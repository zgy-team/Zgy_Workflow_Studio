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
  await current.click()
  const liveResult=page.getByTestId('artifact-integrity')
  await liveResult.waitFor()
  await liveResult.getByText('SHA-256',{exact:true}).click()
  assert.equal(await liveResult.locator('code').innerText(),fixture.obj.sha256)
  await page.getByTestId('run-history-toggle').click()
  const older=page.locator('[data-testid="run-history-item"][data-run-id="'+fixture.fbx.runId+'"]')
  await older.click()
  const detail=page.getByTestId('run-history-detail')
  const button=detail.getByTestId('artifact-verify')
  await button.waitFor()
  assert.match(await button.innerText(),/校验 FBX/)
  await button.click()
  const saved=detail.getByTestId('artifact-integrity')
  await saved.waitFor()
  await saved.getByText('SHA-256',{exact:true}).click()
  assert.equal(await saved.locator('code').innerText(),fixture.fbx.sha256)
  // The private fixture mutates only the selected producer's file after
  // checking that all earlier browser actions were read-only.
  parent.stdin.write('tamper\n')
  await expectLine('ARTIFACT_INTEGRITY_BROWSER_TAMPERED',12000)
  await button.click()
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
