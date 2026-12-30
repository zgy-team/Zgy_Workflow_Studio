// Exercise the real UI against a fresh loopback service which inherited an
// interrupted queue commit. The earlier synthetic host completed exactly once.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {fileURLToPath} from 'node:url'
import {createInterface} from 'node:readline'
import {chromium} from '@playwright/test'

const root=fileURLToPath(new URL('../../../', import.meta.url))
const code=`
import json,sys
sys.path.insert(0,"tests")
from test_queue_recovery_authoring import QueueRecoveryContract
case=QueueRecoveryContract()
case.setUp()
try:
    req,item=case.fixture("BrowserRecovery")
    (case.base/req["runId"]/"worker.log").write_text("browser: local worker finished",encoding="utf-8")
    with case.w.serving():
        print(json.dumps(dict(origin=case.w.session[1],id=req["id"],runId=req["runId"])),flush=True)
        sys.stdin.readline()
finally:
    case.doCleanups()
`
const proc=spawn(process.env.STUDIO_PYTHON||'python',['-B','-c',code],{cwd:root,stdio:['pipe','pipe','pipe']})
let err='';proc.stderr.on('data',b=>{err=(err+b).slice(-2500)})
const exited=once(proc,'exit')
let browser
try {
  const lines=createInterface({input:proc.stdout})
  const fixture=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('Timed out preparing recovery state: '+err)),30000)
    exited.then(([s])=>{clearTimeout(timer);reject(Error('Fixture exited: '+s+' '+err))},reject)
    lines.once('line',line=>{clearTimeout(timer);try{resolve(JSON.parse(line))}catch(e){reject(e)}})
  })
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?
    {executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?
    {channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  const page=await browser.newPage({viewport:{width:1440,height:900}})
  const requests=[],errors=[]
  page.setDefaultTimeout(15000)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.url().endsWith('/api/execution')&&r.method()==='POST')requests.push(r.postDataJSON())})
  await page.goto(fixture.origin)
  await page.getByRole('button',{name:'后台运行',exact:true}).click()
  const list=page.getByTestId('queue-list')
  const old=list.locator('[data-state="unknown"]')
  await old.waitFor()
  assert.equal(await list.locator('[data-state="pending"]').count(),1)
  await old.getByTestId('queue-reconcile').click()
  await list.locator('[data-state="succeeded"]').waitFor()
  assert.equal(await list.locator('[data-state="pending"]').count(),1)
  await list.locator('[data-state="succeeded"]').getByTestId('queue-log').click()
  const log=page.getByTestId('run-log-text')
  await log.waitFor()
  assert.match(await log.innerText(), /browser: local worker finished/)
  const logReads=requests.filter(r=>r.action==='log')
  assert.equal(logReads.length,1); assert.equal(logReads[0].runId,fixture.runId)
  const mutations=requests.filter(r=>!['status','history','queue','log'].includes(r.action))
  assert.equal(mutations.length,1)
  assert.deepEqual([mutations[0].action,mutations[0].id,mutations[0].runId],['queueReconcile',fixture.id,fixture.runId])
  assert.deepEqual(errors,[])
  console.log('PASS actual Chromium: exact queue receipt reconciled, read-only log shown, pending sibling not started')
} finally {
  if(browser) await browser.close()
  proc.stdin.end()
  if(proc.exitCode===null&&proc.signalCode===null) await exited
}
