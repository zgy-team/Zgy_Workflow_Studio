// Opt-in integration proof on actual local Chromium, not Windows WebView2.
// Supply an independent real Vite + build_web_release.py schema2 artifact
// and the matching ordinary project dist. Neither path is written by this test.
// Reproduction (in a disposable checkout with pinned Kit/npm deps installed):
// 1. npm run build in desktop/web; copy dist to an external fallback folder.
// 2. STUDIO_WEB_RESOURCE_VERSION=web-900000002 npm run build; copy the
//    pinned Kit LICENSE + NOTICE and Vue LICENSE into dist as the normal build does.
// 3. python -B tools/build_web_release.py --resource-version web-900000002 --output <artifact>
//    from project root.
// 4. STUDIO_NATIVE_DOM_ARTIFACT=<artifact> STUDIO_NATIVE_DOM_FALLBACK=<fallback>
//    STUDIO_BROWSER_EXECUTABLE=<chromium> node tests/native-resource-dom-authoring.mjs
//    from desktop/web. Python's optional cryptography backend is required by the test parent.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {createHash} from 'node:crypto'
import {readFile,readdir} from 'node:fs/promises'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createInterface} from 'node:readline'
import {chromium} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url))
assert.ok(process.env.STUDIO_NATIVE_DOM_ARTIFACT&&process.env.STUDIO_NATIVE_DOM_FALLBACK,
  'Set STUDIO_NATIVE_DOM_ARTIFACT and STUDIO_NATIVE_DOM_FALLBACK to independently built fixtures')
