// Exercise the real UI against a local server containing an actual failed synthetic run.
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
from test_queue_retry_authoring import QueueRetryContract
case=QueueRetryContract()
case.setUp()
try:
    _,row,_=case.stopped()
    with case.w.serving():
        print(json.dumps(dict(origin=case.w.session[1],id=row["id"],runId=row["runId"],output=row["outputs"][0])),flush=True)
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
  const old=list.locator('[data-state="failed"]')
  const prepare=old.getByTestId('queue-reprepare'), plan=old.getByTestId('queue-retry-plan')
  await prepare.click()
  assert.ok((await plan.innerText()).includes(fixture.output))
  assert.equal(await list.locator('[data-state="pending"]').count(),0)
  await plan.getByRole('button',{name:'放弃'}).click()
  assert.equal(await plan.count(),0)
  await prepare.click()
  await plan.getByTestId('queue-reenqueue').click()
  await list.locator('[data-state="pending"]').waitFor()
  assert.equal(await old.count(),1)
  assert.equal(await list.locator('[data-state="running"]').count(),0)
  assert.ok((await list.locator('[data-state="pending"]').innerText()).includes(fixture.output))
  const writes=requests.filter(r=>!['status','history','queue','log'].includes(r.action))
  assert.deepEqual(writes.map(r=>r.action),['queueReprepare','queueReprepare','queueReenqueue'])
  assert.ok(writes.every(r=>r.id===fixture.id))
  assert.deepEqual(errors,[])
  console.log('PASS: failed item reviewed, dismissed, explicitly re-enqueued as pending without starting or replacing history')
} finally {
  if(browser) await browser.close()
  proc.stdin.end()
  if(proc.exitCode===null&&proc.signalCode===null) await exited
}
