// Chromium + authenticated HTTP + a controlled local worker, no DCC needed.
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
import os
if os.environ.get("STUDIO_TEST_WEB_DIST"):
    import functools,test_run_authoring
    test_run_authoring.server_for=functools.partial(test_run_authoring.server_for,folder=os.environ["STUDIO_TEST_WEB_DIST"])
from test_queue_authoring import QueueAuthoringTests
c=QueueAuthoringTests()
c.setUp()
try:
    with c.web.serving(), c.gated_child(lambda _: c.web.root/"finish",timeout=90):
        c.add("Observed")
        c.start(c.call("queue"))
        q=c.wait(lambda q:q["items"][0]["runId"])
        print(json.dumps(dict(origin=c.web.session[1],runId=q["items"][0]["runId"])),flush=True)
        if sys.stdin.readline().strip()=="finish":
            (c.web.root/"finish").touch()
            sys.stdin.readline()
finally:
    c.doCleanups()
`
const proc=spawn(process.env.STUDIO_PYTHON||'python',['-B','-c',code],{cwd:root,stdio:['pipe','pipe','pipe']})
let err='';proc.stderr.on('data',b=>{err=(err+b).slice(-2500)})
const exited=once(proc,'exit')
let browser
try {
  const lines=createInterface({input:proc.stdout})
  const fixture=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('Timed out preparing running state: '+err)),30000)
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
  await page.getByTestId('run-current-node').waitFor()
  assert.match(await page.getByTestId('run-status').innerText(), /0\/1/)
  assert.match(await page.getByTestId('run-task-progress').innerText(), /运行中 1|启动中 1/)
  assert.match(await page.getByTestId('run-elapsed').innerText(), /\d+ 秒.*剩余时间未知/)
  assert.match(await page.getByTestId('queue-batch-progress').innerText(), /1/)
  const reads=()=>requests.filter(r=>r.action==='log')
  await page.getByTestId('run-open-log').click()
  await page.getByTestId('run-log-text').filter({hasText:'worker opened'}).waitFor()
  await page.getByTestId('run-log-follow').click()
  const waitRead=()=>page.waitForRequest(r=>r.url().endsWith('/api/execution')&&r.postDataJSON()?.action==='log')
  await waitRead()
  await page.getByTestId('run-log-follow').click()
  const stopped=reads().length
  await page.waitForTimeout(3000)
  assert.equal(reads().length,stopped,'Turning follow off must stop log traffic')
  await page.getByTestId('run-log-follow').click()
  await page.getByRole('button',{name:'返回画布',exact:true}).click()
  const closed=reads().length
  await page.waitForTimeout(3000)
  assert.equal(reads().length,closed,'Closing panel must stop log traffic')
  assert.ok(closed>=3)
  await page.getByRole('button',{name:'后台运行',exact:true}).click()
  await page.getByTestId('run-open-log').click()
  await page.getByTestId('run-log-text').filter({hasText:'worker opened'}).waitFor()
  await page.getByTestId('run-log-follow').click()
  await page.locator('[data-testid="run-log-follow"][aria-pressed="true"]').waitFor()
  const liveReads=reads().length
  const finalRead=page.waitForResponse(r=>r.url().endsWith('/api/execution')&&r.request().postDataJSON()?.action==='log')
  proc.stdin.write('finish\n')
  await page.locator('[data-testid="run-status"][data-state="succeeded"]').waitFor()
  await finalRead
  await page.getByTestId('run-log-text').filter({hasText:'worker finished'}).waitFor()
  assert.ok(reads().length>liveReads,'Terminal receipt should refresh final log tail')
  assert.equal(await page.getByTestId('run-log-follow').count(),0)
  const finalCount=reads().length
  await page.waitForTimeout(3000)
  assert.equal(reads().length,finalCount,'Terminal run must not poll logs forever')
  assert.ok(reads().every(r=>r.runId===fixture.runId))
  assert.ok(requests.every(r=>['status','queue','log','history','reportPreview'].includes(r.action)),JSON.stringify(requests))
  assert.deepEqual(errors,[])
  console.log('PASS Chromium: honest task, time and batch evidence; exact read-only log following stops on toggle and unmount')
} finally {
  if(browser) await browser.close()
  proc.stdin.end()
  if(proc.exitCode===null&&proc.signalCode===null) await exited
}
