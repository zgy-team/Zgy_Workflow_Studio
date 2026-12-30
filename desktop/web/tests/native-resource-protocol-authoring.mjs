// True native Python child protocol 2 with external Node Ed25519 verification.
// Temporary signed actual Web build only; no production key, no native EXE claim.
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
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-native-verifier-browser-')),project=join(tmp,'project with spaces'),python=process.env.STUDIO_PYTHON||'python'
const product=JSON.parse(await readFile(join(root,'desktop/web/src/snapshot.json'),'utf8')).productVersion
const kit=JSON.parse(await readFile(join(root,'desktop/web/kit-lock.json'),'utf8'))
const cache=join(project,'config/workflow_studio/web_resource_cache'),draft=join(project,'config/workflow_studio/web_graph/maya-blank/workspace.json'),pointer=join(cache,'selection/pending.json')
const setupCode=`
import json, shutil, sys
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from workflow_studio.runtime import web_release,web_candidate,web_selection
from workflow_studio.version import __version__
project,root=Path(sys.argv[1]),Path(sys.argv[2])
kit=json.loads(Path("desktop/web/kit-lock.json").read_text(encoding="utf8"))
source=root/"signed"
shutil.copytree(Path("desktop/web/dist"),source)
p=source/"index.html";s=p.read_bytes()
assert s.count(b"</head>")==1
p.write_bytes(s.replace(b"</head>",b'<meta name="studio-resource-version" content="web-908"><meta name="local-test-fixture" content="native-protocol-two"></head>'))
key=Ed25519PrivateKey.generate()
public=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
(root/"public.raw").write_bytes(public)
manifest,archive=web_release.build(source,"web-908",kit["version"],"a"*40,core_version=__version__,kit_commit=kit["commit"])
options=dict(cache_root=project/"config/workflow_studio/web_resource_cache",expected_version="web-908",trusted_public_key=public)
web_candidate.stage_signed_candidate(manifest,archive,key.sign(manifest),**options)
web_candidate.prepare_signed_candidate(**options)
web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(manifest),expected_core_version=__version__,**options)
(root/"expected-manifest.json").write_bytes(manifest)
`
let browser,owner
try{
 for(const item of ['tools/studio_native_authoring.py','launch_web_studio.py','workflow_studio','desktop/web/dist','registry']){
  await mkdir(join(project,item,'..'),{recursive:true});await cp(join(root,item),join(project,item),{recursive:true})
 }
 const setup=spawn(python,['-B','-c',setupCode,project,tmp],{cwd:root,stdio:['ignore','inherit','inherit']})
 assert.deepEqual(await once(setup,'exit'),[0,null])
 const publicRaw=await readFile(join(tmp,'public.raw')),manifest=await readFile(join(tmp,'expected-manifest.json'))
 // Ed25519 raw public key -> standard SPKI; Node actually verifies signatures.
 const key=createPublicKey({key:Buffer.concat([Buffer.from('302a300506032b6570032100','hex'),publicRaw]),format:'der',type:'spki'})
 const manifestSha256=createHash('sha256').update(manifest).digest('hex'),originalPointer=await readFile(pointer)
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 async function launch(expected,run){
  owner=spawn(python,['-I','-S','-B',join(project,'tools/studio_native_authoring.py')],{cwd:tmp,stdio:['pipe','pipe','inherit']})
  const proc=owner,ended=once(proc,'exit'),lines=createInterface({input:proc.stdout}),iterator=lines[Symbol.asyncIterator]()
  const nonce=randomBytes(16).toString('hex'),seen=new Set(),verdicts=[]
  let context,origin
  function send(data){proc.stdin.write(JSON.stringify(data)+'\n')}
  try{
   send({kind:'native-hello',protocol:2,nonce,publisherKey:publicRaw.toString('hex')})
   let ready
   for(let i=0;i<9;i++){
    let timer
    const line=await Promise.race([iterator.next(),ended.then(([code])=>{throw Error('child exited '+code)}),new Promise((_,reject)=>timer=setTimeout(()=>reject(Error('native message timeout')),10000))]).finally(()=>clearTimeout(timer))
    assert.equal(line.done,false);const frame=JSON.parse(line.value)
    assert.equal(frame.nonce,nonce);assert.equal(frame.protocol,2)
    if(frame.kind==='native-ready'){ready=frame;break}
    assert.equal(frame.kind,'native-verify');assert.match(frame.requestId,/^[a-f0-9]{32}$/);assert.ok(!seen.has(frame.requestId));seen.add(frame.requestId)
    const bytes=Buffer.from(frame.manifestBase64,'base64'),sig=Buffer.from(frame.signatureBase64,'base64')
    assert.deepEqual(bytes,manifest);assert.equal(frame.manifestSha256,manifestSha256)
    assert.equal(createHash('sha256').update(bytes).digest('hex'),frame.manifestSha256);assert.equal(sig.length,64)
    const verified=verify(null,bytes,key,sig);verdicts.push(verified)
    send({kind:'native-verified',protocol:2,nonce,requestId:frame.requestId,manifestSha256,verified})
   }
   assert.ok(ready);assert.equal(ready.resourceStatus,expected);assert.equal(ready.version,product);assert.equal(ready.mode,'authoring')
   if(expected==='verified_snapshot'){
    assert.ok(verdicts.length>=1&&verdicts.every(Boolean))
    assert.equal(ready.resource.resourceVersion,'web-908');assert.equal(ready.resource.manifestSha256,manifestSha256);assert.equal(ready.resource.kitVersion,kit.version);assert.equal(ready.resource.kitCommit,kit.commit);assert.equal(ready.resource.coreVersion,product)
   }else{assert.ok(verdicts.includes(false),'actual verifier must reject damaged signature');assert.equal(ready.resource,null)}
   origin='http://127.0.0.1:'+ready.port+'/'
   context=await browser.newContext({viewport:{width:1440,height:900}})
   await context.addInitScript(()=>{window.__unexpectedNativeInvoke=0;window.__TAURI__={core:{invoke(){window.__unexpectedNativeInvoke++;throw Error('unexpected native IPC')}}}})
   const page=await context.newPage();page.setDefaultTimeout(15000)
   const errors=[],writes=[]
   page.on('pageerror',e=>errors.push(String(e)))
   page.on('request',r=>{if(r.url().endsWith('/api/authoring')){const a=r.postDataJSON()?.action;if(['edit','layout','gesture-commit','journal-commit','undo','redo'].includes(a))writes.push(a)}})
   await page.goto(origin);await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接'))
   assert.equal(await page.locator('meta[name="studio-host"]').getAttribute('content'),'local-project')
   assert.equal(await page.locator('meta[name="local-test-fixture"]').count(),expected==='verified_snapshot'?1:0)
   assert.equal(await page.locator('meta[name="studio-resource-manager"]').count(),0)
   assert.match(await page.locator('.brand small').innerText(),/本机项目工作台/)
   await page.getByRole('button',{name:'更新管理',exact:true}).click()
   const manager=page.getByRole('region',{name:'更新管理'})
   assert.equal(await manager.getByTestId('studio-web-version').innerText(),product)
   assert.equal(await manager.getByTestId('kit-version').innerText(),kit.version)
   if(expected==='verified_snapshot')assert.equal(await manager.getByTestId('studio-resource-version').innerText(),'web-908')
   else assert.equal(await manager.getByTestId('studio-resource-version').count(),0)
   await manager.getByRole('button',{name:'关闭',exact:true}).click()
   await page.getByRole('button',{name:/空白工作流/}).click()
   await page.waitForFunction(()=>{const b=document.querySelector('.templates button.active');return b?.textContent.includes('空白工作流')&&!b.disabled})
   await run(page,writes)
   assert.equal(await page.evaluate(()=>window.__unexpectedNativeInvoke),0);assert.deepEqual(errors,[])
   assert.deepEqual(await readFile(pointer),originalPointer)
  }finally{lines.close();if(context)await context.close();proc.stdin.end();const timer=setTimeout(()=>proc.kill(),9000);try{assert.deepEqual(await ended,[0,null]);if(origin)await assert.rejects(fetch(origin))}finally{clearTimeout(timer);owner=undefined}}
 }
 await launch('verified_snapshot',async(page,writes)=>{await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===0);await page.getByRole('button',{name:'添加 打开源场景',exact:true}).click();await page.getByText('草稿已保存',{exact:true}).waitFor();assert.deepEqual(writes,['edit'])})
 const saved=await readFile(draft)
 await writeFile(join(cache,'candidates/web-908/manifest.sig'),Buffer.alloc(64))
 await launch('selection_unavailable',async(page,writes)=>{await page.locator('.zgy-gnode').filter({hasText:'打开源场景'}).waitFor();assert.equal(await page.locator('.zgy-gnode').count(),1);assert.deepEqual(writes,[]);assert.deepEqual(await readFile(draft),saved)})
 console.log('PASS: protocol 2 true -I -S child, actual external Ed25519 verification, native project signed DOM, bad signature real rejection and fallback, persisted draft unchanged')
}finally{if(owner)owner.kill();if(browser)await browser.close();await rm(tmp,{recursive:true,force:true})}
