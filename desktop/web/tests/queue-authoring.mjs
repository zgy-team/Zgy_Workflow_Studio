// Real Chromium -> authenticated authoring server -> explicitly queued Blender FBX.
// A deliberately dropped queueStart acknowledgement must not replay the launch.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {once} from 'node:events'
import {mkdtemp,mkdir,readFile,readdir,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,isAbsolute} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'

const blender=process.env.ZGY_TEST_BLENDER
if(!blender){console.log('SKIP queue UI: set ZGY_TEST_BLENDER');process.exit(0)}
assert.ok(isAbsolute(blender),'ZGY_TEST_BLENDER must be absolute')
const root=fileURLToPath(new URL('../../../',import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'zgy-queue-ui-'))
const src=join(tmp,'src'),out=join(tmp,'out'),scene=join(src,'shot.blend')
const hash=async file=>createHash('sha256').update(await readFile(file)).digest('hex')
const env={...process.env,BLENDER_USER_CONFIG:join(tmp,'cfg'),BLENDER_USER_SCRIPTS:join(tmp,'scripts'),
  BLENDER_USER_DATAFILES:join(tmp,'data')}
let server,browser
try {
  await Promise.all([mkdir(src),mkdir(out)])
  const host=spawnSync(blender,['--background','--factory-startup','--disable-autoexec','--threads','1',
    '--python-exit-code','17','--python-expr',
    "import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='Body'; bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])",'--',scene],
  {cwd:tmp,env,encoding:'utf8',timeout:90000})
  assert.equal(host.status,0,host.stdout+'\n'+host.stderr)
  const before=await hash(scene)
  server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser','--authoring',
    '--draft-directory',join(tmp,'drafts'),'--execution','--execution-source-root',src,
    '--execution-output-root',out,'--blender-program',blender],{cwd:root,env,stdio:['ignore','pipe','pipe']})
  const url=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('Timed out starting server')),10000)
    const fail=error=>{clearTimeout(timer);reject(error)};server.once('error',fail)
    server.once('exit',code=>fail(Error('Server exited: '+code)))
    server.stdout.on('data',buf=>{const u=String(buf).match(/http:\/\/127\.0\.0\.1:\d+\//)
      if(u){clearTimeout(timer);resolve(u[0])}})
  })
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?
    {executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?
    {channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  const page=await browser.newPage({viewport:{width:1440,height:900}})
  const errors=[],actions=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.url().endsWith('/api/execution') && r.method()==='POST')actions.push(r.postDataJSON().action)})
  page.setDefaultTimeout(12000)
  await page.goto(url)
  // The authoring API prepares only synthetic test data; queue operations below are all UI clicks.
  await page.evaluate(async ({scene,out})=>{
    const token=document.querySelector('meta[name="studio-session"]').content
    const call=async p=>{
      const r=await fetch('/api/authoring',{method:'POST',headers:{'Content-Type':'application/json','X-Studio-Session':token},
        body:JSON.stringify({api:1,workspace:'blender-fbx',...p})})
      const result=await r.json();if(!r.ok)throw Error(JSON.stringify(result));return result
    }
    const state=await call({action:'load'})
    await call({action:'edit',revision:state.revision,operations:[
      {kind:'params',id:'source',values:{source:scene}},
      {kind:'params',id:'output',values:{directory:out,name:'queueUI'}},
      {kind:'params',id:'selection',values:{targets:['Body']}},
      {kind:'params',id:'frames',values:{frames:[1,3]}}
    ]})
  },{scene,out})
  await page.locator('.topbar').getByRole('combobox').first().click()
  await page.getByRole('option',{name:'Blender',exact:true}).click()
  await page.waitForFunction(()=>document.querySelector('.canvas-toolbar small')?.textContent==='BLENDER')
  await page.getByRole('button',{name:'后台运行',exact:true}).click()
  const add=async()=>{
    await page.getByTestId('run-prepare').click()
    await page.getByTestId('queue-add').click()
    await page.getByTestId('queue-list').locator('[data-state="pending"]').waitFor()
  }
  const list=page.getByTestId('queue-list')
  await add()
  assert.ok((await list.innerText()).includes('queueUI_fbx.fbx'))
  await list.getByTestId('queue-remove').click()
  await list.locator('li').waitFor({state:'detached'})
  await add()
  await page.getByRole('button',{name:'返回画布',exact:true}).click()
  await page.getByRole('button',{name:'后台运行',exact:true}).click()
  await list.locator('[data-state="pending"]').waitFor()
  assert.deepEqual(await readdir(out),[])
  assert.equal(actions.filter(x=>['start','queueStart'].includes(x)).length,0)

  const dropAck=process.env.ZGY_TEST_DROP_ACK==='1'
  if(dropAck){
    await page.route('**/api/execution',async route=>{
      if(route.request().postDataJSON()?.action!=='queueStart'){await route.continue();return}
      const response=await route.fetch();assert.equal(response.status(),200)
      await route.abort('failed')
    })
  }
  await page.getByTestId('queue-start').click()
  if(dropAck)await page.getByRole('button',{name:'刷新队列',exact:true}).click()
  await list.locator('[data-state="succeeded"]').waitFor({timeout:90000})
  assert.equal(await list.locator('li').count(),1)
  assert.equal(actions.filter(x=>x==='queueStart').length,1)
  assert.equal(actions.filter(x=>x==='start').length,0)
  assert.equal(await page.getByTestId('queue-start').isDisabled(),true)
  assert.deepEqual(await readdir(out),['queueUI_fbx.fbx'])
  assert.ok((await readFile(join(out,'queueUI_fbx.fbx'))).subarray(0,23).toString().startsWith('Kaydara FBX Binary'))
  assert.equal(await hash(scene),before)
  assert.deepEqual(errors,[])
  console.log('PASS Chromium queue: add/remove, reopen pending without execution, one explicit launch, verified real FBX, source unchanged. Dropped ACK:',dropAck)
} finally {
  try{
    if(browser)await browser.close()
    if(server?.pid && server.exitCode===null && server.signalCode===null){const done=once(server,'exit');server.kill();await done}
  } finally {await rm(tmp,{recursive:true,force:true})}
}
