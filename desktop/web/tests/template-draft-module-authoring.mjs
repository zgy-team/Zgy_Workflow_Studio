// Actual Chromium user entry point for .120 independent local module saves.
// Real server, real disk manifests, native mouse/keyboard; intercept only
// delivery of actual committed receipts to prove unknown-state safeguards.
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,readdir,rm,access} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-promotion-qa-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),store=join(drafts,'module_drafts'),lib=join(modules,'module_library'),index=join(lib,'index.json')
const audit=join(tmp,'writes'),meta=join(tmp,'meta.json'),py=process.env.STUDIO_PYTHON||'python'
const dist=resolve(process.env.STUDIO_PROMOTION_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_PROMOTION_DPR||1)
assert.ok([1,2].includes(dpr))
const LOAD='template-draft-work-load',EDIT='template-draft-work-edit',LIST='template-draft-list',SNAP='template-draft-load',SAVE='template-draft-work-save-module',PROOF='template-draft-work-module-proof'
const requests=[],errors=[],forbidden=[]
let server,browser,page,url,actor,fixtures,protectedFiles
const sha=bytes=>createHash('sha256').update(bytes).digest('hex')
const canonical=v=>JSON.stringify(v instanceof Array?v.map(sortValue):sortValue(v))
function sortValue(v){return v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,sortValue(v[k])])):Array.isArray(v)?v.map(sortValue):v}
const source=w=>join(drafts,w,'workspace.json'),snap=e=>join(store,'snapshots',e.id,'draft.json'),state=e=>join(store,'workspaces',e.id,'state.json')
const manifest=(r,d)=>{const [id,v]=r.split('@');return join(lib,d,id,v,'manifest.json')}
const row=(id,field)=>page.locator('[data-testid=template-work-row][data-step-id="'+id+'"][data-field="'+field+'"]')
const input=(id,field)=>row(id,field).getByTestId('template-work-input')
const tid=id=>page.getByTestId(id),button=name=>page.getByRole('button',{name,exact:true}),settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const save=()=>tid('template-promotion-save'),proof=()=>tid('template-promotion-proof'),status=()=>tid('template-promotion-status'),unknown=()=>tid('template-promotion-unknown')
const installed=r=>page.locator('[data-library-source=installed][data-library-ref="'+r+'"]')
const draftRow=e=>page.locator('[data-testid=template-draft-entry][data-draft-id="'+e.id+'"]')
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const op=(stepId,field,value)=>({kind:'set-step-default',stepId,field,value})
const saveReq=(e,revision)=>({api:1,action:SAVE,id:e.id,snapshotSha256:e.snapshot_sha256,revision})
const proofReq=(e,overrides)=>({api:1,action:PROOF,id:e.id,snapshotSha256:e.snapshot_sha256,overrides})
const workReq=(e,revision,operation)=>({api:1,action:EDIT,id:e.id,snapshotSha256:e.snapshot_sha256,revision,operation})
const readCount=async()=>{try{return (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)}catch(e){if(e.code==='ENOENT')return [];throw e}}
const mark=async()=>({i:requests.length,writes:await readCount()}),actions=m=>requests.slice(m.i).map(x=>x.action)
async function files(dir){const out={};for(const item of await readdir(dir,{withFileTypes:true}).catch(e=>{if(e.code==='ENOENT')return [];throw e})){const p=join(dir,item.name);if(item.isDirectory())Object.assign(out,await files(p));else if(item.isFile())out[p]=(await readFile(p)).toString('base64')}return out}
async function protectedCheck(){for(const [p,b] of Object.entries(protectedFiles))assert.equal((await readFile(p)).toString('base64'),b,p);assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[])}
async function unchanged(m,want){await settle();assert.deepEqual(actions(m),want);assert.deepEqual(await readCount(),m.writes);await protectedCheck()}
const paneView=async()=>({nodes:await page.locator('article[data-node-id]').evaluateAll(a=>a.map(e=>e.dataset.nodeId).sort()),selected:await page.locator('article[data-node-id][aria-selected=true]').evaluateAll(a=>a.map(e=>e.dataset.nodeId).sort()),camera:await page.locator('.workspace').evaluate(e=>e.style.transform)})
function expected(e,rows,definition){
 const hash=sha(Buffer.from(canonical({domain:'template-work-module-v1',id:e.id,snapshotSha256:e.snapshot_sha256,overrides:rows}))),r='local.graph.'+hash+'@1.0.0'
 const value=structuredClone(definition);value.module_id=r.split('@')[0];value.version='1.0.0';const suffix=' · 副本 '+hash.slice(0,8)
 value.name=Array.from(value.name).slice(0,100-Array.from(suffix).length).join('')+suffix
 for(const row of rows)value.steps.find(s=>s.id===row.stepId).params[row.field]=row.value
 delete value.sha256
 return {ref:r,raw:value}
}
async function witness(body,e,rows,kind,revision){
 const keys=['api','id','snapshotSha256','ref','sha256','status','indexRevision','index_base64','closure',...(revision?['revision','added']:[])].sort()
 assert.deepEqual(Object.keys(body).sort(),keys);assert.equal(body.api,1);assert.equal(body.id,e.id);assert.equal(body.snapshotSha256,e.snapshot_sha256);assert.equal(body.status,kind)
 if(revision)assert.equal(body.revision,revision)
 const env=JSON.parse(await readFile(snap(e),'utf8')),want=expected(e,rows,env.definition)
 assert.equal(body.ref,want.ref)
 if(kind==='not-found'){assert.deepEqual(body.closure,[])}else{
  const rr=body.closure.find(r=>r.ref===want.ref);assert(rr);const actualRoot=JSON.parse(Buffer.from(rr.body_base64,'base64'))
  // Actual exact manifest data, not only a digest. Python may preserve .0
  // number spellings in its canonical hash; raw semantic comparison is strict
  // for all fields except the hash, independently checked against actual file.
  const expectedRaw={...want.raw,sha256:actualRoot.sha256};assert.deepEqual(actualRoot,expectedRaw);assert.equal(body.sha256,actualRoot.sha256)
  // Independent semantic digest on the actual raw JSON retains Python float
  // spellings instead of JS losing a possible .0. Never trust only ACK fields.
  const computed=spawnSync(py,['-B','-c','import hashlib,json,sys; d=json.loads(sys.stdin.buffer.read()); d.pop("sha256"); raw=json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8"); sys.stdout.buffer.write(hashlib.sha256(raw).hexdigest().encode("ascii"))'],{input:Buffer.from(rr.body_base64,'base64'),cwd:root});assert.equal(computed.status,0,computed.stderr?.toString('utf8'));assert.match(body.sha256,/^[a-f0-9]{64}$/);assert.deepEqual(computed.stdout,Buffer.from(body.sha256,'utf8'))
  const closure=[actualRoot,...env.dependencies].sort((a,b)=>{const l=a.module_id+'@'+a.version,r=b.module_id+'@'+b.version;return l<r?-1:l>r?1:0})
  assert.deepEqual(body.closure.map(r=>r.ref),closure.map(r=>r.module_id+'@'+r.version))
  for(let i=0;i<closure.length;i++){const row=body.closure[i],bytes=Buffer.from(row.body_base64,'base64');assert.equal(row.body_base64,bytes.toString('base64'));assert.deepEqual(JSON.parse(bytes),closure[i]);assert.equal(row.sha256,closure[i].sha256);const disk=await readFile(manifest(row.ref,row.dcc));assert.deepEqual(JSON.parse(disk.toString('utf8').replace(/^\uFEFF/,'')),closure[i]);const rawCanonical=spawnSync(py,['-B','-c','import json,sys; d=json.loads(sys.stdin.buffer.read()); sys.stdout.buffer.write(json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode())'],{input:disk,cwd:root});assert.equal(rawCanonical.status,0,rawCanonical.stderr?.toString());assert.deepEqual(bytes,rawCanonical.stdout)}
 }
 if(body.index_base64===null){assert.equal(body.indexRevision,'new');await assert.rejects(access(index),{code:'ENOENT'})}
 else{const data=Buffer.from(body.index_base64,'base64');assert.equal(data.toString('base64'),body.index_base64);assert.equal(body.indexRevision,'stored:'+sha(data));assert.deepEqual(data,await readFile(index));const parsed=JSON.parse(data);for(const row of body.closure)assert.deepEqual(parsed.entries.find(r=>r.ref===row.ref),{ref:row.ref,dcc:row.dcc,sha256:row.sha256});if(kind==='not-found')assert(!parsed.entries.some(r=>r.ref===body.ref))}
 return body
}
async function startServer(){
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.normcase(os.path.realpath(sys.argv[2]));library=os.path.normcase(os.path.realpath(sys.argv[3]))
def audit(event,args):
 if event=='os.rename' and isinstance(args[1],(str,bytes)):
  p=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
  if p.startswith(base+os.sep) and os.path.basename(p) in ('workspace.json','index.json','state.json','draft.json'):
   with open(sys.argv[4],'a',encoding='utf8',newline='\\r\\n') as f:f.write('draft:'+os.path.basename(p)+'\\n')
  if p.startswith(library+os.sep) and os.path.basename(p)=='index.json':
   with open(sys.argv[4],'a',encoding='utf8',newline='\\r\\n') as f:f.write('library:index.json\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3]);print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',x=>{const m=String(x).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
}
async function stopServer(){if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}server=null}
async function external(payload){const token=await page.locator('meta[name="studio-session"]').getAttribute('content'),origin=new URL(url).origin;const r=await page.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:payload});assert.equal(r.status(),200,await r.text());return r.json()}
async function fresh(){
 if(page)await page.close();page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(22000)
 page.on('request',r=>{const p=new URL(r.url()).pathname;if(p==='/api/authoring')requests.push(r.postDataJSON());if(p==='/api/execution')forbidden.push(p)})
 page.on('pageerror',e=>errors.push(String(e)));page.on('download',d=>forbidden.push(d.suggestedFilename()))
 await page.route('**/api/authoring',r=>actor?actor(r):r.continue())
 const m=await mark();await page.goto(url);await expect(button('刷新模块库')).toBeEnabled();await settle()
 assert.equal(await page.evaluate(()=>devicePixelRatio),dpr);assert.deepEqual(actions(m).filter(a=>[SAVE,PROOF,LOAD,EDIT,LIST,SNAP].includes(a)),[])
}
async function list(){const m=await mark(),wait=response(LIST);await tid('template-draft-list').focus();await tid('template-draft-list').press('Enter');assert.equal((await wait).status(),200);await expect(tid('template-draft-entry')).toHaveCount(4);await unchanged(m,[LIST])}
async function openDraft(f,e){
 const m=await mark(),wait=response(SNAP);await draftRow(e).getByTestId('template-draft-load').click();assert.equal((await wait).status(),200)
 await expect(tid('template-draft-viewer')).toHaveAttribute('data-draft-id',e.id)
 await expect(tid('template-work-open')).toBeVisible();await expect(save()).toHaveCount(0);await unchanged(m,[SNAP])
 const before=await mark(),w=response(LOAD);await tid('template-work-open').focus();await tid('template-work-open').press('Enter');const r=await w;assert.equal(r.status(),200)
 const body=await r.json();await expect(tid('template-work-revision')).toHaveText(body.revision);await unchanged(before,[LOAD]);return body
}
async function edit(f,e,prior,fps){const m=await mark(),wait=response(EDIT),i=input(f.camera,'fps');const operation=op(f.camera,'fps',fps);await i.fill(String(fps));await i.press('Enter');const r=await wait;assert.equal(r.status(),200);assert.deepEqual(r.request().postDataJSON(),workReq(e,prior.revision,operation));const value=await r.json();await expect(tid('template-work-revision')).toHaveText(value.revision);await settle();assert.deepEqual(actions(m),[EDIT]);assert.deepEqual(await readCount(),[...m.writes,'draft:state.json']);assert.deepEqual(Buffer.from(value.working_base64,'base64'),await readFile(state(e)));await protectedCheck();return value}
const overrides=v=>JSON.parse(Buffer.from(v.working_base64,'base64')).overrides
async function saveKnown(e,work,kind='saved'){
 const m=await mark(),before=await files(drafts),wait=response(SAVE);await expect(save()).toBeEnabled();await save().focus();await save().press('Enter');const r=await wait;assert.equal(r.status(),200,await r.text());assert.deepEqual(r.request().postDataJSON(),saveReq(e,work.revision));const value=await witness(await r.json(),e,overrides(work),kind,work.revision)
 await expect(status()).toContainText('已另存为本地私有模块');await expect(tid('template-promotion-ref')).toHaveText(value.ref);await expect(tid('template-promotion-sha')).toHaveText(value.sha256);await expect(save()).toBeDisabled();await expect(unknown()).toHaveCount(0);await settle();assert.deepEqual(actions(m),[SAVE]);assert.deepEqual(await files(drafts),before);assert.deepEqual(await readCount(),[...m.writes,...(kind==='saved'?['library:index.json']:[])]);await protectedCheck();return value
}
async function faultSave(e,work,mutator){
 const m=await mark(),before=await files(drafts);let actual,delivered,hit=0
 actor=async route=>{if(route.request().postDataJSON()?.action!==SAVE)return route.continue();hit++;assert.deepEqual(route.request().postDataJSON(),saveReq(e,work.revision));const real=await route.fetch();assert.equal(real.status(),200);actual=await real.json();await witness(actual,e,overrides(work),'saved',work.revision);if(!mutator)return route.abort('failed');delivered=mutator(structuredClone(actual));return route.fulfill({response:real,json:delivered})}
 try{
  const event=mutator?response(SAVE):page.waitForEvent('requestfailed',{predicate:r=>r.postDataJSON()?.action===SAVE});await expect(save()).toBeEnabled();await save().click();const r=await event;if(mutator)assert.deepEqual(await r.json(),delivered)
  await expect(unknown()).toBeVisible();await expect(proof()).toBeEnabled();await expect(save()).toBeDisabled();await expect(status()).toHaveCount(0)
  await settle();assert.equal(hit,1);assert.deepEqual(actions(m),[SAVE]);assert.deepEqual(await files(drafts),before);assert.deepEqual(await readCount(),[...m.writes,'library:index.json']);await protectedCheck();return actual
 }finally{actor=null}
}
async function checkProof(e,frozen,kind='available',mutator=null){
 const m=await mark(),before=await files(drafts);let actual,delivered,hit=0
 if(mutator)actor=async route=>{if(route.request().postDataJSON()?.action!==PROOF)return route.continue();hit++;const real=await route.fetch();assert.equal(real.status(),200);actual=await witness(await real.json(),e,overrides(frozen),kind);delivered=mutator(structuredClone(actual));return route.fulfill({response:real,json:delivered})}
 try{
  const wait=response(PROOF);await expect(proof()).toBeEnabled();await proof().focus();await proof().press('Enter');const r=await wait;assert.equal(r.status(),200);assert.deepEqual(r.request().postDataJSON(),proofReq(e,overrides(frozen)));const value=await r.json();if(mutator){assert.deepEqual(value,delivered);assert.equal(hit,1);await expect(unknown()).toBeVisible();await expect(tid('template-promotion-error')).toBeVisible()}else{await witness(value,e,overrides(frozen),kind);if(kind==='available'){await expect(unknown()).toHaveCount(0);await expect(status()).toBeVisible()}else{await expect(unknown()).toBeVisible();await expect(tid('template-promotion-error')).toBeVisible()}}
  await unchanged(m,[PROOF]);assert.deepEqual(await files(drafts),before);return value
 }finally{actor=null}
}
function corruptIndex(v,mutate){const doc=JSON.parse(Buffer.from(v.index_base64,'base64'));mutate(doc);const raw=Buffer.from(JSON.stringify(doc));v.index_base64=raw.toString('base64');v.indexRevision='stored:'+sha(raw);return v}
function corruptBody(v,rootOnly){const row=v.closure.find(r=>rootOnly?r.ref===v.ref:r.ref!==v.ref);assert(row);const doc=JSON.parse(Buffer.from(row.body_base64,'base64'));doc.description+=' forged';delete doc.sha256;doc.sha256=sha(Buffer.from(canonical(doc)));row.sha256=doc.sha256;row.body_base64=Buffer.from(canonical(doc)).toString('base64');if(rootOnly)v.sha256=row.sha256;return corruptIndex(v,x=>{x.entries.find(r=>r.ref===row.ref).sha256=row.sha256})}
async function heldSaveScope(f,e,work,foreign){
 const m=await mark();let release,arrive,fail,actual
 const gate=new Promise(r=>release=r),got=new Promise((yes,no)=>{arrive=yes;fail=no})
 actor=async route=>{if(route.request().postDataJSON()?.action!==SAVE)return route.continue();try{const r=await route.fetch();assert.equal(r.status(),200);actual=await witness(await r.json(),e,overrides(work),'saved',work.revision);arrive();await gate;return route.fulfill({response:r})}catch(error){fail(error);await route.abort().catch(()=>{})}}
 let timer
 try{
  const wait=response(SAVE);await save().click();await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('actual held save did not reach index')),20000))])
  // Viewer navigation is explicitly permitted; an old ACK may not relabel a
  // different draft or mutate its visible effective values or canvas state.
  await tid('template-draft-viewer-close').click();await expect(tid('template-draft-viewer')).toHaveCount(0)
  const loading=response(SNAP);await draftRow(foreign).getByTestId('template-draft-load').click();assert.equal((await loading).status(),200)
  await expect(tid('template-draft-viewer')).toHaveAttribute('data-draft-id',foreign.id)
  release();assert.equal((await wait).status(),200);await settle();await expect(tid('template-draft-viewer')).toHaveAttribute('data-draft-id',foreign.id);await expect(tid('template-work-panel')).toHaveCount(0);await expect(status()).toHaveCount(0);await expect(unknown()).toHaveCount(0)
  assert.deepEqual(actions(m),[SAVE,SNAP]);assert.deepEqual(await readCount(),[...m.writes,'library:index.json']);await protectedCheck();return actual
 }finally{clearTimeout(timer);release();actor=null}
}
try{
 const setup=spawnSync(py,['-B','tests/template_draft_work_fixture.py',drafts,meta,'--unicode-names'],{cwd:root,encoding:'utf8'});assert.equal(setup.status,0,setup.stderr)
 fixtures=JSON.parse(await readFile(meta,'utf8'));protectedFiles=await files(drafts);await writeFile(audit,'')
 // Real stored definitions and nested dependency names carry non-BMP text.
 // This fails if the actual fixture omits it or a text/argv codec replaces it.
 for(const f of Object.values(fixtures)){const raw=JSON.parse(await readFile(snap(f.entry),'utf8'));for(const manifest of [raw.definition,...raw.dependencies]){assert(manifest.name.includes('\u{20BB7}'));assert(manifest.name.includes('\u{1F680}'))}}
 await startServer();browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 await fresh();const canvas=await paneView(),f=fixtures.maya,e=f.entry
 await list();let work=await openDraft(f,e);assert.equal(work.revision,'new');await expect(save()).toBeDisabled()
 // Script-dispatched click is not an entry authorization, then trusted edit.
 const no=await mark();await save().dispatchEvent('click');await unchanged(no,[])
 work=await edit(f,e,work,24);await expect(save()).toBeEnabled();const untrusted=await mark();await save().dispatchEvent('click');await unchanged(untrusted,[]);const first=await saveKnown(e,work)
 // Undo/redo genuinely writes new work generations, yet identical confirmed
 // effective override content must remain already confirmed, no append.
 let mUndo=await mark(),pUndo=response(EDIT);await tid('template-work-undo').click();let undoRes=await pUndo;assert.equal(undoRes.status(),200);const undo=await undoRes.json();await expect(tid('template-work-revision')).toHaveText(undo.revision);await expect(save()).toBeDisabled();assert.deepEqual(overrides(undo),[]);await settle();assert.deepEqual(actions(mUndo),[EDIT]);assert.deepEqual(await readCount(),[...mUndo.writes,'draft:state.json'])
 mUndo=await mark();pUndo=response(EDIT);await tid('template-work-redo').click();undoRes=await pUndo;assert.equal(undoRes.status(),200);const redo=await undoRes.json();await expect(tid('template-work-revision')).toHaveText(redo.revision);assert.notEqual(redo.revision,work.revision);assert.deepEqual(overrides(redo),overrides(work));await expect(save()).toBeDisabled();await expect(tid('template-promotion-receipt')).toContainText('已另存并核对');await settle();assert.deepEqual(actions(mUndo),[EDIT]);assert.deepEqual(await readCount(),[...mUndo.writes,'draft:state.json']);work=redo
 // Multiple first-save actual commits, each new effective value, each malformed
 // receipt. Proof is explicit and does not submit save again.
 for(const [n,mutator] of [[30,v=>({...v,ref:'local.graph.'+'0'.repeat(64)+'@1.0.0'})],[31,v=>corruptBody(v,true)],[32,v=>corruptBody(v,false)],[33,v=>corruptIndex(v,i=>{i.entries=i.entries.filter(r=>r.ref!==v.ref)})],[34,v=>({...v,indexRevision:'stored:'+'a'.repeat(64)})]]){
  work=await edit(f,e,work,n);const real=await faultSave(e,work,mutator)
  const bad=await checkProof(e,work,'available',mutator);assert.notDeepEqual(bad,{...Object.fromEntries(Object.entries(real).filter(([k])=>!['revision','added'].includes(k))),status:'available'})
  if(n===30)await checkProof(e,work,'available',v=>({...v,status:'not-found',closure:[]}))
  const good=await checkProof(e,work);assert.equal(good.ref,real.ref)
 }
 // Lost ACK after actual commit. External working revision changes, but proof
 // may only use the old frozen exact rows. New revision cannot clear old token.
 work=await edit(f,e,work,35);const frozen=work,lost=await faultSave(e,work,null)
 const ext=await external(workReq(e,work.revision,op(f.camera,'fps',36)))
 assert.deepEqual(overrides(ext),[op(f.camera,'fps',36)])
 const reload=response(LOAD);await tid('template-work-refresh').click();assert.equal((await reload).status(),200);await expect(tid('template-work-revision')).toHaveText(ext.revision)
 await expect(unknown()).toBeVisible();const found=await checkProof(e,frozen);assert.equal(found.ref,lost.ref);await expect(tid('template-work-revision')).toHaveText(ext.revision)
 work=ext
 // Native request abort before server admission: explicit proof not-found is
 // not a confirmed save, never causes automatic retry/replay.
 const before=await mark();actor=async route=>route.request().postDataJSON()?.action===SAVE?route.abort('failed'):route.continue()
 const failure=page.waitForEvent('requestfailed',{predicate:r=>r.postDataJSON()?.action===SAVE});await save().click();await failure;actor=null;await expect(unknown()).toBeVisible();await unchanged(before,[SAVE]);await checkProof(e,work,'not-found')
 await expect(save()).toBeDisabled();await expect(unknown()).toBeVisible()
 // Independent draft remains usable. A held exact response from that draft
 // cannot overwrite a newer loaded draft, even if the real commit succeeded.
 await tid('template-draft-viewer-close').click();const p=f.peer;let peer=await openDraft(f,p);peer=await edit(f,p,peer,48)
 const late=await heldSaveScope(f,p,peer,fixtures.blender.entry)
 await tid('template-draft-close').click();await settle();assert.deepEqual(await paneView(),canvas)
 // Existing actual catalog and manual add-installed are the only path that
 // changes a graph; promotion itself did not create nodes.
 const blank=page.getByRole('button',{name:/空白工作流/});await blank.click();await expect(page.locator('.canvas-toolbar')).toContainText('空白工作流');await expect(button('刷新模块库')).toBeEnabled();await button('刷新模块库').click();await expect(installed(first.ref)).toBeVisible();await expect(installed(late.ref)).toBeVisible()
 const preAdd=await files(drafts),m=await mark(),added=response('edit');await installed(first.ref).locator('.module-add').click();const addResponse=await added;assert.equal(addResponse.status(),200);const addOperations=addResponse.request().postDataJSON().operations;assert.equal(addOperations.length,1);assert.equal(addOperations[0].kind,'add-installed');assert.equal(addOperations[0].ref,first.ref);assert.equal(addOperations[0].sha256,first.sha256);assert.deepEqual(actions(m).filter(a=>!['palette','catalog','inspect','choices'].includes(a)),['edit']);const graph=await addResponse.json();assert(graph.graph.nodes.some(n=>n.ref===first.ref));await expect(page.locator('article[data-node-id="'+addOperations[0].id+'"]')).toBeVisible();await settle();assert.deepEqual(await readCount(),[...m.writes,'draft:workspace.json']);for(const [p,b] of Object.entries(preAdd))assert.equal((await readFile(p)).toString('base64'),b)
 // DCC filtering: the same installed Maya ref must not appear in Blender.
 await page.locator('.topbar').getByRole('combobox').first().click();await page.getByRole('option',{name:'Blender',exact:true}).click();await expect(page.locator('.canvas-toolbar small').first()).toHaveText('BLENDER');await expect(button('刷新模块库')).toBeEnabled();await expect(installed(first.ref)).toHaveCount(0)
 await stopServer();await startServer();await fresh();await list();await openDraft(f,p);await expect(tid('template-work-revision')).toHaveText(peer.revision)
 // Actual persisted library survives process restart; no implicit promotion.
 assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[]);await protectedCheck()
 console.log('PASS actual .120 promotion/proof dpr='+dpr+'; trusted edits, 7 first-save commits + forged/held/lost ACKs, exact frozen proof, no replay, DCC-filtered manual add, restart.')
}finally{await browser?.close();await stopServer();await rm(tmp,{recursive:true,force:true})}