const artifact=resolve(process.env.STUDIO_NATIVE_DOM_ARTIFACT),fallback=resolve(process.env.STUDIO_NATIVE_DOM_FALLBACK)
const manifestBytes=await readFile(join(artifact,'studio-web-manifest.json'))
const manifest=JSON.parse(manifestBytes),sha=bytes=>createHash('sha256').update(bytes).digest('hex')
const manifestSha=sha(manifestBytes)
assert.equal(manifest.schema,2);assert.equal(manifest.version,'web-900000002')
assert.equal(sha(await readFile(join(artifact,manifest.archive))),manifest.archive_sha256)
const fallbackIndex=await readFile(join(fallback,'index.html'),'utf8')
assert.ok(fallbackIndex.includes('name="studio-product-version" content="'+manifest.core_version+'"'))
assert.ok(!fallbackIndex.includes('name="studio-resource-version"'))
const fallbackAssets=await readdir(join(fallback,'assets'))
function stripRuntimeMeta(html){
  return html.replace(/<meta name="studio-(?:session|core-version|resource-status|resource-manifest|resource-native-api|host)" content="[^"]*">/g,'')
}
async function nextLine(iterator){
 let timer
 try{
  const value=await Promise.race([iterator.next(),new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('Fixture parent timed out')),20000)})])
  assert.equal(value.done,false,'Fixture parent exited before response')
  return JSON.parse(value.value)
 }finally{clearTimeout(timer)}
}
const reports=[]
const browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:{})})
try{
 for(const scenario of ['valid','bad-signature','wrong-digest','null-key']){
  const fixture=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','tests/native_resource_dom_fixture.py',artifact,fallback,scenario],
    {cwd:root,stdio:['pipe','pipe','inherit']})
  const exited=once(fixture,'exit')
  const lines=createInterface({input:fixture.stdout})[Symbol.asyncIterator]()
  let context
  try{
   const info=await nextLine(lines);assert.equal(info.kind,'fixture-ready')
   const {ready}=info,url='http://127.0.0.1:'+ready.port+'/'
   context=await browser.newContext({viewport:{width:1440,height:900}})
   const page=await context.newPage(),errors=[],api=[]
   page.on('pageerror',e=>errors.push(e.message))
   page.on('request',r=>{if(r.url().includes('/api/'))api.push(r.postDataJSON()?.action)})
   const home=await page.goto(url);assert.equal(home.status(),200)
   const httpIndex=await home.text()
   const stripped=stripRuntimeMeta(httpIndex)
   const meta=async(name)=>page.locator('meta[name="'+name+'"]').getAttribute('content')
   assert.equal(await meta('studio-product-version'),manifest.core_version)
   assert.equal(await meta('studio-core-version'),manifest.core_version)
   assert.equal(await meta('studio-ui-kit-version'),manifest.kit_version)
   assert.equal(await meta('studio-ui-kit-commit'),manifest.kit_commit)
   assert.equal(await meta('studio-host'),'local-project')
   assert.equal(await meta('studio-resource-status'),ready.resourceStatus)
   assert.equal(await page.locator('meta[name="studio-resource-manager"],meta[name="studio-durable-gestures"]').count(),0)
   const verified=scenario==='valid'
   if(verified){
     assert.equal(await meta('studio-resource-version'),manifest.version)
     assert.equal(await meta('studio-resource-manifest'),manifestSha)
     assert.equal(await meta('studio-resource-native-api'),String(manifest.native_api))
     assert.equal(sha(Buffer.from(stripped)),manifest.files.find(file=>file.path==='index.html').sha256)
   }else{
     assert.equal(await page.locator('meta[name="studio-resource-version"],meta[name="studio-resource-manifest"],meta[name="studio-resource-native-api"]').count(),0)
     assert.equal(stripped,fallbackIndex)
   }
   // Direct HTTP reads of the actual selected bundle assets, not an injected
   // WebView simulator or requested root filesystem path.
   const files=verified?manifest.files.filter(file=>file.path!=='index.html'):
      await Promise.all(fallbackAssets.map(async name=>({path:'assets/'+name,sha256:sha(await readFile(join(fallback,'assets',name)))})))
   for(const file of files){
     const response=await page.request.get(url+file.path)
     assert.equal(response.status(),200)
     assert.equal(sha(await response.body()),file.sha256,file.path)
   }
   await page.locator('.workspace .zgy-gnode').first().waitFor()
   assert.equal(await page.locator('.workspace .zgy-gnode').count(),4)
   assert.equal(await page.locator('.canvas-toolbar strong').innerText(),info.draftName)
   await page.getByRole('button',{name:'更新管理',exact:true}).click()
   assert.equal(await page.getByTestId('studio-web-version').innerText(),manifest.core_version)
   assert.equal(await page.getByTestId('kit-version').innerText(),manifest.kit_version)
   const core=page.getByText('Python 核心',{exact:true}).locator('..').locator('dd')
   assert.equal(await core.innerText(),manifest.core_version)
   const mode=page.getByText('运行方式',{exact:true}).locator('..').locator('dd')
   assert.equal(await mode.innerText(),'本机项目工作台')
   if(verified)assert.equal(await page.getByTestId('studio-resource-version').innerText(),manifest.version)
   else assert.equal(await page.getByTestId('studio-resource-version').count(),0)
   assert.match(await page.getByTestId('studio-update-status').innerText(),/暂无可安装/)
   assert.equal(await page.getByRole('button',{name:/检查可安装资源|下载并验证|选择下次启动/}).count(),0)
   assert.ok(!api.includes('gesture-commit')&&!api.includes('edit')&&!api.includes('journal-commit'))
   assert.deepEqual(errors,[])
   await context.close();context=null
   fixture.stdin.end('done\n')
   const complete=await nextLine(lines);assert.deepEqual(complete,{kind:'fixture-complete',preserved:true})
   const [code]=await exited;assert.equal(code,0)
   reports.push({scenario,status:ready.resourceStatus,publisherChecks:info.checks,verifiedAssetCount:files.length,
     preserved:true,pageErrors:errors})
  }finally{
   if(context)await context.close()
   if(fixture.exitCode===null){fixture.kill();await exited}
  }
 }
 console.log(JSON.stringify({browser:browser.version(),resourceVersion:manifest.version,coreVersion:manifest.core_version,
   kitVersion:manifest.kit_version,manifestSha,scenarios:reports},null,2))
}finally{await browser.close()}
