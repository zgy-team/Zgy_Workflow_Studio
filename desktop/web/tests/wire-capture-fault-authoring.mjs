// Actual native capture fault injection on isolated synthetic graph. No synthetic event, no production state.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {createHash} from 'node:crypto'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-wire-capture-fault-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),id='maya-fbx',draft=join(drafts,id,'workspace.json'),audit=join(tmp,'writes')
const dist=resolve(process.env.STUDIO_WIRE_CAPTURE_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_WIRE_CAPTURE_DPR||1);assert.ok([1,2].includes(dpr))
const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
const coords={source:[120,-200],output:[-260,160],frames:[520,-200],result:[520,160]}
for(const n of graph.nodes)[n.x,n.y]=coords[n.id]
const manifest=JSON.parse(await readFile(join(root,'workflow_studio/modules/maya/builtin.maya.scene.reference-swap/1.1.0/manifest.json'),'utf8'))
graph.nodes.push({id:'rig',ref:'builtin.maya.scene.reference-swap@1.1.0',params:Object.fromEntries(manifest.spec.parameters.map(p=>[p.key,p.default])),x:-260,y:-200})
graph.nodes.push({...structuredClone(graph.nodes.find(n=>n.id==='frames')),id:'free',x:120,y:160})
const old={source:'rig',output:'scene',target:'frames',input:'scene'},occupied={source:'source',output:'scene',target:'output',input:'scene'},next={...old,target:'free'}
graph.edges=[old,occupied,{source:'source',output:'scene',target:'result',input:'scene'},{source:'output',output:'destination',target:'result',input:'destination'}]
const layout={groups:[{id:'keep-group',title:'保持布局',nodeIds:['rig','source']}],notes:[{id:'keep-note',text:'保留文字',x:-280,y:480}]}
const initial={graph,layout},requests=[],errors=[]
let page,browser,server,url,routeActor=null,knownRevision=null
const tuple=['source','output','target','input'],key=e=>JSON.stringify(tuple.map(k=>e[k])),selector=e=>tuple.map(k=>'[data-edge-'+k+'="'+e[k]+'"]').join('')
const edge=e=>page.locator('svg.wires '+selector(e)),node=id=>page.locator('article[data-node-id="'+id+'"]')
const header=id=>node(id).locator('.zgy-gnode__header')
const port=(id,d,name)=>node(id).locator('[data-port-direction="'+d+'"][data-port-id="'+name+'"] button')
const input=(id,name='scene')=>port(id,'input',name),output=(id,name='scene')=>port(id,'output',name)
const oldInput=()=>input('frames'),preview=()=>page.locator('[data-wire-preview]'),panel=()=>page.locator('.wire-panel')
const area=()=>page.locator('.viewport'),footer=()=>page.locator('.canvas-footer'),button=name=>page.getByRole('button',{name,exact:true})
const action=r=>r.url().endsWith('/api/authoring')?r.request().postDataJSON()?.action:''
const response=a=>page.waitForResponse(r=>action(r)===a)
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const raw=()=>readFile(draft,'utf8'),disk=async()=>JSON.parse(await raw()),state=d=>({graph:d.graph,layout:d.layout})
const writes=async()=>(await readFile(audit,'utf8')).length
const mutations=()=>requests.filter(p=>['layout','edit','gesture-commit','undo','redo'].includes(p.action))
const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform)
const mark=async()=>({bytes:await raw(),writes:await writes(),mutations:mutations().length,requests:requests.length,camera:await camera()})
const wanted=doc=>({graph:{...doc.graph,edges:[...doc.graph.edges.filter(e=>key(e)!==key(old)),next]},layout:doc.layout})
const ops=[{kind:'disconnect',...old},{kind:'connect',...next,replace:false}]
async function unchanged(m,{view=true,reads=false}={}){
 await settle();assert.equal(await raw(),m.bytes);assert.equal(await writes(),m.writes);assert.equal(mutations().length,m.mutations)
 if(!reads)assert.equal(requests.length,m.requests)
 if(view)assert.equal(await camera(),m.camera)
 await expect(preview()).toHaveCount(0);await expect(panel()).toHaveCount(0)
}
async function edgeVisible(e){await expect(edge(e)).toHaveCount(1);const p=edge(e).locator('.zgy-gedge__hit');assert.ok(await p.evaluate(el=>el.getTotalLength()>0&&getComputedStyle(el).visibility==='visible'))}
async function point(loc){
 const r=await loc.boundingBox();assert.ok(r)
 const q={x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)}
 assert.ok(await loc.evaluate((el,p)=>el.contains(document.elementFromPoint(p.x,p.y)),q),'socket native hit')
 return q
}
async function blank(){return area().evaluate(v=>{const r=v.getBoundingClientRect();for(let y=r.top+30;y<r.bottom-30;y+=23)for(let x=r.left+30;x<r.right-30;x+=19)if(document.elementFromPoint(x,y)===v)return{x,y};throw Error('no real blank')})}

