// Actual signed local Web snapshot + isolated editor, using ephemeral test-only Ed25519.
// No network fetch, production signer, update activation UI, or install writes.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {cp,mkdtemp,readFile,rm,writeFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {createInterface} from 'node:readline'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const folder=await mkdtemp(join(tmpdir(),'studio-signed-browser-'))
const python=process.env.STUDIO_PYTHON||'python'
const projectDist=join(root,'desktop/web/dist')
const fixtureDist=resolve(process.env.STUDIO_SIGNED_FIXTURE_DIST||projectDist)
const pointer=join(folder,'cache','selection','pending.json')
const drafts=join(folder,'drafts')
const draft=join(drafts,'maya-blank','workspace.json')
const product=JSON.parse(await readFile(join(root,'desktop/web/src/snapshot.json'),'utf8')).productVersion
const sourceMeta=async dir=>{
 const html=await readFile(join(dir,'index.html'),'utf8')
 const read=name=>{const matches=[...html.matchAll(new RegExp('<meta name="'+name+'" content="([^"]+)">','g'))];assert.equal(matches.length,1,name);return matches[0][1]}
 const meta={product:read('studio-product-version'),kit:read('studio-ui-kit-version'),commit:read('studio-ui-kit-commit')}
 assert.equal(meta.product,product);assert.match(meta.kit,/^\d+\.\d+\.\d+$/);assert.match(meta.commit,/^[0-9a-f]{40}$/)
 return meta
}
const fixture=await sourceMeta(fixtureDist), project=await sourceMeta(projectDist)
const fixtureSource=join(folder,'signed-fixture')
const setupCode = `
import json, shutil, sys, subprocess
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from workflow_studio.runtime import web_release, web_candidate, web_selection
from workflow_studio.version import __version__
root, source = Path(sys.argv[1]), Path(sys.argv[2])
kit = sys.argv[3]
# Test marker proves the selected snapshot was served, not byte-identical checkout fallback.
html = source / "index.html"
data = html.read_bytes()
assert data.count(b"</head>")==1
html.write_bytes(data.replace(b"</head>", b'<meta name="local-test-fixture" content="signed-browser-fixture"></head>'))
key=Ed25519PrivateKey.generate()
public=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
(root/"pubkey").write_bytes(public)
manifest, archive=web_release.build(source,__version__,kit,subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip())
opts=dict(cache_root=root/"cache",expected_version=__version__,trusted_public_key=public)
web_candidate.stage_signed_candidate(manifest,archive,key.sign(manifest),**opts)
prepared=web_candidate.prepare_signed_candidate(**opts)
web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(manifest),**opts)
js=list((prepared/"assets").glob("*.js"))
assert js
print(json.dumps({"preparedJs":str(js[0]),"asset":"/assets/"+js[0].name, "manifest":web_release.digest(manifest)}),flush=True)
`
const ownerCode = `
import json, sys, threading
from pathlib import Path
from launch_web_studio import server_for
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig
root=Path(sys.argv[1])
cfg=SignedResourceConfig(root/"cache",(root/"pubkey").read_bytes())
with server_for(authoring_directory=root/"drafts",module_directory=root/"modules",native_project=True,signed_resources=cfg) as server:
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        print(json.dumps({"status":server.resource_status,"url":"http://127.0.0.1:%d/"%server.server_port}),flush=True)
        sys.stdin.buffer.read(1)
    finally:
        server.shutdown();thread.join(5)
`
let browser,owner
async function setup(){
 await cp(fixtureDist,fixtureSource,{recursive:true})
 const proc=spawn(python,['-B','-c',setupCode,folder,fixtureSource,fixture.kit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const ended=once(proc,'exit')
 let out='';proc.stdout.on('data',data=>out+=data)
 assert.deepEqual(await ended,[0,null])
 return JSON.parse(out)
}
async function withEditor(expectStatus,expectMeta,expectMarker,run){
 owner=spawn(python,['-B','-c',ownerCode,folder],{cwd:root,stdio:['pipe','pipe','inherit']})
 const process=owner,ended=once(process,'exit'),lines=createInterface({input:process.stdout})
 let timer,context,origin
 try{
  const ready=JSON.parse(await Promise.race([once(lines,'line').then(([line])=>line),ended.then(([code])=>{throw Error('signed resource service exited '+code)}),new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('signed resource service timeout')),20000)})]))
  clearTimeout(timer)
  assert.deepEqual(Object.keys(ready).sort(),['status','url'])
  assert.equal(ready.status,expectStatus)
  assert.match(ready.url,/^http:\/\/127\.0\.0\.1:\d+\/$/)
  origin=ready.url
  context=await browser.newContext({viewport:{width:1440,height:900}})
  // Model the actual project-mode shell. Any old-preview native IPC is a failure.
  await context.addInitScript(()=>{window.__unexpectedNativeInvoke=0;window.__TAURI__={core:{invoke(){window.__unexpectedNativeInvoke++;throw Error('unexpected native IPC')}}}})
  const page=await context.newPage();page.setDefaultTimeout(15000)
  const errors=[],mutations=[]
  page.on('pageerror',error=>errors.push(String(error)))
  page.on('request',request=>{if(request.url().endsWith('/api/authoring')){const action=request.postDataJSON()?.action;if(['edit','gesture-commit','layout','undo','redo'].includes(action))mutations.push(action)}})
  await page.goto(origin)
  await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接'))
  for(const [name,expected] of Object.entries({'studio-product-version':expectMeta.product,'studio-ui-kit-version':expectMeta.kit,'studio-ui-kit-commit':expectMeta.commit,'studio-core-version':product,'studio-host':'local-project'})){
   assert.equal(await page.locator('meta[name="'+name+'"]').getAttribute('content'),expected)
  }
  assert.equal(await page.locator('meta[name="local-test-fixture"]').count(),expectMarker?1:0)
  assert.match(await page.locator('.brand small').innerText(),/本机项目工作台/)
  assert.equal(await page.evaluate(()=>window.__unexpectedNativeInvoke),0)
  await page.getByRole('button',{name:'更新管理',exact:true}).click()
  const manager=page.getByRole('region',{name:'更新管理'})
  assert.equal(await manager.getByTestId('studio-web-version').innerText(),product)
  assert.equal(await manager.getByTestId('kit-version').innerText(),expectMeta.kit)
  await manager.getByRole('button',{name:'关闭',exact:true}).click()
  await page.getByRole('button',{name:/空白工作流/}).click()
  await page.waitForFunction(()=>{const active=document.querySelector('.templates button.active');return active?.textContent.includes('空白工作流')&&!active.disabled})
  await run(page,origin,mutations)
  assert.deepEqual(errors,[])
 }finally{
  clearTimeout(timer);lines.close()
  if(context)await context.close()
  process.stdin.end()
  const watchdog=setTimeout(()=>process.kill(),9000)
  try{assert.deepEqual(await ended,[0,null]);if(origin)await assert.rejects(fetch(origin))}
  finally{clearTimeout(watchdog);owner=undefined}
 }
}
try{
 const prepared=await setup(),unchangedPointer=await readFile(pointer),originalJs=await readFile(prepared.preparedJs)
 assert.match(prepared.manifest,/^[0-9a-f]{64}$/)
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 await withEditor('verified_snapshot',fixture,true,async(page,origin,mutations)=>{
  await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===0)
  await page.getByRole('button',{name:'添加 打开源场景',exact:true}).click()
  await page.getByText('草稿已保存',{exact:true}).waitFor()
  assert.deepEqual(mutations,['edit'])
  assert.equal(JSON.parse(await readFile(draft,'utf8')).graph.nodes.length,1)
  // Tamper only with a prepared test file once selection has been frozen.
  // Already-running snapshot still serves the signed, original in-memory bytes.
  await writeFile(prepared.preparedJs,Buffer.from('/* changed inert temp fixture */'))
  const res=await fetch(new URL(prepared.asset,origin))
  assert.equal(res.status,200)
  assert.deepEqual(Buffer.from(await res.arrayBuffer()),originalJs)
  assert.deepEqual(await readFile(pointer),unchangedPointer)
 })
 const savedDraft=await readFile(draft)
 await withEditor('selection_unavailable',project,false,async(page,origin,mutations)=>{
  await page.locator('.zgy-gnode').filter({hasText:'打开源场景'}).waitFor()
  assert.equal(await page.locator('.zgy-gnode').count(),1)
  assert.deepEqual(await readFile(draft),savedDraft)
  assert.deepEqual(mutations,[])
  assert.deepEqual(await readFile(pointer),unchangedPointer)
 })
 console.log('PASS actual signed local Chromium editor: '+product+' Kit '+fixture.kit+' -> invalid prepared fallback Kit '+project.kit+'; exact snapshot, persisted one edit, restart restore and zero replay')
}finally{
 if(owner)owner.kill()
 if(browser)await browser.close()
 await rm(folder,{recursive:true,force:true})
}
