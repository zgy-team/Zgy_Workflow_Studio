// DIAGNOSTIC ONLY: actual active ordinary node drag cancellation on .125.
// Observe old selection and inspector focus, never assume they were lost.
// Candidate mode (STUDIO_NODE_CANCEL_EXPECT_RESTORE=1) requires full restore.
// All scenes/history are synthetic. No DCC process or user workspace.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createHash} from 'node:crypto'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-active-node-cancel-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),file=join(drafts,'maya-fbx','workspace.json'),audit=join(tmp,'replacements.log')
const dist=resolve(process.env.STUDIO_NODE_CANCEL_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_NODE_CANCEL_DPR||1),py=process.env.STUDIO_PYTHON||'python'
assert.ok([1,2].includes(dpr))
let server,browser,page
const calls=[],errors=[],unexpected=[],observations=[],requestRecords=new Map(),key='__STUDIO_TEST_ONLY_ACTIVE_CANCEL_NATIVE_EVENTS__'
const button=name=>page.getByRole('button',{name,exact:true}),header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header'),area=()=>page.locator('.viewport')
const ready=()=>expect(button('刷新模块库')).toBeEnabled()
const redraw=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const matrix=()=>page.locator('.workspace').evaluate(el=>{const t=new DOMMatrixReadOnly(getComputedStyle(el).transform);return {x:t.e,y:t.f,z:t.a}})
const selected=()=>page.locator('article[data-node-id][aria-selected=true]').evaluateAll(nodes=>nodes.map(n=>n.dataset.nodeId).sort())
const positions=()=>page.locator('article[data-node-id]').evaluateAll(nodes=>Object.fromEntries(nodes.map(n=>{const r=n.getBoundingClientRect();return [n.dataset.nodeId,{x:r.left+r.width/2,y:r.top+r.height/2}]})))
const native=()=>page.evaluate(k=>window[k].slice(),key),reset=()=>page.evaluate(k=>window[k].length=0,key)
const near=(a,b,t=.5,label='')=>assert.ok(Math.abs(a-b)<t,`${label} actual ${a}, expected ${b}`)
const hash=b=>createHash('sha256').update(b).digest('hex')
const writes=async()=> (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const disk=()=>readFile(file),actions=m=>calls.slice(m.at).map(r=>r.action)
const wait=async(fn,label,timeout=20000)=>{const start=Date.now();while(Date.now()-start<timeout){if(await fn())return;await new Promise(r=>setTimeout(r,25))}throw Error('wait timeout '+label)}
function readScope(){return calls.map(r=>({method:r.method,action:r.action,status:r.status,done:r.done}))}
async function mark(){await redraw();const bytes=await disk();return {at:calls.length,bytes,doc:JSON.parse(bytes),writes:await writes(),selected:await selected(),camera:await matrix(),positions:await positions(),edges:await edges(),focus:await focus()}}
async function fit(){await button('适应画布').click();await redraw()}
async function chooseMembers(ids){
 if(ids.length){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']})}
 else{
  const point=await area().evaluate(el=>{const r=el.getBoundingClientRect();for(let y=1;y<10;y++)for(let x=1;x<10;x++){const p={x:Math.round(r.left+r.width*x/10),y:Math.round(r.top+r.height*y/10)};if(document.elementFromPoint(p.x,p.y)===el)return p}throw Error('no real blank canvas hit')})
  await page.mouse.click(point.x,point.y)
 }
 await redraw();assert.deepEqual(await selected(),[...ids].sort())
}
const focus=async()=>{const row=page.locator('.inspector .ref-label').first();return await row.count()?row.textContent():null}
const edges=()=>page.locator('[data-edge-source][data-edge-target]').evaluateAll(es=>es.map(e=>{
 const tuple=['source','output','target','input'].map(k=>e.getAttribute('data-edge-'+k))
 const paths=[...e.querySelectorAll('path')].map(p=>p.getAttribute('d'))
 return {tuple,paths}
}).sort((a,b)=>JSON.stringify(a.tuple).localeCompare(JSON.stringify(b.tuple))))
async function witness(m){
 assert.deepEqual(await disk(),m.bytes,'whole graph/history bytes retained')
 assert.deepEqual(await writes(),m.writes,'zero atomic disk writes')
 assert.deepEqual(actions(m),[],'zero API traffic after measurement start')
 assert.deepEqual(await matrix(),m.camera,'independent camera stays fixed')
 assert.deepEqual(await positions(),m.positions,'all node projections restored')
 assert.deepEqual(await edges(),m.edges,'all rendered semantic paths restored')
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
}
async function headerHit(id){return header(id).evaluate(el=>{
 const r=el.getBoundingClientRect()
 for(const fx of [.36,.48,.24,.61])for(const fy of [.45,.38,.60]){
  const x=Math.round(r.left+r.width*fx),y=Math.round(r.top+r.height*fy),hit=document.elementFromPoint(x,y)
  if(hit&&el.contains(hit)&&!hit.closest('button,input,label,select,textarea,a'))return{x,y}
 }
 throw Error('no native non-control header hit')
})}
async function bodyHit(id){
 return page.locator('article[data-node-id="'+id+'"]').evaluate(el=>{
  const body=el.getBoundingClientRect(),head=el.querySelector('header').getBoundingClientRect()
  for(let y=Math.ceil(head.bottom)+2;y<body.bottom-2;y+=3)for(const fx of [.5,.42,.58,.36,.64,.25,.75]){
   const x=Math.round(body.left+body.width*fx),hit=document.elementFromPoint(x,y)
   if(hit&&el.contains(hit)&&!hit.closest('.zgy-gnode__header,button,input,label,select,textarea,a,[data-port-id], [role=button], [contenteditable=true]'))
    return{x,y}
  }
  throw Error('no real nonheader/noncontrol body hit')
 })
}
async function focused(id,doc){assert.equal(await focus(),id===null?null:doc.graph.nodes.find(n=>n.id===id).ref)}
async function activeDrag(id,m,ids,dx=28,dy=17){
 const p=await headerHit(id);await page.mouse.move(p.x,p.y);await reset()
 await page.mouse.down({button:'left'})
 await page.mouse.move(p.x+dx,p.y+dy,{steps:5});await redraw()
 const rows=await native(),down=rows.find(e=>e.type==='pointerdown'),moves=rows.filter(e=>e.type==='pointermove')
 assert(down?.trusted&&down.primary&&down.pointerType==='mouse'&&down.header===id&&down.button===0&&down.buttons===1)
 near(down.x,p.x,.01);near(down.y,p.y,.01)
 assert(moves.length>=1&&moves.every(e=>e.trusted&&e.primary&&e.pointerType==='mouse'&&e.id===down.id&&e.header===id&&e.buttons===1&&e.headerCapture))
 assert(rows.some(e=>e.type==='gotpointercapture'&&e.trusted&&e.id===down.id&&e.header===id&&e.headerCapture))
 assert(!rows.some(e=>['pointerup','pointercancel','lostpointercapture'].includes(e.type)),'must be real active held drag')
 near(moves.at(-1).x,p.x+dx,.01);near(moves.at(-1).y,p.y+dy,.01)
 assert.equal(await header(id).evaluate((el,q)=>el.hasPointerCapture(q),down.id),true)
 await expect(page.getByTestId('grid-snap-toggle')).toBeDisabled()
 assert.deepEqual(await selected(),[...ids].sort());await focused(id,m.doc)
 const projected=await positions()
 for(const [node,prior] of Object.entries(m.positions)){
  near(projected[node].x,prior.x+(ids.includes(node)?dx:0),.5,'real active x '+node)
  near(projected[node].y,prior.y+(ids.includes(node)?dy:0),.5,'real active y '+node)
 }
 const movedEdges=await edges()
 assert.deepEqual(movedEdges.map(e=>e.tuple),m.edges.map(e=>e.tuple))
 assert(movedEdges.some((e,i)=>JSON.stringify(e.paths)!==JSON.stringify(m.edges[i].paths)),'real active path must move')
 for(let i=0;i<movedEdges.length;i++)if(![movedEdges[i].tuple[0],movedEdges[i].tuple[2]].some(n=>ids.includes(n)))assert.deepEqual(movedEdges[i],m.edges[i],'nonincident path unchanged')
 assert.deepEqual(await disk(),m.bytes);assert.deepEqual(await writes(),m.writes);assert.deepEqual(actions(m),[]);assert.deepEqual(await matrix(),m.camera)
 return {p,pointerId:down.id,dx,dy,previewSelection:await selected(),previewFocus:await focus(),heldNative:rows}
}
async function settledNoWrite(m,label){
 // JS enqueues an admitted drag synchronously at pointerup. Wait across two
 // real paint frames and a bounded idle observation before declaring no CAS.
 await redraw();await page.waitForTimeout(350);await redraw()
 assert.deepEqual(actions(m),[],label+' no graph/API traffic');assert.deepEqual(await writes(),m.writes,label+' no atomic replacements');assert.deepEqual(await disk(),m.bytes,label+' graph/history/raw bytes unchanged');assert.deepEqual(await matrix(),m.camera,label+' no camera movement');assert.deepEqual(await positions(),m.positions,label+' no residual DOM projection')
 assert.deepEqual(await edges(),m.edges);assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
}
async function actualCommit(m,label,ids,terminal){
 await wait(()=>{const a=calls.slice(m.at);return a.some(r=>r.action==='load'&&r.done)||a.some(r=>r.done&&r.status!==200)},label+' actual commit/proof/readback')
 const records=calls.slice(m.at);assert.deepEqual(records.map(r=>r.action),['gesture-commit','gesture-receipt','load'],label+' exactly one write plus two reads')
 assert(records.every(r=>r.method==='POST'&&r.status===200&&r.done),JSON.stringify(readScope()))
 const req=records[0].payload,proofReq=records[1].payload,commit=records[0].body,proof=records[1].body,load=records[2].body
 assert.equal(req.workspace,'maya-fbx');assert.equal(req.revision,'stored:'+hash(m.bytes));assert.match(req.gestureId,/^[a-f0-9]{32}$/);assert.deepEqual(req.operation.kind,'translate');assert.deepEqual([...req.operation.ids].sort(),[...ids].sort());assert.equal(new Set(req.operation.ids).size,ids.length)
 near(req.operation.dx*m.camera.z,terminal[0],.1,label+' independent world dx');near(req.operation.dy*m.camera.z,terminal[1],.1,label+' independent world dy')
 assert.deepEqual(proofReq,{...req,action:'gesture-receipt'});assert.equal(commit.status,'current');assert.equal(proof.status,'current');assert.equal(commit.revision,proof.revision);assert.deepEqual(commit.receipt,proof.receipt);assert.equal(load.revision,commit.revision)
 const raw=await disk(),doc=JSON.parse(raw),expected=structuredClone(m.doc.graph);for(const node of expected.nodes)if(ids.includes(node.id)){node.x+=req.operation.dx;node.y+=req.operation.dy}
 assert.notDeepEqual(raw,m.bytes);assert.equal(load.revision,'stored:'+hash(raw));assert.deepEqual(doc.graph,expected);assert.deepEqual(load.graph,expected);assert.deepEqual(doc.layout,m.doc.layout);assert.deepEqual(doc.executables,m.doc.executables);assert.deepEqual(doc.pending,m.doc.pending);assert.notEqual(doc.generation,m.doc.generation);assert.deepEqual(doc.undo,[...m.doc.undo,{graph:m.doc.graph,layout:m.doc.layout}]);assert.deepEqual(doc.redo,[])
 assert.equal(doc.receipts.length,(m.doc.receipts||[]).length+1);assert.equal(doc.receipts.at(-1).id,req.gestureId);assert.deepEqual(await writes(),[...m.writes,'workspace.json'])
 await redraw();assert.deepEqual(await matrix(),m.camera);const projected=await positions();for(const [id,prior] of Object.entries(m.positions)){near(projected[id].x,prior.x+(ids.includes(id)?terminal[0]:0),.5,label+' actual node x '+id);near(projected[id].y,prior.y+(ids.includes(id)?terminal[1]:0),.5,label+' actual node y '+id)}
 assert.deepEqual(await selected(),[...ids].sort());assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
 return {raw,doc,operation:req.operation,gestureId:req.gestureId,revision:load.revision}
}
async function undoConfirmed(m,witness,label){
 await expect(button('撤销')).toBeEnabled();const i=calls.length,prior=await writes(),waiter=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='undo');await button('撤销').click();const r=await waiter;assert.equal(r.status(),200);const response=await r.json();await ready();await redraw();const raw=await disk(),doc=JSON.parse(raw)
 assert.equal(r.request().postDataJSON().revision,witness.revision);assert.equal(response.revision,'stored:'+hash(raw));assert.deepEqual(response.graph,m.doc.graph);assert.deepEqual(doc.graph,m.doc.graph);assert.deepEqual(doc.layout,m.doc.layout);assert.deepEqual(doc.undo,m.doc.undo);assert.deepEqual(doc.redo,[{graph:witness.doc.graph,layout:witness.doc.layout}]);assert.deepEqual(await writes(),[...prior,'workspace.json']);assert.deepEqual(calls.slice(i).map(x=>x.action),['undo'],label+' exactly one independent undo')
}
async function normalRecovery(label,target,body=false){
 const clicks=[]
 // The first fresh click tests no global stuck state; the second uses the
 // precise previously cancelled header, to catch a stale per-header skip.
 for(const step of body?[{id:'result',body:false},{id:target,body:true},{id:'result',body:false},{id:target,body:false}]:[{id:'result',body:false},{id:target,body:false}]){
  const {id}=step,before=await mark(),p=step.body?await bodyHit(id):await headerHit(id);await page.mouse.move(p.x,p.y);await reset();await page.mouse.click(p.x,p.y);await redraw()
  const nativeClick=await native();assert(nativeClick.some(e=>e.type==='click'&&e.trusted&&(step.body?e.targetNode===id&&e.header===null&&!e.targetControl:e.header===id)))
  assert.deepEqual(await selected(),[id]);await focused(id,before.doc);await settledNoWrite(before,label+' next native click '+id)
  clicks.push({id,body:step.body,native:nativeClick})
 }
 const m=await mark(),motion=await activeDrag(target,m,[target],24,12)
 await page.mouse.up({button:'left'});await redraw()
 const rows=await native();assert(rows.some(e=>e.type==='pointerup'&&e.trusted&&e.id===motion.pointerId&&e.buttons===0&&e.header===target))
 const persisted=await actualCommit(m,label+' following real drag',[target],[24,12])
 await undoConfirmed(m,persisted,label+' following drag');await redraw()
 assert.deepEqual(await positions(),m.positions);assert.deepEqual(await edges(),m.edges)
 return {clicks,operation:persisted.operation,oneCAS:true,exactUndo:true}
}
async function cancelCase(label,target,reason,{body=false,members=['source','frames'],fractional=false}={}){
 await chooseMembers(members);const m=await mark();await focused(members.at(-1)||null,m.doc)
 assert.deepEqual(m.selected,[...members].sort());assert.equal(m.edges.length,m.doc.graph.edges.length)
 assert(m.edges.every(e=>e.paths.length>0&&e.paths.every(p=>typeof p==='string'&&p.length>0&&!/NaN|Infinity/.test(p))))
 const ids=members.includes(target)?members:[target],motion=await activeDrag(target,m,ids)
 let beforeRelease,bodyPoint=null
 try{
  if(reason==='escape'){
   await page.keyboard.press('Escape');await redraw()
   const rows=await native()
   const down=rows.findIndex(e=>e.type==='pointerdown'&&e.trusted),key=rows.findIndex(e=>e.type==='keydown'&&e.key==='Escape'&&e.trusted)
   assert(key>down&&rows.slice(0,key).some(e=>e.type==='pointermove')&&!rows.slice(0,key).some(e=>e.type==='pointerup'),'actual Escape while native mouse held')
  }else{
   // Test-induced releasePointerCapture is an actual browser capture action,
   // not dispatchEvent. UA delivers its own trusted lostpointercapture.
   await header(target).evaluate((el,q)=>{if(!el.hasPointerCapture(q))throw Error('actual capture absent');el.releasePointerCapture(q)},motion.pointerId)
   await page.mouse.move(motion.p.x+motion.dx+1,motion.p.y+motion.dy+1)
   await wait(async()=> (await native()).some(e=>e.type==='lostpointercapture'&&e.trusted&&e.id===motion.pointerId&&e.header===target),'actual trusted capture loss')
   await redraw()
   assert(!(await native()).some(e=>e.type==='pointerup'),'capture loss proved before native release')
  }
  await expect(page.getByTestId('grid-snap-toggle')).toBeEnabled()
  await witness(m)
  beforeRelease={selected:await selected(),focus:await focus()}
  if(body){
   // Still physically held after actual cancellation. Navigate to a genuine
   // nonheader body point on the same restored article, then let native
   // pointerup/click routing decide what target it actually delivers.
   bodyPoint=await bodyHit(target)
   if(fractional){
    bodyPoint={x:bodyPoint.x+.625,y:bodyPoint.y+.375}
    assert(await page.evaluate(({x,y,id})=>{const t=document.elementFromPoint(x,y);return t?.closest('article[data-node-id]')?.dataset.nodeId===id&&!t.closest('.zgy-gnode__header,button,input,label,select,textarea,a,[data-port-id],[role=button],[contenteditable=true]')},{...bodyPoint,id:target}),'native fractional body point remains same noncontrol article')
   }
   await page.mouse.move(bodyPoint.x,bodyPoint.y);await redraw()
   const last=(await native()).filter(e=>e.type==='pointermove'&&e.id===motion.pointerId).at(-1)
   assert(last?.trusted&&last.buttons===1);near(last.x,bodyPoint.x,.01);near(last.y,bodyPoint.y,.01)
   if(reason==='capture-loss')assert(last.targetNode===target&&last.header===null&&!last.targetControl&&!last.headerCapture,'body hit after actual capture loss')
   await witness(m)
  }
 }finally{await page.mouse.up({button:'left'})}
 await redraw();const rows=await native()
 const up=rows.find(e=>e.type==='pointerup'&&e.trusted&&e.id===motion.pointerId&&e.buttons===0)
 assert(up,'actual primary release')
 if(body){
  near(up.x,bodyPoint.x,.01);near(up.y,bodyPoint.y,.01)
  if(reason==='capture-loss')assert(up.targetNode===target&&up.header===null&&!up.targetControl,'actual terminal event delivered to same article body, NOT the header')
 }
 const cancellation=rows.findIndex(e=>reason==='escape'?e.type==='keydown'&&e.key==='Escape'&&e.trusted:e.type==='lostpointercapture'&&e.trusted&&e.id===motion.pointerId)
 assert(cancellation>=0&&rows.findIndex(e=>e.type==='pointerup'&&e.id===motion.pointerId)>cancellation,'true cancel precedes physical release')
 await settledNoWrite(m,label)
 const after={selected:await selected(),focus:await focus()},expected={selected:m.selected,focus:m.focus}
 const restoredBefore=JSON.stringify(beforeRelease)===JSON.stringify(expected),restoredAfter=JSON.stringify(after)===JSON.stringify(expected)
 const actualTailClicks=rows.filter(e=>e.type==='click')
 // Native click routing may select the common ancestor article when the
 // previously captured header and uncaptured body release have different
 // hit descendants. Record exact browser target identity, not an inference
 // from closest(article). Enable strict identity only after real baseline
 // proves this UA emits that exact article click for these inputs.
 // Fractional native pointerup may be rounded down by the browser's click
 // dispatch; keep the original seven strict integer tests unchanged.
 const articleTail=actualTailClicks.filter(e=>e.trusted&&e.id===motion.pointerId&&e.button===0&&e.buttons===0&&e.detail>0&&((e.x===up.x&&e.y===up.y)||(fractional&&e.x===Math.floor(up.x)&&e.y===Math.floor(up.y)))&&e.targetNode===target&&e.targetIsArticle&&e.targetTag==='ARTICLE'&&e.header===null&&!e.targetControl)
 if(fractional){
  assert(!Number.isInteger(up.x)&&!Number.isInteger(up.y),'actual fractional pointerup required, not a synthetic DOM event')
  console.log('ACTIVE NODE CANCEL FRACTIONAL NATIVE '+JSON.stringify({label,dpr,bodyPoint,up,articleTail,actualTailClicks}))
 }
 const outcome={label,target,reason,dpr,body,members,bodyPoint,actualRelease:up,actualTailClicks,articleTail,expected,preview:{selected:motion.previewSelection,focus:motion.previewFocus},beforeRelease,after,restoredBefore,restoredAfter,native:rows,graphSHA:hash(m.bytes),undoCount:m.doc.undo.length,redoCount:m.doc.redo.length,edgeCount:m.edges.length,zeroAPI:true,zeroCAS:true,positionAndEdgesRestored:true}
 if(reason==='capture-loss'){
  assert(restoredBefore,'actual capture loss must restore before body release')
  if(!body)assert(restoredAfter,'known plain capture-loss path must restore after release')
 }
 console.log('ACTIVE NODE CANCEL OBSERVATION '+JSON.stringify(outcome))
 if(body&&reason==='capture-loss'&&process.env.STUDIO_NODE_CANCEL_EXPECT_ARTICLE_TAIL==='1')
   assert.equal(articleTail.length,1,'must observe exactly one actual trusted common-ancestor article click, not a child or absent click')
 if(process.env.STUDIO_NODE_CANCEL_EXPECT_RESTORE==='1')assert(restoredBefore&&restoredAfter,label+' failed to restore original selection/focus')
 outcome.normalRecovery=await normalRecovery(label,target,body)
 observations.push(outcome)
}
try{
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8')),pos={source:[0,0],output:[380,0],frames:[380,300],result:[800,145]}
 for(const n of graph.nodes)[n.x,n.y]=pos[n.id]
 await mkdir(join(drafts,'maya-fbx'),{recursive:true});await writeFile(file,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))
 const setup=spawnSync(py,['-B','-c',`import sys
from workflow_studio.authoring import GraphAuthoring
api=GraphAuthoring(sys.argv[1]);w='maya-fbx'
def call(action,state=None,**extra):
 if state:extra['revision']=state['revision']
 return api.dispatch(dict(api=1,action=action,workspace=w,**extra))
s=call('load');s=call('edit',s,operations=[dict(kind='rename',name='Active cancel fixture history A')]);s=call('edit',s,operations=[dict(kind='rename',name='Active cancel fixture history B')]);call('undo',s)`,drafts],{cwd:root,encoding:'utf8'});assert.equal(setup.status,0,setup.stderr);const doc=JSON.parse(await disk());assert(doc.undo.length>0&&doc.redo.length>0)
 await writeFile(audit,'')
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.normcase(os.path.realpath(sys.argv[2]))
def audit(event,args):
 if event=='os.rename' and isinstance(args[1],(str,bytes)):
  target=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
  if target.startswith(base+os.sep):
   with open(sys.argv[4],'a',encoding='utf8',newline='\\r\\n') as f:f.write(os.path.basename(target)+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3]);print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('server startup')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('exit',c=>no(Error('server exit '+c)))})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})});page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 await page.addInitScript(k=>{const rows=[];Object.defineProperty(window,k,{value:rows});for(const type of ['pointerdown','pointermove','pointerup','pointercancel','gotpointercapture','lostpointercapture','click','dblclick','wheel','keydown'])window.addEventListener(type,e=>{const h=e.target?.closest?.('.zgy-gnode__header'),article=h?.closest('article[data-node-id]'),targetArticle=e.target?.closest?.('article[data-node-id]'),view=document.querySelector('.viewport');rows.push({type:e.type,trusted:e.isTrusted,id:e.pointerId,primary:e.isPrimary,pointerType:e.pointerType,x:e.clientX,y:e.clientY,button:e.button,buttons:e.buttons,header:article?.dataset.nodeId||null,targetNode:targetArticle?.dataset.nodeId||null,targetIsArticle:Boolean(targetArticle&&e.target===targetArticle),targetTag:e.target?.tagName??null,targetClass:e.target?.getAttribute?.('class')??null,targetControl:Boolean(e.target?.closest?.('button,input,label,select,textarea,a,[data-port-id],[role=button],[contenteditable=true]')),headerCapture:Number.isInteger(e.pointerId)&&Boolean(h?.hasPointerCapture(e.pointerId)),viewportCapture:Number.isInteger(e.pointerId)&&Boolean(view?.hasPointerCapture(e.pointerId)),detail:e.detail,key:e.key??null,deltaY:e.deltaY,deltaMode:e.deltaMode})},{capture:true,passive:true})},key)
 page.on('request',r=>{const path=new URL(r.url()).pathname;if(path.startsWith('/api/')){const payload=path==='/api/authoring'&&r.method()==='POST'?r.postDataJSON():null,record={method:r.method(),path,action:payload?.action,payload,done:false};calls.push(record);requestRecords.set(r,record)}if(path.startsWith('/api/execution'))unexpected.push(path)})
 page.on('response',async r=>{const record=requestRecords.get(r.request());if(record){record.status=r.status();try{record.body=await r.json()}catch(e){record.error=String(e)}record.done=true}})
 page.on('pageerror',e=>errors.push(e.message));page.on('download',d=>unexpected.push(d.suggestedFilename()))
 await page.goto(url);await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelectorAll('article[data-node-id]').length===4);await ready();await fit();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 await cancelCase('unselected output active drag Esc','output','escape')
 await cancelCase('selected non-focus source active drag Esc','source','escape')
 await cancelCase('unselected output actual established capture loss','output','capture-loss')
 // The next native release is physically inside the same article body.
 // Include both prior multi-selection and prior truly empty selection/focus.
 await cancelCase('unselected output lost capture - release same article body','output','capture-loss',{body:true})
 await cancelCase('selected non-focus source lost capture - release same article body','source','capture-loss',{body:true})
 await cancelCase('no selection/focus lost capture - release same article body','output','capture-loss',{body:true,members:[]})
 // A real Escape may retain native header capture; report delivered target
 // rather than claiming an article-body event solely from coordinates.
 await cancelCase('unselected output Escape - release at same article body coordinates','output','escape',{body:true})
 if(process.env.STUDIO_NODE_CANCEL_FRACTIONAL==='1')await cancelCase('unselected output lost capture - fractional same article body','output','capture-loss',{body:true,fractional:true})
 const hypotheses=observations.filter(e=>e.reason==='escape'||e.body),bad=hypotheses.filter(e=>!e.restoredBefore||!e.restoredAfter)
 console.log('ACTIVE NODE CANCEL BASELINE '+JSON.stringify({dpr,browser:browser.version(),hypotheses:hypotheses.length,reproduced:bad.length,result:bad.length===0?'NOT REPRODUCED; do not assume selection/focus defect':bad.length===hypotheses.length?'CONFIRMED_ALL':'CONFIRMED_SOME',actualPlainCaptureLossPassed:true,actualBodyTailEvents:observations.filter(e=>e.body).map(e=>({label:e.label,up:e.actualRelease,clicks:e.actualTailClicks,articleTail:e.articleTail,restoredAfter:e.restoredAfter})),followingRealControls:observations.length,observations}))

}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
