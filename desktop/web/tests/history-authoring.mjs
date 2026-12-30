// Real Chromium and loopback HTTP with synthetic restart receipts. No DCC child is launched.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,mkdir,writeFile,readdir,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url))
const folder=await mkdtemp(join(tmpdir(),'zgy-history-ui-'))
const src=join(folder,'src'), out=join(folder,'out'), drafts=join(folder,'drafts')
const journal=join(drafts,'.execution'), host=join(folder,process.platform==='win32'?'blender.exe':'blender')
let server,browser
try {
  await Promise.all([mkdir(src),mkdir(out),mkdir(journal,{recursive:true}),writeFile(host,'fixture only',{mode:0o700})])
  const ids=Array.from({length:12},(_,i)=>(256+i).toString(16).padStart(32,'0')).reverse()
  const older=ids[11], broken=ids[3]
  for (const id of ids) {
    const dir=join(journal,id), info={runId:id,workspace:'blender-obj',revision:'test-revision'}
    await mkdir(dir)
    await writeFile(join(dir,'web.json'),JSON.stringify(info))
    const state=id===older?'succeeded':'failed'
    const nodes=[{path:['result'],state,ref:'builtin.blender.export.obj-snapshot@1.0.0',
                  message:'fixture '+id,outputs:[join(out,'test-'+id+'.obj')]}]
    await writeFile(join(dir,'ledger.json'),id===broken?'truncated':JSON.stringify({schema:1,workflow:"fixture",state,nodes}))
  }
  await writeFile(join(journal,'latest.json'),JSON.stringify({runId:ids[0],recent:ids}))
  server=spawn(process.env.STUDIO_PYTHON||'python',['-u','launch_web_studio.py','--no-browser',
    '--authoring','--draft-directory',drafts,'--execution','--execution-source-root',src,
    '--execution-output-root',out,'--blender-program',host],{cwd:root,stdio:['ignore','pipe','pipe']})
  const url=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(new Error('Web server did not start')),12000)
    const abort=e=>{ clearTimeout(timer); reject(e) };server.once('error',abort)
    server.once('exit',code=>abort(new Error('Web server exit '+code)))
    server.stdout.on('data',data=>{const match=String(data).match(/http:\/\/127\.0\.0\.1:\d+\//)
      if(match){clearTimeout(timer);resolve(match[0])}})
  })
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?
    {executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?
    {channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  const page=await browser.newPage({viewport:{width:1280,height:800}})
  page.setDefaultTimeout(10000)
  const errors=[],requests=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{ if(r.method()==='POST'&&r.url().endsWith('/api/execution'))requests.push(r.postDataJSON()) })
  await page.goto(url)
  await page.getByRole('button',{name:'后台运行',exact:true}).click()
  const live=page.locator('[data-testid="run-status"][data-state="failed"]')
  await live.waitFor()
  await page.getByTestId('run-history-toggle').click()
  await page.getByTestId('run-history-more').waitFor()
  const rows=page.getByTestId('run-history-item')
  assert.deepEqual(await rows.evaluateAll(rs=>rs.map(r=>r.dataset.runId)),ids.slice(0,10))
  await page.getByTestId('run-history-more').click()
  await page.locator('[data-run-id="'+older+'"][data-testid="run-history-item"]').waitFor()
  assert.deepEqual(await rows.evaluateAll(rs=>rs.map(r=>r.dataset.runId)),ids)
  const detail=page.getByTestId('run-history-detail')
  await rows.nth(ids.indexOf(broken)).click()
  await detail.getByRole('alert').waitFor()
  await rows.nth(11).click()
  await detail.getByText('fixture '+older,{exact:true}).waitFor()
  assert.ok((await detail.innerText()).includes('test-'+older+'.obj'))
  assert.equal(await live.isVisible(),true,'查看成功的旧记录不应改写最新失败的状态')
  assert.equal(await page.getByTestId('run-cancel').count(),0)
  await page.getByTestId('run-history-toggle').click()
  assert.equal(await detail.count(),0)
  // The run panel now reads the queue as well; none of these actions can write or execute.
  assert.ok(requests.every(r=>['status','history','queue'].includes(r.action)))
  assert.ok(requests.some(r=>r.action==='history'&&r.cursor===ids[10]))
  assert.deepEqual(await readdir(out),[])
  assert.deepEqual(errors,[])
  console.log('PASS Chromium: 12 durable fixture rows, pagination, corrupt detail isolated, archive distinct from live status, zero writes or starts')
} finally {
  try {
    if(browser)await browser.close()
    if(server?.pid&&server.exitCode===null&&server.signalCode===null){
      const done=once(server,'exit');server.kill();await done
    }
  } finally {await rm(folder,{recursive:true,force:true})}
}
