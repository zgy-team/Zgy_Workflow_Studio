// Actual Chromium user work-state editing with real saved .118 snapshots.
// No graph writes, execution, module install, or unrelated file changes.
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,rm,access} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-work-qa-'))
const drafts=join(tmp,'drafts'),store=join(drafts,'module_drafts'),index=join(store,'index.json'),audit=join(tmp,'writes'),meta=join(tmp,'meta.json')
const dist=resolve(process.env.STUDIO_WORK_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_WORK_DPR||1)
assert.ok([1,2].includes(dpr))
const LOAD='template-draft-work-load',EDIT='template-draft-work-edit',LIST='template-draft-list',SNAP='template-draft-load'
const requests=[],errors=[],forbidden=[]
let server,browser,page,url,actor,fixtures,beforeFiles
const sha=bytes=>createHash('sha256').update(bytes).digest('hex')
const source=w=>join(drafts,w,'workspace.json'),snap=e=>join(store,'snapshots',e.id,'draft.json'),state=e=>join(store,'workspaces',e.id,'state.json')
const writeCount=async()=>(await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const actions=i=>requests.slice(i).map(p=>p.action),mark=async()=>({i:requests.length,writes:await writeCount()})
const tid=id=>page.getByTestId(id),button=name=>page.getByRole('button',{name,exact:true}),settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const panel=()=>tid('template-work-panel'),revision=()=>tid('template-work-revision'),unknown=()=>tid('template-work-unknown')
const row=(id,field)=>panel().locator('[data-testid=template-work-row][data-step-id="'+id+'"][data-field="'+field+'"]')
const input=(id,field)=>row(id,field).getByTestId('template-work-input')
const effective=(id,field)=>row(id,field).getByTestId('template-work-effective')
const draftRow=e=>page.locator('[data-testid=template-draft-entry][data-draft-id="'+e.id+'"]')
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const op=(stepId,field,value)=>({kind:'set-step-default',stepId,field,value})
const display=v=>typeof v==='boolean'?v?'开启':'关闭':String(v)
const view=async()=>({nodes:await page.locator('article[data-node-id]').evaluateAll(a=>a.map(e=>e.dataset.nodeId).sort()),selected:await page.locator('article[data-node-id][aria-selected=true]').evaluateAll(a=>a.map(e=>e.dataset.nodeId).sort()),camera:await page.locator('.workspace').evaluate(e=>e.style.transform)})
async function noSource(){
 for(const [path,bytes] of beforeFiles)assert.deepEqual(await readFile(path),bytes,path)
 assert.deepEqual((await writeCount()).filter(s=>s!=='state.json'),[])
 await assert.rejects(access(join(tmp,'modules')),{code:'ENOENT'})
 assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[])
}
async function unchanged(m,want=[]){await settle();assert.deepEqual(actions(m.i),want);assert.deepEqual(await writeCount(),m.writes);await noSource()}
function editRequest(entry,revision,operation){return {api:1,action:EDIT,id:entry.id,snapshotSha256:entry.snapshot_sha256,revision,operation}}
function readRequest(entry){return {api:1,action:LOAD,id:entry.id,snapshotSha256:entry.snapshot_sha256}}
async function witness(value,f,entry,status){
 const keys=['api','eligible','id','revision','snapshotSha256','working_base64',...(status?['status']:[])].sort()
 assert.deepEqual(Object.keys(value).sort(),keys);assert.equal(value.api,1);assert.equal(value.id,entry.id);assert.equal(value.snapshotSha256,entry.snapshot_sha256)
 assert.deepEqual(value.eligible,f.expected);if(status)assert.equal(value.status,status)
 if(value.revision==='new'){assert.equal(value.working_base64,null);await assert.rejects(access(state(entry)),{code:'ENOENT'});return {overrides:[],undo:[],redo:[]}}
 const raw=Buffer.from(value.working_base64,'base64');assert.equal(raw.toString('base64'),value.working_base64);assert.equal(value.revision,'stored:'+sha(raw));assert.deepEqual(raw,await readFile(state(entry)))
 const doc=JSON.parse(raw);assert.deepEqual(doc.base,{id:entry.id,snapshot_sha256:entry.snapshot_sha256});assert.equal(doc.schema,1);assert.match(doc.generation,/^[a-f0-9]{32}$/)
 return doc
}
async function external(payload){
 const token=await page.locator('meta[name="studio-session"]').getAttribute('content'),origin=new URL(url).origin
 const r=await page.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:payload})
 assert.equal(r.status(),200,await r.text());return r.json()
}
async function startServer(){
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.normcase(os.path.realpath(sys.argv[2]))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)):
        path=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
        if path.startswith(base+os.sep) and os.path.basename(path) in ("workspace.json","index.json","state.json","draft.json"):
            with open(sys.argv[4],"a",encoding="utf8",newline="\\r\\n") as f:f.write(os.path.basename(path)+"\\n")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,join(tmp,'modules'),audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',x=>{const m=String(x).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
}
async function stopServer(){if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}server=null}
async function fresh(){
 if(page)await page.close()
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(22000)
 page.on('request',r=>{const p=new URL(r.url()).pathname;if(p==='/api/authoring')requests.push(r.postDataJSON());if(p==='/api/execution')forbidden.push(p)})
 page.on('pageerror',e=>errors.push(String(e)));page.on('download',d=>forbidden.push(d.suggestedFilename()))
 await page.route('**/api/authoring',r=>actor?actor(r):r.continue())
 const start=requests.length
 await page.goto(url);await expect(button('刷新模块库')).toBeEnabled();await button('适应画布').click();await settle()
 assert.equal(await page.evaluate(()=>devicePixelRatio),dpr);assert.deepEqual(actions(start).filter(a=>[LOAD,EDIT,LIST,SNAP].includes(a)),[])
}
async function list(){
 const m=await mark(),wait=response(LIST);await tid('template-draft-list').focus();await tid('template-draft-list').press('Enter')
 const r=await wait;assert.equal(r.status(),200);await expect(tid('template-draft-entry')).toHaveCount(4)
 await unchanged(m,[LIST])
}
async function loadDraft(entry){
 const m=await mark(),wait=response(SNAP);const b=draftRow(entry).getByTestId('template-draft-load');await b.focus();await b.press('Enter')
 const r=await wait;assert.equal(r.status(),200);const body=await r.json()
 assert.deepEqual(Buffer.from(body.snapshot_base64,'base64'),await readFile(snap(entry)))
 await expect(tid('template-draft-viewer')).toHaveAttribute('data-draft-id',entry.id)
 await expect(panel()).toHaveCount(0);await expect(tid('template-work-open')).toBeVisible()
 await unchanged(m,[SNAP])
}
async function checkRows(f,doc,entry){
 await expect(panel()).toHaveAttribute('data-draft-id',entry.id)
 await expect(panel().getByTestId('template-work-row')).toHaveCount(f.expected.length)
 const ids=await panel().getByTestId('template-work-row').evaluateAll(els=>els.map(e=>[e.dataset.stepId,e.dataset.field]))
 assert.deepEqual(ids,f.expected.map(r=>[r.stepId,r.field]))
 for(const r of f.expected){
   await expect(row(r.stepId,r.field).getByTestId('template-work-base')).toHaveText(display(r.baseValue))
   const over=doc.overrides.find(o=>o.stepId===r.stepId&&o.field===r.field)
   await expect(effective(r.stepId,r.field)).toHaveText(display(over?over.value:r.baseValue))
 }
 // Only independently expected direct primitive fields are editable.
 for(const s of [f.bound,f.nested,f.output,f.source,f.obj])await expect(panel().locator('[data-step-id="'+s+'"]')).toHaveCount(0)
 await expect(row(f.camera,'mp4')).toHaveCount(0)
}
async function openWork(f,entry,refresh=false){
 const before=await mark(),wait=response(LOAD),control=tid(refresh?'template-work-refresh':'template-work-open')
 await expect(control).toBeEnabled({timeout:22000});await control.focus();await control.press('Enter');const r=await wait;assert.equal(r.status(),200,await r.text())
 assert.deepEqual(r.request().postDataJSON(),readRequest(entry))
 const value=await r.json(),doc=await witness(value,f,entry)
 await expect(revision()).toHaveText(value.revision,{timeout:22000});await checkRows(f,doc,entry)
 await unchanged(before,[LOAD]);return {value,doc}
}
async function edit(f,entry,prior,operation,trigger){
 const before=await mark(),wait=response(EDIT);await trigger()
 const r=await wait;assert.equal(r.status(),200,await r.text());assert.deepEqual(r.request().postDataJSON(),editRequest(entry,prior.value.revision,operation))
 const value=await r.json(),doc=await witness(value,f,entry,'saved')
 await expect(revision()).toHaveText(value.revision,{timeout:22000});await checkRows(f,doc,entry)
 await expect(tid('template-work-status')).toContainText('工作副本已保存')
 await settle();assert.deepEqual(actions(before.i),[EDIT]);assert.equal((await writeCount()).length,before.writes.length+1);await noSource()
 return {value,doc}
}
async function type(id,field,value){const i=input(id,field);await i.fill(String(value));await i.press('Enter')}
async function closeWork(){await tid('template-work-close').click();await expect(panel()).toHaveCount(0)}
async function failedBeforeWrite(f,entry,prior,operation){
 const before=await mark()
 actor=async route=>route.request().postDataJSON()?.action===EDIT?route.abort('failed'):route.continue()
 try{
  const failed=page.waitForEvent('requestfailed',{predicate:r=>r.url().endsWith('/api/authoring')&&r.postDataJSON()?.action===EDIT})
  await type(operation.stepId,operation.field,operation.value);const request=await failed
  assert.deepEqual(request.postDataJSON(),editRequest(entry,prior.value.revision,operation))
  await expect(unknown()).toBeVisible({timeout:22000});await expect(input(operation.stepId,operation.field)).toBeDisabled()
  await expect(row(operation.stepId,operation.field).getByTestId('template-work-proposal')).toContainText(String(operation.value))
  await unchanged(before,[EDIT]);assert.equal(sha(await readFile(state(entry))),prior.value.revision.slice(7))
 }finally{actor=null}
}
async function corruptSaved(f,entry,prior,operation){
 const before=await mark();let actual,delivered
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==EDIT)return route.continue()
  const r=await route.fetch();assert.equal(r.status(),200);actual=await r.json();delivered=structuredClone(actual)
  // Valid-looking new generation/hash but wrong complete override set.
  // A different allowed field cannot satisfy the captured operation.
  const doc=JSON.parse(Buffer.from(delivered.working_base64,'base64'))
  doc.overrides=[op(f.camera,'fps',24)]
  const bytes=Buffer.from(JSON.stringify(doc));delivered.working_base64=bytes.toString('base64');delivered.revision='stored:'+sha(bytes)
  return route.fulfill({response:r,json:delivered})
 }
 try{
  const wait=response(EDIT);await input(operation.stepId,operation.field).check();const r=await wait
  assert.equal(r.status(),200);assert.deepEqual(await r.json(),delivered)
  const doc=await witness(actual,f,entry,'saved');assert.deepEqual(doc.overrides,[operation])
  await expect(unknown()).toBeVisible({timeout:22000});await expect(input(operation.stepId,operation.field)).toBeDisabled()
  await expect(effective(operation.stepId,operation.field)).toHaveText('关闭')
  assert.deepEqual(actions(before.i),[EDIT]);assert.equal((await writeCount()).length,before.writes.length+1);await noSource()
  return actual
 }finally{actor=null}
}
async function invalidRead(entry){
 const before=await mark()
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==LOAD)return route.continue()
  const r=await route.fetch();assert.equal(r.status(),200);const value=await r.json()
  return route.fulfill({response:r,json:{...value,working_base64:'AA==',revision:'stored:'+'0'.repeat(64)}})
 }
 try{
  const wait=response(LOAD);await tid('template-work-refresh').click();assert.equal((await wait).status(),200)
  await expect(tid('template-work-error')).toBeVisible();await expect(unknown()).toBeVisible();await unchanged(before,[LOAD])
 }finally{actor=null}
}
const loadShape=value=>Object.fromEntries(Object.entries(value).filter(([key])=>key!=='status'))
function rehashWork(value,doc){
 const bytes=Buffer.from(JSON.stringify(doc))
 return {...value,working_base64:bytes.toString('base64'),revision:'stored:'+sha(bytes)}
}
async function committedLost(f,entry,prior,operation){
 const before=await mark();let real,doc,actualRequest
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==EDIT)return route.continue()
  actualRequest=route.request().postDataJSON()
  const r=await route.fetch();assert.equal(r.status(),200);real=await r.json();doc=await witness(real,f,entry,'saved')
  // Actual server CAS already completed; drop the real ACK instead of
  // fabricating a write result. The browser sees only a transport failure.
  return route.abort('failed')
 }
 try{
  const failed=page.waitForEvent('requestfailed',{predicate:r=>r.url().endsWith('/api/authoring')&&r.postDataJSON()?.action===EDIT})
  await type(operation.stepId,operation.field,operation.value);await failed
  assert.deepEqual(actualRequest,editRequest(entry,prior.value.revision,operation))
  await expect(unknown()).toBeVisible({timeout:22000})
  await expect(row(operation.stepId,operation.field).getByTestId('template-work-proposal')).toContainText(String(operation.value))
  assert.deepEqual(actions(before.i),[EDIT]);assert.equal((await writeCount()).length,before.writes.length+1);await noSource()
  return {value:real,doc}
 }finally{actor=null}
}
async function staleWorkRead(f,entry,current,forged,label){
 const before=await mark(),actualDisk=await readFile(state(entry));let real,hit=0
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==LOAD)return route.continue()
  hit++;const r=await route.fetch();assert.equal(r.status(),200);real=await r.json()
  await witness(real,f,entry);assert.notDeepEqual(forged,real)
  return route.fulfill({response:r,json:forged})
 }
 try{
  const responsePromise=response(LOAD);await tid('template-work-refresh').click()
  const r=await responsePromise;assert.equal(r.status(),200);assert.deepEqual(await r.json(),forged)
  await expect(tid('template-work-error')).toBeVisible({timeout:22000})
  await expect(unknown()).toBeVisible();await expect(tid('template-work-refresh')).toBeEnabled()
  // Rejected bytes cannot roll the displayed authority back to A/new or
  // invent a changed revision. The prior verified B is the only allowed
  // displayed state while the view reports unknown.
  await expect(revision()).toHaveText(current.value.revision)
  await checkRows(f,current.doc,entry)
  for(const r of f.expected)await expect(input(r.stepId,r.field)).toBeDisabled()
  await expect(tid('template-work-undo')).toBeDisabled();await expect(tid('template-work-redo')).toBeDisabled()
  assert.equal(hit,1,label);assert.deepEqual(await readFile(state(entry)),actualDisk)
  await unchanged(before,[LOAD])
 }finally{actor=null}
}
async function forgedOldGenerationAck(f,entry,prior,operation,knownGeneration){
 const before=await mark();let real,doc,forged
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==EDIT)return route.continue()
  const r=await route.fetch();assert.equal(r.status(),200);real=await r.json();doc=await witness(real,f,entry,'saved')
  const oldGen={...doc,generation:knownGeneration};assert.notEqual(oldGen.generation,doc.generation)
  forged=rehashWork(real,oldGen)
  return route.fulfill({response:r,json:forged})
 }
 try{
  const waiting=response(EDIT);await type(operation.stepId,operation.field,operation.value)
  const r=await waiting;assert.equal(r.status(),200);assert.deepEqual(await r.json(),forged)
  assert.deepEqual(r.request().postDataJSON(),editRequest(entry,prior.value.revision,operation))
  await expect(unknown()).toBeVisible({timeout:22000});await expect(input(operation.stepId,operation.field)).toBeDisabled()
  assert.deepEqual(actions(before.i),[EDIT]);assert.equal((await writeCount()).length,before.writes.length+1);await noSource()
  return {value:real,doc}
 }finally{actor=null}
}
async function antiAba(f,entry,initial){
 const zip=f.expected.find(r=>r.field==='zip'&&r.baseValue===false).stepId
 const savedA=await edit(f,entry,initial,op(zip,'zip',true),()=>input(zip,'zip').check())
 const A=await openWork(f,entry,true);assert.equal(A.value.revision,savedA.value.revision);assert.deepEqual(A.doc,savedA.doc)
 const savedB=await edit(f,entry,A,op(f.camera,'width',1920),()=>type(f.camera,'width',1920))
 const B=await openWork(f,entry,true);assert.equal(B.value.revision,savedB.value.revision);assert.deepEqual(B.doc,savedB.doc)
 const C=await committedLost(f,entry,B,op(f.camera,'fps',24))
 assert.notEqual(A.doc.generation,B.doc.generation);assert.notEqual(B.doc.generation,C.doc.generation)
 // All false proofs are syntactically valid. A is the actual earlier
 // accepted raw state, new is the actual previously seen virtual state,
 // and the rehashed B-shaped document reuses A's actual generation.
 await staleWorkRead(f,entry,B,loadShape(A.value),'old exact A')
 await staleWorkRead(f,entry,B,loadShape(initial.value),'previous virtual new')
 const reused={...B.doc,generation:A.doc.generation}
 const sameGenDifferentHash=rehashWork(loadShape(B.value),reused)
 assert.notEqual(sameGenDifferentHash.revision,A.value.revision)
 await staleWorkRead(f,entry,B,sameGenDifferentHash,'same generation, alternate valid bytes')
 let verified=await openWork(f,entry,true);assert.equal(verified.value.revision,C.value.revision);assert.deepEqual(verified.doc,C.doc)
 await expect(unknown()).toHaveCount(0);await expect(tid('template-work-status')).toContainText('与上次提案一致')
 // A later actual external generation must clear the prior matched hint.
 const actualD=await external(editRequest(entry,verified.value.revision,op(f.camera,'fps',30)));await witness(actualD,f,entry,'saved')
 verified=await openWork(f,entry,true);assert.equal(verified.value.revision,actualD.revision)
 await expect(tid('template-work-status')).toHaveText('已读取本机工作副本。')
 // True undo can have identical effective override contents to earlier C,
 // but is legitimate because it has a new generation and new raw revision.
 const undone=await edit(f,entry,verified,{kind:'undo'},()=>tid('template-work-undo').press('Enter'))
 assert.deepEqual(undone.doc.overrides,C.doc.overrides)
 assert.notEqual(undone.doc.generation,C.doc.generation);assert.notEqual(undone.value.revision,C.value.revision)
 const actualE=await forgedOldGenerationAck(f,entry,undone,op(f.camera,'width',1280),B.doc.generation)
 const matched=await openWork(f,entry,true);assert.equal(matched.value.revision,actualE.value.revision);assert.deepEqual(matched.doc,actualE.doc)
 await expect(unknown()).toHaveCount(0);await expect(tid('template-work-status')).toContainText('与上次提案一致')
}
async function held(kind,entry,trigger,whileHeld,after){
 const m=await mark();let release,arrive,fail,actual
 const gate=new Promise(r=>release=r),got=new Promise((yes,no)=>{arrive=yes;fail=no})
 actor=async route=>{
  const sent=route.request().postDataJSON()
  if(sent?.action!==kind||sent.id!==entry.id)return route.continue()
  try{const r=await route.fetch();assert.equal(r.status(),200);actual=await r.json();arrive();await gate;await route.fulfill({response:r})}
  catch(e){fail(e);await route.abort().catch(()=>{})}
 }
 let timer
 try{
  const wait=response(kind);await trigger();await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('held work did not arrive')),15000))])
  await whileHeld();release();assert.equal((await wait).status(),200);await after(actual,m)
 }finally{clearTimeout(timer);release();actor=null}
}
try{
 const result=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/template_draft_work_fixture.py',drafts,meta],{cwd:root,encoding:'utf8'})
 assert.equal(result.status,0,result.stderr);fixtures=JSON.parse(await readFile(meta));await writeFile(audit,'')
 const paths=[index,...Object.values(fixtures).flatMap(f=>[source(f.workspace),snap(f.entry),snap(f.peer)])]
 beforeFiles=await Promise.all(paths.map(async p=>[p,await readFile(p)]))
 await startServer();browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 await fresh();const canvas=await view(),a=fixtures.maya,b=fixtures.blender,za=a.expected.find(r=>r.field==='zip'&&r.baseValue===false).stepId,zb=b.expected.find(r=>r.field==='zip'&&r.baseValue===false).stepId
 await list();await loadDraft(a.entry)
 // Untrusted programmatic open is not user authorization.
 let m=await mark();await tid('template-work-open').evaluate(el=>el.click());await unchanged(m);await expect(panel()).toHaveCount(0)
 let current=await openWork(a,a.entry);assert.equal(current.value.revision,'new')
 await expect(tid('template-work-undo')).toBeDisabled();await expect(tid('template-work-redo')).toBeDisabled()
 current=await edit(a,a.entry,current,op(za,'zip',true),()=>input(za,'zip').check())
 const firstRevision=current.value.revision
 // Real invalid odd MP4 size and noninteger text stays local, no write.
 m=await mark();await type(a.camera,'width',65);await expect(tid('template-work-error')).toContainText('整数')
 await expect(input(a.camera,'width')).toHaveValue('65');await expect(effective(a.camera,'width')).toHaveText('1280');await unchanged(m)
 await type(a.camera,'width','64.5');await expect(input(a.camera,'width')).toHaveValue('64.5');await unchanged(m)
 await row(a.camera,'width').getByTestId('template-work-discard').click();await expect(input(a.camera,'width')).toHaveValue('1280');await unchanged(m)
 current=await edit(a,a.entry,current,op(a.camera,'width',1920),()=>type(a.camera,'width',1920))
 m=await mark();await type(a.camera,'width',1920);await unchanged(m)
 current=await edit(a,a.entry,current,{kind:'undo'},()=>tid('template-work-undo').press('Enter'))
 assert.notEqual(current.value.revision,firstRevision);await expect(effective(a.camera,'width')).toHaveText('1280')
 current=await edit(a,a.entry,current,{kind:'redo'},()=>tid('template-work-redo').press('Enter'))
 await expect(effective(a.camera,'width')).toHaveText('1920')
 // Same-before unknown readback cannot prove the lost request did nothing.
 await failedBeforeWrite(a,a.entry,current,op(a.camera,'width',1284))
 let reread=await openWork(a,a.entry,true);assert.equal(reread.value.revision,current.value.revision);await expect(unknown()).toBeVisible()
 await expect(tid('template-work-status')).toContainText('仍未确认编辑结果');await expect(input(a.camera,'width')).toHaveValue('1284')
 // A separate draft can mutate but cannot clear the first draft's unknown.
 await loadDraft(b.peer);let other=await openWork(b,b.peer);assert.equal(other.value.revision,'new')
 const committed=await corruptSaved(b,b.peer,other,op(zb,'zip',true))
 await invalidRead(b.peer)
 other=await openWork(b,b.peer,true);assert.equal(other.value.revision,committed.revision)
 await expect(unknown()).toHaveCount(0);await expect(tid('template-work-status')).toContainText('与上次提案一致')
 await expect(draftRow(a.entry).getByTestId('template-work-row-unknown')).toBeVisible()
 // The actual writer advances A but with an unrelated field: readback
 // retains A's stale proposal, never auto-replays it.
 const ext=await external(editRequest(a.entry,current.value.revision,op(a.camera,'fps',24)));await witness(ext,a,a.entry,'saved')
 await loadDraft(a.entry);reread=await openWork(a,a.entry)
 assert.equal(reread.value.revision,ext.revision);await expect(unknown()).toHaveCount(0)
 await expect(tid('template-work-status')).toContainText('与上次提案不同')
 await expect(row(a.camera,'width').getByTestId('template-work-proposal')).toContainText('来自旧版本')
 await expect(input(a.camera,'width')).toHaveValue('1284')
 // Clicking explicitly adopts on current revision; this is the only replay.
 current=await edit(a,a.entry,reread,op(a.camera,'width',1284),()=>row(a.camera,'width').getByTestId('template-work-adopt').click())
 // Distinct actual stale-CAS: remote changes after last read, user's new
 // typed value is retained after real 409.
 const next=await external(editRequest(a.entry,current.value.revision,op(a.camera,'fps',30)));await witness(next,a,a.entry,'saved')
 m=await mark();let waiting=response(EDIT);await type(a.camera,'height',1080);const conflict=await waiting;assert.equal(conflict.status(),409)
 await expect(unknown()).toBeVisible();await expect(input(a.camera,'height')).toHaveValue('1080');await unchanged(m,[EDIT])
 reread=await openWork(a,a.entry,true);assert.equal(reread.value.revision,next.revision)
 await expect(row(a.camera,'height').getByTestId('template-work-proposal')).toContainText('来自旧版本')
 current=await edit(a,a.entry,reread,op(a.camera,'height',1080),()=>row(a.camera,'height').getByTestId('template-work-adopt').click())
 // Late actual read is retired when the user chooses another snapshot.
 await closeWork()
 await held(LOAD,a.entry,()=>tid('template-work-open').click(),()=>loadDraft(b.entry),async(actual,before)=>{
   await witness(actual,a,a.entry);await expect(tid('template-draft-viewer')).toHaveAttribute('data-draft-id',b.entry.id)
   await expect(panel()).toHaveCount(0);await unchanged(before,[LOAD,SNAP])
 })
 // Blender MP4=false allows odd dimensions legitimately.
 other=await openWork(b,b.entry);other=await edit(b,b.entry,other,op(b.camera,'width',65),()=>type(b.camera,'width',65))
 // Late already admitted write can commit, but must not overwrite the new viewer.
 await held(EDIT,b.entry,()=>input(zb,'zip').check(),()=>loadDraft(a.peer),async(actual,before)=>{
   await witness(actual,b,b.entry,'saved');await expect(tid('template-draft-viewer')).toHaveAttribute('data-draft-id',a.peer.id)
   await expect(panel()).toHaveCount(0);await expect(tid('template-work-open')).toBeEnabled({timeout:22000})
   assert.deepEqual(actions(before.i),[EDIT,SNAP]);assert.equal((await writeCount()).length,before.writes.length+1);await noSource()
 })
 const isolated=await openWork(a,a.peer);assert.equal(isolated.value.revision,'new')
 await antiAba(a,a.peer,isolated)
 await tid('template-draft-close').click();await expect(panel()).toHaveCount(0);assert.deepEqual(await view(),canvas);await noSource()
 // Restart the actual service; the immutable snapshot and work state survive.
 await page.close();page=null;await stopServer();await startServer();await fresh();await list();await loadDraft(a.entry)
 const recovered=await openWork(a,a.entry);assert.deepEqual(recovered.doc,current.doc);await noSource()
 console.log('PASS actual .119 work state Chromium DPR'+dpr+': whitelist, valid/invalid proposals, actual CAS/undo/redo/ABA, same-before unknown, per-draft conflict/readback, late scope, restart, no source/index/install/exec.')
}finally{await browser?.close();await stopServer();await rm(tmp,{recursive:true,force:true})}
