// Explicit opt-in durable browser path. Real HTTP, files, and subprocess restarts.
// Never touch a user workspace; default in-memory FIFO has its own existing suites.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,readdir,rm,writeFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const temp=await mkdtemp(join(tmpdir(),'studio-durable-gesture-browser-'))
const python=process.env.STUDIO_PYTHON||'python'
let browser
const near=(a,b)=>Math.abs(a-b)<1.6
const mutate=new Set(['journal-append-batch','journal-dispatch','journal-commit-with-marker','journal-confirm','journal-close'])
const mutationActions=new Set([...mutate,'gesture-commit','edit','layout','undo','redo'])
const KILL_CODE=`
import os,runpy,sys
target,flag=sys.argv[1:3]
target=os.path.normcase(os.path.abspath(target))
original=os.replace
def replace(source,destination,*args,**kwargs):
    if os.path.normcase(os.path.abspath(os.fsdecode(destination)))==target and os.path.exists(flag):
        os._exit(91)
    return original(source,destination,*args,**kwargs)
os.replace=replace
sys.argv=['launch_web_studio.py']+sys.argv[3:]
runpy.run_path('launch_web_studio.py',run_name='__main__')
`
async function waitFor(fn,name,ms=20000){const at=Date.now()+ms;while(Date.now()<at){if(await fn())return;await new Promise(r=>setTimeout(r,20))}throw Error('timeout: '+name)}
function proxy(id){return process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{}}
async function journalFiles(drafts){
 const folder=join(drafts,'maya-fbx','gesture-journals')
 return (await readdir(folder).catch(e=>{if(e.code==='ENOENT')return [];throw e})).filter(n=>/^[a-f0-9]{32}\.json$/.test(n))
}
async function journalDoc(drafts,session){const path=join(drafts,'maya-fbx','gesture-journals',session+'.json');const stored=JSON.parse(await readFile(path,'utf8'));return stored.document}
async function start(name,{durable=true,killBefore=false}={}){
 const folder=join(temp,name),drafts=join(folder,'drafts'),disk=join(drafts,'maya-fbx','workspace.json'),flag=join(folder,'arm-kill')
 await mkdir(folder,{recursive:true})
 const args=['--no-browser','--authoring','--draft-directory',drafts,'--module-directory',join(folder,'modules'),...(durable?['--durable-gestures']:[])]
 const journalKill=killBefore==='journal'
 const killCode=journalKill?KILL_CODE.replace('os.path.normcase(os.path.abspath(os.fsdecode(destination)))==target','os.path.dirname(os.path.normcase(os.path.abspath(os.fsdecode(destination))))==target and os.fsdecode(destination).endswith(".json")'):KILL_CODE
 const killTarget=journalKill?join(drafts,'maya-fbx','gesture-journals'):disk
 const owner=spawn(python,killBefore?['-B','-u','-c',killCode,killTarget,flag,...args]:['-B','launch_web_studio.py',...args],{cwd:root,stdio:['ignore','pipe','pipe']})
 const ended=once(owner,'exit'),errors=[],requests=[]
 let stderr='',context
 owner.stderr.on('data',b=>stderr=(stderr+String(b)).slice(-2000))
 try{
  const origin=await new Promise((res,rej)=>{const timeout=setTimeout(()=>rej(Error('server timeout '+stderr)),20000);owner.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timeout);res(m[0])}});ended.then(x=>{clearTimeout(timeout);rej(Error('server exited '+x+' '+stderr))})})
  context=await browser.newContext({viewport:{width:1680,height:980},acceptDownloads:true})
  const page=await context.newPage();page.setDefaultTimeout(20000)
  page.on('pageerror',e=>errors.push(String(e)))
  page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
  const response=async(action,fn)=>{
   const [res]=await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action),fn()])
   assert.equal(res.status(),200);return res.json()
  }
  await response('load',()=>page.goto(origin))
  await page.waitForFunction(()=>[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='刷新模块库'&&!b.disabled))
  const meta=page.locator('meta[name="studio-durable-gestures"]')
  assert.equal(await meta.count(),durable?1:0)
  if(durable)assert.equal(await meta.getAttribute('content'),'enabled')
  return {folder,drafts,disk,flag,owner,ended,context,page,requests,errors,origin,response,
   async stop(){if(owner.exitCode===null&&owner.signalCode===null){owner.kill();await ended}await context.close()},
   async kill(){if(owner.exitCode===null&&owner.signalCode===null){owner.kill('SIGKILL');await ended}}
  }
 }catch(error){if(context)await context.close();if(owner.exitCode===null&&owner.signalCode===null){owner.kill();await ended}throw error}
}
const button=(s,name)=>s.page.getByRole('button',{name,exact:true})
const header=(s,id)=>s.page.locator('article[data-node-id="'+id+'"] header')
const note=s=>s.page.getByTestId('note-label')
const redraw=s=>s.page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
async function seed(s){
 await s.page.getByTestId('create-canvas-note').click();await s.page.getByTestId('annotation-input').fill('持久日志测试便签')
 const state=await s.response('layout',()=>s.page.getByTestId('annotation-save').click())
 await header(s,'source').click()
 return state
}
async function drag(s,handle,dx,dy,up=true){
 const r=await handle.boundingBox(),x=r.x+r.width*.38,y=r.y+Math.min(r.height*.5,14)
 assert.ok(r.width>0&&r.height>0)
 await s.page.mouse.move(x,y);await s.page.mouse.down();await s.page.mouse.move(x+dx,y+dy,{steps:8});await redraw(s)
 if(up){await s.page.mouse.up();await redraw(s)}
}
const boxes=s=>Promise.all([header(s,'source').boundingBox(),header(s,'frames').boundingBox(),note(s).boundingBox()])
const moved=(base,d)=>base.map((r,i)=>({...r,x:r.x+(d[i]?.[0]||0),y:r.y+(d[i]?.[1]||0)}))
async function positions(s,expected){
 const actual=await boxes(s)
 for(let i=0;i<actual.length;i++){assert.ok(near(actual[i].x,expected[i].x)&&near(actual[i].y,expected[i].y),JSON.stringify({i,actual:actual[i],expected:expected[i]}))}
}
function actions(s,name){return s.requests.filter(r=>r.action===name)}
async function clean(s,count){
 await waitFor(async()=>actions(s,'journal-confirm').length===count&&actions(s,'journal-close').length>0&&(await journalFiles(s.drafts)).length===0,'journal confirmed and closed')
 await redraw(s)
 assert.equal(actions(s,'journal-commit-with-marker').length,count)
 assert.equal(actions(s,'gesture-commit').length,0,'durable mode never bypasses journal')
}
async function assertRecovery(s,session,sequence,attempted,expectBytes){
 const panel=s.page.getByTestId('gesture-recovery-panel')
 await panel.waitFor()
 const row=panel.locator('[data-session-id="'+session+'"]')
 await row.waitFor()
 await row.getByTestId('gesture-recovery-inspect').click()
 const details=panel.getByTestId('gesture-recovery-details')
 await details.waitFor()
 const shown=JSON.parse(await details.innerText());assert.equal(shown.sessionId,session);assert.equal(shown.entries[0].sequence,sequence)
 if(attempted!==null){
   const doc=await journalDoc(s.drafts,session)
   assert.equal(doc.entries[0].attempted,attempted)
 }
 const downloadPromise=s.page.waitForEvent('download')
 await panel.getByTestId('gesture-recovery-export').click()
 const download=await downloadPromise
 const exported=JSON.parse(await readFile(await download.path(),'utf8'))
 assert.deepEqual(exported,shown,'export is exact validated journal projection, not merely label')
 assert.equal(await readFile(s.disk,'utf8'),expectBytes,'recovery UI is read-only')
 assert.equal(s.requests.filter(r=>mutationActions.has(r.action)).length,0,'startup/inspect/export cannot replay')
}
try{
 browser=await chromium.launch({headless:true,...proxy()})
 // Healthy FIFO: hold actual first journal commit response, then release while fourth pointer is actively down.
 {
  const s=await start('healthy');let release
  try{
   const baseline=await seed(s),startBoxes=await boxes(s)
   const e1=moved(startBoxes,[[22,16]]),e2=moved(e1,[[18,12],[18,12]]),e3=moved(e2,[null,null,[28,24]]),e4=moved(e3,[[-12,16],[-12,16]])
   const gates=[],records=[]
   await s.page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(!mutate.has(p?.action))return route.continue()
    const res=await route.fetch(),body=await res.json()
    records.push({request:p,status:res.status(),body})
    if(p.action==='journal-commit-with-marker'&&res.status()===200){
     // Actual journal evidence must already indicate the exact HEAD attempted.
     const doc=await journalDoc(s.drafts,p.sessionId)
     assert.equal(doc.entries[0].sequence,p.sequence);assert.equal(doc.entries[0].attempted,true)
     assert.deepEqual(body.journal.entries,doc.entries);assert.equal(body.journal.journalRevision,body.journalRevision)
     assert.equal(body.journal.nextSequence,doc.nextSequence);assert.equal(body.journal.sessionId,p.sessionId)
     let unlock;const lock=new Promise(r=>unlock=r);gates.push({body,p,unlock});release=unlock
     await lock
    }
    await route.fulfill({response:res})
   })
   await drag(s,header(s,'source'),22,16)
   await waitFor(()=>gates.length===1,'first committed journal ACK held')
   await positions(s,e1)
   const first=gates[0],session=first.p.sessionId
   assert.equal((await journalDoc(s.drafts,session)).entries[0].gestureId,first.body.gestureId)
   assert.equal(await button(s,'撤销').evaluate(b=>b.disabled),false)
   await header(s,'frames').click({modifiers:['Control']});await drag(s,header(s,'source'),18,12)
   await positions(s,e2);await drag(s,note(s),28,24);await positions(s,e3)
   // The durable journal CAS is itself serialized. Later releases can remain
   // local until the held response reveals its new token; none may dispatch
   // before their own actual durable append.
   assert.equal(actions(s,'journal-commit-with-marker').length,1)
   assert.equal((await journalDoc(s.drafts,session)).entries[0].attempted,true)
   const beforeNodes=await s.page.locator('article[data-node-id="source"]').elementHandle()
   await drag(s,header(s,'source'),-12,16,false);await positions(s,e4)
   first.unlock();await waitFor(()=>gates.length===2,'second bound/committed after proof')
   const persistedTail=await journalDoc(s.drafts,session)
   assert.deepEqual(persistedTail.entries.map(row=>row.sequence),[2,3])
   assert.equal(persistedTail.entries[0].attempted,true)
   assert.equal(persistedTail.entries[1].attempted,false)
   assert.equal(await beforeNodes.evaluate(el=>el===document.querySelector('article[data-node-id="source"]')),true)
   await positions(s,e4);await s.page.mouse.up();await redraw(s)
   for(let i=1;i<=3;i++){
    await waitFor(()=>gates.length>i,'next FIFO receipt '+i)
    await positions(s,e4)
    gates[i].unlock()
   }
   await clean(s,4);await positions(s,e4)
   const batches=actions(s,'journal-append-batch'),dispatch=actions(s,'journal-dispatch'),commit=actions(s,'journal-commit-with-marker'),proof=actions(s,'journal-proof-state'),confirm=actions(s,'journal-confirm')
   assert.deepEqual(batches.map(p=>p.entries.length),[1,2,1])
   const append=batches.flatMap(p=>p.entries.map(row=>({...row,sessionId:p.sessionId,request:p})))
   assert.equal(append.length,4);assert.equal(dispatch.length,4);assert.equal(proof.length,4);assert.equal(confirm.length,4)
   assert.equal(actions(s,'gesture-receipt').length,0);assert.equal(actions(s,'load').length,1,'only initial ordinary load; each gesture uses pinned proof + state')
   assert.equal(actions(s,'journal-load').length,0,'successful attempted marker needs no extra read')
   assert.deepEqual(append.map(p=>p.operation.kind),['translate','translate','move-note','translate'])
   assert.equal(new Set(append.map(p=>p.gestureId)).size,4)
   assert.deepEqual(append[1].operation.ids.slice().sort(),['frames','source'])
   for(let i=0;i<4;i++){
    const a=append[i],b=dispatch[i],c=commit[i],d=proof[i],e=confirm[i]
    assert.equal(a.sequence,i+1);assert.equal(b.sequence,a.sequence);assert.equal(c.sequence,a.sequence);assert.equal(e.sequence,a.sequence)
    assert.equal(a.sessionId,b.sessionId);assert.equal(b.sessionId,c.sessionId);assert.equal(c.sessionId,e.sessionId)
    assert.deepEqual(d.operation,a.operation);assert.equal(d.gestureId,a.gestureId);assert.equal(d.revision,b.revision)
    assert.ok(s.requests.indexOf(a.request)<s.requests.indexOf(b)&&s.requests.indexOf(b)<s.requests.indexOf(c)&&s.requests.indexOf(c)<s.requests.indexOf(d)&&s.requests.indexOf(d)<s.requests.indexOf(e))
    assert.ok(records.find(r=>r.request.action==='journal-append-batch'&&r.request.entries.some(row=>row.sequence===i+1))?.status===200)
   }
   assert.equal(await s.page.getByText(/待保存手势已暂停/).count(),0)
   for(const expected of [e3,e2,e1,startBoxes]){await s.response('undo',()=>button(s,'撤销').click());await redraw(s);await positions(s,expected)}
   const stored=JSON.parse(await readFile(s.disk,'utf8'));assert.deepEqual(stored.graph,baseline.graph);assert.deepEqual(stored.layout,baseline.layout);assert.equal(stored.receipts.length,4)
   assert.deepEqual(s.errors,[])
  }finally{release?.();await s.stop()}
 }

 // A delayed first journal ACK must not delay local projection or freeze
 // pointer input. The next token admits all three queued immutable releases
 // in one append. Lose the entire real multi-row response, then recover only
 // through the exact read-only journal snapshot.
 {
  const s=await start('batch-lost-ack');let release
  try{
   const baseline=await seed(s),startBoxes=await boxes(s)
   let firstHeld=false,tailDropped=false
   await s.page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(p.action!=='journal-append-batch')return route.continue()
    const res=await route.fetch();assert.equal(res.status(),200)
    if(!firstHeld){firstHeld=true;await new Promise(r=>release=r);return route.fulfill({response:res})}
    assert.equal(p.entries.length,3)
    const physical=await journalDoc(s.drafts,p.sessionId)
    assert.deepEqual(physical.entries.slice(-3),p.entries.map(row=>({...row,revision:null,attempted:false})))
    tailDropped=true;return route.abort('failed')
   })
   await drag(s,header(s,'source'),18,10)
   await waitFor(()=>Boolean(release),'first append ACK held')
   assert.equal(actions(s,'journal-commit-with-marker').length,0)
   await drag(s,header(s,'source'),14,12)
   await drag(s,note(s),20,14)
   await drag(s,header(s,'source'),-9,16)
   const expected=moved(startBoxes,[[23,38],null,[20,14]])
   await positions(s,expected);release()
   await clean(s,4);await positions(s,expected)
   assert(tailDropped)
   const batches=actions(s,'journal-append-batch')
   assert.deepEqual(batches.map(p=>p.entries.length),[1,3])
   assert.equal(actions(s,'journal-load').length,1,'only the lost tail append needs exact snapshot readback')
   assert.equal(s.requests.filter(r=>r.action==='gesture-commit').length,0)
   for(const target of [moved(startBoxes,[[32,22],null,[20,14]]),moved(startBoxes,[[32,22]]),moved(startBoxes,[[18,10]]),startBoxes]){
    await s.response('undo',()=>button(s,'撤销').click());await redraw(s);await positions(s,target)
   }
   const raw=JSON.parse(await readFile(s.disk,'utf8'))
   assert.deepEqual(raw.graph,baseline.graph);assert.deepEqual(raw.layout,baseline.layout);assert.equal(raw.receipts.length,4)
   assert.deepEqual(s.errors,[])
  }finally{release?.();await s.stop()}
 }
 // Actual process death immediately before/after a MULTI-row journal rename.
 // The preceding graph CAS is already durable; no prefix of the new batch
 // may appear after restart, and recovery UI must not replay it.
 for(const when of ['before','after']){
  const name='batch-death-'+when,s=await start(name,{killBefore:when==='before'?'journal':false})
  let firstHeld=false,releaseFirst,held,releaseTail
  try{
   await seed(s)
   await s.page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(p.action==='journal-commit-with-marker'&&!firstHeld){
     const res=await route.fetch();assert.equal(res.status(),200)
     firstHeld=true;await new Promise(r=>releaseFirst=r);return route.fulfill({response:res})
    }
    if(p.action!=='journal-append-batch'||p.entries.length===1)return route.continue()
    assert.equal(p.entries.length,2)
    if(when==='before'){
     await writeFile(s.flag,'armed')
     try{await route.fetch()}catch{}
     held=p;return route.abort('failed')
    }
    const res=await route.fetch();assert.equal(res.status(),200);held=p
    await new Promise(r=>releaseTail=r);return route.abort('failed')
   })
   await drag(s,header(s,'source'),23,12)
   await waitFor(()=>Boolean(releaseFirst),'first graph CAS held')
   await drag(s,header(s,'source'),14,11);await drag(s,note(s),21,17)
   releaseFirst();await waitFor(()=>Boolean(held),'multi-row append crash boundary')
   if(when==='before'){await s.ended;assert.equal(s.owner.exitCode,91)}else await s.kill()
   const physical=await journalDoc(s.drafts,held.sessionId),bytes=await readFile(s.disk,'utf8')
   assert.deepEqual(physical.entries.map(r=>r.sequence),when==='before'?[1]:[1,2,3])
   assert.equal(physical.entries[0].attempted,true)
   if(when==='after')assert.deepEqual(physical.entries.slice(1),held.entries.map(row=>({...row,revision:null,attempted:false})))
   assert.equal(JSON.parse(bytes).receipts.length,1)
   releaseTail?.();await s.stop()
   const reopened=await start(name)
   try{
    await assertRecovery(reopened,held.sessionId,1,true,bytes)
    assert.deepEqual(await journalDoc(reopened.drafts,held.sessionId),physical)
   }finally{await reopened.stop()}
  }finally{releaseFirst?.();releaseTail?.();await s.stop()}
 }
 // Every durable operation's real write completes; drop its HTTP response rather than
 // fabricate a receipt. Read-only reconciliation must avoid duplicate mutation.
 {
  const s=await start('drop-all')
  try{
   await seed(s);const dropped=[]
   await s.page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(!mutate.has(p?.action)||dropped.includes(p.action))return route.continue()
    const res=await route.fetch();assert.equal(res.status(),200);dropped.push(p.action)
    return route.abort('failed')
   })
   await drag(s,header(s,'source'),24,18);await clean(s,1)
   assert.deepEqual(dropped,['journal-append-batch','journal-dispatch','journal-commit-with-marker','journal-confirm','journal-close'])
   for(const action of dropped)assert.equal(actions(s,action).length,1,action+' never sent twice')
   assert.ok(actions(s,'journal-load').length>=4)
   assert.equal(JSON.parse(await readFile(s.disk,'utf8')).receipts.length,1)
   assert.equal(await s.page.getByText(/待保存手势已暂停/).count(),0)
  }finally{await s.stop()}
 }
 // Real independent process death after a durable step and before its ACK reaches
 // the browser. Fresh launch reads pending intent; it does not submit any mutation.
 for(const phase of ['journal-append-batch','journal-dispatch','journal-commit-with-marker','journal-confirm','crash-before-graph']){
  const name='death-'+phase,s=await start(name,{killBefore:phase==='crash-before-graph'})
  let held,release
  try{
   await seed(s)
   await s.page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(phase==='crash-before-graph'&&p?.action==='journal-commit-with-marker'){
     await writeFile(s.flag,'armed')
     try{await route.fetch()}catch{}
     held={request:p};return route.abort('failed')
    }
    if(p?.action!==phase)return route.continue()
    const res=await route.fetch();assert.equal(res.status(),200)
    held={request:p,body:await res.json()}
    await new Promise(r=>release=r)
    return route.abort('failed')
   })
   await drag(s,header(s,'source'),27,19)
   await waitFor(()=>Boolean(held),'actual step before process death')
   const session=held.request.sessionId,stored=await journalDoc(s.drafts,session)
   if(phase==='crash-before-graph'){await s.ended;assert.equal(s.owner.exitCode,91);assert.equal(stored.entries[0].attempted,true)}
   else await s.kill()
   const durableBytes=await readFile(s.disk,'utf8')
   release?.()
   await s.stop()
   const reopened=await start(name)
   try{
    if(phase==='journal-confirm'){
     assert.equal(stored.entries.length,0)
     assert.deepEqual(await journalDoc(reopened.drafts,session),stored)
     await waitFor(()=>actions(reopened,'journal-list').length>0,'fresh workspace journal listing')
     assert.equal(reopened.requests.filter(r=>mutationActions.has(r.action)).length,0)
     assert.equal(await readFile(reopened.disk,'utf8'),durableBytes)
    }else{
     await assertRecovery(reopened,session,1,phase==='journal-commit-with-marker'||phase==='crash-before-graph',durableBytes)
     assert.deepEqual(await journalDoc(reopened.drafts,session),stored)
     const graph=JSON.parse(durableBytes)
     assert.equal((graph.receipts||[]).length,phase==='journal-commit-with-marker'?1:0)
    }
    assert.deepEqual(reopened.errors,[])
   }finally{await reopened.stop()}
  }finally{release?.();await s.stop()}
 }


 // A successful commit response missing or contradicting the durable marker
 // is not a licence to read around a protocol failure or adopt a graph.
 for(const mode of ['missing-marker','marker-token','attempted-false']){
  const s=await start('marker-'+mode)
  try{
   await seed(s);let observed
   await s.page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(p.action!=='journal-commit-with-marker')return route.continue()
    const res=await route.fetch();assert.equal(res.status(),200)
    const body=await res.json();observed=p
    const physical=await journalDoc(s.drafts,p.sessionId)
    assert.deepEqual(body.journal.entries,physical.entries)
    if(mode==='missing-marker')delete body.journal
    if(mode==='marker-token')body.journal.journalRevision='f'.repeat(64)
    if(mode==='attempted-false')body.journal.entries[0].attempted=false
    return route.fulfill({response:res,json:body})
   })
   await drag(s,header(s,'source'),21,15)
   await s.page.getByText(/待保存手势已暂停/).waitFor()
   assert(observed)
   assert.equal(actions(s,'journal-commit-with-marker').length,1)
   assert.equal(actions(s,'journal-load').length,0)
   assert.equal(actions(s,'journal-proof-state').length,0)
   assert.equal(actions(s,'journal-confirm').length,0)
   const physical=await journalDoc(s.drafts,observed.sessionId)
   assert.equal(physical.entries[0].attempted,true)
   assert.equal(JSON.parse(await readFile(s.disk,'utf8')).receipts.length,1)
   assert.deepEqual(s.errors,[])
  }finally{await s.stop()}
 }
 // A lost or malformed read-only proof-state cannot confirm, retry a graph
 // write or silently adopt a checkpoint assembled from inconsistent facts.
 for(const mode of ['lost','bad-revision','bad-graph']){
  const s=await start('proof-'+mode)
  try{
   await seed(s);let observed
   await s.page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(p.action!=='journal-proof-state')return route.continue()
    const res=await route.fetch();assert.equal(res.status(),200)
    const value=await res.json();assert.equal(value.status,'current');assert.equal(value.state.revision,value.revision)
    observed=p
    if(mode==='lost')return route.abort('failed')
    if(mode==='bad-revision')value.state.revision='stored:'+'f'.repeat(64)
    else value.state.graph.nodes[0].x+=1
    return route.fulfill({response:res,json:value})
   })
   await drag(s,header(s,'source'),21,15)
   await s.page.getByText(/待保存手势已暂停/).waitFor()
   assert(observed)
   assert.equal(actions(s,'journal-proof-state').length,1)
   assert.equal(actions(s,'journal-commit-with-marker').length,1)
   assert.equal(actions(s,'journal-confirm').length,0)
   assert.equal(actions(s,'gesture-receipt').length,0)
   assert.equal(actions(s,'load').length,1)
   const physical=await journalDoc(s.drafts,actions(s,'journal-commit-with-marker')[0].sessionId)
   assert.equal(physical.entries[0].attempted,true)
   assert.equal(JSON.parse(await readFile(s.disk,'utf8')).receipts.length,1)
   assert.deepEqual(s.errors,[])
  }finally{await s.stop()}
 }
 // The merged proof is pinned, but another process can advance the graph
 // after its lock releases. Confirmation must independently see historical
 // status and freeze the durable tail instead of using the old checkpoint.
 {
  const s=await start('proof-historical-race');let other,release
  try{
   await seed(s)
   other=await start('proof-historical-race')
   const token=await other.page.locator('meta[name="studio-session"]').getAttribute('content')
   let held
   await s.page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(p.action!=='journal-proof-state')return route.continue()
    const res=await route.fetch();assert.equal(res.status(),200)
    const value=await res.json();assert.equal(value.status,'current');assert.equal(value.state.revision,value.revision)
    const winner=await other.page.request.post(new URL('/api/authoring',other.origin).href,{headers:{Origin:new URL(other.origin).origin,'X-Studio-Session':token},
      data:{api:1,action:'edit',workspace:'maya-fbx',revision:value.revision,operations:[{kind:'rename',name:'回执后的外部权威'}]}})
    assert.equal(winner.status(),200);held=value
    await new Promise(r=>release=r);return route.fulfill({response:res})
   })
   await drag(s,header(s,'source'),22,15)
   await waitFor(()=>Boolean(release),'pinned proof held after external winner')
   assert(held);await drag(s,header(s,'source'),12,10)
   const winner=await readFile(s.disk,'utf8');release()
   await s.page.getByText(/待保存手势已暂停/).waitFor()
   assert.equal(actions(s,'journal-commit-with-marker').length,1)
   assert.equal(actions(s,'journal-proof-state').length,1)
   assert.equal(actions(s,'journal-confirm').length,1)
   assert.equal(await readFile(s.disk,'utf8'),winner)
   const physical=await journalDoc(s.drafts,actions(s,'journal-commit-with-marker')[0].sessionId)
   assert.equal(physical.halted,true);assert.deepEqual(physical.entries.map(e=>e.sequence),[2])
   assert.equal(physical.entries[0].attempted,false);assert.equal(physical.entries[0].revision,null)
   assert.deepEqual(s.errors,[])
  }finally{release?.();if(other)await other.stop();await s.stop()}
 }
 // Another server advances the same authoritative workspace before the head binds:
 // no rebase, no graph mutation, and the unconfirmed record remains inspectable.
 {
  const s=await start('external')
  let other
  try{
   const baseline=await seed(s)
   // Two actual loopback server processes and browser contexts share only the
   // test draft directory. Their ephemeral HTTP capabilities are different.
   other=await start('external')
   const token=await other.page.locator('meta[name="studio-session"]').getAttribute('content')
   assert.notEqual(token,await s.page.locator('meta[name="studio-session"]').getAttribute('content'))
   let held,release
   await s.page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(p?.action!=='journal-append-batch')return route.continue()
    const res=await route.fetch();assert.equal(res.status(),200);held=p
    const winner=await other.page.request.post(new URL('/api/authoring',other.origin).href,{headers:{Origin:new URL(other.origin).origin,'X-Studio-Session':token},
      data:{api:1,action:'edit',workspace:'maya-fbx',revision:baseline.revision,operations:[{kind:'rename',name:'外部权威'}]}})
    assert.equal(winner.status(),200)
    await new Promise(r=>release=r);await route.fulfill({response:res})
   })
   await drag(s,header(s,'source'),22,15)
   await waitFor(()=>Boolean(held),'append persisted and external winner')
   await waitFor(()=>typeof release==='function','winner accepted')
   const winner=await readFile(s.disk,'utf8');release()
   await s.page.getByText(/待保存手势已暂停/).waitFor()
   assert.equal(actions(s,'journal-commit-with-marker').length,0);assert.equal(actions(s,'gesture-commit').length,0)
   assert.equal(await readFile(s.disk,'utf8'),winner)
   assert.equal((await journalDoc(s.drafts,held.sessionId)).entries[0].revision,null)
  }finally{if(other)await other.stop();await s.stop()}
 }
 console.log('PASS: opt-in durable FIFO, exact ordered append/bind/commit/proof/confirm, ACK during active pointer, independent undo, lost packets, real process crashes/recovery read/export, no duplicate or rebase')
}finally{if(browser)await browser.close();await rm(temp,{recursive:true,force:true})}
