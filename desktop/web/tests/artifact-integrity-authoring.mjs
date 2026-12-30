// Real Chromium + fixed authored receipt from real DCC when available, synthetic otherwise.
// No network interception, arbitrary output requests, or replayed child runs.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {createInterface} from 'node:readline'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url))
const parent=spawn(process.env.STUDIO_PYTHON||'python',['-B','tests/artifact_integrity_browser_fixture.py'],{
  cwd:root,stdio:['pipe','pipe','inherit']
})
const ended=once(parent,'exit')
const lines=createInterface({input:parent.stdout})
const iterator=lines[Symbol.asyncIterator]()
async function expectLine(prefix, timeout=100000) {
  let timer
  const read=(async()=>{
    while(true){
      const {value,done}=await iterator.next()
      if(done)throw Error('Fixture ended before '+prefix)
      if(value.startsWith(prefix))return value.slice(prefix.length)
    }
  })()
  try{return await Promise.race([read,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('Fixture timeout '+prefix)),timeout)})])}
  finally{clearTimeout(timer)}
}
// Diagnostics are intentionally bounded fixed categories: never echo a raw
// response, filesystem path, request body or private proof to CI logs.
const reasonCategories = new Map([
  ['此产物没有可核对的完整性凭据（旧记录或超出预算），不会重新执行','missing-witness'],
  ['此产物没有可核对的完整性凭据','missing-witness'],
  ['文件打开时身份已变化','opened-file-identity-mismatch'],
  ['产物文件身份已变化','artifact-identity-changed'],
  ['产物内容摘要已变化','artifact-digest-changed'],
  ['产物运行凭据或授权目录已变化','witness-or-root-mismatch'],
  ['产物运行凭据已变化','metadata-identity-changed'],
  ['验证时运行凭据已变化','concurrent-metadata-change'],
  ['产物凭据或文件不可安全核对','unsafe-or-unreadable'],
  ['授权目录身份已变化','root-identity-changed'],
  ['读取超过本次验证时间预算','verification-time-budget'],
  ['产物与所选运行节点不一致','projection-mismatch'],
  ['未收到有效的运行回执','invalid-response'],
])
const safeReason = (message) => reasonCategories.get(message) || 'unclassified'
const rowAlert = button => button.locator('xpath=ancestor::div[contains(concat(" ",normalize-space(@class)," ")," artifact-row ")][1]').getByRole('alert')
async function verifyClick(page, origin, button, expected, label, success=true) {
  const [reply] = await Promise.all([page.waitForResponse(response=>{
    const url=new URL(response.url())
    const request=response.request()
    if(url.origin!==origin || url.pathname!=='/api/execution' || request.method()!=='POST')return false
    try {
      const value=request.postDataJSON()
      return Object.keys(value).length===4 && value.api===1 && value.action==='artifactVerify' &&
        value.runId===expected.runId && value.nodeIndex===expected.nodeIndex
    } catch { return false }
  }),button.click()])
  let value
  try { value=await reply.json() }
  catch { throw Error(label+' artifactVerify HTTP '+reply.status()+' non-JSON response') }
  if(success && (!reply.ok() || value?.ok!==true)) {
    let visible='no-alert'
    try {
      const alert=rowAlert(button)
      await alert.waitFor({timeout:1000})
      visible=safeReason(await alert.innerText())
    } catch {}
    const type=['invalid_graph','revision_conflict','workspace_unavailable'].includes(value?.error)?value.error:'unclassified'
    throw Error(label+' artifactVerify HTTP '+reply.status()+' type='+type+
      ' reason='+safeReason(value?.message)+' visible='+visible)
  }
  if(success && (value.api!==1 || value.verified!==true || value.runId!==expected.runId ||
      value.nodeIndex!==expected.nodeIndex || value.sha256!==expected.sha256))
    throw Error(label+' artifactVerify response did not match the expected safe projection')
  if(!success && (reply.status()!==400 || value?.error!=='invalid_graph' || value?.verified===true ||
      !['artifact-identity-changed','artifact-digest-changed'].includes(safeReason(value?.message))))
    throw Error(label+' artifactVerify unexpected changed-artifact response (HTTP '+reply.status()+
      ', reason='+safeReason(value?.message)+')')
  // A correct HTTP response is only half the proof; render outcome below.
}
async function waitProjection(result, button, label) {
  await Promise.race([
    result.waitFor(),
    rowAlert(button).waitFor().then(async()=> {
      throw Error(label+' artifactVerify visible refusal: '+safeReason(await rowAlert(button).innerText()))
    })
  ])
}
let browser
try {
  const fixture=JSON.parse(await expectLine('ARTIFACT_INTEGRITY_BROWSER_READY '))
  assert.match(fixture.url,/^http:\/\/127\.0\.0\.1:\d+$/)
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?
    {executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?
    {channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  const page=await browser.newPage({viewport:{width:1280,height:850}})
  page.setDefaultTimeout(12000)
  const requests=[],errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.method()==='POST'&&r.url().endsWith('/api/execution'))requests.push(r.postDataJSON())})
  await page.goto(fixture.url)
  await page.getByRole('button',{name:'后台运行',exact:true}).click()
  await page.locator('[data-testid="run-status"][data-state="succeeded"]').waitFor()
  const current=page.getByTestId('artifact-verify')
  await current.waitFor()
  assert.match(await current.innerText(),/校验 OBJ/)
  assert.equal(requests.filter(r=>r.action==='artifactVerify').length,0,'No implicit browser verification')
  await verifyClick(page,fixture.url,current,fixture.obj,"current OBJ")
  const liveResult=page.getByTestId('artifact-integrity')
  await waitProjection(liveResult,current,"current OBJ")
  await liveResult.getByText('SHA-256',{exact:true}).click()
  assert.equal(await liveResult.locator('code').innerText(),fixture.obj.sha256)
  await page.getByTestId('run-history-toggle').click()
  const older=page.locator('[data-testid="run-history-item"][data-run-id="'+fixture.fbx.runId+'"]')
  await older.click()
  const detail=page.getByTestId('run-history-detail')
  const button=detail.getByTestId('artifact-verify')
  await button.waitFor()
  assert.match(await button.innerText(),/校验 FBX/)
  await verifyClick(page,fixture.url,button,fixture.fbx,"historical FBX")
  const saved=detail.getByTestId('artifact-integrity')
  await waitProjection(saved,button,"historical FBX")
  await saved.getByText('SHA-256',{exact:true}).click()
  assert.equal(await saved.locator('code').innerText(),fixture.fbx.sha256)
  // The private fixture mutates only the selected producer's file after
  // checking that all earlier browser actions were read-only.
  parent.stdin.write('tamper\n')
  await expectLine('ARTIFACT_INTEGRITY_BROWSER_TAMPERED',12000)
  await verifyClick(page,fixture.url,button,fixture.fbx,"changed historical FBX",false)
  await detail.getByRole('alert').waitFor()
  assert.equal(await detail.getByTestId('artifact-integrity').count(),0)
  // A failure for a historical producer does not affect current results.
  const live=page.getByTestId('artifact-integrity').first()
  assert.ok((await live.innerText()).includes(fixture.obj.sha256))
  const calls=requests.filter(r=>r.action==='artifactVerify')
  assert.deepEqual(calls,[
    {api:1,action:'artifactVerify',runId:fixture.obj.runId,nodeIndex:fixture.obj.nodeIndex},
    {api:1,action:'artifactVerify',runId:fixture.fbx.runId,nodeIndex:fixture.fbx.nodeIndex},
    {api:1,action:'artifactVerify',runId:fixture.fbx.runId,nodeIndex:fixture.fbx.nodeIndex}
  ])
  assert.ok(requests.every(r=>['status','queue','history','artifactVerify'].includes(r.action)))
  assert.deepEqual(errors,[])
  await browser.close();browser=undefined
  parent.stdin.end()
  await expectLine('ARTIFACT_INTEGRITY_BROWSER_FIXTURE_CLEAN',15000)
  assert.deepEqual(await ended,[0,null])
  console.log(fixture.real?'PASS real Blender + Chromium: current and historical receipt verification, changed output refusal, no replay/writes':
    'PASS synthetic producer + Chromium: current and historical receipt verification, changed output refusal, no replay/writes')
}finally{
  if(browser)await browser.close()
  if(parent.exitCode===null&&parent.signalCode===null){parent.stdin.end();parent.kill();await ended}
  lines.close()
}
