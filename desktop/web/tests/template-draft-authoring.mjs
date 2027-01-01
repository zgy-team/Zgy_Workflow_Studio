// Actual trusted user actions against a real local Python authoring server.
// Both DCC source fixtures are synthetic. No execution, installation or edit.
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,rm,access} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-template-draft-qa-'))
const drafts=join(tmp,'drafts'),store=join(drafts,'module_drafts'),index=join(store,'index.json'),audit=join(tmp,'writes')
const dist=resolve(process.env.STUDIO_TEMPLATE_DRAFT_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_TEMPLATE_DRAFT_DPR||1)
assert.ok([1,2].includes(dpr))
const names=['template-draft-list','template-draft-create','template-draft-load']
const requests=[],errors=[],forbidden=[]
let server,browser,page,url,actor,sourceBytes,workspace='maya-fbx',acceptedSourceWrites=0
const sha=bytes=>createHash('sha256').update(bytes).digest('hex')
function canonical(v){
 if(Array.isArray(v))return '['+v.map(canonical).join(',')+']'
 if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}'
 return JSON.stringify(v)
}
const ref=m=>m.module_id+'@'+m.version
const rawSource=w=>readFile(join(drafts,w,'workspace.json'))
const sourceDoc=async w=>JSON.parse(await rawSource(w))
const diskIndex=async()=>JSON.parse(await readFile(index))
const snapBytes=e=>readFile(join(store,'snapshots',e.id,'draft.json'))
const writes=async()=>(await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const actions=i=>requests.slice(i).map(p=>p.action),templates=i=>actions(i).filter(a=>names.includes(a))
const mark=async()=>({i:requests.length,index:await readFile(index),writes:await writes()})
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const testid=id=>page.getByTestId(id),button=name=>page.getByRole('button',{name,exact:true})
const create=()=>testid('template-draft-create'),listing=()=>testid('template-draft-list'),rows=()=>testid('template-draft-entry')
const viewer=()=>testid('template-draft-viewer'),unknown=()=>testid('template-draft-unknown'),receipt=()=>testid('template-draft-receipt')
const definition=()=>testid('composite-definition-toggle'),layer=n=>page.getByText(new RegExp('复合节点内部 · 第 '+n+' 层 · 只读'))
const header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const ready=()=>expect(button('刷新模块库')).toBeEnabled()
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const view=async()=>({ids:await page.locator('article[data-node-id]').evaluateAll(a=>a.map(x=>x.dataset.nodeId).sort()),
 selected:await page.locator('article[data-node-id][aria-selected=true]').evaluateAll(a=>a.map(x=>x.dataset.nodeId).sort()),
 camera:await page.locator('.workspace').evaluate(e=>e.style.transform)})
async function noSourceWrites(){
 assert.deepEqual(await rawSource('maya-fbx'),sourceBytes.maya)
 assert.deepEqual(await rawSource('blender-fbx'),sourceBytes.blender)
 assert.equal((await writes()).filter(x=>x==='workspace.json').length,acceptedSourceWrites)
 assert.deepEqual(forbidden,[]);assert.deepEqual(errors,[]);await assert.rejects(access(join(tmp,'modules')),{code:'ENOENT'})
}
async function noWrites(m,want=[]){await settle();assert.deepEqual(await readFile(index),m.index);assert.deepEqual(await writes(),m.writes);assert.deepEqual(actions(m.i),want);await noSourceWrites()}
async function expected(path,manifest,w=workspace){
 const raw=await rawSource(w),graph=JSON.parse(raw).graph
 const found=new Map(),visit=m=>{for(const pin of m.dependencies){const dep=graph.composites.find(x=>ref(x)===pin.ref);if(dep&&!found.has(pin.ref)){assert.equal(dep.sha256,pin.sha256);found.set(pin.ref,dep);visit(dep)}}}
 visit(manifest)
 let origin={workspace:w,host:w.split('-')[0],revision:'stored:'+sha(raw),path,ref:ref(manifest),sha256:manifest.sha256}
 return {schema:1,origin,definition:manifest,dependencies:[...found].sort(([a],[b])=>a<b?-1:a>b?1:0).map(([,v])=>v)}
}
async function verifyCreate(body,want,status){
 assert.deepEqual(Object.keys(body).sort(),['api','entry','index_base64','revision','snapshot_base64','status'])
 assert.equal(body.api,1);assert.equal(body.status,status)
 const e=body.entry
 assert.deepEqual(e.origin,want.origin);assert.equal(e.id,sha(Buffer.from(canonical(want.origin))))
 assert.equal(e.label,want.definition.name)
 const bytes=Buffer.from(body.snapshot_base64,'base64')
 assert.equal(bytes.toString('base64'),body.snapshot_base64);assert.equal(e.size,bytes.length);assert.equal(e.snapshot_sha256,sha(bytes))
 assert.deepEqual(bytes,await snapBytes(e));assert.deepEqual(JSON.parse(bytes),want)
 const rawIndex=Buffer.from(body.index_base64,'base64');assert.equal(rawIndex.toString('base64'),body.index_base64);assert.deepEqual(rawIndex,await readFile(index));assert.equal(body.revision,'stored:'+sha(rawIndex));assert.ok(JSON.parse(rawIndex).entries.some(x=>canonical(x)===canonical(e)))
 return e
}
async function verifyList(value){
 assert.deepEqual(Object.keys(value).sort(),['api','entries','index_base64','revision']);assert.equal(value.api,1)
 const proof=Buffer.from(value.index_base64,'base64');assert.equal(proof.toString('base64'),value.index_base64)
 assert.deepEqual(proof,await readFile(index));assert.equal(value.revision,'stored:'+sha(proof))
 assert.deepEqual(value.entries,JSON.parse(proof).entries)
 return value
}
async function badList(){
 const before=await mark();let hit=0
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==names[0])return route.continue()
  hit++;const r=await route.fetch();assert.equal(r.status(),200);const v=await r.json();await verifyList(v)
  return route.fulfill({response:r,json:{...v,revision:'stored:'+'e'.repeat(64)}})
 }
 try{
  const waiting=response(names[0]);await create().click();assert.equal((await waiting).status(),200)
  await expect(receipt()).toContainText('未能创建');await expect(create()).toBeEnabled()
  assert.equal(hit,1);await noWrites(before,[names[0]])
 }finally{actor=null}
}
async function ensureFresh(){
 if(page)await page.close()
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(22000)
 await page.context().grantPermissions(['clipboard-read','clipboard-write'],{origin:new URL(url).origin})
 page.on('request',r=>{const p=new URL(r.url()).pathname;if(p==='/api/authoring')requests.push(r.postDataJSON());if(p==='/api/execution')forbidden.push(p)})
 page.on('pageerror',e=>errors.push(String(e)));page.on('download',d=>forbidden.push(d.suggestedFilename()))
 await page.route('**/api/authoring',r=>actor?actor(r):r.continue())
 const mark=requests.length
 await page.goto(url);await ready();await button('适应画布').click();await settle();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 workspace='maya-fbx';assert.deepEqual(templates(mark),[]);await expect(create()).toHaveCount(0)
}
async function enterPath(path,manifest){
 for(let i=0;i<path.length;i++){
   await header(path[i]).click();const waiting=response('inspect');await button('进入复合节点').click()
   const r=await waiting;assert.equal(r.status(),200,await r.text());const v=await r.json()
   assert.deepEqual(v.path,path.slice(0,i+1));await expect(layer(i+1)).toBeVisible();await settle()
   if(i===path.length-1){assert.equal(v.ref,ref(manifest));assert.equal(v.sha256,manifest.sha256)}
 }
 await expect(definition()).toHaveAttribute('aria-expanded','false');await expect(create()).toHaveCount(0)
 await definition().focus();await definition().press('Enter');await expect(create()).toBeVisible()
}
async function returnRoot(){
 while(await button('返回上一级').count())await button('返回上一级').click()
 await settle();await expect(create()).toHaveCount(0)
}
async function createKnown(want,status='saved'){
 const before=await mark(),oldView=await view(),li=response(names[0]),cr=response(names[1])
 await create().focus();await create().press('Enter')
 const lr=await li;assert.equal(lr.status(),200);const listed=await lr.json();const oldIndex=Buffer.from(listed.index_base64,'base64');assert.deepEqual(oldIndex,before.index);assert.equal(listed.revision,'stored:'+sha(oldIndex));assert.deepEqual(listed.entries,JSON.parse(oldIndex).entries)
 const r=await cr;assert.equal(r.status(),200,await r.text());const sent=r.request().postDataJSON()
 assert.deepEqual(sent,{api:1,action:names[1],workspace:want.origin.workspace,revision:want.origin.revision,path:want.origin.path,ref:want.origin.ref,sha256:want.origin.sha256,indexRevision:listed.revision})
 const body=await r.json();const entry=await verifyCreate(body,want,status)
 await expect(receipt()).toHaveText(status==='saved'?'本地草稿已创建，可在模板草稿中查看。':'本地草稿已存在，已核对完整定义。',{timeout:22000})
 await expect(create()).toBeEnabled({timeout:22000});await settle();assert.deepEqual(await view(),oldView)
 assert.deepEqual(actions(before.i),[names[0],names[1]])
 assert.equal((await writes()).length,before.writes.length+(status==='saved'?1:0));await noSourceWrites()
 return entry
}
async function heldList(){
 const before=await mark(),old=await view();let release,arrive,fail
 const gate=new Promise(r=>release=r),got=new Promise((yes,no)=>{arrive=yes;fail=no})
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==names[0])return route.continue()
  try{const r=await route.fetch();assert.equal(r.status(),200);arrive();await gate;await route.fulfill({response:r})}
  catch(e){fail(e);await route.abort().catch(()=>{})}
 }
 let timer
 try{
  const wait=response(names[0]);await create().click()
  await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('held list did not arrive')),15000))])
  await button('更新管理').click();await expect(page.locator('.update-panel')).toBeVisible();await button('关闭').click()
  await expect(layer(1)).toBeVisible();release();assert.equal((await wait).status(),200)
  // "刷新模块库" is intentionally disabled within a readonly composite.
  // The actual eligibility control is a stronger wait for the retired
  // preliminary read to finish, even if the inspector was unmounted.
  await expect(definition()).toBeEnabled()
  if(await definition().getAttribute('aria-expanded')==='false')await definition().click()
  await expect(create()).toBeEnabled({timeout:22000});await settle()
  assert.deepEqual(await view(),old);await noWrites(before,[names[0]])
 }finally{clearTimeout(timer);release();actor=null}
}
async function heldCreate(want){
 const before=await mark(),old=await view();let release,arrive,fail,actual
 const gate=new Promise(r=>release=r),got=new Promise((yes,no)=>{arrive=yes;fail=no})
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==names[1])return route.continue()
  try{const r=await route.fetch();assert.equal(r.status(),200);actual=await r.json();arrive();await gate;await route.fulfill({response:r})}
  catch(e){fail(e);await route.abort().catch(()=>{})}
 }
 let timer
 try{
  const wait=response(names[1]);await create().click()
  await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('held create did not arrive')),15000))])
  await button('更新管理').click();await expect(page.locator('.update-panel')).toBeVisible();await button('关闭').click();await expect(layer(1)).toBeVisible()
  release();assert.equal((await wait).status(),200)
  // Returning from the passive panel recreates the collapsed inspector.
  // No receipt may be projected into that closed/new view. Open only the
  // exact same origin and then wait for the verified receipt to settle.
  await expect(definition()).toHaveAttribute('aria-expanded','false')
  await expect(receipt()).toHaveCount(0);await expect(unknown()).toHaveCount(0)
  await definition().click();await expect(create()).toBeEnabled({timeout:22000})
  await expect(receipt()).toHaveText('本地草稿已存在，已核对完整定义。')
  await verifyCreate(actual,want,'already-saved')
  assert.deepEqual(await view(),old);await noWrites(before,[names[0],names[1]])
 }finally{clearTimeout(timer);release();actor=null}
}
async function heldCreateReturn(want){
 const m=await mark();let release,arrive,fail,result
 const gate=new Promise(r=>release=r),got=new Promise((yes,no)=>{arrive=yes;fail=no})
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==names[1])return route.continue()
  try{const r=await route.fetch();assert.equal(r.status(),200);result=await r.json();arrive();await gate;await route.fulfill({response:r})}
  catch(e){fail(e);await route.abort().catch(()=>{})}
 }
 let timer
 try{
  const wait=response(names[1]);await create().click()
  await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('held create return did not arrive')),15000))])
  await returnRoot()
  const parent=await view(),field=page.getByRole('textbox',{name:'输出目录',exact:true})
  await expect(field).toBeDisabled();const oldValue=await field.inputValue()
  // Real physical attempts while the actual create mutation is admitted.
  const f=await field.boundingBox();assert.ok(f);await page.mouse.click(f.x+f.width/2,f.y+f.height/2);await page.keyboard.type('must not change')
  await expect(field).toHaveValue(oldValue)
  const node=page.locator('article[data-node-id="instance_b"]'),position=()=>node.evaluate(el=>el.style.transform),old=await position()
  const box=await header('instance_b').boundingBox();assert.ok(box)
  await page.mouse.move(box.x+box.width*.34,box.y+Math.min(box.height*.5,14));await page.mouse.down();await page.mouse.move(box.x+box.width*.34+46,box.y+Math.min(box.height*.5,14)+28,{steps:8});await page.mouse.up();await settle()
  assert.equal(await position(),old)
  const ordinary=page.locator('.module-row[data-library-source="builtin"][data-library-ref="builtin.context.output@1.0.0"] strong')
  await expect(ordinary).toBeVisible();await ordinary.dblclick();await settle()
  assert.deepEqual(await view(),parent);assert.deepEqual(actions(m.i),[names[0],names[1]])
  await noSourceWrites();assert.deepEqual(await readFile(index),m.index)
  // Listing and navigation are still read-only, usable and do not clear the
  // writer barrier; do not replace this scoped gate by a global frozen UI.
  await openList();await closeList();await expect(field).toBeDisabled()
  release();assert.equal((await wait).status(),200);await verifyCreate(result,want,'already-saved')
  await expect(field).toBeEnabled();await ready();await settle()
  assert.deepEqual(actions(m.i),[names[0],names[1],names[0]]);assert.deepEqual(await view(),parent);await noSourceWrites()
  // Prove the ordinary editor really works after settlement. This is the
  // single explicitly intended source write in this browser test.
  const oldDoc=JSON.parse(sourceBytes.maya),expected=structuredClone(oldDoc.graph),freshValue='relative/QA_after_confirm'
  expected.nodes.find(n=>n.id==='instance_b').params.directory=freshValue
  const started=requests.length,edit=response('edit')
  await field.fill(freshValue);await field.press('Enter')
  const r=await edit;assert.equal(r.status(),200,await r.text());const body=await r.json();assert.deepEqual(body.graph,expected)
  assert.deepEqual(body.layout,oldDoc.layout);await ready();await settle()
  assert.deepEqual(actions(started),['edit']);const saved=await rawSource('maya-fbx')
  assert.deepEqual(JSON.parse(saved).graph,expected);assert.deepEqual(JSON.parse(saved).layout,oldDoc.layout)
  assert.notDeepEqual(saved,sourceBytes.maya);sourceBytes.maya=saved;acceptedSourceWrites++
  await noSourceWrites()
 }finally{clearTimeout(timer);release();actor=null}
}
async function openList(){
 const before=await mark(),old=await view(),wait=response(names[0]);await listing().focus();await listing().press('Enter')
 const r=await wait;assert.equal(r.status(),200);assert.deepEqual(r.request().postDataJSON(),{api:1,action:names[0]})
 await expect(rows().first()).toBeVisible();await noWrites(before,[names[0]])
 assert.deepEqual(await view(),old)
 return await verifyList(await r.json())
}
async function movePage(which){
 const loc=testid('template-draft-'+which);await expect(loc).toBeEnabled();await loc.focus();await loc.press('Enter');await settle()
}
async function rowFor(id){
 for(let j=0;j<5;j++){
  const row=page.locator('[data-testid=template-draft-entry][data-draft-id="'+id+'"]')
  if(await row.count())return row
  if(await testid('template-draft-next').isEnabled())await movePage('next')
  else break
 }
 for(let j=0;j<5;j++){
  if(await testid('template-draft-prev').isEnabled())await movePage('prev')
  const row=page.locator('[data-testid=template-draft-entry][data-draft-id="'+id+'"]')
  if(await row.count())return row
 }
 throw Error('missing indexed row '+id)
}
async function loadRow(e,want){
 const m=await mark(),row=await rowFor(e.id),wait=response(names[2])
 const load=row.getByTestId('template-draft-load');await load.focus();await load.press('Enter')
 const r=await wait;assert.equal(r.status(),200,await r.text());assert.deepEqual(r.request().postDataJSON(),{api:1,action:names[2],id:e.id,snapshotSha256:e.snapshot_sha256})
 const value=await r.json();assert.deepEqual(value.entry,e);assert.deepEqual(Buffer.from(value.snapshot_base64,'base64'),await snapBytes(e))
 await expect(viewer()).toBeVisible();await expect(testid('template-draft-raw')).toHaveCount(0)
 await expect(viewer().locator('input,textarea,[contenteditable=true]')).toHaveCount(0)
 const defaults=()=>viewer().getByTestId('template-draft-default')
 for(let offset=0;offset<want.definition.parameters.length;offset+=16){
   const values=want.definition.parameters.slice(offset,offset+16).map(p=>JSON.stringify(p.default))
   await expect(defaults()).toHaveCount(values.length)
   assert.deepEqual(await defaults().allTextContents(),values)
   if(values.includes('false')){
     const value=defaults().nth(values.indexOf('false'));await value.scrollIntoViewIfNeeded();await value.focus()
     assert.equal(await value.evaluate(e=>getComputedStyle(e).userSelect),'text')
     const word=await value.evaluate(e=>{const r=document.createRange();r.selectNodeContents(e);const p=r.getBoundingClientRect();return {x:p.x+p.width/2,y:p.y+p.height/2}})
     await page.mouse.dblclick(word.x,word.y);assert.equal(await page.evaluate(()=>getSelection().toString()),'false')
     await page.keyboard.press('Control+c');await expect.poll(()=>page.evaluate(()=>navigator.clipboard.readText())).toBe('false')
     await page.keyboard.press('Control+z');await page.keyboard.press('Control+y')
     await page.evaluate(()=>getSelection().removeAllRanges())
   }
   if(offset+16<want.definition.parameters.length){const b=testid('template-draft-formal-next');await b.focus();await b.press('Enter');await settle()}
 }
 await testid('template-draft-raw-toggle').focus();await testid('template-draft-raw-toggle').press('Enter')
 const text=await testid('template-draft-raw').textContent();assert.deepEqual(JSON.parse(text),want)
 const disk=await snapBytes(e);assert.equal(text,disk.toString('utf8'));assert.deepEqual(JSON.parse(disk),want)
 assert.equal(await testid('template-draft-raw').evaluate(el=>getComputedStyle(el).userSelect),'text')
 await noWrites(m,[names[2]])
}
async function badLoad(e){
 const before=await mark(),row=await rowFor(e.id),rwait=response(names[2]);let hit=0
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==names[2])return route.continue()
  hit++;const r=await route.fetch();assert.equal(r.status(),200);const real=await r.json()
  return route.fulfill({response:r,json:{...real,snapshot_base64:'AA=='}})
 }
 try{
  await row.getByTestId('template-draft-load').click();assert.equal((await rwait).status(),200)
  await expect(testid('template-draft-view-error')).toBeVisible();await expect(testid('template-draft-panel').getByTestId('template-draft-unknown')).toBeVisible();await expect(viewer()).toHaveCount(0)
  assert.equal(hit,1);await noWrites(before,[names[2]])
 }finally{actor=null}
}
async function closeList(){await testid('template-draft-close').click();await expect(viewer()).toHaveCount(0);await expect(rows()).toHaveCount(0);await settle()}
function forgeIndex(body,mutate,recompute){
 const document=JSON.parse(Buffer.from(body.index_base64,'base64'));mutate(document)
 const raw=Buffer.from(JSON.stringify(document));body.index_base64=raw.toString('base64')
 if(recompute)body.revision='stored:'+sha(raw)
 return body
}
async function reconcile(entry,want){
 await openList();await expect(testid('template-draft-panel').getByTestId('template-draft-unknown')).toBeVisible()
 await loadRow(entry,want)
 await expect(testid('template-draft-panel').getByTestId('template-draft-receipt')).toContainText('已核对')
 await expect(testid('template-draft-panel').getByTestId('template-draft-unknown')).toHaveCount(0)
 await closeList();await expect(create()).toBeDisabled()
 const m=await mark();await create().evaluate(e=>e.click());await noWrites(m)
}
function reencode(body,value){
 const raw=Buffer.from(JSON.stringify(value));body.snapshot_base64=raw.toString('base64');body.entry.size=raw.length;body.entry.snapshot_sha256=sha(raw)
 // Forge matching raw index proof too. The first saved closure case now
 // passes raw index digest/row shape and must be rejected at the captured
 // definition/closure boundary, not accidentally by the stale index digest.
 return forgeIndex(body,d=>{
   const i=d.entries.findIndex(e=>e.origin.workspace===body.entry.origin.workspace&&e.origin.revision===body.entry.origin.revision&&canonical(e.origin.path)===canonical(body.entry.origin.path))
   assert.ok(i>=0);d.entries[i]=body.entry
 },true)
}
async function badReceipt(label,mutate,want,written=false){
 const before=await mark(),old=await view();let genuine,delivered,hit=0
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==names[1])return route.continue()
  hit++;const r=await route.fetch();assert.equal(r.status(),200);genuine=await r.json()
  delivered=mutate(structuredClone(genuine));assert.notDeepEqual(delivered,genuine)
  return route.fulfill({response:r,json:delivered})
 }
 try{
  const res=response(names[1]);await create().click()
  const r=await res;assert.equal(r.status(),200);assert.deepEqual(await r.json(),delivered)
  await expect(unknown().first()).toBeVisible({timeout:22000});await expect(create()).toBeDisabled();await expect(receipt()).toHaveCount(0);await settle()
  assert.equal(hit,1,label);assert.deepEqual(actions(before.i),[names[0],names[1]])
  assert.deepEqual(await view(),old);assert.equal((await writes()).length,before.writes.length+(written?1:0))
  if(!written)assert.deepEqual(await readFile(index),before.index)
  const actual=await verifyCreate(genuine,want,written?'saved':'already-saved')
  const denied=await mark();await create().evaluate(el=>el.click());await settle();await noWrites(denied)
  return actual
 }finally{actor=null}
}
async function startServer(){
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.normcase(os.path.realpath(sys.argv[2]))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)):
        target=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
        if target.startswith(base+os.sep) and os.path.basename(target) in ("workspace.json","index.json"):
            with open(sys.argv[4],"a",encoding="utf8",newline="\\r\\n") as f:f.write(os.path.basename(target)+"\\n")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,join(tmp,'modules'),audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',x=>{const m=String(x).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
}
async function stopServer(){if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}server=null}
try{
 const fixture=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/web_template_draft_fixture.py',drafts],{cwd:root,encoding:'utf8'})
 assert.equal(fixture.status,0,fixture.stderr);await writeFile(audit,'')
 sourceBytes={maya:await rawSource('maya-fbx'),blender:await rawSource('blender-fbx')}
 const maya=(await sourceDoc('maya-fbx')).graph,inner=maya.composites[0],outer=maya.composites[1]
 const initialEntries=(await diskIndex()).entries;assert.equal(initialEntries.length,17)
 await startServer();browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 await ensureFresh()
 // Explicit list only, native keyboard pager, 17 genuine rows with no graph/API writes from paging.
 const initialView=await view(),listed=await openList(),m=await mark()
 assert.equal(listed.entries.length,17);await expect(rows()).toHaveCount(16)
 const first=await rows().evaluateAll(a=>a.map(x=>x.dataset.draftId));await movePage('next');await expect(rows()).toHaveCount(1)
 const all=[...first,...await rows().evaluateAll(a=>a.map(x=>x.dataset.draftId))]
 assert.deepEqual(all.slice().sort(),initialEntries.map(e=>e.id).sort())
 await movePage('prev');await expect(rows()).toHaveCount(16);await noWrites(m);await closeList();assert.deepEqual(await view(),initialView)
 await enterPath(['instance_a'],inner)
 // Untrusted programmatic activation must not even issue the preliminary list.
 let before=await mark();await create().evaluate(el=>el.click());await noWrites(before)
 await badList();await heldList()
 if(await definition().getAttribute('aria-expanded')==='false')await definition().click()
 const wantA=await expected(['instance_a'],inner),entryA=await createKnown(wantA)
 await createKnown(wantA,'already-saved');await heldCreate(wantA)
 await returnRoot();await enterPath(['instance_b'],inner);const entryB=await createKnown(await expected(['instance_b'],inner));assert.notEqual(entryA.id,entryB.id)
 await returnRoot();await enterPath(['outer'],outer);const wantOuter=await expected(['outer'],outer)
 // Actual new durable write, but a forged dependency closure with matching
 // bytes digest/size is not a successful receipt for the captured graph.
 const outerEntry=await badReceipt('closure rehashed',body=>{const v=JSON.parse(Buffer.from(body.snapshot_base64,'base64'));v.dependencies=[];return reencode(body,v)},wantOuter,true)
 await openList();await expect(testid('template-draft-panel').getByTestId('template-draft-unknown')).toBeVisible()
 // List alone and an exact load of a different origin cannot clear unknown.
 await loadRow(entryA,wantA);await expect(testid('template-draft-panel').getByTestId('template-draft-unknown')).toBeVisible();await closeList()
 await openList();await badLoad(outerEntry)
 const freshList=response(names[0]);await testid('template-draft-refresh').click();assert.equal((await freshList).status(),200)
 await expect(rows().first()).toBeVisible({timeout:22000})
 await expect(testid('template-draft-panel').getByTestId('template-draft-unknown')).toBeVisible()
 await loadRow(outerEntry,wantOuter);await expect(testid('template-draft-panel').getByTestId('template-draft-receipt')).toContainText('已核对')
 await expect(testid('template-draft-panel').getByTestId('template-draft-unknown')).toHaveCount(0)
 // The matching exact load verifies this origin only. The original unsafe
 // create intent is never retried, even after it is verified.
 await closeList();await expect(create()).toBeDisabled()
 const unresolved=await mark();await create().evaluate(el=>el.click());await noWrites(unresolved)
 // Each further stage starts a fresh UI session with the real committed index:
 // exact existing-origin response is requested, corrupted by the transport,
 // and never accepted or retried. No fake write counts are credited.
 const tamper=[
  ['status',b=>({...b,status:'unknown'})],
  ['id',b=>{b.entry.id='0'.repeat(64);return b}],
  ['origin path',b=>{b.entry.origin.path=['instance_a'];return b}],
  ['ref',b=>{b.entry.origin.ref=ref(inner);return b}],
  ['definition pin',b=>{b.entry.origin.sha256='0'.repeat(64);return b}],
  ['index token',b=>({...b,revision:'stored:'+'f'.repeat(64)})],
  ['bytes',b=>({...b,snapshot_base64:'AA=='})],
  ['digest',b=>{b.entry.snapshot_sha256='0'.repeat(64);return b}],
  ['valid rehashed wrong definition',b=>{const v=JSON.parse(Buffer.from(b.snapshot_base64,'base64'));v.definition.name='伪造名称';delete v.definition.sha256;v.definition.sha256=sha(Buffer.from(canonical(v.definition)));v.origin.sha256=v.definition.sha256;b.entry.origin=v.origin;b.entry.id=sha(Buffer.from(canonical(v.origin)));b.entry.label=v.definition.name;return reencode(b,v)}],
 ]
 for(const [label,mutate] of tamper){await ensureFresh();await enterPath(['outer'],outer);await badReceipt(label,mutate,wantOuter,false)}
 // New actual nested path uses the captured direct parent scope and exact raw pin.
 await ensureFresh();const nested=outer.steps.find(s=>s.ref===ref(inner)).id;await enterPath(['outer',nested],inner)
 const nestedEntry=await createKnown(await expected(['outer',nested],inner));assert.notEqual(nestedEntry.id,entryA.id)
 // True NEW saved ACK variants, with actual immutable index commit each
 // time. A valid-looking fresh revision, rehashed wrong prior rows, missing
 // or extra legitimate-shaped rows must never confirm solely by format/hash.
 await returnRoot();await page.getByRole('combobox',{name:'制作软件'}).click();await page.getByRole('option',{name:'Blender',exact:true}).click();workspace='blender-fbx'
 await ready();await expect(header('bl_17')).toBeVisible();await button('适应画布').click()
 const blender=(await sourceDoc(workspace)).graph.composites[0],extra=await expected(['bl_22'],blender)
 const extraBytes=Buffer.from(JSON.stringify(extra)),extraEntry={id:sha(Buffer.from(canonical(extra.origin))),origin:extra.origin,snapshot_sha256:sha(extraBytes),size:extraBytes.length,label:extra.definition.name}
 const firstSaved=[
  ['forged new stored revision',b=>({...b,revision:'stored:'+'f'.repeat(64)})],
  ['raw index bytes wrong hash',b=>forgeIndex(b,d=>{d.entries[0].label='伪造标签'},false)],
  ['rehashed changed prior entry',b=>forgeIndex(b,d=>{d.entries[0].label='伪造标签'},true)],
  ['rehashed missing prior entry',b=>forgeIndex(b,d=>{d.entries.shift()},true)],
  ['rehashed extra valid row',b=>forgeIndex(b,d=>{d.entries.splice(0,0,extraEntry)},true)],
 ]
 for(let i=0;i<firstSaved.length;i++){
  const [label,mutate]=firstSaved[i],path=['bl_'+String(17+i).padStart(2,'0')],want=await expected(path,blender)
  await enterPath(path,blender);const actual=await badReceipt(label,mutate,want,true)
  await reconcile(actual,want);await returnRoot()
 }
 await enterPath(['bl_22'],blender)
 const blenderEntry=await createKnown(await expected(['bl_22'],blender));assert.notEqual(blenderEntry.id,entryA.id)
 // Actual in-flight create leaves the parent visually stable and ordinary
 // mutation controls gated, then normal editing works after receipt.
 await ensureFresh();await enterPath(['instance_b'],inner)
 await heldCreateReturn(await expected(['instance_b'],inner))
 // Restart the real server. An authenticated fresh page can read the
 // immutable entry without re-entering/creating it.
 await page.close();page=null;await stopServer()
 const edited=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','-c',`import sys
from workflow_studio.authoring import GraphAuthoring
a=GraphAuthoring(sys.argv[1]);w="maya-fbx"
s=a.dispatch(dict(api=1,action="load",workspace=w))
a.dispatch(dict(api=1,action="edit",workspace=w,revision=s["revision"],operations=[dict(kind="rename",name="Intentional later source revision")]))`,drafts],{cwd:root,encoding:'utf8'})
 assert.equal(edited.status,0,edited.stderr);const later=await rawSource('maya-fbx');assert.notDeepEqual(later,sourceBytes.maya);sourceBytes.maya=later
 await startServer();await ensureFresh()
 await openList();await loadRow(outerEntry,wantOuter);await closeList();await noSourceWrites()
 console.log('PASS template draft actual Chromium DPR'+dpr+': explicit list/pages, trusted captured sources, exact dual-host/nested receipts, held scope retirement, real bad ACK readback and forged digest/closure rejection, server restart, no graph/exec writes.')
}finally{await browser?.close();await stopServer();await rm(tmp,{recursive:true,force:true})}
