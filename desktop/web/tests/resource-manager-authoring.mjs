// Real trusted browser UI + same-origin endpoints, with only official-network transport
// replaced by ephemeral signed local fixtures. No production key or external download.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {createHash,createPublicKey,randomBytes,verify} from 'node:crypto'
import {cp,mkdir,mkdtemp,readFile,writeFile,rm,stat} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {createInterface} from 'node:readline'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const temp=await mkdtemp(join(tmpdir(),'studio-resource-manager-'))
const python=process.env.STUDIO_PYTHON||'python'
const native=process.env.STUDIO_RESOURCE_NATIVE==='1',nativeProject=join(temp,'native-project'),
      nativeConfig=join(nativeProject,'config/workflow_studio')
const draft=join(native?join(nativeConfig,'web_graph'):join(temp,'drafts'),'maya-blank','workspace.json')
const pointer=join(native?join(nativeConfig,'web_resource_cache'):join(temp,'cache'),'selection','pending.json')
const allowArchive=join(temp,'allow-web-2')
const calls=join(temp,'transport.log')
const project=JSON.parse(await readFile(join(root,'desktop/web/src/snapshot.json'),'utf8')).productVersion
const kit=JSON.parse(await readFile(join(root,'desktop/web/kit-lock.json'),'utf8'))
const setupCode=`
import json, shutil, sys, subprocess, re
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from workflow_studio.runtime import web_release, web_download
from workflow_studio.version import __version__
root=Path(sys.argv[1]); source=Path("desktop/web/dist")
kit=json.loads(Path("desktop/web/kit-lock.json").read_text(encoding="utf8"))
key=Ed25519PrivateKey.generate()
(root/"public").write_bytes(key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw))
tagged={}
for i in (1,2,3,4):
    resource="web-"+str(i); target=root/resource
    shutil.copytree(source,target)
    path=target/"index.html"; html=path.read_text(encoding="utf8")
    core="0.1.1-dev" if i==4 else __version__
    if i==4: html=html.replace('content="'+__version__+'"','content="'+core+'"',1)
    assert html.count("</head>")==1
    html=re.sub(r'<meta name="studio-resource-version" content="[^"]+">','',html)
    html=html.replace("</head>",'<meta name="studio-resource-version" content="'+resource+'"><meta name="local-test-fixture" content="'+resource+'"></head>')
    path.write_text(html,encoding="utf8")
    manifest,archive=web_release.build(target,resource,kit["version"],subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),core_version=core,kit_commit=kit["commit"])
    name=json.loads(manifest)["archive"]
    assets=root/"transport"/resource;assets.mkdir(parents=True)
    (assets/"studio-web-manifest.json").write_bytes(manifest)
    (assets/"studio-web-manifest.sig").write_bytes(b"x"*64 if i==3 else key.sign(manifest))
    (assets/name).write_bytes(archive)
    tagged[resource]={"manifestSha256":web_release.digest(manifest),"archive":name}
(root/"fixture.json").write_text(json.dumps(tagged))
print("fixture ready",flush=True)
`
const ownerCode=`
import json, threading, sys
from pathlib import Path
from launch_web_studio import server_for
from workflow_studio.runtime import web_download, web_release_index
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig
root=Path(sys.argv[1]); mode=sys.argv[2]
# Shorten only the real production TTL clock in this isolated fixture process.
# The index/manifest/ZIP verification and browser observation remain real.
if mode=="trusted-expiry": web_release_index._INDEX_TTL=8
tagged=json.loads((root/"fixture.json").read_text())
paths={web_download._url(resource,name):root/"transport"/resource/name
       for resource,info in tagged.items() for name in ("studio-web-manifest.json","studio-web-manifest.sig",info["archive"])}
def fixture_transport(url,limit,**kwargs):
    # All URLs must match the fixed official locator. No arbitrary fixture URLs.
    with (root/"transport.log").open("a",encoding="utf8") as log: log.write(url+"\\n")
    if kwargs.get("index"):
        assert url==web_download._INDEX_URL
        data=json.dumps([dict(tag_name=v,draft=False,prerelease=False) for v in tagged]).encode()
    else:
        path=paths[url]
        if path.parent.name=="web-2" and path.suffix==".zip" and not (root/"allow-web-2").exists():
            raise OSError("synthetic network interruption")
        data=path.read_bytes()
    assert len(data)<=limit
    return data
web_download._fetch=fixture_transport
config=SignedResourceConfig(root/"cache",(root/"public").read_bytes())
kwargs={} if mode=="ordinary" else dict(signed_resources=config,resource_manager=True)
if mode.startswith("native-"):
    # Only in the temporary test checkout, use the fixed child entry with the
    # fixture transport above. The actual native handshake and HTTP entry run
    # under -I -S -B, with no child crypto dependency.
    if mode=="native-trusted-expiry": web_release_index._INDEX_TTL=8
    from workflow_studio.desktop_sidecar import serve_sidecar
    serve_sidecar(None,sys.stdin.buffer.raw,sys.stdout.buffer.raw,native=True)
    sys.exit(0)
with server_for(authoring_directory=root/"drafts",module_directory=root/"modules",**kwargs) as server:
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    try:
        print(json.dumps({"url":"http://127.0.0.1:%d/"%server.server_port,"status":server.resource_status}),flush=True)
        sys.stdin.buffer.read(1)
    finally:
        server.shutdown();worker.join(5)
`
let browser,owner
const exists=async p=>stat(p).then(()=>true,e=>{if(e.code==='ENOENT')return false;throw e})
async function setup(){
 if(native){
   for(const item of ['tools/studio_native_authoring.py','launch_web_studio.py','workflow_studio','desktop/web/dist','registry']){
     await mkdir(join(nativeProject,item,'..'),{recursive:true});await cp(join(root,item),join(nativeProject,item),{recursive:true})
   }
   // Test-only wrapper, isolated from the real checkout and never shipped.
   const code='import sys\nfrom pathlib import Path\nsys.path.insert(0,str(Path(__file__).resolve().parents[1]))\n'+ownerCode
   await writeFile(join(nativeProject,'tools','test_resource_transport.py'),code)
 }
 const proc=spawn(python,['-B','-c',setupCode,temp],{cwd:root,stdio:['ignore','pipe','inherit']})
 let output='';proc.stdout.on('data',data=>output+=data)
 assert.deepEqual(await once(proc,'exit'),[0,null]);assert.match(output,/fixture ready/)
 return JSON.parse(await readFile(join(temp,'fixture.json'),'utf8'))
}
async function withEditor(mode,status,run){
 owner=spawn(python,native?['-I','-S','-B',join(nativeProject,'tools','test_resource_transport.py'),temp,'native-'+mode]:['-B','-c',ownerCode,temp,mode],{cwd:root,stdio:['pipe','pipe','inherit']})
 const proc=owner,ended=once(proc,'exit'),lines=createInterface({input:proc.stdout})
 let timer,context,origin,broker,brokerError
 try{
  let ready
  if(native){
    const nonce=randomBytes(16).toString('hex'),seen=new Set(),raw=await readFile(join(temp,'public'))
    const key=createPublicKey({key:Buffer.concat([Buffer.from('302a300506032b6570032100','hex'),raw]),format:'der',type:'spki'})
    const send=frame=>proc.stdin.write(JSON.stringify(frame)+'\n')
    const iterator=lines[Symbol.asyncIterator]()
    let accept,reject
    const started=new Promise((yes,no)=>{accept=yes;reject=no})
    broker=(async()=>{try{for await(const line of { [Symbol.asyncIterator]:()=>iterator }){
       const frame=JSON.parse(line);assert.equal(frame.protocol,3);assert.equal(frame.nonce,nonce)
       if(frame.kind==='native-ready'){accept({status:frame.resourceStatus,url:'http://127.0.0.1:'+frame.port+'/'});continue}
       assert.equal(frame.kind,'native-verify');assert.match(frame.requestId,/^[a-f0-9]{32}$/);assert.ok(!seen.has(frame.requestId));seen.add(frame.requestId)
       const bytes=Buffer.from(frame.manifestBase64,'base64'),sig=Buffer.from(frame.signatureBase64,'base64')
       assert.equal(createHash('sha256').update(bytes).digest('hex'),frame.manifestSha256);assert.equal(sig.length,64)
       send({kind:'native-verified',protocol:3,nonce,requestId:frame.requestId,manifestSha256:frame.manifestSha256,verified:verify(null,bytes,key,sig)})
    }}catch(e){brokerError=e;reject(e);proc.kill()}})()
    send({kind:'native-hello',protocol:3,nonce,publisherKey:mode==='ordinary'?null:raw.toString('hex')})
    ready=await Promise.race([started,ended.then(([c])=>{throw Error('native child exited '+c)}),new Promise((_,no)=>timer=setTimeout(()=>no(Error('native ready timeout')),20000))])
  }else ready=JSON.parse(await Promise.race([once(lines,'line').then(([line])=>line),ended.then(([c])=>{throw Error('resource owner exit '+c)}),new Promise((_,reject)=>timer=setTimeout(()=>reject(Error('resource owner timeout')),20000))]))
  clearTimeout(timer);assert.equal(ready.status,native&&mode==='ordinary'?'publisher_unconfigured':status);assert.match(ready.url,/^http:\/\/127\.0\.0\.1:\d+\/$/)
  origin=ready.url;context=await browser.newContext({viewport:{width:1440,height:900}})
  const page=await context.newPage(),errors=[],writes=[],resourceRequests=[]
  page.setDefaultTimeout(20000)
  page.on('pageerror',e=>errors.push(String(e)))
  page.on('request',r=>{if(r.url().endsWith('/api/authoring')){const a=r.postDataJSON()?.action;if(['edit','layout','gesture-commit','journal-commit','undo','redo'].includes(a))writes.push(a)}if(r.url().endsWith('/api/web-resources'))resourceRequests.push(r.postDataJSON()?.action)})
  await page.goto(origin);if(native)assert.equal(await page.locator('meta[name=studio-native-resource-manager]').count(),mode==='ordinary'?0:1);await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接'))
  await page.getByRole('button',{name:/空白工作流/}).click()
  await page.waitForFunction(()=>{const b=document.querySelector('.templates button.active');return b?.textContent.includes('空白工作流')&&!b.disabled})
  const token=await page.locator('meta[name="studio-session"]').getAttribute('content')
  async function api(action,fields={},headers={}){
    return page.request.post(new URL('/api/web-resources',origin).href,{headers:{Origin:new URL(origin).origin,'X-Studio-Session':token,...headers},data:{api:1,action,...fields}})
  }
  async function manager(){await page.getByRole('button',{name:'更新管理',exact:true}).click();return page.getByRole('region',{name:'更新管理'})}
  await run({page,api,manager,writes,resourceRequests})
  assert.deepEqual(errors,[])
 }finally{
  clearTimeout(timer);lines.close();if(context)await context.close()
  proc.stdin.end();const watchdog=setTimeout(()=>proc.kill(),9000)
  try{assert.deepEqual(await ended,[0,null]);if(broker)await broker;if(brokerError)throw brokerError;if(origin)await assert.rejects(fetch(origin))}
  finally{clearTimeout(watchdog);owner=undefined}
 }
}
const button=(page,name)=>page.getByRole('button',{name,exact:true})
async function choose(page,version){
 const combo=page.getByRole('combobox',{name:'选择工作台资源版本'})
 await combo.click();await page.getByRole('option',{name:new RegExp('^'+version+' ·')}).click()
}
async function check(page){
 await button(page,'检查可安装资源').click()
 await page.getByTestId('resource-operation-status').filter({hasText:'发布清单已核验'}).waitFor()
}
async function prepare(page,success){
 await button(page,'下载并验证').click()
 await page.getByTestId('resource-operation-status').filter({hasText:success?'完整资源已准备':'下载或验证资源失败'}).waitFor()
}
async function select(page,version){
 await button(page,'选择下次启动').click()
 await page.getByTestId('resource-pending-selection').filter({hasText:version}).waitFor()
}
async function identity(page,manager,version){
 assert.equal(await manager.getByTestId('studio-web-version').innerText(),project)
 assert.equal(await manager.getByTestId('kit-version').innerText(),kit.version)
 if(version){
   assert.equal(await page.locator('meta[name="local-test-fixture"]').getAttribute('content'),version)
   assert.equal(await manager.getByTestId('studio-resource-version').innerText(),version)
 }else{
   assert.equal(await page.locator('meta[name="local-test-fixture"]').count(),0)
   assert.equal(await manager.getByTestId('studio-resource-version').count(),0)
 }
}
try{
 const fixture=await setup()
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 await withEditor('ordinary','project',async({page,api,manager})=>{
   const panel=await manager()
   assert.equal(await button(page,'检查可安装资源').count(),0)
   assert.equal((await api('status')).status(),404)
   assert.match(await panel.getByTestId('studio-update-status').innerText(),/暂无可安装/)
 })
 assert.equal(await exists(calls),false)
 await withEditor('trusted','no_selection',async({page,api,manager,writes})=>{
   await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===0)
   await button(page,'添加 打开源场景').click();await page.getByText('草稿已保存',{exact:true}).waitFor()
   assert.deepEqual(writes,['edit'])
   const saved=await readFile(draft)
   const panel=await manager();await identity(page,panel,null)
   assert.equal((await api('check',{}, {'X-Studio-Session':'not-the-session'})).status(),403)
   assert.equal((await api('check',{}, {Origin:'https://example.invalid'})).status(),403)
   assert.equal(await exists(calls),false,'no background official fetch or rejected action')
   await check(page)
   const status=await (await api('status')).json()
   assert.equal(status.entries.find(e=>e.version==='web-3').state,'unverified')
   assert.equal(status.entries.find(e=>e.version==='web-4').state,'verified_incompatible_core')
   assert.equal(status.entries.find(e=>e.version==='web-1').manifestSha256,fixture['web-1'].manifestSha256)
   for(const version of ['web-3','web-4']){
     await choose(page,version)
     assert.equal(await button(page,'下载并验证').isDisabled(),true)
     assert.equal(await button(page,'选择下次启动').isDisabled(),true)
   }
   await choose(page,'web-1')
   assert.equal(await button(page,'选择下次启动').isDisabled(),true)
   assert.equal((await api('prepare',{version:'web-1',manifestSha256:'0'.repeat(64)})).status(),400)
   await prepare(page,true)
   assert.equal(await exists(pointer),false,'prepare cannot activate/select')
   await identity(page,panel,null)
   await select(page,'web-1')
   assert.equal(JSON.parse(await readFile(pointer,'utf8')).version,'web-1')
   await identity(page,panel,null)
   assert.deepEqual(await readFile(draft),saved)
 })
 const saved=await readFile(draft),selected1=await readFile(pointer)
 await withEditor('trusted-expiry','verified_snapshot',async({page,api,manager,writes,resourceRequests})=>{
   await page.locator('.zgy-gnode').filter({hasText:'打开源场景'}).waitFor()
   const panel=await manager();await identity(page,panel,'web-1')
   assert.deepEqual(writes,[])
   await check(page);await choose(page,'web-2')
   await page.waitForFunction(()=>Array.from(document.querySelectorAll('button')).some(b=>b.textContent.trim()==='下载并验证'&&!b.disabled))
   const checkedCalls=await readFile(calls),checkedRequests=resourceRequests.slice()
   // Browser's single real expiration timer must disable network preparation
   // without polling or dispatching an automatic refresh/check.
   await page.getByTestId('resource-index-expired').waitFor()
   assert.equal(await button(page,'下载并验证').isDisabled(),true)
   assert.deepEqual(resourceRequests,checkedRequests)
   assert.deepEqual(await readFile(calls),checkedCalls)
   assert.equal((await (await api('status')).json()).validForSeconds,0)
   assert.deepEqual(await readFile(calls),checkedCalls)
   assert.deepEqual(await readFile(pointer),selected1)
   await check(page);await choose(page,'web-2')
   await prepare(page,false)
   assert.equal(await button(page,'选择下次启动').isDisabled(),true)
   assert.deepEqual(await readFile(pointer),selected1)
   await identity(page,panel,'web-1')
   // Restore only the test transport, then retry a new user-confirmed prepare.
   await writeFile(allowArchive,'yes')
   await check(page);await choose(page,'web-2')
   await prepare(page,true)
   // A checked and prepared package remains eligible after the index TTL:
   // selecting it performs local verification only, and does not download again.
   await check(page);await choose(page,'web-2')
   assert.equal(await button(page,'选择下次启动').isEnabled(),true)
   const preparedCalls=await readFile(calls),preparedRequests=resourceRequests.slice()
   await page.waitForTimeout(8500)
   assert.deepEqual(resourceRequests,preparedRequests)
   assert.deepEqual(await readFile(calls),preparedCalls)
   assert.equal((await (await api('status')).json()).validForSeconds,0)
   assert.equal(await button(page,'选择下次启动').isEnabled(),true)
   await button(page,'检查本机已下载资源').click()
   await page.getByTestId('resource-operation-status').filter({hasText:'本机完整资源已核验'}).waitFor()
   await choose(page,'web-2')
   assert.equal(await button(page,'下载并验证').count(),0)
   assert.equal(await button(page,'选择下次启动').isEnabled(),true)
   assert.equal((await (await api('status')).json()).localEntries.find(e=>e.version==='web-2').state,'verified_compatible_local')
   await select(page,'web-2')
   assert.deepEqual(await readFile(calls),preparedCalls)
   assert.equal(JSON.parse(await readFile(pointer,'utf8')).version,'web-2')
   await identity(page,panel,'web-1')
   assert.deepEqual(await readFile(draft),saved)
 })
 const selected2=await readFile(pointer)
 await withEditor('trusted','verified_snapshot',async({page,manager,writes})=>{
   await page.locator('.zgy-gnode').filter({hasText:'打开源场景'}).waitFor()
   const panel=await manager();await identity(page,panel,'web-2')
   assert.equal(await page.locator('meta[name="studio-resource-manager"]').getAttribute('content'),'enabled')
   assert.deepEqual(writes,[]);assert.deepEqual(await readFile(draft),saved);assert.deepEqual(await readFile(pointer),selected2)
 })
 console.log('PASS: '+(native?'actual private native protocol3 child':'real trusted browser')+' UI checked manifests, blocked incompatible/bad signature, failed archive preserves current, explicit prepared selection, two genuine selected snapshots after process restart, TTL expiry without polling and prepared selection, persisted draft unchanged, no replay')
}finally{if(owner)owner.kill();if(browser)await browser.close();await rm(temp,{recursive:true,force:true})}
