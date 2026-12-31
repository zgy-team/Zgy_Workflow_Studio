// Real production dist, native select and real Python CAS. Synthetic graph,
// no DCC execution. Explicit topology selection plan, not global layout.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-topology-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),audit=join(tmp,'atomic.log')
const dist=resolve(process.env.STUDIO_TOPOLOGY_DIST||join(root,'desktop/web/dist'))
let server,browser,page,url
const requests=[],errors=[]
const smallId='maya-fbx',largeId='maya-camera'
const file=id=>join(drafts,id,'workspace.json'),raw=id=>readFile(file(id),'utf8'),disk=async id=>JSON.parse(await raw(id))
const writes=async()=> (await readFile(audit,'utf8')).trim().split('\n').filter(Boolean)
const mutations=()=>requests.filter(r=>['edit','layout','undo','redo','gesture-commit'].includes(r.action))
const mark=async id=>({raw:await raw(id),writes:(await writes()).length,mutations:mutations().length,requests:requests.length})
const snapshot=d=>({graph:d.graph,layout:d.layout})
const sort=ids=>[...new Set(ids)].sort()
const area=()=>page.locator('.viewport'),tool=()=>page.getByTestId('selection-arrange'),option=()=>tool().locator('option[value="topology"]')
const header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header'),footer=()=>page.locator('.canvas-footer')
const selected=()=>page.locator('article[data-node-id][aria-selected="true"]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
const camera=()=>area().evaluate(v=>({style:v.querySelector('.workspace').style.transform,scrollLeft:v.scrollLeft,scrollTop:v.scrollTop}))
const near=(a,b,msg,tol=.12)=>assert.ok(Math.abs(a-b)<=tol,JSON.stringify({a,b,msg,tol}))
async function equalSelection(ids){await page.waitForFunction(expected=>JSON.stringify([...document.querySelectorAll('article[data-node-id][aria-selected="true"]')].map(n=>n.dataset.nodeId).sort())===JSON.stringify(expected),sort(ids));assert.deepEqual(await selected(),sort(ids))}
async function choose(ids){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']});await equalSelection(ids)}
async function selectAll(ids){await area().focus();await page.keyboard.press('Control+a');await equalSelection(ids)}
// Native selectOption dispatches synthetic change in Chromium; topology
// is an explicit trusted user command. End selects the last enabled option.
async function invokeTopology(){await expect(option()).toBeEnabled();await tool().focus();await tool().press('End')}
async function fit(){await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()}
async function reload(){const waiting=response('load');await page.getByRole('button',{name:'重新读取',exact:true}).click();assert.equal((await waiting).status(),200);await ready();await settle()}
async function unchanged(id,m){await settle();assert.equal(await raw(id),m.raw);assert.equal((await writes()).length,m.writes);assert.equal(mutations().length,m.mutations);assert.deepEqual(requests.slice(m.requests),[])}
async function receipt(action,id,fn){
 const m=await mark(id),r=response(action);await fn();const res=await r;assert.equal(res.status(),200,await res.text());await ready();await settle()
 assert.equal(mutations().length,m.mutations+1);assert.deepEqual((await writes()).slice(m.writes),[id])
 const after=await disk(id),value=await res.json();assert.deepEqual(snapshot(value),snapshot(after));return {request:res.request().postDataJSON(),after}
}
async function history(action,id,expected){const r=await receipt(action,id,()=>page.getByRole('button',{name:action==='undo'?'撤销':'重做',exact:true}).click());assert.deepEqual(snapshot(r.after),snapshot(expected))}
async function seed(id,graph,layout){await mkdir(join(drafts,id),{recursive:true});await writeFile(file(id),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))}
async function geometry(){
 return page.evaluate(()=>{
   const w=document.querySelector('.workspace'),z=new DOMMatrix(w.style.transform).a,origin=w.getBoundingClientRect(),logical=v=>Math.round(v/z*64)/64
   const rows={}
   for(const e of w.querySelectorAll('article[data-node-id]')){
     const r=e.getBoundingClientRect(),m=new DOMMatrix(getComputedStyle(e).transform)
     rows[e.dataset.nodeId]={x:m.e,y:m.f,width:logical(r.width),height:logical(r.height),domX:logical(r.x-origin.x),domY:logical(r.y-origin.y)}
   }
   const furniture=[...w.querySelectorAll('.canvas-note,[data-testid="group-label"]')].map(e=>{const r=e.getBoundingClientRect();return {id:e.dataset.annotationId||e.closest('.visual-group')?.dataset.annotationId,x:logical(r.x-origin.x),y:logical(r.y-origin.y),width:logical(r.width),height:logical(r.height),text:e.textContent}})
   const paths=[...w.querySelectorAll('[data-insert-edge]')].map(e=>({id:e.getAttribute('data-insert-edge'),source:e.dataset.edgeSource,target:e.dataset.edgeTarget,d:e.querySelector('.zgy-gedge__hit').getAttribute('d')}))
   return {rows,furniture,paths,z}
 })
}
function disjoint(a,b,gap=0){return a.x+a.width+gap<=b.x+.12||b.x+b.width+gap<=a.x+.12||a.y+a.height+gap<=b.y+.12||b.y+b.height+gap<=a.y+.12}
// Independent contract oracle uses actual DOM measured extents, and fixed
// known DAG rank map supplied by this fixture (not the production planner).
function assertLayout(before,after,components,ranks,allGraph){
 const ids=Object.keys(ranks),old=before.rows,newRows=after.rows,minX=Math.min(...ids.map(id=>old[id].x)),minY=Math.min(...ids.map(id=>old[id].y))
 const maxRank=Math.max(...Object.values(ranks)),cols=[minX]
 for(let r=1;r<=maxRank;r++)cols[r]=cols[r-1]+Math.max(...ids.filter(i=>ranks[i]===r-1).map(i=>old[i].width))+96
 const componentOrder=components.slice().sort((a,b)=>Math.min(...a.map(i=>old[i].y))-Math.min(...b.map(i=>old[i].y))||Math.min(...a.map(i=>old[i].x))-Math.min(...b.map(i=>old[i].x))||sort(a)[0].localeCompare(sort(b)[0]))
 let y=minY
 for(const component of componentOrder){
   let bottom=y
   for(let r=0;r<=maxRank;r++){
     const layer=component.filter(i=>ranks[i]===r).sort((a,b)=>old[a].y-old[b].y||old[a].x-old[b].x||a.localeCompare(b));let ly=y
     for(const id of layer){
       near(newRows[id].x,cols[r],'rank column '+id);near(newRows[id].y,ly,'rank lane '+id)
       near(newRows[id].domX,newRows[id].x,'real DOM x '+id);near(newRows[id].domY,newRows[id].y,'real DOM y '+id)
       bottom=Math.max(bottom,ly+old[id].height);ly+=old[id].height+56
     }
   }
   y=bottom+96
 }
 for(const id of ids)for(const j of ids)if(id!==j)assert.ok(disjoint(newRows[id],newRows[j]),'selected overlap '+id+' '+j)
 for(const id of Object.keys(old))if(!ids.includes(id)){
   assert.deepEqual(newRows[id],old[id],'unselected node changed '+id)
   for(const s of ids)assert.ok(disjoint(newRows[id],newRows[s],8),'unselected collision '+id+' '+s)
 }
 for(const e of allGraph.edges)if(ids.includes(e.source)&&ids.includes(e.target))assert.ok(newRows[e.target].x>newRows[e.source].x+newRows[e.source].width,'edge direction reversed '+e.source+' '+e.target)
 assert.deepEqual(after.furniture.filter(x=>before.furniture.some(b=>b.id===x.id)&&x.id.startsWith('note')),before.furniture.filter(x=>x.id.startsWith('note')))
 const previous=new Map(before.paths.map(e=>[e.id,e.d]))
 for(const e of after.paths)if(!ids.includes(e.source)&&!ids.includes(e.target))assert.equal(e.d,previous.get(e.id))
}
async function arrange(id,ids,components,ranks){
 const before=await disk(id),old=await geometry(),view=await camera()
 await equalSelection(ids);await expect(option()).toBeEnabled()
 const saved=await receipt('edit',id,()=>invokeTopology())
 const ops=saved.request.operations
 assert.ok(ops.length>=1&&ops.length<=ids.length);assert.deepEqual(ops.map(o=>o.id),sort(ops.map(o=>o.id)))
 assert.ok(ops.every(o=>o.kind==='move'&&ids.includes(o.id)));assert.equal(new Set(ops.map(o=>o.id)).size,ops.length)
 const expected=structuredClone(before);for(const op of ops){const n=expected.graph.nodes.find(n=>n.id===op.id);n.x=op.x;n.y=op.y}
 assert.deepEqual(snapshot(saved.after),snapshot(expected));assert.deepEqual(saved.after.layout,before.layout);assert.deepEqual(saved.after.graph.edges,before.graph.edges)
 await equalSelection(ids);assert.deepEqual(await camera(),view)
 const after=await geometry();assertLayout(old,after,components,ranks,before.graph)
 // Repeat the already-arranged command, even with same selection, is no-op.
 const m=await mark(id);await invokeTopology();await settle();await unchanged(id,m);assert.deepEqual(await camera(),view)
 await history('undo',id,before);await history('redo',id,saved.after);await history('undo',id,before)
 return saved
}
try{
 const template=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const g=structuredClone(template),positions={source:[400,350],output:[0,650],frames:[750,100],result:[1100,500]}
 for(const n of g.nodes)[n.x,n.y]=positions[n.id]
 // A separate weak component, a fixed unselected obstacle. Use actual
 // typed Scene source and reference-pass module, no execution/paths.
 g.nodes.push({...structuredClone(g.nodes.find(n=>n.id==='source')),id:'source2',x:0,y:1100},
  {id:'swap1',ref:'builtin.maya.scene.reference-swap@1.1.0',params:{node:'',source:'',namespace:'',path:''},x:700,y:1230},
  {id:'swap2',ref:'builtin.maya.scene.reference-swap@1.1.0',params:{node:'',source:'',namespace:'',path:''},x:380,y:1120},
  {...structuredClone(g.nodes.find(n=>n.id==='output')),id:'fixed',x:1700,y:1000})
 g.edges.push({source:'source2',output:'scene',target:'swap1',input:'scene'},{source:'swap1',output:'scene',target:'swap2',input:'scene'})
 const layout={groups:[{id:'group_main',title:'选区分组',nodeIds:['source','frames','result']},{id:'group_fixed',title:'固定分组标题',nodeIds:['fixed']}],notes:[{id:'note_safe',text:'不允许挪动标注',x:1900,y:1300}]}
 await seed(smallId,g,layout)
 const large={schema:2,name:'64 节点拓扑排列基准',nodes:[],edges:[],composites:[]}
 const largeComponents=[],largeRanks={}
 for(let i=0;i<16;i++){
   const prefix='g'+String(i).padStart(2,'0')+'_',offsetX=i%4*1000,offsetY=Math.floor(i/4)*840
   largeComponents.push(template.nodes.map(n=>prefix+n.id))
   for(const n of template.nodes){const [x,y]=({source:[550,310],output:[20,10],frames:[680,535],result:[290,210]})[n.id]
     large.nodes.push({...n,id:prefix+n.id,x:offsetX+x,y:offsetY+y});largeRanks[prefix+n.id]=({source:0,output:1,frames:1,result:2})[n.id]}
   for(const e of template.edges)large.edges.push({...e,source:prefix+e.source,target:prefix+e.target})
 }
 assert.equal(large.nodes.length,64);assert.equal(large.edges.length,80)
 await seed(largeId,large,{groups:[{id:'group_all',title:'所有选中的合法图',nodeIds:large.nodes.map(n=>n.id)}],notes:[{id:'note_large',text:'独立注释',x:3200,y:7000}]})
 await writeFile(audit,'')
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.abspath(sys.argv[2])
def audit(event,args):
    if event=='os.rename' and isinstance(args[1],(str,bytes)):
        target=os.path.abspath(os.fsdecode(args[1]))
        if os.path.basename(target)=='workspace.json' and os.path.dirname(os.path.dirname(target))==base:
            with open(sys.argv[4],'a',encoding='utf8') as log: log.write(os.path.basename(os.path.dirname(target))+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print('http://127.0.0.1:%d/'%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:Number(process.env.STUDIO_TOPOLOGY_DPR||1)});page.setDefaultTimeout(30000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 await page.goto(url);await expect(header('fixed')).toBeVisible();await ready();await settle();await fit()
 const token=await page.locator('meta[name="studio-session"]').getAttribute('content'),origin=new URL(url).origin
 const external=(action,extra={})=>page.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:{api:1,action,workspace:smallId,...extra}})
 async function externalState(){const r=await external('load');assert.equal(r.status(),200);return r.json()}
 // A one-node or disconnected two-node selection has no induced edge.
 await choose(['source']);await expect(tool()).toBeDisabled()
 await choose(['output','frames']);await expect(option()).toBeDisabled()
 // Real normal minimum two-node layout, fixed other graph elements.
 await choose(['source','output'])
 // A DOM-dispatched untrusted event is not user authorization. It must
 // neither move the graph nor enqueue a real authoring request.
 const synthetic=await mark(smallId),synthView=await camera()
 await expect(option()).toBeEnabled();await tool().evaluate(e=>{e.value='topology';e.dispatchEvent(new Event('change',{bubbles:true}));e.value=''})
 await unchanged(smallId,synthetic);assert.deepEqual(await camera(),synthView)
 // Real node DOM dimensions can change after the first planning read but
 // before the CAS guard. Observe the actual browser reads and mutate one
 // CSS width between those phases; never forge a returned DOMRect.
 const resizeMark=await mark(smallId),resizeView=await camera()
 await page.evaluate(()=>{
   const native=Element.prototype.getBoundingClientRect,target=document.querySelector('article[data-node-id="source"]'),old=target.style.getPropertyValue('width'),priority=target.style.getPropertyPriority('width')
   let armed=false,changed=false;const reads=[]
   const arm=e=>{if(e.isTrusted&&e.target?.matches('[data-testid="selection-arrange"]')&&e.target.value==='topology')armed=true}
   window.addEventListener('change',arm,true)
   Element.prototype.getBoundingClientRect=function(...args){
     const r=native.apply(this,args)
     if(armed&&this===target){reads.push({width:r.width,changed})
       if(reads.length===1)queueMicrotask(()=>{target.style.setProperty('width','312px','important');changed=true})
     }
     return r
   }
   window.__topologyResizeProbe={read:()=>({armed,changed,reads:[...reads]}),restore:()=>{
     Element.prototype.getBoundingClientRect=native;window.removeEventListener('change',arm,true)
     if(old)target.style.setProperty('width',old,priority);else target.style.removeProperty('width')
     delete window.__topologyResizeProbe
   }}
 })
 try{
   await invokeTopology();await page.waitForFunction(()=>{const p=window.__topologyResizeProbe?.read();return p?.armed&&p.changed&&p.reads.some((r,i)=>i>0&&r.changed&&Math.abs(r.width-p.reads[0].width)>1)})
   await settle();const p=await page.evaluate(()=>window.__topologyResizeProbe.read())
   assert.ok(p.reads.some((r,i)=>i>0&&r.changed&&Math.abs(r.width-p.reads[0].width)>1),JSON.stringify(p))
   await expect(footer()).toContainText('节点或标注外框已改变，未提交排列')
   await unchanged(smallId,resizeMark);assert.deepEqual(await camera(),resizeView)
 }finally{await page.evaluate(()=>window.__topologyResizeProbe?.restore());await settle()}
 await arrange(smallId,['source','output'],[['source','output']],{source:0,output:1})
 // Full diamond branch/merge, weak component appended in a separate lane.
 const main=['source','output','frames','result'],second=['source2','swap1','swap2'],all=[...main,...second]
 await choose(all);await arrange(smallId,all,[main,second],{source:0,output:1,frames:1,result:2,source2:0,swap1:1,swap2:2})
 // Actual fixed note blocks the calculated output target, not an empty
 // synthetic error. External legitimate note move then explicit readback.
 let st=await externalState()
 let r=await external('layout',{revision:st.revision,operation:{kind:'move-note',id:'note_safe',x:355,y:420}})
 assert.equal(r.status(),200);st=await r.json();await reload();await choose(['source','output'])
 let m=await mark(smallId),v=await camera();await expect(option()).toBeEnabled();await invokeTopology()
 await expect(footer()).toContainText('重叠');await unchanged(smallId,m);assert.deepEqual(await camera(),v)
 r=await external('layout',{revision:st.revision,operation:{kind:'move-note',id:'note_safe',x:1900,y:1300}})
 assert.equal(r.status(),200);await reload()
 // Another real obstacle: fixed unselected node and its group label lie on
 // the source target. The original source header remains independently hit.
 st=await externalState();r=await external('edit',{revision:st.revision,operations:[{kind:'move',id:'fixed',x:10,y:350}]})
 assert.equal(r.status(),200);st=await r.json();await reload();await choose(['source','output'])
 m=await mark(smallId);v=await camera();await expect(option()).toBeEnabled();await invokeTopology()
 await expect(footer()).toContainText('重叠');await unchanged(smallId,m);assert.deepEqual(await camera(),v)
 r=await external('edit',{revision:st.revision,operations:[{kind:'move',id:'fixed',x:1700,y:1000}]})
 assert.equal(r.status(),200);await reload()
 // Cycles cannot be persisted through real graph validation. Inject only a
 // malformed LOAD response for the separate UI rejection oracle.
 st=await externalState();m=await mark(smallId)
 const cycleOps=[{kind:'disconnect',source:'source2',output:'scene',target:'swap1',input:'scene'},{kind:'connect',replace:false,source:'swap2',output:'scene',target:'swap1',input:'scene'}]
 r=await external('edit',{revision:st.revision,operations:cycleOps});assert.equal(r.status(),400);assert.match((await r.json()).message,/cycle|循环/i);assert.equal(await raw(smallId),m.raw);assert.equal((await writes()).length,m.writes)
 const malformed=async route=>{
   if(route.request().postDataJSON()?.action!=='load')return route.continue()
   const actual=await route.fetch();assert.equal(actual.status(),200);const state=await actual.json()
   state.graph.edges=state.graph.edges.filter(e=>!(e.source==='source2'&&e.target==='swap1'))
   state.graph.edges.push({source:'swap2',output:'scene',target:'swap1',input:'scene'})
   return route.fulfill({status:200,json:state})
 }
 await page.route('**/api/authoring',malformed);await reload();await page.unroute('**/api/authoring',malformed)
 await choose(['swap1','swap2']);m=await mark(smallId);await expect(option()).toBeDisabled();await settle();await unchanged(smallId,m);await reload()
 // Real conflicting external revision. No auto-load, retry or optimistic
 // position overwrite; explicit readback required.
 await choose(['source','output']);st=await externalState();r=await external('edit',{revision:st.revision,operations:[{kind:'rename',name:'另一个客户端的实际修改'}]})
 assert.equal(r.status(),200);m=await mark(smallId);v=await camera();const conflict=response('edit');await invokeTopology();assert.equal((await conflict).status(),409)
 await expect(footer()).toContainText('不会自动重发');await ready();await settle();await expect(option()).toBeDisabled()
 assert.equal(await raw(smallId),m.raw);assert.equal((await writes()).length,m.writes);assert.equal(mutations().length,m.mutations+1);assert.deepEqual(requests.slice(m.requests).map(p=>p.action),['edit']);assert.deepEqual(await camera(),v)
 // A 200 wrong-host or malformed readback is not authority to clear the
 // blocked workspace. Real authorized load fetched, only response forged.
 for(const bad of ['wrong-host','invalid-shape']){
   const blocked=await mark(smallId),oldUI=await geometry()
   const corrupt=async route=>{
     if(route.request().postDataJSON()?.action!=='load')return route.continue()
     const actual=await route.fetch();assert.equal(actual.status(),200);const state=await actual.json()
     if(bad==='wrong-host')state.host='blender';else state.graph.nodes=null
     return route.fulfill({status:200,json:state})
   }
   await page.route('**/api/authoring',corrupt)
   try{await reload();await expect(footer()).toContainText('节点排列读回未确认，保留当前画布');await expect(option()).toBeDisabled();assert.deepEqual((await geometry()).rows,oldUI.rows)
     assert.equal(await raw(smallId),blocked.raw);assert.equal((await writes()).length,blocked.writes);assert.equal(mutations().length,blocked.mutations)
     assert.equal(requests.slice(blocked.requests).filter(p=>p.action==='load').length,1)
     assert.ok(requests.slice(blocked.requests).every(p=>p.action==='load'),'malformed readback must not proceed to catalog or write')
   }finally{await page.unroute('**/api/authoring',corrupt)}
 }
 await reload();await expect(page.locator('.canvas-toolbar')).toContainText('另一个客户端的实际修改')
 await choose(['source','output']);await expect(option()).toBeEnabled()
 // Real persisted success, forged unrelated node in the 200 receipt. The
 // candidate must reject this as unknown and keep original UI until readback.
 await choose(['source','output']);const prior=await disk(smallId),priorUI=await geometry();m=await mark(smallId);v=await camera()
 const forged=async route=>{if(route.request().postDataJSON()?.action!=='edit')return route.continue();const actual=await route.fetch();assert.equal(actual.status(),200);const state=await actual.json();state.graph.nodes.find(n=>n.id==='fixed').x+=33;return route.fulfill({status:200,json:state})}
 await page.route('**/api/authoring',forged);const ack=response('edit');await invokeTopology();assert.equal((await ack).status(),200)
 await expect(footer()).toContainText('不会自动重发');await ready();await page.unroute('**/api/authoring',forged);await expect(option()).toBeDisabled()
 assert.equal((await writes()).length,m.writes+1);assert.equal(mutations().length,m.mutations+1);assert.deepEqual(requests.slice(m.requests).map(p=>p.action),['edit'])
 assert.deepEqual((await geometry()).rows,priorUI.rows);assert.deepEqual(await camera(),v)
 const real=await disk(smallId);assert.equal(real.graph.nodes.find(n=>n.id==='fixed').x,prior.graph.nodes.find(n=>n.id==='fixed').x)
 // Interleaved frame and topology gates share the same real graph but
 // neither readback may silently discard an unrelated scoped draft.
 const frameEditor=()=>page.getByTestId('frame-range-editor'),frameMode=()=>frameEditor().getByLabel('时间范围来源'),firstFrame=()=>frameEditor().getByLabel('起始帧'),lastFrame=()=>frameEditor().getByLabel('结束帧')
 async function showFrame(){await choose(['frames']);await expect(frameEditor()).toBeVisible()}
 async function frameValues(a,b){await expect(firstFrame()).toHaveValue(String(a));await expect(lastFrame()).toHaveValue(String(b))}
 await showFrame();assert.equal(await frameMode().inputValue(),'scene')
 await frameMode().focus();await frameMode().press('End');await firstFrame().fill('99');await lastFrame().fill('1')
 await frameValues(99,1);await expect(frameEditor()).toContainText('结束帧不能小于起始帧')
 // Topology-only block does not grant permission to discard invalid frame.
 m=await mark(smallId);await choose(['source','output']);await expect(option()).toBeDisabled()
 await tool().evaluate(e=>{e.value='topology';e.dispatchEvent(new Event('change',{bubbles:true}));e.value=''})
 await page.getByRole('button',{name:'重新读取',exact:true}).click()
 await expect(footer()).toContainText('未保存的时间范围');await unchanged(smallId,m)
 await showFrame();await frameValues(99,1);await expect(frameEditor()).toContainText('结束帧不能小于起始帧')
 // The first real arrangement already advanced the disk revision. A distinct
 // user-authorized frame CAS now receives real 409; no automatic replay/load.
 await firstFrame().fill('12');await lastFrame().fill('23');m=await mark(smallId)
 const frameConflict=response('edit');await lastFrame().press('Enter');const frame409=await frameConflict
 assert.equal(frame409.status(),409);assert.deepEqual(frame409.request().postDataJSON().operations,[{kind:'params',id:'frames',values:{frames:[12,23]}}])
 await ready();await expect(frameEditor()).toContainText('上次保存未确认');await frameValues(12,23)
 assert.equal(await raw(smallId),m.raw);assert.equal((await writes()).length,m.writes);assert.equal(mutations().length,m.mutations+1);assert.deepEqual(requests.slice(m.requests).map(p=>p.action),['edit'])
 // Both blocks present. Each forged load comes from an actual server response.
 // Wrong host and malformed node shape cannot clear either gate or scope.
 for(const bad of ['wrong-host','invalid-shape']){
   const blocked=await mark(smallId),ui=await geometry()
   const corrupt=async route=>{
     if(route.request().postDataJSON()?.action!=='load')return route.continue()
     const actual=await route.fetch();assert.equal(actual.status(),200);const state=await actual.json()
     if(bad==='wrong-host')state.host='blender';else state.graph.nodes=null
     return route.fulfill({status:200,json:state})
   }
   await page.route('**/api/authoring',corrupt)
   try{
     await reload();await expect(footer()).toContainText('节点排列读回未确认，保留当前画布');await frameValues(12,23)
     await expect(frameEditor()).toContainText('上次保存未确认')
     assert.deepEqual((await geometry()).rows,ui.rows);assert.equal(await raw(smallId),blocked.raw)
     assert.equal((await writes()).length,blocked.writes);assert.equal(mutations().length,blocked.mutations)
     assert.deepEqual(requests.slice(blocked.requests).map(p=>p.action),['load'])
     await choose(['source','output']);await expect(option()).toBeDisabled();await showFrame();await frameValues(12,23)
     const noRetry=await mark(smallId);await lastFrame().press('Enter');await unchanged(smallId,noRetry)
   }finally{await page.unroute('**/api/authoring',corrupt)}
 }
 await reload();await showFrame();await frameValues(12,23);await expect(frameEditor()).toContainText('上次保存未确认')
 const reread=await geometry();for(const n of real.graph.nodes){near(reread.rows[n.id].x,n.x,'readback x');near(reread.rows[n.id].y,n.y,'readback y')}
 // A confirmed topology snapshot still does not authorize an implicit frame
 // replay. Genuine user edits can apply exactly once after valid readback.
 await choose(['source','output']);await expect(option()).toBeDisabled();await showFrame()
 await lastFrame().fill('24');const frameSave=await receipt('edit',smallId,()=>lastFrame().press('Enter'))
 assert.deepEqual(frameSave.after.graph.nodes.find(n=>n.id==='frames').params.frames,[12,24])
 const wantFrame=structuredClone(real);wantFrame.graph.nodes.find(n=>n.id==='frames').params.frames=[12,24]
 assert.deepEqual(snapshot(frameSave.after),snapshot(wantFrame));await frameValues(12,24)
 await expect(frameEditor()).not.toContainText('上次保存未确认')
 await history('undo',smallId,real);await history('undo',smallId,prior)
 // Exact topology receipt is accepted even if the update page is open when
 // the admitted real server CAS finishes. Never resend or mislabel as unknown.
 await choose(['source','output']);m=await mark(smallId)
 let release,arrive
 const arrived=new Promise(r=>arrive=r),held=new Promise(r=>release=r)
 const delay=async route=>{
   if(route.request().postDataJSON()?.action!=='edit')return route.continue()
   const actual=await route.fetch();assert.equal(actual.status(),200);arrive();await held;return route.fulfill({response:actual})
 }
 await page.route('**/api/authoring',delay)
 try{
   const exact=response('edit');await invokeTopology();await arrived
   assert.equal((await writes()).length,m.writes+1)
   await page.getByRole('button',{name:'更新管理',exact:true}).click();await expect(page.getByRole('button',{name:'关闭',exact:true})).toBeVisible()
   release();assert.equal((await exact).status(),200)
   await page.getByRole('button',{name:'关闭',exact:true}).click();await expect(area()).toBeVisible();await ready();await settle()
   await expect(footer()).toContainText('草稿已保存');assert.deepEqual(requests.slice(m.requests).map(p=>p.action),['edit'])
   assert.equal((await writes()).length,m.writes+1);assert.equal(mutations().length,m.mutations+1)
   const accepted=await disk(smallId),ui=await geometry()
   for(const n of accepted.graph.nodes){near(ui.rows[n.id].x,n.x,'passive ACK x');near(ui.rows[n.id].y,n.y,'passive ACK y')}
   await choose(['source','output']);await expect(option()).toBeEnabled()
 }finally{release();await page.unroute('**/api/authoring',delay)}
 await history('undo',smallId,prior)
 // 64 nodes: normal native select-all + maximum legal topology operation.
 // Node count and true diagram edges are actual DOM from the real service.
 await page.getByRole('button',{name:/镜头拍屏/}).click();await expect(page.locator('.templates button.active')).toContainText(/镜头拍屏/);await ready();await settle()
 await expect(page.locator('article[data-node-id]')).toHaveCount(64);await expect(page.locator('.zgy-gedge')).toHaveCount(80)
 const ids=large.nodes.map(n=>n.id);await selectAll(ids);await arrange(largeId,ids,largeComponents,largeRanks)
 assert.deepEqual(errors,[])
 console.log('PASS real topology 2/64, measured geometry/weak components, collision/cycle no writes, exact CAS/undo/redo, real 409 and forged success no replay.')
}finally{
 await browser?.close()
 if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(tmp,{recursive:true,force:true})
}
