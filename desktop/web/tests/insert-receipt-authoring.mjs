// Genuine SVG picker + existing inspector, isolated real Python CAS and
// actual post-commit adverse HTTP responses. No hosts or production files.
import {invalidFrames,clearInvalidFrames} from './frame-range-ui-fixture.mjs'
import assert from 'node:assert/strict'
import {spawn,execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url)),python=process.env.STUDIO_PYTHON||'python'
const temp=await mkdtemp(join(tmpdir(),'studio-insert-receipt-')),drafts=join(temp,'drafts'),modules=join(temp,'modules')
const raw=()=>readFile(join(drafts,'maya-blank','workspace.json'),'utf8'),disk=async()=>JSON.parse(await raw())
const wire={source:'src',output:'scene',target:'dst',input:'scene'},fanout={...wire,target:'sibling'}
const tuple=['source','output','target','input'],sameWire=(a,b)=>tuple.every(k=>a[k]===b[k])
const builtin='builtin.maya.scene.reference-swap@1.1.0',parentRef='zgy.test.receipt.scene-parent@1.0.0',childRef='zgy.test.receipt.scene-child@1.0.0'
const requests=[],errors=[]
let page,browser,server,url
const footer=()=>page.locator('.canvas-footer'),picker=()=>page.locator('[data-insert-picker]')
const node=id=>page.locator('article[data-node-id="'+id+'"]')
const selector=edge=>tuple.map(k=>'[data-edge-'+k+'="'+edge[k]+'"]').join('')
const option=ref=>picker().locator('[data-insert-ref="'+ref+'"]')
const edits=()=>requests.filter(r=>r.action==='edit')
const previews=()=>requests.filter(r=>r.action==='insert-preview')
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const match=(r,action)=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action
const response=action=>page.waitForResponse(r=>match(r,action))
async function ready(){await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled();await settle()}
async function receipt(action,op,status=200){
 const waiting=response(action);await op();const r=await waiting;assert.equal(r.status(),status,await r.text());await ready();return {request:r.request().postDataJSON(),state:await r.json()}
}
async function point(edge){
 return await (await page.waitForFunction(sel=>{
   const el=document.querySelector(sel+' .zgy-gedge__hit'),matrix=el?.getScreenCTM(),len=el?.getTotalLength()
   if(!matrix||!len)return false
   for(let i=20;i<81;i+=3){const p=el.getPointAtLength(len*i/100).matrixTransform(matrix),x=Math.round(p.x),y=Math.round(p.y)
     if([[0,0],[-1,0],[1,0],[0,-1],[0,1]].every(([dx,dy])=>document.elementFromPoint(x+dx,y+dy)===el))return {x,y}}
   return false
 },selector(edge))).jsonValue()
}
async function open(ref,right=true){
 const p=await point(wire),waiting=response('insert-choices')
 if(right)await page.mouse.click(p.x,p.y,{button:'right'});else await page.mouse.dblclick(p.x,p.y)
 const r=await waiting;assert.equal(r.status(),200,await r.text());assert.deepEqual(r.request().postDataJSON().edge,wire)
 const state=await r.json(),chosen=state.choices.find(c=>c.ref===ref);assert.ok(chosen)
 await expect(option(ref)).toBeVisible();return {state,chosen}
}
async function readback(){
 await receipt('load',()=>page.getByRole('button',{name:'重新读取',exact:true}).click())
}
async function undo(before){
 await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())
 const d=await disk();assert.deepEqual(d.graph,before.graph);assert.deepEqual(d.layout,before.layout)
}
function assertSplice(before,after,ops,chosen){
 assert.equal(ops.length,4);assert.deepEqual(ops[0],{kind:'disconnect',...wire})
 const add=ops[1],id=add.id
 assert.equal(add.ref,chosen.ref);assert.equal(add.kind,chosen.source==='installed'?'add-installed':'add')
 if(chosen.source==='installed')assert.equal(add.sha256,chosen.sha256)
 assert.deepEqual(ops.slice(2),[
   {kind:'connect',...wire,target:id,input:chosen.input,replace:false},
   {kind:'connect',...wire,source:id,output:chosen.output,replace:false}])
 assert.equal(after.graph.nodes.length,before.graph.nodes.length+1)
 assert.deepEqual(after.graph.nodes.filter(n=>n.id!==id),before.graph.nodes)
 assert.deepEqual(after.graph.edges,[fanout,...ops.slice(2).map(({kind,replace,...e})=>e)])
 assert.deepEqual(after.layout,before.layout);assert.equal(after.undo.length,before.undo.length+1);assert.equal(after.redo.length,0)
 const inserted=after.graph.nodes.find(n=>n.id===id);assert.equal(inserted.ref,chosen.ref);assert.deepEqual([inserted.x,inserted.y],[add.x,add.y])
 if(chosen.ref===parentRef){
   const refs=after.graph.composites.map(m=>m.module_id+'@'+m.version)
   assert.deepEqual(new Set(refs),new Set([parentRef,childRef]));assert.equal(refs.length,2)
   assert.equal(after.graph.composites.find(m=>m.module_id+'@'+m.version===parentRef).sha256,chosen.sha256)
   assert.ok(Object.keys(inserted.params).length>0,'installed nested defaults fixture must not be empty')
 }
 return id
}
function comparePreview(preview,edit){
 assert.equal(preview.request.action,'insert-preview')
 assert.deepEqual(preview.request.operations,edit.request.operations)
 assert.equal(preview.state.revision,edit.request.revision)
 assert.equal(preview.state.baseRevision,edit.request.revision)
 assert.equal(preview.state.workspace,'maya-blank');assert.deepEqual(preview.state.operations,edit.request.operations)
 assert.deepEqual(preview.state.choice,preview.request.choice)
 assert.equal(edit.state.workspace,'maya-blank');assert.equal(edit.state.baseRevision,edit.request.revision)
 assert.deepEqual(edit.state.operations,edit.request.operations)
 assert.notEqual(edit.state.revision,preview.state.revision)
 for(const k of ['graph','layout','modules','embedded','moduleLibraryConfigured','host','canUndo','canRedo'])assert.deepEqual(preview.state[k],edit.state[k],k)
}
async function insert(ref,right=true){
 const {chosen}=await open(ref,right),before=await disk(),n=edits().length,p=previews().length
 // Capture exact bytes while the real preview has finished and the edit
 // remains impossible until this read-only response is delivered.
 const rawBefore=await raw()
 const intercept=async route=>{
   if(route.request().postDataJSON()?.action!=='insert-preview')return route.continue()
   const real=await route.fetch();assert.equal(real.status(),200,await real.text())
   assert.equal(await raw(),rawBefore,'preview must not persist any graph/history change')
   assert.equal(edits().length,n)
   return route.fulfill({response:real})
 }
 await page.route('**/api/authoring',intercept)
 const waiting=response('insert-preview'),editWaiting=response('edit')
 await option(ref).click()
 const preview=await waiting;assert.equal(preview.status(),200,await preview.text())
 const edit=await editWaiting;assert.equal(edit.status(),200,await edit.text());await page.unroute('**/api/authoring',intercept);await ready()
 const previewReceipt={request:preview.request().postDataJSON(),state:await preview.json()},editReceipt={request:edit.request().postDataJSON(),state:await edit.json()}
 comparePreview(previewReceipt,editReceipt);assert.equal(previews().length,p+1);assert.equal(edits().length,n+1)
 const after=await disk(),id=assertSplice(before,after,editReceipt.request.operations,chosen)
 assert.deepEqual(editReceipt.state.graph,after.graph)
 await expect(node(id)).toBeVisible();await expect(footer()).toContainText('草稿已保存')
 return {before,after,id}
}
async function inspector(edge){
 await node(edge.target).locator('.zgy-gnode__header').click()
 const button=page.getByRole('button',{name:'断开 '+edge.input,exact:true});await expect(button).toBeEnabled();return button
}
async function assertUncertain(n,before,id){
 await expect(footer()).toContainText('断线结果未确认')
 await expect(node(id)).toHaveCount(0);await expect(page.locator(selector(wire))).toHaveCount(1)
 await ready();assert.equal(edits().length,n+1)
 const blocked=await inspector(wire);await blocked.click();await expect(footer()).toContainText('上次断线结果未确认');assert.equal(edits().length,n+1)
 // Another real chooser must not bypass the same workspace lock.
 const stale=async route=>{
   // Return a genuine pre-write choice response, not a synthesized candidate.
   if(route.request().postDataJSON()?.action==='insert-choices')return route.fulfill({status:200,json:before})
   return route.continue()
 }
 await page.route('**/api/authoring',stale)
 const p=await point(wire);await page.mouse.click(p.x,p.y,{button:'right'});await expect(option(builtin)).toBeVisible()
 await option(builtin).click();await expect(footer()).toContainText('上次断线结果未确认');assert.equal(edits().length,n+1)
 await page.unroute('**/api/authoring',stale)
}
try{
 execFileSync(python,['-B','tests/web_insert_receipt_fixture.py',drafts,modules],{cwd:root})
 server=spawn(python,['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',drafts,'--module-directory',modules],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((ok,fail)=>{const timer=setTimeout(()=>fail(Error('server startup timeout')),20000)
   server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);ok(m[0])}})
   server.once('exit',fail);server.once('error',fail)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1600,height:1000}});page.setDefaultTimeout(18000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 page.on('pageerror',e=>errors.push(e.message))
 await page.goto(url);await page.getByRole('button',{name:/空白工作流/}).click();await expect(node('dst')).toBeVisible();await ready();await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()
 // Invalid parameter text on the already selected destination (no
 // selection switch), physical inspector and SVG actions preserve the draft.
 {
   const before=await raw(),n=edits().length,pn=previews().length,q=requests.filter(r=>r.action==='insert-choices').length
   const disconnect=await inspector(wire),inlineInsert=page.getByRole('button',{name:'在线上插入节点',exact:true})
   const field=await invalidFrames(page),invalid='2'
   if(await disconnect.isEnabled())await disconnect.click()
   await expect(field).toHaveValue(invalid);assert.equal(edits().length,n)
   if(await inlineInsert.isEnabled())await inlineInsert.click()
   await expect(picker()).toHaveCount(0);await expect(field).toHaveValue(invalid)
   let pt=await point(wire);await page.mouse.click(pt.x,pt.y,{button:'right'});await expect(picker()).toHaveCount(0)
   pt=await point(wire);await page.mouse.dblclick(pt.x,pt.y);await expect(picker()).toHaveCount(0)
   await expect(field).toHaveValue(invalid);assert.equal(edits().length,n);assert.equal(previews().length,pn)
   assert.equal(requests.filter(r=>r.action==='insert-choices').length,q);assert.equal(await raw(),before)
   await expect(page.getByLabel('结束帧')).toHaveValue('1');await clearInvalidFrames(field);await readback()
 }
 // Real native modal with unsaved annotation: physical attempts at the
 // background inspector / SVG never issue edit or preview, draft stays.
 {
   const before=await raw(),n=edits().length,pn=previews().length,q=requests.filter(r=>r.action==='insert-choices').length
   const disconnect=await inspector(wire),buttonRect=await disconnect.boundingBox(),pt=await point(wire)
   assert.ok(buttonRect)
   await page.getByTestId('create-canvas-note').click()
   const field=page.getByTestId('annotation-input'),value='未保存注释保留'
   await field.fill(value)
   await page.mouse.click(buttonRect.x+buttonRect.width/2,buttonRect.y+buttonRect.height/2)
   await page.mouse.click(pt.x,pt.y,{button:'right'})
   await expect(field).toHaveValue(value);await expect(picker()).toHaveCount(0)
   assert.equal(edits().length,n);assert.equal(previews().length,pn);assert.equal(requests.filter(r=>r.action==='insert-choices').length,q)
   assert.equal(await raw(),before);await page.getByTestId('annotation-cancel').click()
 }
 // Successful builtin and nested installed: exact preview/commit, one
 // atomic undo step, all unaffected fanout, groups/notes and graph pins.
 for(const ref of [builtin,parentRef]){
   const {before,after}=await insert(ref,ref!==builtin)
   await undo(before)
   await receipt('redo',()=>page.getByRole('button',{name:'重做',exact:true}).click())
   assert.deepEqual((await disk()).graph,after.graph);assert.deepEqual((await disk()).layout,after.layout)
   await undo(before)
 }
 // Wrong preview authority or operation echo must not send mutation at all.
 for(const kind of ['old-revision','wrong-operation','wrong-workspace','wrong-host','wrong-choice','old-edge-survives','wrong-old-node','wrong-pin','missing-closure','missing-embedded']){
   const before=await raw(),n=edits().length,pn=previews().length
   const choiceRef=['wrong-pin','missing-closure','missing-embedded'].includes(kind)?parentRef:builtin
   await open(choiceRef)
   const corrupt=async route=>{if(route.request().postDataJSON()?.action!=='insert-preview')return route.continue()
     const real=await route.fetch();assert.equal(real.status(),200);const fake=await real.json()
     if(kind==='old-revision')fake.revision='stored:'+'0'.repeat(64)
     if(kind==='wrong-operation')fake.operations[1].id='unrelated'
     if(kind==='wrong-workspace')fake.workspace='maya-fbx'
     if(kind==='wrong-host')fake.host='blender'
     if(kind==='wrong-choice')fake.choice.sha256='0'.repeat(64)
     if(kind==='old-edge-survives')fake.graph.edges.push(wire)
     if(kind==='wrong-old-node')fake.graph.nodes[0].x+=30
     if(kind==='wrong-pin')fake.graph.composites.find(m=>m.module_id+'@'+m.version===parentRef).sha256='0'.repeat(64)
     if(kind==='missing-closure')fake.graph.composites=fake.graph.composites.filter(m=>m.module_id+'@'+m.version!==childRef)
     if(kind==='missing-embedded')fake.embedded=[]
     return route.fulfill({status:200,json:fake})}
   await page.route('**/api/authoring',corrupt);const r=response('insert-preview');await option(choiceRef).click();assert.equal((await r).status(),200);await ready()
   await expect(footer()).not.toContainText('草稿已保存');assert.equal(previews().length,pn+1);assert.equal(edits().length,n);assert.equal(await raw(),before)
   await page.unroute('**/api/authoring',corrupt);await readback()
 }
 // Passive panel navigation is intentionally allowed while read-only
 // preview waits. Switching away and back invalidates the old interaction.
 {
   const n=edits().length,before=await raw();await open(builtin)
   let release,arrived
   const held=new Promise(r=>release=r),seen=new Promise(r=>arrived=r)
   const delay=async route=>{
     if(route.request().postDataJSON()?.action!=='insert-preview')return route.continue()
     const real=await route.fetch();assert.equal(real.status(),200);arrived();await held
     return route.fulfill({response:real})
   }
   await page.route('**/api/authoring',delay)
   try{
     const waiting=response('insert-preview');await option(builtin).click();await seen
     const panel=page.getByRole('button',{name:'更新管理',exact:true})
     await panel.click();await expect(page.locator('.workbench')).not.toBeVisible()
     await panel.click();await expect(page.locator('.workbench')).toBeVisible()
     release();assert.equal((await waiting).status(),200);await ready()
     assert.equal(edits().length,n);assert.equal(await raw(),before)
   }finally{release();await page.unroute('**/api/authoring',delay)}
 }
 // A competing editor wins AFTER the genuine preview, before the actual
 // mutation. The ordinary CAS must return 409; no rebase/retry or lost edit.
 {
   const n=edits().length,{state:choice}=await open(builtin),before=await disk()
   const token=await page.locator('meta[name="studio-session"]').getAttribute('content')
   let changedBytes=null
   const compete=async route=>{
     if(route.request().postDataJSON()?.action!=='insert-preview')return route.continue()
     const real=await route.fetch();assert.equal(real.status(),200)
     const changed=await page.request.post(new URL('/api/authoring',url).href,{
       headers:{Origin:new URL(url).origin,'X-Studio-Session':token},
       data:{api:1,action:'edit',workspace:'maya-blank',revision:choice.revision,operations:[{kind:'move',id:'sibling',x:590,y:284}]}})
     assert.equal(changed.status(),200,await changed.text());changedBytes=await raw()
     return route.fulfill({response:real})
   }
   await page.route('**/api/authoring',compete);const waiting=response('edit');await option(builtin).click()
   assert.equal((await waiting).status(),409);await ready();await page.unroute('**/api/authoring',compete)
   assert.equal(edits().length,n+1,'only the user-facing CAS once, never a replay')
   assert.equal(await raw(),changedBytes);assert.deepEqual((await disk()).graph.edges,before.graph.edges)
   await readback();await undo(before)
 }
 // Actual preview then actual atomic write; manipulate only the success
 // response. No graph adoption, no repeat, workspace guard; explicit read
 // shows real result and undo restores all old fanout/pins/annotations.
 for(const mode of ['false400','old-graph','old-revision','new-revision','wrong-edge','wrong-params','wrong-layout','wrong-modules','wrong-embedded','wrong-pin','missing-closure','wrong-history']){
   const {state:choices,chosen}=await open(parentRef),before=await disk(),n=edits().length
   let actual,ops
   const corrupt=async route=>{const req=route.request().postDataJSON();if(req?.action!=='edit')return route.continue()
     const real=await route.fetch();assert.equal(real.status(),200,await real.text());actual=await real.json();ops=req.operations
     if(mode==='false400')return route.fulfill({status:400,json:{api:1,message:'test false400 after authoritative write'}})
     const fake=structuredClone(actual),newNode=fake.graph.nodes.find(x=>x.id===ops[1].id)
     if(mode==='old-graph')fake.graph=before.graph
     if(mode==='old-revision')fake.revision=req.revision
     if(mode==='new-revision')fake.revision='new:'+actual.revision.split(':')[1]
     if(mode==='wrong-edge')fake.graph.edges[0]={...wire}
     if(mode==='wrong-params')newNode.params[Object.keys(newNode.params)[0]]='wrong'
     if(mode==='wrong-layout')fake.layout.notes[0].text='wrong'
     if(mode==='wrong-modules')fake.modules.at(-1).label='wrong'
     if(mode==='wrong-embedded')fake.embedded=[]
     if(mode==='wrong-pin')fake.graph.composites.find(m=>m.module_id+'@'+m.version===parentRef).sha256='0'.repeat(64)
     if(mode==='missing-closure')fake.graph.composites=fake.graph.composites.filter(m=>m.module_id+'@'+m.version!==childRef)
     if(mode==='wrong-history')fake.canUndo=false
     return route.fulfill({status:200,json:fake})
   }
   await page.route('**/api/authoring',corrupt);const waiting=response('edit');await option(parentRef).click();assert.equal((await waiting).status(),mode==='false400'?400:200)
   await expect(footer()).toContainText('断线结果未确认');await page.unroute('**/api/authoring',corrupt)
   const committed=await disk(),id=assertSplice(before,committed,ops,chosen);assert.deepEqual(committed.graph,actual.graph)
   await assertUncertain(n,choices,id)
   const sealed=await raw();await readback();assert.equal(await raw(),sealed);await expect(node(id)).toBeVisible();await undo(before)
 }
 // Inspector direct disconnect uses the same strict receipt contract.
 let before=await disk(),button=await inspector(wire),n=edits().length
 const saved=await receipt('edit',()=>button.click())
 assert.deepEqual(saved.request.operations,[{kind:'disconnect',...wire}]);assert.equal(edits().length,n+1)
 let after=await disk();assert.deepEqual(after.graph,{...before.graph,edges:before.graph.edges.filter(e=>!sameWire(e,wire))})
 assert.deepEqual(after.layout,before.layout);assert.equal(after.undo.length,before.undo.length+1)
 await undo(before)
 before=await disk();button=await inspector(wire);n=edits().length
 const badInspector=async route=>{if(route.request().postDataJSON()?.action!=='edit')return route.continue()
   const real=await route.fetch();assert.equal(real.status(),200);const fake=await real.json();fake.graph=before.graph
   return route.fulfill({status:200,json:fake})}
 await page.route('**/api/authoring',badInspector);const pending=response('edit');await button.click();assert.equal((await pending).status(),200)
 await expect(footer()).toContainText('断线结果未确认');await page.unroute('**/api/authoring',badInspector);await expect(page.locator(selector(wire))).toHaveCount(1)
 await (await inspector(wire)).click();await expect(footer()).toContainText('上次断线结果未确认');assert.equal(edits().length,n+1)
 after=await disk();assert.deepEqual(after.graph,{...before.graph,edges:before.graph.edges.filter(e=>!sameWire(e,wire))});await readback();await undo(before)
 assert.deepEqual(errors,[])
 console.log('PASS: builtin + exact installed nested pin/default/metadata, bad preview no mutation, actual malformed commit receipts no repeat, reload and one undo; Inspector exact receipt guard.')
}finally{
 await browser?.close();if(server&&server.exitCode===null&&server.signalCode===null){const done=once(server,'exit');server.kill();await done.catch(()=>{})}
 await rm(temp,{recursive:true,force:true})
}
