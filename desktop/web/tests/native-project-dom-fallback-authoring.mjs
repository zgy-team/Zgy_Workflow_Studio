// Actual signed inert-DOM snapshot and project-only retry on Chromium + real
// isolated Python children. This is NOT Tauri's native window destroy/reap test;
// Windows CI separately exercises the real Rust/WebView2 supervisor.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {createHash,createPublicKey,randomBytes,verify} from 'node:crypto'
import {once} from 'node:events'
import {cp,mkdir,mkdtemp,readFile,rm,writeFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {createInterface} from 'node:readline'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-native-dom-recovery-')),fixture=join(tmp,'isolated project'),python=process.env.STUDIO_PYTHON||'python'
const sha=bytes=>createHash('sha256').update(bytes).digest('hex')
const pending=join(fixture,'config/workflow_studio/web_resource_cache/selection/pending.json'),draft=join(fixture,'config/workflow_studio/web_graph/maya-fbx/workspace.json')
let browser,active
async function prepare(){
  for(const item of ['tools/studio_native_authoring.py','workflow_studio','launch_web_studio.py','desktop/web/dist','desktop/web/kit-lock.json','desktop/native/protocol/src/lib.rs','registry']){
    await mkdir(join(fixture,item,'..'),{recursive:true});await cp(join(root,item),join(fixture,item),{recursive:true})
  }
  const proc=spawn(python,['-B',join(root,'tools/prepare_native_signed_fixture.py'),'--root',fixture],{cwd:root,stdio:['ignore','inherit','inherit']})
  assert.deepEqual(await once(proc,'exit'),[0,null])
  const protocol=await readFile(join(fixture,'desktop/native/protocol/src/lib.rs'),'utf8')
  const bytes=protocol.match(/const PUBLISHER_KEY: Option<\[u8; 32\]> = Some\(\[([\d,]+)\]\);/)?.[1].split(',').map(Number)
  assert.equal(bytes?.length,32);assert.ok(bytes.every(n=>Number.isInteger(n)&&n>=0&&n<=255))
  return Buffer.from(bytes)
}
async function launch(publicRaw,projectOnly){
  assert.equal(active,undefined,'previous authoring context must be reaped')
  const proc=spawn(python,['-I','-S','-B',join(fixture,'tools/studio_native_authoring.py')],{cwd:tmp,stdio:['pipe','pipe','inherit']})
  const ended=once(proc,'exit'),nonce=randomBytes(16).toString('hex'),seen=new Set(),lines=createInterface({input:proc.stdout})
  const key=createPublicKey({key:Buffer.concat([Buffer.from('302a300506032b6570032100','hex'),publicRaw]),format:'der',type:'spki'})
  let accept,reject,brokerError,readyCount=0
  const started=new Promise((yes,no)=>{accept=yes;reject=no})
  const send=frame=>proc.stdin.write(JSON.stringify(frame)+'\n')
  const broker=(async()=>{try{for await(const line of lines){
    const frame=JSON.parse(line);assert.equal(frame.protocol,3);assert.equal(frame.nonce,nonce)
    if(frame.kind==='native-ready'){assert.equal(++readyCount,1);accept(frame);continue}
    assert.equal(projectOnly,false,'project-only cannot request verification')
    assert.equal(frame.kind,'native-verify');assert.match(frame.requestId,/^[0-9a-f]{32}$/);assert.ok(!seen.has(frame.requestId));seen.add(frame.requestId)
    const bytes=Buffer.from(frame.manifestBase64,'base64'),signature=Buffer.from(frame.signatureBase64,'base64');assert.equal(sha(bytes),frame.manifestSha256);assert.equal(signature.length,64)
    send({kind:'native-verified',protocol:3,nonce,requestId:frame.requestId,manifestSha256:frame.manifestSha256,verified:verify(null,bytes,key,signature)})
  }}catch(e){brokerError=e;reject(e);proc.kill()}})()
  active={proc,ended,broker,lines,nonce}
  send({kind:'native-hello',protocol:3,nonce,publisherKey:projectOnly?null:publicRaw.toString('hex'),...(projectOnly?{startupMode:'project-only'}:{})})
  let timer
  const ready=await Promise.race([started,ended.then(([c])=>{throw Error('native child exited '+c)}),new Promise((_,no)=>timer=setTimeout(()=>no(Error('native ready timeout')),20000))]).finally(()=>clearTimeout(timer))
  const origin='http://127.0.0.1:'+ready.port+'/'
  return {...active,ready,origin,close:async()=>{proc.stdin.end();const watchdog=setTimeout(()=>proc.kill(),9000);try{assert.deepEqual(await ended,[0,null]);await broker;if(brokerError)throw brokerError;await assert.rejects(fetch(origin));active=undefined}finally{clearTimeout(watchdog);lines.close()}}}
}
try{
 const publicRaw=await prepare()
 // A prepared signed bundle with valid metadata and inert JS cannot reach the DOM gate.
 await writeFile(pending,await readFile(join(fixture,'fixture-dom-pending.json')))
 const selectionBytes=await readFile(pending),draftBytes=await readFile(draft)
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const first=await launch(publicRaw,false);assert.equal(first.ready.resourceStatus,'verified_snapshot');assert.equal(first.ready.resource.resourceVersion,'web-2')
 const context=await browser.newContext(),page=await context.newPage()
 assert.equal((await page.goto(first.origin)).status(),200)
 assert.equal(await page.locator('meta[name=studio-resource-version]').getAttribute('content'),'web-2')
 await page.waitForLoadState('load');assert.equal(await page.locator('.studio-shell,.workspace,.statusbar').count(),0)
 assert.deepEqual(await readFile(pending),selectionBytes);assert.deepEqual(await readFile(draft),draftBytes)
 await context.close();await first.close()
 const retry=await launch(publicRaw,true);assert.notEqual(retry.nonce,first.nonce);assert.notEqual(retry.ready.port,first.ready.port)
 assert.equal(retry.ready.resourceStatus,'project_requested');assert.equal(retry.ready.resource,null)
 const second=await browser.newContext(),recovered=await second.newPage(),errors=[],writes=[]
 recovered.on('pageerror',e=>errors.push(e.message));recovered.on('request',r=>{if(r.url().endsWith('/api/authoring')&&['edit','layout','gesture-commit','journal-commit','undo','redo'].includes(r.postDataJSON()?.action))writes.push(r.postDataJSON().action)})
 assert.equal((await recovered.goto(retry.origin)).status(),200)
 await recovered.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelector('.workspace .zgy-gnode'))
 assert.equal(await recovered.locator('meta[name=studio-resource-status]').getAttribute('content'),'project_requested')
 assert.equal(await recovered.locator('meta[name=studio-resource-manager],meta[name=studio-native-resource-manager],meta[name=studio-resource-version]').count(),0)
 assert.equal(await recovered.getByRole('button',{name:'更新管理',exact:true}).count(),1)
 await recovered.getByRole('button',{name:'更新管理',exact:true}).click()
 assert.equal(await recovered.getByTestId('studio-resource-status').innerText(),'本次使用项目界面')
 assert.equal(await recovered.getByRole('button',{name:'检查可安装资源'}).count(),0)
 assert.deepEqual(errors,[]);assert.deepEqual(writes,[])
 assert.deepEqual(await readFile(pending),selectionBytes);assert.deepEqual(await readFile(draft),draftBytes)
 await second.close();await retry.close()
 console.log('PASS: actual signed inert DOM, closed old child, new project-only child DOM without manager, preserved pending and draft bytes')
}finally{if(active)active.proc.kill();if(browser)await browser.close();await rm(tmp,{recursive:true,force:true})}
