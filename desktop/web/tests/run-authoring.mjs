// Real browser -> explicitly enabled loopback authoring server -> real Blender -> FBX.
// ZGY_TEST_BLENDER is a trusted absolute executable path, supplied only to the server.
import assert from 'node:assert/strict'
import {spawn, spawnSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {once} from 'node:events'
import {mkdtemp, mkdir, readFile, readdir, rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,isAbsolute} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'

const blender=process.env.ZGY_TEST_BLENDER
if (!blender) { console.log('SKIP real execution UI: set ZGY_TEST_BLENDER'); process.exit(0) }
assert.ok(isAbsolute(blender), 'ZGY_TEST_BLENDER must be absolute')
const root=fileURLToPath(new URL('../../../', import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'zgy-web-run-ui-'))
const src=join(tmp,'src'), out=join(tmp,'out'), drafts=join(tmp,'drafts'), scene=join(src,'shot.blend')
const hash=async p=>createHash('sha256').update(await readFile(p)).digest('hex')
let server,browser
try {
  await Promise.all([mkdir(src),mkdir(out)])
  const fixture=spawnSync(blender,['--background','--factory-startup','--disable-autoexec','--threads','1',
    '--python-exit-code','17','--python-expr',
    "import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='Body'; bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])",
    '--',scene],{cwd:tmp,env:{...process.env,BLENDER_USER_CONFIG:join(tmp,'cfg'),BLENDER_USER_SCRIPTS:join(tmp,'scripts'),BLENDER_USER_DATAFILES:join(tmp,'data')},encoding:'utf8',timeout:90000})
  assert.equal(fixture.status,0,fixture.stdout+'\n'+fixture.stderr)
  const before=await hash(scene)
  server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',drafts,
    '--execution','--execution-source-root',src,'--execution-output-root',out,'--blender-program',blender],
    {cwd:root,stdio:['ignore','pipe','pipe']})
  const url=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(new Error('Timed out starting Web Studio')),10000)
    server.stdout.on('data',b=>{const u=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(u){clearTimeout(timer);resolve(u[0])}})
    server.once('exit',code=>{clearTimeout(timer);reject(new Error('Server exited '+code))})
  })
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  const page=await browser.newPage({viewport:{width:1440,height:900}})
  const errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(12000)
  await page.goto(url)
  // Exercise the real draft API for fixture setup, not a mock of Vue or execution.
  await page.evaluate(async ({scene,out})=>{
    const token=document.querySelector('meta[name="studio-session"]').content
    const call=async p=>{
      const r=await fetch('/api/authoring',{method:'POST',headers:{'Content-Type':'application/json','X-Studio-Session':token},body:JSON.stringify({api:1,workspace:'blender-fbx',...p})})
      const result=await r.json()
      if(!r.ok)throw Error(JSON.stringify(result))
      return result
    }
    const state=await call({action:'load'})
    await call({action:'edit',revision:state.revision,operations:[
      {kind:'params',id:'source',values:{source:scene}},
      {kind:'params',id:'output',values:{directory:out,name:'ui'}},
      {kind:'params',id:'selection',values:{targets:['Body']}},
      {kind:'params',id:'frames',values:{frames:[1,3]}}
    ]})
  },{scene,out})
  await page.locator('.topbar').getByRole('combobox').first().click()
  await page.getByRole('option',{name:'Blender',exact:true}).click()
  await page.waitForFunction(()=>document.querySelector('.canvas-toolbar small')?.textContent==='BLENDER')
  await page.getByRole('button',{name:'后台运行',exact:true}).click()
  await page.getByTestId('run-prepare').click()
  await page.getByTestId('run-start').waitFor()
  assert.deepEqual(await readdir(out),[],'Previewing the run must not write FBX')
  const dropAck=process.env.ZGY_TEST_DROP_ACK==='1'
  let count=0, resolveStart
  const serverAccepted=new Promise(resolve=>{resolveStart=resolve})
  page.on('request',r=>{if(r.url().endsWith('/api/execution')&&r.postDataJSON()?.action==='start')count++})
  if(dropAck) {
    await page.route('**/api/execution',async route=>{
      if(route.request().postDataJSON()?.action!=='start'){await route.continue();return}
      const result=await route.fetch()
      resolveStart(await result.json())
      await route.abort('failed') // The server accepted it; only the browser's response is lost.
    })
  } else {
    page.on('response',async r=>{
      if(r.url().endsWith('/api/execution')&&r.request().postDataJSON()?.action==='start')resolveStart(await r.json())
    })
  }
  await page.getByTestId('run-start').click()
  await page.getByRole('button',{name:'返回画布',exact:true}).click()
  await page.getByRole('button',{name:'后台运行',exact:true}).click()
  await page.locator('[data-testid="run-status"][data-state="succeeded"]').waitFor({timeout:100000})
  const start=await serverAccepted;assert.ok(start.runId,JSON.stringify(start))
  assert.equal(count,1,'Never replay a start operation, even after a lost response')
  const outputText=await page.getByTestId('run-output').allTextContents()
  assert.ok(outputText.some(t=>t.includes('ui_fbx.fbx')),JSON.stringify(outputText))
  assert.deepEqual(await readdir(out),['ui_fbx.fbx'])
  assert.ok((await readFile(join(out,'ui_fbx.fbx'))).subarray(0,23).toString().startsWith('Kaydara FBX Binary'))
  assert.equal(await hash(scene),before)
  assert.deepEqual(errors,[])
  console.log('PASS: Chromium confirmed prepared run; Blender FBX verified; switching panels preserved it; source unchanged; start count = 1; dropped ACK =',dropAck)
} finally {
  if(browser)await browser.close()
  if(server && server.exitCode===null && server.signalCode===null){
    const exit=once(server,'exit');server.kill();await exit
  }
  await rm(tmp,{recursive:true,force:true})
}
