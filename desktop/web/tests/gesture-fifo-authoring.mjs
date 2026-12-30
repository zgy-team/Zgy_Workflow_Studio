// Live Chromium + actual loopback authoring service. Only HTTP delivery is gated.
// No real project data, no synthetic server receipts, no automatic mutation retries.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {isAbsolute,join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const temp=await mkdtemp(join(tmpdir(),'studio-fifo-'))
let browser
const near=(a,b)=>Math.abs(a-b)<1.6
async function waitFor(predicate,label,timeout=15000){
 const end=Date.now()+timeout
 while(Date.now()<end){if(await predicate())return;await new Promise(r=>setTimeout(r,20))}
 throw Error('timeout: '+label)
}
async function runCase(name,run){
 const drafts=join(temp,name,'drafts'), disk=join(drafts,'maya-fbx','workspace.json')
 const options=[]
 if(name==='execution-barrier'){
  const blender=process.env.ZGY_TEST_BLENDER
  assert.ok(blender&&isAbsolute(blender))
  const src=join(temp,name,'sources'),out=join(temp,name,'outputs')
  await mkdir(src,{recursive:true});await mkdir(out,{recursive:true})
  options.push('--execution','--execution-source-root',src,'--execution-output-root',out,'--blender-program',blender)
 }
 const server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser','--authoring',
   '--draft-directory',drafts,'--module-directory',join(temp,name,'modules'),...options],{cwd:root,stdio:['ignore','pipe','pipe']})
 const ended=once(server,'exit'),errors=[],requests=[],executionRequests=[],gates=[]
 let context
 try{
  const origin=await new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error('server ready timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);resolve(m[0])}});ended.then(x=>{clearTimeout(t);reject(Error('server exited '+x))})})
  context=await browser.newContext({viewport:{width:1680,height:980}})
  const page=await context.newPage();page.setDefaultTimeout(15000)
  page.on('pageerror',e=>errors.push(String(e)))
  page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON());if(r.url().endsWith('/api/execution'))executionRequests.push(r.postDataJSON())})
  const redraw=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
  const h=id=>page.locator('article[data-node-id="'+id+'"] header')
  const note=()=>page.getByTestId('note-label')
  const button=name=>page.getByRole('button',{name,exact:true})
  const actionOf=r=>r.url().endsWith('/api/authoring')?r.request().postDataJSON()?.action:''
  async function response(action,fn){
   const [res]=await Promise.all([page.waitForResponse(r=>actionOf(r)===action),fn()])
   assert.equal(res.status(),200);const data=await res.json();await redraw();return data
  }
  await response('load',()=>page.goto(origin))
  await page.waitForFunction(()=>[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='刷新模块库'&&!b.disabled))
  await page.getByTestId('create-canvas-note').click()
  await page.getByTestId('annotation-input').fill('连续操作回归')
  const baseline=await response('layout',()=>page.getByTestId('annotation-save').click())
  await h('source').click()
  const initial=await readFile(disk)
  const boxes=async()=>Promise.all([h('source').boundingBox(),h('frames').boundingBox(),note().boundingBox()])
  const start=await boxes()
  const assertPositions=async(expected)=>{
   const current=await boxes()
   for(let i=0;i<current.length;i++){
    assert.ok(near(current[i].x,expected[i].x),name+' x '+i+': '+current[i].x+' != '+expected[i].x)
    assert.ok(near(current[i].y,expected[i].y),name+' y '+i+': '+current[i].y+' != '+expected[i].y)
   }
  }
  const moved=(base,deltas)=>base.map((r,i)=>({...r,x:r.x+(deltas[i]?.[0]||0),y:r.y+(deltas[i]?.[1]||0)}))
  async function drag(handle,dx,dy,up=true){
   const r=await handle.boundingBox(),x=r.x+r.width*.37,y=r.y+Math.min(r.height*.5,14)
   await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x+dx,y+dy,{steps:8});await redraw()
   if(up){await page.mouse.up();await redraw()}
  }
  function commits(){return requests.filter(r=>r.action==='gesture-commit')}
  function queries(){return requests.filter(r=>r.action==='gesture-receipt')}
  async function waitGate(i){await waitFor(()=>gates[i]?.status!==undefined,'real receipt '+i);return gates[i]}
  const gateMode=name==='conflict'?'conflict':name==='lost-before'?'abort':name==='lost-after'?'drop-ack':'normal'
  const route=async route=>{
   const p=route.request().postDataJSON()
   if(p?.action!=='gesture-commit')return route.continue()
   let release
   const gate=new Promise(r=>release=r)
   const entry={request:p,release,status:undefined}
   gates.push(entry)
   try{
    if(gates.length===1&&gateMode==='conflict'){
     const token=await page.locator('meta[name="studio-session"]').getAttribute('content')
     const winner=await page.request.post(route.request().url(),{
       headers:{Origin:new URL(origin).origin,'X-Studio-Session':token},
       data:{api:1,action:'edit',workspace:p.workspace,revision:p.revision,operations:[{kind:'rename',name:'真实竞争者保留'}]}
     })
     assert.equal(winner.status(),200)
    }
    if(gates.length===1&&gateMode==='abort'){entry.status=0;await gate;return route.abort('failed')}
    // Real write, validated receipt; only delay the client response.
    const actual=await route.fetch()
    entry.status=actual.status();entry.receipt=await actual.json()
    await gate
    if(gates.length===1&&gateMode==='drop-ack')return route.abort('failed')
    return route.fulfill({response:actual})
   }catch(e){entry.failure=String(e);entry.status=-1;await route.abort().catch(()=>{})}
  }
  await page.route('**/api/authoring',route)
  try{
   await run({page,h,note,button,drag,redraw,boxes,start,moved,assertPositions,waitGate,gates,commits,queries,requests,executionRequests,disk,initial,baseline,response})
   assert.deepEqual(errors,[])
  }catch(error){console.error('case',name,'actions',requests.map(r=>r.action),'footer',await page.locator('.canvas-footer').innerText(),'pageerrors',errors);throw error}finally{for(const g of gates)g.release();await page.unroute('**/api/authoring',route)}
 }finally{
  if(context)await context.close()
  if(server.exitCode===null&&server.signalCode===null){server.kill();await ended}
 }
}
try{
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 await runCase('fifo',async t=>{
  const {page,h,note,button,drag,redraw,start,moved,assertPositions,waitGate,commits,queries,requests,disk,baseline,response}=t
  const expected1=moved(start,[[22,16]]),expected2=moved(expected1,[[18,12],[18,12]]),expected3=moved(expected2,[null,null,[28,24]]),expected4=moved(expected3,[[-12,16],[-12,16]])
  // The first gesture is durably persisted but its ACK is held.
  await drag(h('source'),22,16)
  const first=await waitGate(0);assert.equal(first.status,200)
  await assertPositions(expected1)
  assert.equal(await button('撤销').evaluate(b=>b.disabled),false)
  assert.equal(await button('重做').evaluate(b=>b.disabled),true)
  // Group selection remains interactive and can add another unsent gesture.
  await h('frames').click({modifiers:['Control']})
  await drag(h('source'),18,12)
  await assertPositions(expected2)
  await drag(note(),28,24)
  await assertPositions(expected3)
  assert.equal(commits().length,1,'one in flight despite two further released gestures')
  const beforeAck=JSON.parse(await readFile(disk,'utf8'))
  assert.equal(beforeAck.receipts.length,1)
  // ACK while a later pointer gesture is still active must not cancel capture or projection.
  const beforeNodes=await page.locator('article[data-node-id="source"]').elementHandle()
  await drag(h('source'),-12,16,false)
  await assertPositions(expected4)
  first.release()
  const second=await waitGate(1);assert.equal(second.status,200)
  assert.equal(second.request.revision,first.receipt.revision)
  assert.equal(await beforeNodes.evaluate(el=>el===document.querySelector('article[data-node-id="source"]')),true)
  await assertPositions(expected4)
  await page.mouse.up();await redraw()
  assert.equal(commits().length,2)
  second.release()
  const third=await waitGate(2);assert.equal(third.status,200)
  assert.equal(third.request.revision,second.receipt.revision)
  await assertPositions(expected4)
  third.release()
  const fourth=await waitGate(3);assert.equal(fourth.status,200)
  assert.equal(fourth.request.revision,third.receipt.revision)
  await assertPositions(expected4)
  assert.deepEqual(commits().map(r=>r.operation.kind),['translate','translate','move-note','translate'])
  assert.equal(new Set(commits().map(r=>r.gestureId)).size,4)
  assert.deepEqual(commits()[1].operation.ids.slice().sort(),['frames','source'])
  assert.equal(commits()[2].operation.kind,'move-note')
  // Structure/history barrier waits for the outstanding final receipt.
  const priorUndo=requests.filter(r=>r.action==='undo').length
  // Do not use click() while a genuine transient barrier may mark semantics busy:
  // use an actual pointer click on the already-visible undo control.
  const b=await button('撤销').boundingBox();await page.mouse.click(b.x+b.width/2,b.y+b.height/2)
  await redraw()
  assert.equal(requests.filter(r=>r.action==='undo').length,priorUndo)
  fourth.release()
  await waitFor(()=>requests.filter(r=>r.action==='undo').length===priorUndo+1,'draining barrier issued undo')
  await page.getByText('已撤销',{exact:true}).waitFor()
  await assertPositions(expected3)
  for(const expected of [expected2,expected1,start]){
   await response('undo',()=>button('撤销').click())
   await assertPositions(expected)
  }
  const stored=JSON.parse(await readFile(disk,'utf8'))
  assert.deepEqual(stored.graph,baseline.graph)
  assert.deepEqual(stored.layout,baseline.layout)
  assert.equal(stored.receipts.length,4)
  assert.deepEqual(queries(),commits().map(r=>({...r,action:'gesture-receipt'})))
  assert.equal(commits().length,4)
 })
 await runCase('structure-barrier',async t=>{
  const {page,h,button,drag,redraw,waitGate,requests}=t
  // Preflight is a structural/read barrier, and does not begin against a stale revision.
  await drag(h('source'),18,14)
  const first=await waitGate(0);assert.equal(first.status,200)
  const before=requests.filter(r=>r.action==='preflight').length
  const p=await button('执行预检').boundingBox();await page.mouse.click(p.x+p.width/2,p.y+p.height/2)
  await redraw();assert.equal(requests.filter(r=>r.action==='preflight').length,before)
  const preflight=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='preflight')
  first.release()
  const plan=await preflight
  assert.equal(plan.status(),200);assert.equal(plan.request().postDataJSON().revision,first.receipt.revision)
  // Explicitly wait for preflight to finish; no real DCC start occurs.
  await button('执行预检').waitFor();await waitFor(()=>button('执行预检').isEnabled(),'preflight completion')
  await drag(h('source'),12,9)
  const second=await waitGate(1);assert.equal(second.status,200)
  const template=page.locator('.templates button').nth(1)
  const label=await template.innerText()
  const b=await template.boundingBox()
  const loadsBefore=requests.filter(r=>r.action==='load'&&r.workspace!=='maya-fbx').length
  await page.mouse.click(b.x+20,b.y+10);await redraw()
  assert.equal(requests.filter(r=>r.action==='load'&&r.workspace!=='maya-fbx').length,loadsBefore)
  second.release()
  await waitFor(()=>requests.filter(r=>r.action==='load'&&r.workspace!=='maya-fbx').length===loadsBefore+1,'drained workspace switch')
  await page.waitForFunction(label=>document.querySelector('.templates button.active')?.innerText===label,label)
 })
 if(process.env.ZGY_TEST_BLENDER)await runCase('execution-barrier',async t=>{
  const {page,h,button,drag,redraw,waitGate,executionRequests}=t
  await drag(h('source'),18,14)
  const first=await waitGate(0);assert.equal(first.status,200)
  const before=executionRequests.length,b=await button('后台运行').boundingBox()
  await page.mouse.click(b.x+b.width/2,b.y+b.height/2);await redraw()
  assert.equal(executionRequests.length,before)
  assert.equal(await button('后台运行').isVisible(),true)
  first.release()
  await button('返回画布').waitFor()
  // Bare navigation may inspect queue/history but must not start a DCC job.
  assert.ok(executionRequests.every(r=>!['start','execute','run'].includes(r.action)))
 })
 for(const mode of ['conflict','lost-before','lost-after']){
  await runCase(mode,async t=>{
   const {page,h,button,drag,redraw,start,moved,assertPositions,waitGate,commits,queries,requests,disk,initial}=t
   await drag(h('source'),24,18)
   const first=await waitGate(0)
   assert.equal(first.status,mode==='conflict'?409:mode==='lost-before'?0:200)
   const expected1=moved(start,[[24,18]]),expected2=moved(expected1,[[16,-10]])
   await drag(h('source'),16,-10)
   await assertPositions(expected2)
   assert.equal(commits().length,1)
   if(mode==='lost-after'){
    first.release()
    const second=await waitGate(1);assert.equal(second.status,200)
    assert.equal(second.request.revision,first.receipt.revision)
    assert.equal(queries().length,1)
    assert.deepEqual(queries()[0],{...commits()[0],action:'gesture-receipt'})
    await assertPositions(expected2)
    second.release()
    await waitFor(async()=>(await readFile(disk,'utf8')).includes(second.request.gestureId),'second durable receipt')
    // Await authoritative checkpoint read and verify structural operation can resume.
    const b=await button('撤销').boundingBox();await page.mouse.click(b.x+b.width/2,b.y+b.height/2)
    await page.getByText('已撤销',{exact:true}).waitFor()
    await assertPositions(expected1)
    assert.equal(commits().length,2)
    assert.deepEqual(queries(),commits().map(r=>({...r,action:'gesture-receipt'})))
   }else{
    first.release()
    await page.getByText(/待保存手势已暂停/).waitFor()
    assert.equal(commits().length,1)
    assert.equal(queries().length,1)
    assert.deepEqual(queries()[0],{...commits()[0],action:'gesture-receipt'})
    const before=requests.length
    const b=await button('撤销').boundingBox();await page.mouse.click(b.x+b.width/2,b.y+b.height/2)
    await page.keyboard.press('Control+z')
    const template=await page.locator('.templates button').nth(1).boundingBox();await page.mouse.click(template.x+20,template.y+10)
    await redraw()
    assert.equal(requests.length,before,'failed FIFO cannot run structure, history or switch')
    assert.equal(await page.evaluate(()=>{const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented}),true)
    const persisted=await readFile(disk)
    if(mode==='lost-before')assert.deepEqual(persisted,initial)
    else assert.equal(JSON.parse(persisted).graph.name,'真实竞争者保留')
    assert.equal(commits().length,1)
   }
  })
 }
 console.log('PASS: real FIFO gesture/node/group/note, ACK during active pointer, ordered receipts, four independent undo steps, lost ACK read recovery, conflict/unknown stop and no automatic replay')
}finally{if(browser)await browser.close();await rm(temp,{recursive:true,force:true})}
