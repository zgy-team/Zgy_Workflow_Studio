// Actual Chromium App + actual isolated Python P4 owner. Native WebView2
// window behavior is NOT claimed here: native-desktop.yml owns that test.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {randomBytes} from 'node:crypto'
import {cp,mkdir,mkdtemp,readFile,rm,writeFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createInterface} from 'node:readline'
import {chromium} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url))
const fixtureMarker=await readFile(join(root,'.p4-owner-window-fixture'),'utf8')
assert(['isolated-checkpoint','isolated-negative-checkpoint','isolated-successful-close'].includes(fixtureMarker))
const negative=process.argv.includes('--negative'),success=process.argv.includes('--successful-close')
assert(!(negative&&success))
const tmp=await mkdtemp(join(tmpdir(),'studio-owner-browser-fixture-')),fixture=join(tmp,'isolated project')
const python=process.env.STUDIO_PYTHON||'python'
let browser,proc,ended
const wait=async(promise,ms)=>{let timer
 try{return await Promise.race([promise,new Promise((_,no)=>timer=setTimeout(()=>no(Error('fixture timeout')),ms))])}finally{clearTimeout(timer)}
}
try{
 for(const item of ['tools/studio_native_authoring.py','tools/check_owner_checkpoint_fixture.py','workflow_studio',
   'launch_web_studio.py','desktop/web/src/snapshot.json','desktop/web/kit-lock.json','desktop/native/protocol/src/lib.rs','registry']){
   await mkdir(join(fixture,item,'..'),{recursive:true});await cp(join(root,item),join(fixture,item),{recursive:true})
 }
 await cp(join(root,'desktop/web/owner-checkpoint-test-dist'),join(fixture,'desktop/web/dist'),{recursive:true})
 await writeFile(join(fixture,'.p4-owner-window-fixture'),negative?'isolated-negative-checkpoint':success?'isolated-successful-close':'isolated-checkpoint')
 const nonce=randomBytes(16).toString('hex'),closeId=randomBytes(16).toString('hex')
 proc=spawn(python,['-I','-S','-B',join(fixture,'tools/studio_native_authoring.py')],{cwd:tmp,stdio:['pipe','pipe','inherit']})
 ended=once(proc,'exit')
 const lines=createInterface({input:proc.stdout})[Symbol.asyncIterator]()
 const send=async(frame)=>{proc.stdin.write(JSON.stringify(frame)+'\n');const {value,done}=await wait(lines.next(),20000)
  assert(!done);return JSON.parse(value)}
 const ready=await send({kind:'native-hello',protocol:4,nonce,publisherKey:null,closeControl:1})
 assert.equal(ready.kind,'native-ready');assert.equal(ready.protocol,4);assert.equal(ready.closeControl,1)
 const origin='http://127.0.0.1:'+ready.port+'/'
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const page=await browser.newPage(),requests=[],errors=[]
 page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 assert.equal((await page.goto(origin)).status(),200)
 await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelector('.workspace .zgy-gnode'))
 const checkpoints=[];let release,confirmed
 await page.route('**/__studio_fixture_checkpoint_*',async route=>{checkpoints.push(new URL(route.request().url()));await route.fulfill({status:204})})
 await page.route('**/__studio_fixture_released_*',async route=>{assert(!release);release=new URL(route.request().url());await route.fulfill({status:204})})
 await page.route('**/__studio_fixture_confirmed_*',async route=>{assert(!confirmed);confirmed=new URL(route.request().url());await route.fulfill({status:204})})
 // Do not wait for page navigation in the evaluate itself.
 const expiry=performance.now()+6000
 await page.evaluate(({challenge,variant})=>{void window.__STUDIO_TEST_ONLY_OWNER_CHECKPOINT__(challenge,variant)},{challenge:closeId,variant:negative?'negative':'checkpoint'})
 for(let i=0;!checkpoints.length&&i<300;i++)await new Promise(r=>setTimeout(r,50))
 const checkpoint=checkpoints[0]
 assert(checkpoint,'actual actor did not provide a checkpoint')
 const wrong=(closeId[0]==='0'?'1':'0')+closeId.slice(1)
 assert.equal(checkpoint.pathname,'/__studio_fixture_checkpoint_'+(negative?wrong:closeId))
 const {workspace,old,revision}=Object.fromEntries(checkpoint.searchParams)
 assert.equal(workspace,'maya-fbx');assert.match(old,/^(new|stored):[a-f0-9]{64}$/);assert.match(revision,/^stored:[a-f0-9]{64}$/);assert.notEqual(old,revision)
 assert.equal(requests.filter(p=>p.action==='gesture-commit').length,1)
 assert(await page.getByTestId('create-canvas-note').isDisabled())
 const call=async(action,expected,who=closeId)=>{const frame={kind:'native-close-control',protocol:1,nonce,action,closeId:who,...(action==='arm'?{}:{workspace,revision})}
  const result=await send(frame);assert.deepEqual(result,{...frame,kind:'native-close-result',status:expected})}
 if(negative){
  // Actual same challenge held until this test's independent deadline.
  assert(performance.now()<expiry)
  await new Promise(r=>setTimeout(r,Math.ceil(expiry-performance.now())+20))
  assert(performance.now()>=expiry)
  await page.evaluate(challenge=>window.__STUDIO_TEST_ONLY_OWNER_CHECKPOINT___LATE(challenge),closeId)
  for(let i=0;checkpoints.length<2&&i<100;i++)await new Promise(r=>setTimeout(r,50))
  assert.equal(checkpoints.length,2)
  assert.equal(checkpoints[1].pathname,'/__studio_fixture_checkpoint_'+closeId)
  assert.equal(checkpoints[1].search,checkpoint.search)
  // Read-only diagnostic only; neither navigation was an owner arm.
  await call('status','blocked')
  assert(await page.getByTestId('create-canvas-note').isDisabled())
  assert.equal(release,undefined)
 }else if(success){
  await call('arm','armed');await call('prepare','sealed');await call('status','sealed')
  const confirmation=randomBytes(16).toString('hex')
  await page.evaluate(({challenge,confirmation})=>window.__STUDIO_TEST_ONLY_OWNER_CHECKPOINT___CONFIRM(challenge,confirmation),{challenge:closeId,confirmation})
  for(let i=0;!confirmed&&i<100;i++)await new Promise(r=>setTimeout(r,50))
  assert(confirmed)
  assert.equal(confirmed.pathname,'/__studio_fixture_confirmed_'+closeId+'_'+confirmation)
  assert.deepEqual(Object.fromEntries(confirmed.searchParams),{workspace,revision})
  // Independent exact private status after the new actual page confirmation.
  await call('status','sealed')
  assert(await page.getByTestId('create-canvas-note').isDisabled())
  assert.equal(release,undefined)
  assert.equal(checkpoints.length,1)
 }else{
  await call('arm','armed');await call('prepare','sealed');await call('status','sealed')
  await call('prepare','blocked');await call('cancel','released');await call('status','released')
  await call('prepare','blocked')
  await page.evaluate(challenge=>window.__STUDIO_TEST_ONLY_OWNER_CHECKPOINT___RELEASE(challenge),closeId)
  for(let i=0;!release&&i<100;i++)await new Promise(r=>setTimeout(r,50))
  assert(release);assert.equal(release.pathname,'/__studio_fixture_released_'+closeId)
  assert(!(await page.getByTestId('create-canvas-note').isDisabled()))
  assert.equal(checkpoints.length,1)
 }
 assert.equal(requests.filter(p=>p.action==='gesture-commit').length,1)
 assert.equal(page.url(),origin)
 assert.deepEqual(errors,[])
 if(success)await page.close()
 proc.stdin.end();assert.deepEqual(await wait(ended,9000),[0,null]);proc=null
 const check=spawn(python,['-B',join(fixture,'tools/check_owner_checkpoint_fixture.py')],{stdio:'inherit'})
 assert.deepEqual(await wait(once(check,'exit'),5000),[0,null])
 console.log(negative?'PASS: actual Chromium held wrong and late fixture navigations, P4 unarmed status blocked, same document frozen and persisted single gesture':success?'PASS: actual Chromium frozen page confirmation, second exact P4 status sealed, browser page close and graceful EOF, persisted single gesture (not native window)':'PASS: actual Chromium actor drain, exact isolated P4 seal/status/cancel, release and persisted single gesture')
}finally{
 if(proc&&proc.exitCode===null&&proc.signalCode===null){proc.kill();await ended}
 if(browser)await browser.close()
 await rm(tmp,{recursive:true,force:true})
}
