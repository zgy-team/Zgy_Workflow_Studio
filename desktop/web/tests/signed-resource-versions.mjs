// Manual integration gate: two independently compiled complete Studio bundles,
// produced by the real Vite and build_web_release CLI. No production publisher
// key, no network download, no WebView hot reload. Linux Chromium only.
import assert from 'node:assert/strict'
import {spawn,execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {createHash} from 'node:crypto'
import {createInterface} from 'node:readline'
import {cp,mkdir,mkdtemp,readFile,rm,writeFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
if(process.argv.length!==5)throw Error('Usage: node tests/signed-resource-versions.mjs BUNDLE1_DIR BUNDLE2_DIR LEGACY_DIST')
const [firstDir,secondDir,fallbackDist]=process.argv.slice(2).map(p=>resolve(p))
const manifests=await Promise.all([firstDir,secondDir].map(async path=>JSON.parse(await readFile(join(path,'studio-web-manifest.json'),'utf8'))))
const product=JSON.parse(await readFile(join(root,'desktop/web/src/snapshot.json'),'utf8')).productVersion
assert.equal(manifests[0].schema,2);assert.equal(manifests[1].schema,2)
assert.equal(manifests[0].core_version,product);assert.equal(manifests[1].core_version,product)
assert.notEqual(manifests[0].version,manifests[1].version)
assert.notEqual(manifests[0].kit_version,manifests[1].kit_version)
assert.notEqual(manifests[0].kit_commit,manifests[1].kit_commit)
const fixture=await mkdtemp(join(tmpdir(),'studio-two-signed-web-'))
const project=join(fixture,'trusted checkout')
const python=process.env.STUDIO_PYTHON||'python'
const config=join(project,'config','workflow_studio')
let browser,owner
const stageCode=`
import sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from workflow_studio.runtime import web_release,web_candidate
root=Path(sys.argv[1]); cache=root/'config'/'workflow_studio'/'web_resource_cache'
key=Ed25519PrivateKey.generate()
public=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
trust=root/'.studio-publisher'; trust.mkdir()
(trust/'trust.json').write_bytes(web_release.canonical({'schema':1,'publicKey':public.hex()}))
for path in map(Path,sys.argv[2:]):
 raw=(path/'studio-web-manifest.json').read_bytes(); info=json.loads(raw)
 archive=(path/info['archive']).read_bytes()
 opts=dict(trusted_public_key=public,expected_version=info['version'],cache_root=cache)
 web_candidate.stage_signed_candidate(raw,archive,key.sign(raw),**opts)
 web_candidate.prepare_signed_candidate(**opts)
`
const selectCode=`
import sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from workflow_studio.runtime import web_release,web_selection
from workflow_studio.runtime.web_launcher_config import read_deployment
from workflow_studio.version import __version__
root=Path(sys.argv[1]); cfg=read_deployment(root)
raw=(Path(sys.argv[2])/'studio-web-manifest.json').read_bytes()
info=json.loads(raw)
web_selection.select_prepared_version(cache_root=cfg.cache_root,trusted_public_key=cfg.public_key,
    expected_version=info['version'],expected_manifest_sha256=web_release.digest(raw),
    expected_core_version=__version__)
`
function runPy(code,...args){execFileSync(python,['-I','-B','-c',code,project,...args],{cwd:fixture,stdio:'inherit'})}
let saved
const draft=join(config,'web_graph','maya-blank','workspace.json')
async function openEditor(expected, expectedStatus, edit=false, forceProject=false) {
 owner=spawn(python,['-I','-B',join(project,'launch_verified_web_studio.py'),'--no-browser',...(forceProject?['--project']:[])],{
   cwd:fixture,stdio:['ignore','pipe','inherit']})
 const ended=once(owner,'exit')
 const lines=createInterface({input:owner.stdout})
 let timer,context,origin
 try {
  const [line]=await Promise.race([once(lines,'line'), ended.then(([code])=>{throw Error('launcher exit '+code)}),
    new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('launcher readiness timeout')),15000)})])
  assert.match(line,new RegExp('Verified Web Studio '+expectedStatus+':'))
  origin=line.match(/http:\/\/127\.0\.0\.1:\d+\//)?.[0]
  assert.ok(origin)
  context=await browser.newContext({viewport:{width:1440,height:900}})
  const page=await context.newPage(),errors=[]
  page.on('pageerror',err=>errors.push(String(err)))
  await page.goto(origin)
  await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接'))
  await page.getByRole('button',{name:'更新管理',exact:true}).click()
  const panel=page.getByRole('region',{name:'更新管理'})
  assert.equal(await panel.getByTestId('studio-web-version').innerText(),product)
  assert.equal(await panel.getByTestId('kit-version').innerText(),expected.kit_version)
  assert.equal(await panel.getByTestId('studio-resource-status').innerText(),
    expectedStatus==='verified_snapshot'?'已加载本机验签资源':expectedStatus==='project_requested'?'本次使用项目界面':'资源无效，已使用项目界面')
  const resource=panel.getByTestId('studio-resource-version')
  if(expectedStatus==='verified_snapshot'){
    assert.equal(await resource.innerText(),expected.version)
    assert.equal(await page.locator('meta[name="studio-ui-kit-commit"]').getAttribute('content'),expected.kit_commit)
    for(const row of expected.files.filter(row=>row.path!=='index.html')){
      const response=await fetch(new URL(row.path,origin));assert.equal(response.status,200)
      const bytes=Buffer.from(await response.arrayBuffer())
      assert.equal(bytes.length,row.size)
      assert.equal(createHash('sha256').update(bytes).digest('hex'),row.sha256)
    }
  }else assert.equal(await resource.count(),0)
  assert.match(await panel.getByTestId('studio-update-status').innerText(),/暂无可安装的工作台更新包/)
  await panel.getByRole('button',{name:'关闭',exact:true}).click()
  await page.getByRole('button',{name:/空白工作流/}).click()
  await page.waitForFunction(()=>{const active=document.querySelector('.templates button.active');return active?.textContent.includes('空白工作流')&&!active.disabled})
  if(edit){
    await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===0)
    await page.getByRole('button',{name:'添加 打开源场景',exact:true}).click()
    await page.getByText('草稿已保存',{exact:true}).waitFor()
    saved=await readFile(draft,'utf8')
    assert.equal(JSON.parse(saved).graph.nodes.length,1)
  }else{
    await page.locator('.zgy-gnode').filter({hasText:'打开源场景'}).waitFor()
    assert.equal(await page.locator('.zgy-gnode').count(),1)
    assert.equal(await readFile(draft,'utf8'),saved)
  }
  assert.deepEqual(errors,[])
  console.log('Rendered',product,expected.kit_version,expected.version||'project',expectedStatus,'draft intact')
 } finally {
  clearTimeout(timer);lines.close()
  if(context)await context.close()
  owner.kill('SIGINT')
  const timeout=setTimeout(()=>owner?.kill('SIGKILL'),7000)
  try {await ended}finally{clearTimeout(timeout);owner=undefined}
  if(origin)await assert.rejects(fetch(origin))
 }
}
try {
 for(const item of ['launch_verified_web_studio.py','launch_web_studio.py','workflow_studio','registry']){
   await mkdir(join(project,item,'..'),{recursive:true});await cp(join(root,item),join(project,item),{recursive:true})
 }
 await mkdir(join(project,'desktop','web'),{recursive:true})
 await cp(fallbackDist,join(project,'desktop','web','dist'),{recursive:true})
 const fallbackHtml=await readFile(join(fallbackDist,'index.html'),'utf8')
 assert.ok(!fallbackHtml.includes('studio-resource-version'))
 const fallbackKit=fallbackHtml.match(/name="studio-ui-kit-version" content="([^"]+)"/)?.[1]
 assert.ok(fallbackKit)
 const fallback={kit_version:fallbackKit}
 runPy(stageCode,firstDir,secondDir)
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:{})})
 runPy(selectCode,firstDir);await openEditor(manifests[0],'verified_snapshot',true)
 runPy(selectCode,secondDir);await openEditor(manifests[1],'verified_snapshot')
 runPy(selectCode,firstDir);await openEditor(manifests[0],'verified_snapshot')
 runPy(selectCode,secondDir);await openEditor(fallback,'project_requested',false,true)
 const pending=join(config,'web_resource_cache','selection','pending.json')
 const before=await readFile(pending,'utf8')
 const pointer=JSON.parse(before)
 const asset=manifests[1].files.find(row=>row.path.startsWith('assets/')&&row.path.endsWith('.js'))
 await writeFile(join(config,'web_resource_cache','prepared',pointer.version,pointer.manifestSha256,asset.path),'damaged fixture')
 await openEditor(fallback,'selection_unavailable')
 assert.equal(await readFile(pending,'utf8'),before)
 assert.equal(await readFile(draft,'utf8'),saved)
 console.log('Two real same-core bundles, explicit rollback and corruption fallback passed; draft byte-identical.')
}finally{
 if(owner)owner.kill()
 if(browser)await browser.close()
 await rm(fixture,{recursive:true,force:true})
}
