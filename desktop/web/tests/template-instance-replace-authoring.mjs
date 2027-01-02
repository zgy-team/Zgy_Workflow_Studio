// Independent genuine Chromium user-entry replacement QA. All graph,
// closure, draft and module files synthetic, real Python server on loopback.
// Only delivery of already completed receipts is fault-injected.
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,readdir,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve,relative} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-template-replace-'))
const drafts=join(tmp,'drafts'),lib=join(tmp,'modules'),audit=join(tmp,'writes'),meta=join(tmp,'meta.json'),py=process.env.STUDIO_PYTHON||'python'
const dist=resolve(process.env.STUDIO_REPLACE_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_REPLACE_DPR||1)
assert.ok([1,2].includes(dpr))
const PREVIEW='template-draft-work-replace-preview',REPLACE='template-draft-work-replace-instance',REPLACE_PROOF='template-draft-work-replace-proof',SAVE='template-draft-work-save-module',PROOF='template-draft-work-module-proof',LIST='template-draft-list',SNAP='template-draft-load',WORK='template-draft-work-load'
const requests=[],errors=[],forbidden=[]
let server,browser,page,url,actor,fixtures
const sha=b=>createHash('sha256').update(b).digest('hex'),ref=m=>m.module_id+'@'+m.version
const workspace=f=>join(drafts,f.workspace,'workspace.json')
const raw=async f=>JSON.parse(await readFile(workspace(f),'utf8'))
const tid=id=>page.getByTestId(id),button=name=>page.getByRole('button',{name,exact:true}),header=id=>page.locator('article[data-node-id="'+id+'"] header')
const replacement=()=>tid('template-replace-instance'),receipt=()=>tid('template-replace-receipt'),unknown=()=>tid('template-replace-unknown'),replaceError=()=>tid('template-replace-error')
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(button('刷新模块库')).toBeEnabled({timeout:25000})
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
const requestFailed=a=>page.waitForEvent('requestfailed',{predicate:r=>r.url().endsWith('/api/authoring')&&r.postDataJSON()?.action===a})
const row=e=>page.locator('[data-testid=template-draft-entry][data-draft-id="'+e.id+'"]')
const writes=async()=> (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
async function files(dir){
 const out={};for(const item of await readdir(dir,{withFileTypes:true})){const p=join(dir,item.name);if(item.isDirectory())Object.assign(out,await files(p));else if(item.isFile())out[relative(tmp,p).replaceAll('\\','/')]=(await readFile(p)).toString('base64')}
 return out
}
const tree=async()=>({...await files(drafts),...await files(lib)})
const mark=async()=>({i:requests.length,writes:await writes(),tree:await tree()})
const actions=m=>requests.slice(m.i).map(x=>x.action)
const relevant=m=>actions(m).filter(a=>[PREVIEW,REPLACE,REPLACE_PROOF,'load','undo','redo',SAVE,PROOF,'edit','layout','gesture-commit','template-draft-work-edit'].includes(a))
async function unchanged(m,want){await settle();assert.deepEqual(relevant(m),want);assert.deepEqual(await writes(),m.writes);assert.deepEqual(await tree(),m.tree)}
async function onlyGraph(m,f,want){
 await settle();assert.deepEqual(relevant(m),want)
 const now=await tree(),changed=[...new Set([...Object.keys(now),...Object.keys(m.tree)])].filter(k=>now[k]!==m.tree[k])
 assert.deepEqual(changed,['drafts/'+f.workspace+'/workspace.json'])
 assert.deepEqual(await writes(),[...m.writes,'drafts/'+f.workspace+'/workspace.json'])
}
const expectedRequest=(f,basis,a)=>({api:1,action:a,workspace:f.workspace,revision:basis.revision,id:f.entry.id,snapshotSha256:f.entry.snapshot_sha256,workRevision:f.b.work.revision,overrides:f.b.rows,nodeId:f.owner,ref:f.b.save.ref,sha256:f.b.save.sha256,...(a===PREVIEW?{}:{transitionSha256:f.transition})})
function target(f,basis){
 const graph=structuredClone(basis.graph),n=graph.nodes.find(n=>n.id===f.owner);assert.equal(n.ref,ref(f.manifest));n.ref=f.b.save.ref
 for(const row of [...f.b.proof.closure].sort((a,b)=>a.ref<b.ref?-1:a.ref>b.ref?1:0)){
  const m=JSON.parse(Buffer.from(row.body_base64,'base64')),old=graph.composites.find(x=>ref(x)===row.ref)
  if(old)assert.deepEqual(old,m);else graph.composites.push(m)
 }
 return graph
}
async function witness(value,f,basis,a){
 const r=expectedRequest(f,basis,a)
 assert.deepEqual(Object.keys(value).sort(),['api','host','revision','graph','layout','canUndo','canRedo','modules','moduleLibraryConfigured','embedded','workspace','baseRevision','replacement','transitionSha256',...(a===REPLACE_PROOF?['undo','workspaceSha256']:[])].sort())
 assert.equal(value.api,1);assert.equal(value.host,f.host);assert.equal(value.workspace,f.workspace);assert.equal(value.baseRevision,basis.revision)
 assert.deepEqual(value.replacement,{id:r.id,snapshotSha256:r.snapshotSha256,workRevision:r.workRevision,nodeId:r.nodeId,sourceRef:ref(f.manifest),sourceSha256:f.manifest.sha256,ref:r.ref,sha256:r.sha256,overrides:r.overrides})
 assert.deepEqual(value.graph,target(f,basis));assert.deepEqual(value.layout,basis.layout);assert.equal(value.canUndo,true);assert.equal(value.canRedo,false)
 assert.match(value.transitionSha256,/^[a-f0-9]{64}$/)
 if(a===PREVIEW){assert.equal(value.revision,basis.revision);f.transition=value.transitionSha256}
 else{assert.equal(value.transitionSha256,f.transition);assert.equal(value.revision,'stored:'+sha(await readFile(workspace(f))));assert.deepEqual((await raw(f)).graph,value.graph)}
 if(a===REPLACE_PROOF){assert.equal(value.workspaceSha256,sha(await readFile(workspace(f))));assert.deepEqual(value.undo,{graph:basis.graph,layout:basis.layout})}
 return value
}
async function connection(){
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.normcase(os.path.realpath(sys.argv[2]));library=os.path.normcase(os.path.realpath(sys.argv[3]))
def audit(event,args):
 if event=="os.rename" and isinstance(args[1],(str,bytes)):
  p=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
  for prefix,name in ((base,'drafts'),(library,'modules')):
   if p.startswith(prefix+os.sep) and os.path.basename(p) in ('workspace.json','index.json','state.json','draft.json','manifest.json'):
    with open(sys.argv[4],'a',encoding='utf8') as f:f.write(name+'/'+os.path.relpath(p,prefix).replace(os.sep,'/')+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3]);print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`,dist,drafts,lib,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',no)})
}
async function external(f,payload={api:1,action:'load',workspace:f.workspace}){
 const token=await page.locator('meta[name=studio-session]').getAttribute('content'),origin=new URL(url).origin
 const r=await page.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:payload})
 assert.equal(r.status(),200,await r.text());return r.json()
}
async function fresh(f){
 if(page)await page.close();page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(25000)
 page.on('request',r=>{const p=new URL(r.url()).pathname;if(p==='/api/authoring')requests.push(r.postDataJSON());if(p==='/api/execution')forbidden.push(p)})
 page.on('pageerror',e=>errors.push(String(e)));page.on('download',d=>forbidden.push(d.suggestedFilename()))
 await page.route('**/api/authoring',r=>actor?actor(r):r.continue())
 await page.goto(url);await ready();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 if(f.host==='blender')await switchHost(f)
 await button('适应画布').click();await settle();await expect(header(f.owner)).toBeVisible();await assertEdges(f,true)
}
async function switchHost(f){
 await page.getByRole('combobox',{name:'制作软件'}).click();await page.getByRole('option',{name:f.host==='maya'?'Maya':'Blender',exact:true}).click()
 await expect(page.locator('.canvas-toolbar small').first()).toHaveText(f.host.toUpperCase());await ready();await expect(header(f.owner)).toBeVisible()
}
const edgeKey=e=>JSON.stringify([e.source,e.output,e.target,e.input])
async function renderedEdges(){
 const rows=await page.evaluate(()=>{
  const w=document.querySelector('.workspace'),ports=new Map()
  for(const n of w.querySelectorAll('article[data-node-id]'))for(const p of n.querySelectorAll('[data-port-id]')){
   const button=p.querySelector('button');if(!button)continue
   const r=button.getBoundingClientRect();ports.set(JSON.stringify([n.dataset.nodeId,p.dataset.portDirection,p.dataset.portId]),[r.x+r.width/2,r.y+r.height/2])
  }
  return [...w.querySelectorAll('svg.wires .zgy-gedge')].map(e=>{
   const tuple=[e.dataset.edgeSource,e.dataset.edgeOutput,e.dataset.edgeTarget,e.dataset.edgeInput],hit=e.querySelector('.zgy-gedge__hit'),line=e.querySelector('.zgy-gedge__line')
   if(!tuple.every(x=>typeof x==='string'&&x)||!hit||!line)throw Error('rendered edge lacks exact semantic identity or visible/hit SVG paths')
   const len=hit.getTotalLength(),m=hit.getScreenCTM(),a=ports.get(JSON.stringify([tuple[0],'output',tuple[1]])),b=ports.get(JSON.stringify([tuple[2],'input',tuple[3]]))
   if(!m||!a||!b)throw Error('rendered edge has no socket or screen geometry')
   const p=hit.getPointAtLength(0).matrixTransform(m),q=hit.getPointAtLength(len).matrixTransform(m)
   const error=Math.max(Math.hypot(p.x-a[0],p.y-a[1]),Math.hypot(q.x-b[0],q.y-b[1]))
   return{key:JSON.stringify(tuple),d:hit.getAttribute('d'),lineD:line.getAttribute('d'),len,error,marker:e.getAttribute('data-insert-edge')}
  }).sort((a,b)=>a.key<b.key?-1:a.key>b.key?1:0)
 })
 assert.equal(new Set(rows.map(x=>x.key)).size,rows.length,'duplicate actual rendered logical edge')
 for(const r of rows){assert.ok(r.d&&r.d===r.lineD&&Number.isFinite(r.len)&&r.len>0&&Number.isFinite(r.error)&&r.error<2,'invalid actual SVG path/socket projection: '+JSON.stringify(r))}
 return rows
}
async function assertEdges(f,enabled){
 const rows=await renderedEdges(),graph=(await raw(f)).graph
 assert.deepEqual(rows.map(x=>x.key),graph.edges.map(edgeKey).sort(),'every actual rendered semantic edge must match authoritative graph')
 if(enabled===true){assert.equal(new Set(rows.map(x=>x.marker)).size,rows.length);assert.ok(rows.every(x=>typeof x.marker==='string'&&x.marker.startsWith('edge-')),'confirmed canvas restores interactive edge markers')}
 if(enabled===false)assert.ok(rows.every(x=>x.marker===null),'unknown canvas must render its wires without interactive insertion markers')
 return rows.map(({key,d,lineD})=>({key,d,lineD}))
}
async function view(){
 const actual=await page.evaluate(()=>({nodes:[...document.querySelectorAll('article[data-node-id]')].map(e=>e.dataset.nodeId).sort(),
  selected:[...document.querySelectorAll('article[data-node-id][aria-selected=true]')].map(e=>e.dataset.nodeId).sort(),
  camera:document.querySelector('.workspace').style.transform,
  notes:[...document.querySelectorAll('.workspace .canvas-note')].map(e=>e.textContent),groups:[...document.querySelectorAll('.workspace .visual-group')].map(e=>e.textContent)}))
 return {...actual,edges:(await renderedEdges()).map(x=>x.key)}
}
async function select(id){await header(id).click();await settle();assert.deepEqual((await view()).selected,[id])}
async function open(f,id=f.owner,{eligible=true}={}){
 if(id)await select(id)
 const start=await mark()
 const list=response(LIST);await tid('template-draft-list').click();assert.equal((await list).status(),200)
 const snap=response(SNAP);await row(f.entry).getByTestId('template-draft-load').click();assert.equal((await snap).status(),200)
 const load=response(WORK);await tid('template-work-open').focus();await tid('template-work-open').press('Enter');const r=await load;assert.equal(r.status(),200);const work=await r.json()
 assert.equal(work.revision,f.b.work.revision);assert.deepEqual(JSON.parse(Buffer.from(work.working_base64,'base64')).overrides,f.b.rows)
 const saved=response(SAVE);await expect(tid('template-promotion-save')).toBeEnabled();await tid('template-promotion-save').click();const sr=await saved;assert.equal(sr.status(),200);const value=await sr.json()
 assert.equal(value.status,'already-saved');assert.equal(value.ref,f.b.save.ref);assert.equal(value.sha256,f.b.save.sha256)
 await expect(tid('template-promotion-receipt')).toContainText('已另存并核对');await settle();await unchanged(start,[SAVE])
 if(eligible)await expect(replacement()).toBeEnabled()
 else if(await replacement().count())await expect(replacement()).toBeDisabled()
}
async function sameOverridesNewGeneration(f){
 // User undoes/redoes the work copy; final override content equals the
 // prior verified promotion but work revision/generation is new. No
 // replacement admission until explicitly refreshed exact local proof.
 const start=await mark(),prior=f.b.work.revision
 let r=response('template-draft-work-edit');await tid('template-work-undo').click()
 const undone=await r;assert.equal(undone.status(),200);const u=await undone.json();await expect(tid('template-work-revision')).toHaveText(u.revision)
 r=response('template-draft-work-edit');await tid('template-work-redo').click()
 const redone=await r;assert.equal(redone.status(),200);const v=await redone.json();assert.notEqual(v.revision,prior)
 assert.deepEqual(JSON.parse(Buffer.from(v.working_base64,'base64')).overrides,f.b.rows);await expect(tid('template-work-revision')).toHaveText(v.revision)
 await settle();assert.deepEqual(relevant(start),['template-draft-work-edit','template-draft-work-edit'])
 const changed='drafts/module_drafts/workspaces/'+f.entry.id+'/state.json',now=await tree()
 assert.deepEqual([...new Set([...Object.keys(now),...Object.keys(start.tree)])].filter(k=>now[k]!==start.tree[k]),[changed])
 assert.deepEqual(await writes(),[...start.writes,changed,changed])
 if(await replacement().count())await expect(replacement()).toBeDisabled()
 const verify=await mark(),proof=response(PROOF);await expect(tid('template-replace-reverify')).toBeEnabled();await tid('template-replace-reverify').click()
 const pr=await proof;assert.equal(pr.status(),200);assert.deepEqual(pr.request().postDataJSON(),{api:1,action:PROOF,id:f.entry.id,snapshotSha256:f.entry.snapshot_sha256,overrides:f.b.rows})
 const body=await pr.json();assert.equal(body.status,'available');assert.equal(body.ref,f.b.save.ref);assert.equal(body.sha256,f.b.save.sha256)
 await expect(replacement()).toBeEnabled();await unchanged(verify,[PROOF]);f.b.work=v
}
async function closeOverlay(){await tid('template-draft-close').click();await settle()}
async function history(f,action,want){
 const start=await mark(),r=response(action);await button(action==='undo'?'撤销':'重做').click();assert.equal((await r).status(),200);await ready();await settle();assert.deepEqual((await raw(f)).graph,want);await onlyGraph(start,f,[action])
}
async function known(f,basis){
 const before=await mark(),old=await raw(f),v=await view();await assertEdges(f,true)
 const preview=response(PREVIEW),commit=response(REPLACE),proof=response(REPLACE_PROOF);await replacement().focus();await replacement().press('Enter')
 const p=await preview;assert.equal(p.status(),200);assert.deepEqual(p.request().postDataJSON(),expectedRequest(f,basis,PREVIEW));await witness(await p.json(),f,basis,PREVIEW)
 const c=await commit;assert.equal(c.status(),200);assert.deepEqual(c.request().postDataJSON(),expectedRequest(f,basis,REPLACE));const value=await witness(await c.json(),f,basis,REPLACE)
 const pr=await proof;assert.equal(pr.status(),200);assert.deepEqual(pr.request().postDataJSON(),expectedRequest(f,basis,REPLACE_PROOF))
 const verified=await witness(await pr.json(),f,basis,REPLACE_PROOF);assert.deepEqual(Object.fromEntries(Object.entries(verified).filter(([k])=>!['undo','workspaceSha256'].includes(k))),value)
 await expect(receipt()).toBeVisible();await expect(unknown()).toHaveCount(0);await settle();await onlyGraph(before,f,[PREVIEW,REPLACE,REPLACE_PROOF])
 const doc=await raw(f);assert.deepEqual(doc.undo,[...old.undo,{graph:old.graph,layout:old.layout}]);assert.deepEqual(doc.redo,[]);assert.deepEqual(doc.layout,old.layout)
 assert.deepEqual(await view(),v);await assertEdges(f,true);await expect(header(f.owner)).toContainText(value.graph.composites.find(m=>ref(m)===f.b.save.ref).name)
 await expect(header(f.peer)).toContainText(f.manifest.name);return value
}
function mutatePeer(value,f){const v=structuredClone(value);v.graph.nodes.find(n=>n.id===f.peer).x+=10;return v}
async function badPreview(f,basis){
 const before=await mark(),old=await view();let hits=0
 actor=async route=>{if(route.request().postDataJSON()?.action!==PREVIEW)return route.continue();hits++;const real=await route.fetch();assert.equal(real.status(),200);const actual=await witness(await real.json(),f,basis,PREVIEW);return route.fulfill({response:real,json:mutatePeer(actual,f)})}
 try{const r=response(PREVIEW);await replacement().click();assert.equal((await r).status(),200);await expect(replaceError()).toBeVisible();await settle();assert.equal(hits,1);assert.deepEqual(await view(),old);await unchanged(before,[PREVIEW])}
 finally{actor=null}
}
async function faultCommit(f,basis,kind){
 const before=await mark(),old=await view(),oldPaths=await assertEdges(f,true);let realValue,hits=0,previewValue
 actor=async route=>{
  const action=route.request().postDataJSON()?.action
  if(action===PREVIEW){const r=await route.fetch();assert.equal(r.status(),200);previewValue=await witness(await r.json(),f,basis,PREVIEW);return route.fulfill({response:r})}
  if(action!==REPLACE)return route.continue()
  hits++;assert.deepEqual(route.request().postDataJSON(),expectedRequest(f,basis,REPLACE))
  if(kind==='before-write')return route.abort('failed')
  if(kind==='fake-exact'){
   // Complete expected metadata/graph/history flags/digest; only a fresh
   // fabricated stored revision. This request is NOT sent to the server.
   assert(previewValue);return route.fulfill({status:200,contentType:'application/json',json:{...previewValue,revision:'stored:'+'f'.repeat(64)}})
  }
  const r=await route.fetch();assert.equal(r.status(),200);realValue=await witness(await r.json(),f,basis,REPLACE)
  if(kind==='lost')return route.abort('failed')
  return route.fulfill({response:r,json:mutatePeer(realValue,f)})
 }
 try{
  const p=response(PREVIEW),c=['forged','fake-exact'].includes(kind)?response(REPLACE):requestFailed(REPLACE),autoProof=kind==='fake-exact'?response(REPLACE_PROOF):null
  await replacement().click();assert.equal((await p).status(),200);await c
  if(autoProof)assert.equal((await autoProof).status(),409)
  await expect(unknown()).toBeVisible();await expect(tid('template-replace-proof')).toBeEnabled();await settle();assert.equal(hits,1)
  if(await replacement().count())await expect(replacement()).toBeDisabled()
  assert.deepEqual(await view(),old);assert.deepEqual(await assertEdges(f,false),oldPaths,'unknown frozen graph retains exact visible SVG path geometry');await expect(header(f.owner)).toContainText(f.manifest.name)
  const expected=[PREVIEW,REPLACE,...(kind==='fake-exact'?[REPLACE_PROOF]:[])]
  if(['before-write','fake-exact'].includes(kind))await unchanged(before,expected);else await onlyGraph(before,f,expected)
  return realValue
 }finally{actor=null}
}
async function reconcile(f,basis,value,{wrong=false,drift=false}={}){
 const before=await mark(),oldPaths=await assertEdges(f,false)
 if(wrong)actor=async route=>{
  if(route.request().postDataJSON()?.action!==REPLACE_PROOF)return route.continue()
  const r=await route.fetch();assert.equal(r.status(),200);const actual=await witness(await r.json(),f,basis,REPLACE_PROOF)
  // Exact valid-looking candidate and raw revision, but forged latest undo.
  const forged=structuredClone(actual);forged.undo.graph.nodes.find(n=>n.id===f.peer).x+=7
  return route.fulfill({response:r,json:forged})
 }
 try{
  const r=response(REPLACE_PROOF);await tid('template-replace-proof').click();const pr=await r
  assert.deepEqual(pr.request().postDataJSON(),expectedRequest(f,basis,REPLACE_PROOF))
  assert.equal(pr.status(),!value||drift?409:200)
  if(wrong||!value||drift){await expect(unknown()).toBeVisible();assert.deepEqual(await assertEdges(f,false),oldPaths);await expect(header(f.owner)).toContainText(f.manifest.name)}
  else{await witness(await pr.json(),f,basis,REPLACE_PROOF);await expect(unknown()).toHaveCount(0);await expect(receipt()).toBeVisible();await expect(header(f.owner)).toContainText(value.graph.composites.find(m=>ref(m)===f.b.save.ref).name);await settle();await assertEdges(f,true)}
  await unchanged(before,[REPLACE_PROOF])
 }finally{actor=null}
}
async function mutateActualHistory(f,basis,value){
 // Genuine two independent external authoring edits; current graph/layout
 // exactly equals the original candidate but newest undo is intermediate.
 const owner=value.graph.nodes.find(n=>n.id===f.owner),at=await writes()
 let state=await external(f)
 for(const x of [owner.x+7,owner.x])state=await external(f,{api:1,action:'edit',workspace:f.workspace,revision:state.revision,operations:[{kind:'move',id:f.owner,x,y:owner.y}]})
 assert.deepEqual(state.graph,value.graph);assert.deepEqual(state.layout,value.layout)
 assert.notDeepEqual((await raw(f)).undo.at(-1),{graph:basis.graph,layout:basis.layout})
 assert.deepEqual(await writes(),[...at,'drafts/'+f.workspace+'/workspace.json','drafts/'+f.workspace+'/workspace.json'])
 await reconcile(f,basis,value,{drift:true})
}
async function heldPreview(f,basis){
 const before=await mark(),v=await view();let enter,fail,release,timer
 const got=new Promise((yes,no)=>{enter=yes;fail=no}),gate=new Promise(r=>release=r)
 actor=async route=>{if(route.request().postDataJSON()?.action!==PREVIEW)return route.continue();try{const r=await route.fetch();assert.equal(r.status(),200);await witness(await r.json(),f,basis,PREVIEW);enter();await gate;return route.fulfill({response:r})}catch(e){fail(e);await route.abort().catch(()=>{})}}
 try{
  const r=response(PREVIEW);await replacement().click();await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('held preview timeout')),15000))])
  await closeOverlay();await select(f.peer);release();assert.equal((await r).status(),200);await settle()
  assert.deepEqual((await view()).selected,[f.peer]);assert.equal((await view()).camera,v.camera);await unchanged(before,[PREVIEW])
 }finally{clearTimeout(timer);release();actor=null}
}
async function assertHeldToolbar(f){
 // Actual trusted native mouse clicks on the rendered disabled controls,
 // not dispatchEvent/test-only handler calls. A committed but unproved
 // replacement must never preflight or export the frozen old graph.
 await expect(header(f.owner)).toContainText(f.manifest.name)
 const before=await mark(),v=await view(),downloads=forbidden.length
 for(const name of ['执行预检','导出 JSON']){
  const c=button(name);await expect(c).toBeDisabled()
  const r=await c.boundingBox();assert(r)
  await page.mouse.click(r.x+r.width/2,r.y+r.height/2)
 }
 await settle();assert.deepEqual(requests.slice(before.i),[]);assert.equal(forbidden.length,downloads)
 assert.deepEqual(await tree(),before.tree);assert.deepEqual(await writes(),before.writes);assert.deepEqual(await view(),v)
}
async function heldProofToolbar(f,basis){
 const before=await mark();let enter,fail,release,timer,value
 const got=new Promise((yes,no)=>{enter=yes;fail=no}),gate=new Promise(r=>release=r)
 actor=async route=>{
  const action=route.request().postDataJSON()?.action
  try{
   if(action===PREVIEW){const r=await route.fetch();assert.equal(r.status(),200);await witness(await r.json(),f,basis,PREVIEW);return route.fulfill({response:r})}
   if(action===REPLACE){const r=await route.fetch();assert.equal(r.status(),200);value=await witness(await r.json(),f,basis,REPLACE);return route.fulfill({response:r})}
   if(action===REPLACE_PROOF){const r=await route.fetch();assert.equal(r.status(),200);await witness(await r.json(),f,basis,REPLACE_PROOF);enter();await gate;return route.fulfill({response:r})}
   return route.continue()
  }catch(e){fail(e);await route.abort().catch(()=>{})}
 }
 try{
  const p=response(PREVIEW),c=response(REPLACE),pr=response(REPLACE_PROOF);await replacement().click()
  assert.equal((await p).status(),200);assert.equal((await c).status(),200)
  await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('held toolbar proof timeout')),15000))])
  await closeOverlay();await assertHeldToolbar(f)
  release();assert.equal((await pr).status(),200);await settle()
  // Closing the viewer retires its adoption scope. Same workspace stays
  // frozen until an explicit proof, even after the held reply settles.
  await expect(header(f.owner)).toContainText(f.manifest.name);await assertHeldToolbar(f)
  actor=null
  const reading=response(REPLACE_PROOF);await button('重新读取').click()
  const verified=await reading;assert.equal(verified.status(),200);await witness(await verified.json(),f,basis,REPLACE_PROOF)
  await expect(header(f.owner)).toContainText(value.graph.composites.find(m=>ref(m)===f.b.save.ref).name)
  await onlyGraph(before,f,[PREVIEW,REPLACE,REPLACE_PROOF,REPLACE_PROOF]);return value
 }finally{clearTimeout(timer);release();actor=null}
}
async function heldCommit(f,basis,foreign){
 const before=await mark();let enter,fail,release,proofEnter,proofFail,proofRelease,timer,proofTimer,value
 const got=new Promise((yes,no)=>{enter=yes;fail=no}),gate=new Promise(r=>release=r)
 const proofGot=new Promise((yes,no)=>{proofEnter=yes;proofFail=no}),proofGate=new Promise(r=>proofRelease=r)
 actor=async route=>{
  const action=route.request().postDataJSON()?.action
  if(action===PREVIEW){const p=await route.fetch();assert.equal(p.status(),200);await witness(await p.json(),f,basis,PREVIEW);return route.fulfill({response:p})}
  if(action===REPLACE_PROOF){
   try{const pr=await route.fetch();assert.equal(pr.status(),200);await witness(await pr.json(),f,basis,REPLACE_PROOF);proofEnter();await proofGate;return route.fulfill({response:pr})}
   catch(e){proofFail(e);await route.abort().catch(()=>{})}
  }
  if(action!==REPLACE)return route.continue()
  try{const r=await route.fetch();assert.equal(r.status(),200);value=await witness(await r.json(),f,basis,REPLACE);enter();await gate;return route.fulfill({response:r})}
  catch(e){fail(e);await route.abort().catch(()=>{})}
 }
 async function refusedReturn(other){
  const at=requests.length
  await page.getByRole('combobox',{name:'制作软件'}).click();await page.getByRole('option',{name:f.host==='maya'?'Maya':'Blender',exact:true}).click()
  await settle();assert.deepEqual(await view(),other);await expect(page.locator('.canvas-toolbar small').first()).toHaveText(foreign.host.toUpperCase())
  assert.equal(requests.slice(at).filter(r=>r.action==='load'&&r.workspace===f.workspace).length,0)
 }
 try{
  const p=response(PREVIEW),r=response(REPLACE),pr=response(REPLACE_PROOF);await replacement().click();assert.equal((await p).status(),200)
  await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('held replacement timeout')),15000))])
  await closeOverlay();await assertHeldToolbar(f);await switchHost(foreign);const other=await view(),otherRaw=await raw(foreign)
  await refusedReturn(other)
  release();assert.equal((await r).status(),200)
  await Promise.race([proofGot,new Promise((_,no)=>proofTimer=setTimeout(()=>no(Error('held independent proof timeout')),15000))])
  await refusedReturn(other);proofRelease();const proofRes=await pr;assert.equal(proofRes.status(),200);await witness(await proofRes.json(),f,basis,REPLACE_PROOF)
  await settle();assert.deepEqual(await view(),other);assert.deepEqual(await raw(foreign),otherRaw)
  assert.equal(requests.slice(before.i).filter(a=>a.action===REPLACE).length,1)
  assert.deepEqual(await writes(),[...before.writes,'drafts/'+f.workspace+'/workspace.json'])
  const after=await tree();assert.deepEqual(Object.keys(after).sort(),Object.keys(before.tree).sort())
  for(const [k,bytes] of Object.entries(before.tree))if(k!=='drafts/'+f.workspace+'/workspace.json')assert.equal(after[k],bytes)
  assert.deepEqual((await raw(f)).graph,value.graph)
  const returnAt=requests.length;await switchHost(f);await settle()
  assert.equal(requests.slice(returnAt).filter(r=>r.action==='load'&&r.workspace===f.workspace).length,0)
  await expect(header(f.owner)).toContainText(f.manifest.name);await assertEdges(f,false)
  actor=null
  const recovery=await mark(),reading=response(REPLACE_PROOF);await button('重新读取').click()
  const loaded=await reading;assert.equal(loaded.status(),200);await witness(await loaded.json(),f,basis,REPLACE_PROOF)
  await expect(header(f.owner)).toContainText(value.graph.composites.find(m=>ref(m)===f.b.save.ref).name);await settle();await assertEdges(f,true);await unchanged(recovery,[REPLACE_PROOF])
 }finally{clearTimeout(timer);clearTimeout(proofTimer);release();proofRelease();actor=null}
}

try{
 const setup=spawnSync(py,['-B','tests/template_instance_replace_fixture.py',drafts,lib,meta],{cwd:root,encoding:'utf8',timeout:60000});assert.equal(setup.status,0,setup.stderr)
 fixtures=JSON.parse(await readFile(meta,'utf8'));await writeFile(audit,'');await connection()
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const f=fixtures.maya,g=fixtures.blender
 await fresh(f);let basis=await external(f);await open(f)
 let m=await mark();await replacement().dispatchEvent('click');await unchanged(m,[])
 await sameOverridesNewGeneration(f)
 const first=await known(f,basis);await closeOverlay();await history(f,'undo',basis.graph);await history(f,'redo',first.graph);await history(f,'undo',basis.graph)
 // A same-ref but different instance cannot use this archived origin.
 await fresh(f);await open(f,f.peer,{eligible:false});await closeOverlay()
 await fresh(f);basis=await external(f);await open(f);await badPreview(f,basis);await closeOverlay()
 await fresh(f);basis=await external(f);await open(f);await heldPreview(f,basis)
 await fresh(f);basis=await external(f);await open(f);const actual=await faultCommit(f,basis,'forged')
 await reconcile(f,basis,actual,{wrong:true});await reconcile(f,basis,actual);await closeOverlay();await history(f,'undo',basis.graph)
 // Second host actual valid replacement and real lost response proof.
 await fresh(g);basis=await external(g);await open(g);const lost=await faultCommit(g,basis,'lost');await reconcile(g,basis,lost);await closeOverlay();await history(g,'undo',basis.graph)
 // Actual admitted proof, same source toolbar frozen even after viewer closes.
 await fresh(f);basis=await external(f);await open(f);await heldProofToolbar(f,basis);await history(f,'undo',basis.graph)
 // Actual admitted commit, delayed transport, navigate to another workspace.
 await fresh(f);basis=await external(f);await open(f);await heldCommit(f,basis,g)
 // Before-write abort must not be silently treated as applied even when read.
 await fresh(g);basis=await external(g);await open(g);await faultCommit(g,basis,'before-write');await reconcile(g,basis,null)
 await fresh(g);basis=await external(g);await open(g);await faultCommit(g,basis,'fake-exact');await reconcile(g,basis,null)
 // Actual committed graph but two later legitimate edits leave identical
 // canvas and different undo. An exact frozen proof must remain unknown.
 await fresh(g);basis=await external(g);await open(g);const changedHistory=await faultCommit(g,basis,'lost');await mutateActualHistory(g,basis,changedHistory)
 assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[])
 console.log('PASS actual template instance replacement DPR'+dpr+'; two hosts, same-origin only, single CAS/undo/redo, forged preview/ACK, lost committed and before-write results, read-only proof, retired held scope.')
}finally{
 if(browser)await browser.close()
 if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(tmp,{recursive:true,force:true})
}
