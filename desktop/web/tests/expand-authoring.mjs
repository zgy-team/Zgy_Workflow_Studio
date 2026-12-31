// Walk the rendered inspector against a real loopback service. Never start a DCC.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {mkdtemp,readFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {once} from 'node:events'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-expand-')),drafts=join(tmp,'drafts')
const python=process.env.STUDIO_PYTHON||'python', graph=async()=>JSON.parse(await readFile(join(drafts,'maya-abc','workspace.json'),'utf8')).graph
let server,browser
try {
  const fixture=spawnSync(python,['-B','tests/web_composite_fixture.py',drafts],{cwd:root,encoding:'utf8'})
  assert.equal(fixture.status,0,fixture.stderr)
  const before=await graph()
  server=spawn(python,['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',drafts],{cwd:root,stdio:['ignore','pipe','pipe']})
  const url=await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(Error('server startup timeout')),12000);server.stdout.on('data',b=>{const u=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(u){clearTimeout(timeout);resolve(u[0])}});server.once('error',reject);server.once('exit',()=>{clearTimeout(timeout);reject(Error('server exited'))})})
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  const page=await browser.newPage({viewport:{width:1500,height:920}}), errors=[],actions=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.url().endsWith('/api/authoring'))actions.push(r.postDataJSON().action)})
  const open=()=>page.getByRole('button',{name:/精确模型导出 ABC/}).click()
  const outer=page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header')
  const wait=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON().action===action)
  await page.goto(url);await open();await outer.dblclick()
  await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible()
  await expect(page.getByTestId('expand-composite')).toHaveCount(0)
  await page.getByRole('button',{name:'返回上一级',exact:true}).click();await outer.click()
  const response=wait('expand');await page.getByTestId('expand-composite').click()
  assert.equal((await response).status(),200);await expect(outer).toHaveCount(0)
  const after=await graph();assert.deepEqual(after.composites,before.composites);assert.notDeepEqual(after.nodes,before.nodes)
  await page.reload();await open();await expect(outer).toHaveCount(0)
  const undone=wait('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await undone).status(),200)
  await expect(outer).toBeVisible();assert.deepEqual(await graph(),before)
  const redone=wait('redo');await page.getByRole('button',{name:'重做',exact:true}).click();assert.equal((await redone).status(),200)
  await expect(outer).toHaveCount(0);assert.deepEqual(await graph(),after)
  assert.equal(actions.filter(a=>a==='expand').length,1);assert.deepEqual(actions.filter(a=>!['load','catalog','inspect','palette','choices','favorites-list','appearance-get','expand','undo','redo'].includes(a)),[])
  assert.deepEqual(errors,[]);console.log('Nested composite expand, read-only guard, cold reload and undo/redo passed in Chromium.')
} finally {
  await browser?.close()
  if(server&&server.exitCode===null&&server.signalCode===null){const gone=once(server,'exit');server.kill();await gone}
  await rm(tmp,{recursive:true,force:true})
}