const sha=s=>createHash('sha256').update(s).digest('hex')
const origin=()=>output('rig'),destination=()=>input('free')
const eventsKey='__WIRE_CAPTURE_FAULT_DIAGNOSTIC__'
const observations=[]
let pendingResponses=[]
async function native(){return page.evaluate(k=>window[k].events.slice(),eventsKey)}
async function reset(){await page.evaluate(k=>{window[k].events.length=0;window[k].fault=null},eventsKey)}
async function waitIdle(){await settle();await page.waitForTimeout(400);await settle();await Promise.all(pendingResponses.splice(0));await ready();await settle()}
async function assertMutation(m,operation,expectGraph){
 const before=JSON.parse(m.bytes),after=await disk(),delta=requests.slice(m.requests)
 assert.deepEqual(delta.map(a=>a.action),['edit'],'exactly one actual edit API, no unrelated choices or mutation')
 assert.equal(delta[0].revision,'stored:'+sha(m.bytes));assert.deepEqual(delta[0].operations,operation)
 assert.equal(await writes(),m.writes+1,'one real atomic draft write')
 assert.deepEqual(after.graph,expectGraph);assert.deepEqual(after.layout,before.layout)
 assert.deepEqual(after.undo,[...before.undo,{graph:before.graph,layout:before.layout}]);assert.deepEqual(after.redo,[])
 assert.deepEqual(after.executables,before.executables);assert.deepEqual(after.pending,before.pending)
 const rawAfter=await raw()
 const answer=await receiptByAction('undo',()=>button('撤销').click());await ready();await settle()
 assert.equal(answer.request.revision,'stored:'+sha(rawAfter))
 const restored=await disk();assert.deepEqual(restored.graph,before.graph);assert.deepEqual(restored.layout,before.layout)
 assert.deepEqual(restored.undo,before.undo);assert.deepEqual(restored.redo,[{graph:after.graph,layout:after.layout}])
 assert.equal(await writes(),m.writes+2,'one actual undo restoring synthetic graph only')
 assert.deepEqual(requests.slice(m.requests).map(a=>a.action),['edit','undo'])
}
async function receiptByAction(a,fn){
 const p=response(a);await fn();const r=await p;assert.equal(r.status(),200,await r.text())
 return {request:r.request().postDataJSON(),body:await r.json()}
}
async function downMove(src,dst,{fault=false,established=false,alt=false,beginFault=null,terminalOnly=false}={}){
 const a=await point(src),b=await point(dst);await reset()
 if(fault)await src.evaluate((el,k)=>{
  // Fault injection: listener installed after mount, on exact source button,
  // after Kit's existing target pointerdown handler. This is an actual DOM
  // capture API call; no synthetic pointer event or business response.
  el.addEventListener('pointerdown',e=>{
   const ownsBefore=el.hasPointerCapture(e.pointerId)
   if(!e.isTrusted||e.pointerType!=='mouse'||e.button!==0||!ownsBefore)throw Error('expected real source capture before injected early revocation')
   el.releasePointerCapture(e.pointerId)
   window[k].fault={id:e.pointerId,ownsBefore,ownsAfter:el.hasPointerCapture(e.pointerId),trusted:e.isTrusted,source:el.closest('article[data-node-id]').dataset.nodeId}
  },{once:true})
 },eventsKey)
 if(beginFault)await src.evaluate((el,{k,mode})=>{
  // Fault injection scoped to precisely one setPointerCapture invocation on
  // the actual source socket. Restore the native method before returning or
  // throwing; no other DOM method, event, or business response is modified.
  const previous=Object.getOwnPropertyDescriptor(el,'setPointerCapture')
  Object.defineProperty(el,'setPointerCapture',{configurable:true,value:function(id){
   if(previous)Object.defineProperty(this,'setPointerCapture',previous)
   else delete this.setPointerCapture
   window[k].fault={mode,id,ownsBefore:this.hasPointerCapture(id),ownsAfter:this.hasPointerCapture(id)}
   if(mode==='throw')throw new Error('STUDIO_QA_CAPTURE_THROW')
  }})
 },{k:eventsKey,mode:beginFault})
 if(alt)await page.keyboard.down('Alt')
 let cdp=null
 if(terminalOnly){
  // Native Chromium protocol, no programmed intermediate mouseMoved after
  // mousePressed. Observe real emitted events rather than assuming the UA
  // can release at a different point with no intervening pointermove.
  cdp=await page.context().newCDPSession(page)
  await cdp.send('Input.dispatchMouseEvent',{type:'mouseMoved',x:a.x,y:a.y})
  await cdp.send('Input.dispatchMouseEvent',{type:'mousePressed',x:a.x,y:a.y,button:'left',buttons:1,clickCount:1})
 }else{await page.mouse.move(a.x,a.y);await page.mouse.down()}
 const captureAfterDown=await src.evaluate(el=>el.hasPointerCapture(1))
 assert.equal(captureAfterDown,!fault&&!beginFault,'source capture state immediately after actual down')
 const immediateUI={preview:await preview().count(),panel:await panel().count(),gridDisabled:await page.getByTestId('grid-snap-toggle').isDisabled()}
 // For ordinary drag, native movement forces Chromium to process pending
 // capture state. Terminal-only uses a distinct native protocol release.
 if(!terminalOnly){await page.mouse.move(b.x,b.y,{steps:10});await settle()}
 if(established){
  assert((await native()).some(e=>e.type==='gotpointercapture'&&e.trusted&&e.sourceOwned))
  await src.evaluate(el=>{if(!el.hasPointerCapture(1))throw Error('expected established capture');el.releasePointerCapture(1)})
  // A second native move, same socket, delivers trusted lostpointercapture.
  await page.mouse.move(b.x+0.25,b.y+0.25);await settle()
  assert((await native()).some(e=>e.type==='lostpointercapture'&&e.trusted&&e.id===1))
 }
 const captureBeforeUp=await src.evaluate(el=>el.hasPointerCapture(1))
 const previewBeforeUp=await preview().count()
 if(cdp){await cdp.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:b.x,y:b.y,button:'left',buttons:0,clickCount:1});await cdp.detach()}
 else await page.mouse.up();if(alt)await page.keyboard.up('Alt');await waitIdle()
 const rows=await native(),f=await page.evaluate(k=>window[k].fault,eventsKey)
 const down=rows.find(e=>e.type==='pointerdown'),up=rows.find(e=>e.type==='pointerup')
 assert(down?.trusted&&down.id===1&&down.pointerType==='mouse'&&down.buttons===1&&down.button===0)
 assert(up?.trusted&&up.id===down.id&&up.pointerType==='mouse'&&up.buttons===0&&up.button===0)
 const heldMoves=rows.filter(e=>e.type==='pointermove'&&e.trusted&&e.id===1&&e.buttons===1)
 if(!terminalOnly)assert(heldMoves.length>0)
 const actualTerminalOnly=terminalOnly&&heldMoves.length===0
 if(fault){
  assert(f?.trusted&&f.id===1&&f.ownsBefore===true&&f.ownsAfter===false)
  assert.equal(captureBeforeUp,false)
  assert(!rows.some(e=>['gotpointercapture','lostpointercapture'].includes(e.type)),'early capture was never established; no UA capture lifecycle event')
  assert.equal(up.targetNode,'free');assert.equal(up.targetDirection,'input');assert.equal(up.targetPort,'scene');assert(!up.sourceMatches,'actual uncaptured pointerup reaches compatible free socket rather than source')
 }else if(beginFault){
  assert(f?.mode===beginFault&&f.id===1&&f.ownsBefore===false&&f.ownsAfter===false,'exact source method fault invoked')
  assert.equal(captureBeforeUp,false)
  assert(!rows.some(e=>['gotpointercapture','lostpointercapture'].includes(e.type)))
  assert.equal(up.targetNode,'free');assert.equal(up.targetDirection,'input');assert.equal(up.targetPort,'scene')
 }else if(established){
  assert.equal(captureBeforeUp,false);assert.equal(up.targetNode,'free');assert.equal(up.targetDirection,'input');assert.equal(up.targetPort,'scene')
 }else{
  assert.equal(captureBeforeUp,true);assert(rows.some(e=>e.type==='gotpointercapture'&&e.trusted&&e.sourceOwned))
  assert(up.sourceOwned,'real captured pointerup remains at source while hit test sees destination')
 }
 assert.equal(up.hitNode,'free');assert.equal(up.hitDirection,'input');assert.equal(up.hitPort,'scene')
 return {a,b,rows,f,captureAfterDown,captureBeforeUp,previewBeforeUp,immediateUI,terminalOnly:!!terminalOnly,actualTerminalOnly,heldMoveCount:heldMoves.length}
}
const edgeToFree={source:'rig',output:'scene',target:'free',input:'scene'}
const connectOps=[{kind:'connect',...edgeToFree,replace:false}]
const withDirectEdge=before=>({...before.graph,edges:[...before.graph.edges,edgeToFree]})
async function directCase(label,options){
 const m=await mark(),before=JSON.parse(m.bytes)
 assert(!before.graph.edges.some(e=>e.target==='free'&&e.input==='scene'),'target must be unoccupied in raw graph')
 await edgeVisible(old)
 const errorAt=errors.length
 const witness=await downMove(origin(),destination(),options)
 const caseErrors=errors.slice(errorAt)
 if(options.beginFault==='throw'){assert(caseErrors.every(e=>e.includes('STUDIO_QA_CAPTURE_THROW')),'only the exact injected error may be observed on baseline');errors.splice(errorAt)}
 const observed={label,faultInjection:!!options.fault||!!options.beginFault,beginFault:options.beginFault??null,establishedLoss:!!options.established,caseErrors,requests:requests.slice(m.requests),writes:(await writes())-m.writes,
  rawChanged:(await raw())!==m.bytes,beforeGraph:before.graph.edges,afterGraph:(await disk()).graph.edges,undoCountBefore:before.undo.length,undoCountAfter:(await disk()).undo.length,...witness}
 console.log('WIRE_CAPTURE_NATIVE '+JSON.stringify(observed))
 if(options.fault||options.beginFault){
  if(observed.rawChanged)await assertMutation(m,connectOps,withDirectEdge(before))
  else await unchanged(m)
  if(process.env.STUDIO_WIRE_CAPTURE_EXPECT_SAFE==='1'){
   assert(!observed.rawChanged,label+' missing capture must never create a wire')
   assert.equal(observed.previewBeforeUp,0,label+' must not leave preview')
   assert.equal(observed.immediateUI.preview,0);assert.equal(observed.immediateUI.panel,0)
   if(options.beginFault){assert.equal(observed.immediateUI.gridDisabled,false,'failed begin must not arm either pending or interaction state');assert.deepEqual(caseErrors,[])}
   await expect(page.getByTestId('grid-snap-toggle')).toBeEnabled()
  }
 }else if(options.established)await unchanged(m)
 else await assertMutation(m,connectOps,withDirectEdge(before))
 if(options.terminalOnly&&!observed.actualTerminalOnly)console.log('WIRE_CAPTURE_TERMINAL_LIMIT '+JSON.stringify({label,heldMoveCount:observed.heldMoveCount,reason:'UA emitted a held pointermove; this run is not terminal-only evidence'}))
 observations.push(observed)
}
async function tapControl(){
 const m=await mark(),before=JSON.parse(m.bytes);await reset()
 const a=await point(origin()),b=await point(destination())
 await page.mouse.click(a.x,a.y);await settle()
 assert.equal(await raw(),m.bytes);assert.equal(requests.length,m.requests)
 await page.mouse.click(b.x,b.y);await waitIdle()
 const rows=await native()
 assert.equal(rows.filter(e=>e.type==='pointerup'&&e.trusted&&e.sourceOwned).length,2,'two native same-source captured taps')
 await assertMutation(m,connectOps,withDirectEdge(before))
 console.log('WIRE_CAPTURE_TAP_CONTROL '+JSON.stringify({twoCapturedTaps:true,rows,zeroUnrelatedWrites:true}))
}
async function keyboardTapControl(){
 const m=await mark(),before=JSON.parse(m.bytes);await reset()
 await origin().focus();await page.keyboard.press('Enter');await settle()
 assert.equal(await raw(),m.bytes);assert.equal(requests.length,m.requests)
 await destination().focus();await page.keyboard.press('Enter');await waitIdle()
 const rows=await native(),clicks=rows.filter(e=>e.type==='click'&&e.trusted&&e.detail===0)
 assert.equal(clicks.length,2,'two actual keyboard socket clicks, detail=0')
 assert.deepEqual(clicks.map(e=>[e.targetNode,e.targetDirection,e.targetPort]),[['rig','output','scene'],['free','input','scene']])
 assert(!rows.some(e=>['pointerdown','pointerup','gotpointercapture'].includes(e.type)),'keyboard has no physical pointer capture')
 await assertMutation(m,connectOps,withDirectEdge(before))
 console.log('WIRE_CAPTURE_KEYBOARD_CONTROL '+JSON.stringify({twoNativeKeyboardTaps:true,rows,oneCASAndUndo:true}))
}
async function altControl(){
 const m=await mark(),before=JSON.parse(m.bytes),witness=await downMove(oldInput(),destination(),{alt:true})
 await assertMutation(m,ops,wanted(before).graph)
 console.log('WIRE_CAPTURE_ALT_CONTROL '+JSON.stringify({captured:true,witness,oneCASAndUndo:true}))
}
try{
 await mkdir(join(drafts,id),{recursive:true});await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))
 await writeFile(audit,'')
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
target=os.path.normcase(os.path.realpath(os.path.join(sys.argv[2],"maya-fbx","workspace.json")))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)) and os.path.normcase(os.path.realpath(os.fsdecode(args[1])))==target:
        with open(sys.argv[4],"ab") as f: f.write(b"1")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})

 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 await page.addInitScript(k=>{
  const s=window[k]={events:[],fault:null,source:null}
  const desc=t=>{const socket=t?.closest?.('button.zgy-gport__socket'),port=socket?.closest('[data-port-direction]'),node=port?.closest('article[data-node-id]')
   return {node:node?.dataset.nodeId??null,direction:port?.dataset.portDirection??null,port:port?.dataset.portId??null,exactSocket:t===socket,socket,tag:t?.tagName??null,cls:t?.className??null}}
  for(const type of ['pointerdown','pointermove','pointerup','pointercancel','gotpointercapture','lostpointercapture','click'])window.addEventListener(type,e=>{
   const t=desc(e.target),h=desc(document.elementFromPoint(e.clientX,e.clientY))
   if(type==='pointerdown'&&t.socket)s.source=t.socket
   s.events.push({type,trusted:e.isTrusted,id:e.pointerId,primary:e.isPrimary,pointerType:e.pointerType,x:e.clientX,y:e.clientY,buttons:e.buttons,button:e.button,detail:e.detail,
    targetNode:t.node,targetDirection:t.direction,targetPort:t.port,exactSocket:t.exactSocket,targetTag:t.tag,targetClass:String(t.cls??''),hitNode:h.node,hitDirection:h.direction,hitPort:h.port,
    sourceOwned:s.source?.hasPointerCapture?.(e.pointerId)??false,sourceMatches:t.socket===s.source})
  },{capture:true,passive:true})
 },eventsKey)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 page.on('response',r=>{if(r.url().endsWith('/api/authoring')){pendingResponses.push(r.finished().then(e=>{if(e)throw e;assert.equal(r.status(),200)}))}})
 page.on('pageerror',e=>errors.push(String(e)))
 await page.goto(url);await ready();await button('适应画布').click();await settle()
 assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 assert.deepEqual(state(await disk()),initial)
 // Baseline for different admission: established capture lost before native up.
 await directCase('positive real captured drag',{})
 await tapControl()
 await altControl()
 await directCase('established real capture loss control',{established:true})
 await directCase('explicit early pending-capture fault injection',{fault:true})
 // Complementary terminal and begin-failure controls. If the UA emits a
 // held move on protocol release, explicitly record that limitation.
 await directCase('positive native captured protocol terminal',{terminalOnly:true})
 await directCase('explicit early pending-capture fault before native protocol terminal',{fault:true,terminalOnly:true})
 await directCase('explicit capture begin no ownership fault',{beginFault:'no-own'})
 await directCase('explicit capture begin exception fault',{beginFault:'throw'})
 await keyboardTapControl()
 assert.deepEqual(errors,[])
 console.log('WIRE_CAPTURE_FAULT_SUMMARY '+JSON.stringify({dpr,browser:browser.version(),faultInjectionOnly:true,observations:observations.map(o=>({label:o.label,rawChanged:o.rawChanged,writes:o.writes,requests:o.requests.map(a=>a.action)}))}))
}finally{if(browser)await browser.close();if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}await rm(tmp,{recursive:true,force:true})}
