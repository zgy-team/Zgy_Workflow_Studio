import assert from 'node:assert/strict'
import {ref,markRaw} from 'vue'
import {useCanvasSelection} from '../src/useCanvasSelection.js'
import {snapshot,position} from '../src/canvasMotion.js'
import {headerBinding,validHeaderBinding,headerViewportGeometry,sameHeaderViewportGeometry,createHeaderTailGuard} from '../src/nodeHeaderTerminal.js'

// Deterministic identity and existing actor tests. These events are deliberate
// model doubles, not evidence of browser trust/capture (independent Web QA).
function fixture(){
 const rect={left:260,top:100,width:900,height:800},win={innerWidth:1200,innerHeight:950,devicePixelRatio:1};let rectReads=0
 const view=markRaw({ownerDocument:{defaultView:win},getBoundingClientRect(){rectReads++;return {...rect}}}),root=markRaw({parentElement:view}),anchor=markRaw({parentElement:root,dataset:{nodeId:'a'},matches:s=>s==='.node-anchor[data-node-id]'})
 const article=markRaw({parentElement:anchor,dataset:{nodeId:'a'},matches:s=>s==='article[data-node-id]',
   closest:s=>s==='article[data-node-id]'?article:null,contains:el=>el===article||el===header||el===body||el===control})
 const header=markRaw({parentElement:article,isConnected:true,held:false,matches:s=>s==='header.zgy-gnode__header',
   hasPointerCapture:p=>p===1&&header.held,closest:s=>s==='.zgy-gnode__header'?header:null})
 const body=markRaw({closest:s=>s==='article[data-node-id]'?article:null})
 const control=markRaw({closest:s=>s==='article[data-node-id]'?article:s==='button,input,label'?control:null})
 view.contains=el=>article.contains(el)
 const graph=ref({nodes:[{id:'a',ref:'a@1',x:0,y:0},{id:'b',ref:'b@1',x:100,y:50},{id:'c',ref:'c@1',x:300,y:100}]})
 const edges=ref([{link:{source:'a',target:'b'},x1:20,y1:20,x2:110,y2:80,revision:'r1'}])
 const selected=ref(''),zoom=ref(2),notice=ref(''),workspace=ref(root),viewport=ref(view)
 let enabled=true,epoch=0,snap=false
 const commits=[]
 function same(scope){return scope.graph===graph.value&&scope.root===workspace.value&&scope.view===viewport.value&&validHeaderBinding(scope)}
 function capture(id,e){const scope=headerBinding(id,e,root,view),geometry=scope&&headerViewportGeometry(view);return scope&&geometry?{...scope,graph:graph.value,epoch,zoom:zoom.value,geometry}:null}
 const selection=useCanvasSelection({graph,edges,selected,zoom,notice,workspace,viewport,editable:()=>enabled,preview:()=>false,snapEnabled:()=>snap,
   headerScope:capture,sameHeaderGraphScope:same,currentHeaderScope:s=>enabled&&same(s)&&s.epoch===epoch&&s.zoom===zoom.value&&sameHeaderViewportGeometry(s.geometry,view),
   nodeSelectionScope:()=>({graph:graph.value,root:workspace.value,view:viewport.value,epoch}),
   sameNodeSelectionScope:s=>s.graph===graph.value&&s.root===workspace.value&&s.view===viewport.value&&s.epoch===epoch,
   commit(ops){commits.push(ops[0]);const op=ops[0];position(snapshot(graph.value.nodes,edges.value,op.ids),op.dx,op.dy);return true},measure(){}})
 const ev=(type,x=100,y=100,extra={})=>({type,clientX:x,clientY:y,currentTarget:anchor,target:header,
   isTrusted:true,isPrimary:type!=='click',pointerType:'mouse',pointerId:1,button:0,buttons:type==='pointerdown'||type==='pointermove'?1:0,detail:type==='click'?1:0,...extra})
 function down(extra={}){const e=ev('pointerdown',100,100,extra);selection.freshHeaderTail(e);selection.press('a',e,true);header.held=true;return e}
 function up(x,y,extra={}){const e=ev('pointerup',x,y,extra);selection.releasePending('a',e);header.held=false;return e}
 const click=(x,y,extra={})=>selection.suppressHeaderClick(ev('click',x,y,extra))
 return {view,root,anchor,article,header,body,control,graph,edges,selected,zoom,notice,workspace,viewport,commits,selection,ev,down,up,click,rect,win,rectReads:()=>rectReads,
   setEnabled:v=>enabled=v,bumpEpoch:()=>epoch++,setSnap:v=>snap=v}
}
let serial=0;const frames=new Map()
globalThis.requestAnimationFrame=fn=>{frames.set(++serial,fn);return serial}
globalThis.cancelAnimationFrame=id=>frames.delete(id)
const xy=f=>f.graph.value.nodes.map(n=>[n.x,n.y])
{
 const f=fixture();f.selection.set(['a','b'],'b')
 f.down();assert.equal(f.rectReads(),1);f.up(103,100);assert.equal(f.rectReads(),2);assert.equal(f.selection.active(),false);assert.equal(frames.size,0)
 assert.deepEqual(f.commits,[{kind:'translate',ids:['a','b'],dx:1.5,dy:0}]);assert.deepEqual(xy(f),[[1.5,0],[101.5,50],[300,100]])
 assert.equal(f.selection.ids.value.length,2)
 // Native click commonly has isPrimary=false. Exact wrong pointer/coordinate
 // and native keyboard detail0 never consume the terminal click token.
 for(const extra of [{pointerId:2},{isTrusted:false},{detail:0},{target:{closest:()=>null}},{button:1}])assert.equal(f.click(103,100,extra),false)
 assert.equal(f.click(104,100),false);assert.equal(f.click(103,100),true);assert.equal(f.click(103,100),false)
 // No old broad skipClick may consume the next keyboard selection.
 f.selection.select('a',f.ev('click',100,100,{detail:0,pointerId:-1}))
 assert.deepEqual(f.selection.ids.value,['a'])
 // Genuine new header click is not suppressed.
 f.down();f.up(101,101);assert.equal(f.commits.length,1);assert.equal(f.click(101,101),false)
}
{
 const f=fixture();f.selection.set(['b','a'],'b')
 f.down();for(const e of f.edges.value)e.revision='r2' // position-only ACK
 f.up(115,109);assert.deepEqual(f.commits,[{kind:'translate',ids:['b','a'],dx:7.5,dy:4.5}])
 assert.deepEqual(xy(f),[[7.5,4.5],[107.5,54.5],[300,100]])
 assert.deepEqual([f.edges.value[0].x1,f.edges.value[0].y1,f.edges.value[0].x2,f.edges.value[0].y2],[27.5,24.5,117.5,84.5])
 // Kit had truly started before release: pending fallback must do nothing,
 // and the existing finish actor still commits exactly once.
 f.down();const reads=f.rectReads();f.selection.start('a',f.ev('pointermove',102,100))
 const release=f.ev('pointerup',112,107);f.selection.releasePending('a',release);f.selection.finish('a',release)
 assert.equal(f.rectReads(),reads,'already-started gesture does not resample terminal geometry');assert.equal(f.commits.length,2);assert.deepEqual(f.commits[1],{kind:'translate',ids:['b','a'],dx:6,dy:3.5})
 f.header.held=false;assert.equal(frames.size,0)
}
{
 const f=fixture();f.selection.set(['a','b'],'b')
 f.setSnap(true);f.down();f.up(103,100);assert.deepEqual(f.commits,[]);assert.equal(f.click(103,100),true);assert.deepEqual(f.selection.ids.value,['a','b'])
}
{
 const f=fixture();f.selection.only('a');f.down()
 const w=f.rect.width;f.rect.width-=20;f.selection.retireHeaderTerminal();f.rect.width=w
 assert.equal(f.selection.active(),true,'resize retires only new terminal capability')
 f.up(115,109);assert.deepEqual(f.commits,[])
 // The ordinary already-started actor and its final position are not retired.
 f.down();f.selection.retireHeaderTerminal();f.selection.start('a',f.ev('pointermove',102,100))
 const up=f.ev('pointerup',115,109);f.selection.releasePending('a',up);f.selection.finish('a',up)
 assert.deepEqual(f.commits,[{kind:'translate',ids:['a'],dx:7.5,dy:4.5}])
}
for(const change of [
 f=>f.setEnabled(false),f=>f.bumpEpoch(),f=>f.zoom.value=1,f=>f.graph.value={nodes:[...f.graph.value.nodes]},
 f=>f.workspace.value={},f=>f.header.isConnected=false,f=>f.anchor.dataset.nodeId='wrong',
 f=>f.selection.only('b'),f=>f.header.held=false,
 f=>f.rect.left+=1,f=>f.rect.top+=1,f=>f.rect.width-=1,f=>f.rect.height-=1,
 f=>f.win.innerWidth+=1,f=>f.win.innerHeight+=1,f=>f.win.devicePixelRatio=2,
 f=>f.selection.cancel(),f=>f.selection.captureLost(f.ev('pointercancel',200,200))
]){
 const f=fixture();f.selection.only('a');f.down();change(f);f.up(115,109)
 assert.deepEqual(f.commits,[],change.toString());assert.equal(f.selection.active(),false)
}
for(const extra of [{isTrusted:false},{isPrimary:false},{pointerType:'touch'},{pointerType:'pen'},{altKey:true},{shiftKey:true},{ctrlKey:true},{metaKey:true},{button:1},{buttons:4}]){
 const f=fixture();f.selection.only('a');f.down(extra);f.up(115,109);assert.deepEqual(f.commits,[],JSON.stringify(extra))
}
for(const extra of [{isTrusted:false},{isPrimary:false},{pointerType:'touch'},{pointerType:'pen'},{altKey:true},{shiftKey:true},{ctrlKey:true},{metaKey:true},{button:1},{buttons:1},{currentTarget:{}},{target:{closest:()=>null}}]){
 const f=fixture();f.selection.only('a');f.down();f.up(115,109,extra);assert.deepEqual(f.commits,[],JSON.stringify(extra))
}
{
 const f=fixture();f.selection.only('a');f.down();f.selection.releasePending('a',f.ev('pointerup',200,200,{pointerId:2}));assert.equal(f.selection.active(),true)
 f.up(103,100);assert.equal(f.commits.length,1)
}
// Guard specifically suppresses a terminal tail dblclick (without pointerId
// on a legacy MouseEvent), and a mixed double from one prior drag + one tap;
// two new genuine clicks and fresh keyboard or unrelated controls remain.
{
 const f=fixture(),e=f.down(),scope=headerBinding('a',e,f.root,f.view),guard=createHeaderTailGuard(s=>validHeaderBinding(s))
 const up=f.ev('pointerup',115,109)
 const click=(detail,x=115,y=109,extra={})=>f.ev('click',x,y,{detail,...extra})
 const dbl=(x=115,y=109)=>f.ev('dblclick',x,y,{detail:2,pointerId:undefined,pointerType:undefined})
 guard.mark(scope,up);assert.equal(guard.click(click(2)),true);assert.equal(guard.double(dbl(116,109)),false);assert.equal(guard.double(dbl()),true);assert.equal(guard.double(dbl()),false)
 guard.mark(scope,up);assert.equal(guard.click(click(1)),true);guard.fresh(e);assert.equal(guard.click(click(2,100,100)),false);assert.equal(guard.double(dbl(100,100)),true)
 guard.mark(scope,up);assert.equal(guard.click(click(1)),true);guard.fresh(e);assert.equal(guard.click(click(1,100,100)),false);guard.fresh(e);assert.equal(guard.click(click(2,100,100)),false);assert.equal(guard.double(dbl(100,100)),false)
 guard.mark(scope,up);guard.fresh(e);assert.equal(guard.click(click(1,100,100)),false)
 guard.mark(scope,up);f.header.isConnected=false;assert.equal(guard.click(click(1)),false)
}
// Cancel already-started ordinary drags. These are controller doubles;
// baseline reproduction and native tail verification are separate browser QA.
function started(f,base,focus){
 f.selection.set(base,focus);f.down()
 f.selection.start('a',f.ev('pointermove',104,100))
 f.selection.move('a',null,f.ev('pointermove',128,117))
 for(const [id,fn] of [...frames]){frames.delete(id);fn()}
 assert.equal(f.selection.active(),true)
 assert.notDeepEqual(xy(f),[[0,0],[100,50],[300,100]])
}
for(const [base,focus] of [[['b','c'],'b'],[['b','a'],'b'],[[],'']]){
 const f=fixture(),prior=xy(f),edgePrior=structuredClone(JSON.parse(JSON.stringify(f.edges.value)))
 started(f,base,focus)
 assert.equal(f.selected.value,'a')
 f.selection.cancel()
 assert.deepEqual(f.selection.ids.value,base);assert.equal(f.selected.value,focus)
 assert.deepEqual(xy(f),prior);assert.deepEqual(JSON.parse(JSON.stringify(f.edges.value)),edgePrior)
 assert.equal(f.selection.active(),false);assert.equal(frames.size,0);assert.deepEqual(f.commits,[])
 // Ignore a different pointer; accept only the real matching native release.
 f.selection.releasePending('a',f.ev('pointerup',128,117,{pointerId:2}))
 assert.equal(f.click(128,117),false)
 f.up(128,117)
 assert.equal(f.click(128,117,{detail:0}),false)
 assert.equal(f.click(128,117,{pointerId:2}),false)
 assert.equal(f.click(129,117),false)
 assert.equal(f.click(128,117),true)
 assert.deepEqual(f.selection.ids.value,base);assert.equal(f.selected.value,focus)
 // A genuine subsequent click, and keyboard activation, are not swallowed.
 f.selection.select('a',f.ev('click',100,100,{detail:0,pointerId:-1}))
 assert.deepEqual(f.selection.ids.value,['a'])
 f.down();f.up(101,101);assert.equal(f.click(101,101),false)
}
{
 const f=fixture();started(f,['b','c'],'c')
 f.header.held=false
 f.selection.captureLost(f.ev('lostpointercapture',128,117,{button:-1,buttons:1}))
 assert.deepEqual(f.selection.ids.value,['b','c']);assert.equal(f.selected.value,'c')
 f.up(128,117);assert.equal(f.click(128,117),true);assert.deepEqual(f.commits,[])
}
{
 const f=fixture();started(f,['b','c'],'c')
 // Even an equal-looking legitimate new selection revokes the actor claim.
 f.selection.only('a');f.selection.cancel()
 assert.deepEqual(f.selection.ids.value,['a']);assert.equal(f.selected.value,'a')
 f.up(128,117);assert.equal(f.click(128,117),true);assert.deepEqual(f.commits,[])
}
{
 const f=fixture();started(f,['b','c'],'c')
 f.selection.only('b');f.selection.cancel()
 assert.deepEqual(f.selection.ids.value,['b']);assert.equal(f.selected.value,'b')
 f.up(128,117);assert.equal(f.click(128,117),true);assert.deepEqual(f.commits,[])
}
{
 const f=fixture();f.selection.set(['b','c'],'c');f.down()
 f.selection.only('b') // legitimate selection after press before Kit start
 f.selection.start('a',f.ev('pointermove',104,100));f.selection.cancel()
 assert.deepEqual(f.selection.ids.value,['a']);assert.equal(f.selected.value,'a')
}
{
 const f=fixture();started(f,['b','c'],'c')
 const replacement=structuredClone(JSON.parse(JSON.stringify(f.graph.value)));replacement.nodes[1].x=999
 f.graph.value=replacement;f.selection.cancel()
 assert.deepEqual(f.selection.ids.value,['a']);assert.equal(f.selected.value,'a')
 assert.deepEqual(f.graph.value,replacement)
 // New graph cannot be affected by the old actor's delayed release.
 f.up(128,117);assert.equal(f.click(128,117),false);assert.deepEqual(f.commits,[])
 // Old cancellation does not leave an ID-only skip in the next graph.
 f.selection.only('b');f.selection.select('a',f.ev('click',100,100,{detail:0,pointerId:-1}))
 assert.deepEqual(f.selection.ids.value,['a'])
}
{
 const f=fixture();started(f,['b','c'],'c');f.workspace.value={};f.selection.cancel()
 assert.deepEqual(f.selection.ids.value,['a']);assert.equal(f.selected.value,'a');assert.deepEqual(f.commits,[])
}
{
 const f=fixture();started(f,['b','c'],'c');f.selection.cancel()
 // Re-entry via a new native press of the same physical pointer retires
 // the unconsumed cancelled token, preserving its ordinary tap semantics.
 f.down();f.up(101,101);assert.equal(f.click(101,101),false)
}
// Real baseline native evidence: capture loss followed by a release on the
// original node body can yield click.target=article (common ancestor).
// These controller doubles keep that narrow target separate from body/port
// clicks and from the existing exact header-tail / mixed-double behavior.
function cancelledBody(f){
 started(f,['b','c'],'c')
 f.header.held=false;f.selection.captureLost(f.ev('lostpointercapture',128,117,{button:-1,buttons:1}))
 assert.deepEqual(f.selection.ids.value,['b','c']);assert.equal(f.selected.value,'c')
}
{
 const f=fixture();cancelledBody(f);f.up(128,117,{target:f.body})
 for(const extra of [{target:f.body},{target:f.control},{target:f.header},{pointerId:3},{detail:0},{isTrusted:false}])
   assert.equal(f.click(128,117,{target:f.article,...extra}),false)
 assert.equal(f.click(129,117,{target:f.article}),false)
 assert.equal(f.click(128,117,{target:f.article}),true)
 assert.deepEqual(f.selection.ids.value,['b','c']);assert.equal(f.selected.value,'c')
 // A new actual body press is never swallowed, even if it has detail 2.
 f.selection.freshHeaderTail(f.ev('pointerdown',128,117,{target:f.body}))
 assert.equal(f.click(128,117,{target:f.article,detail:2}),false)
 assert.equal(f.selection.suppressHeaderDouble(f.ev('dblclick',128,117,{target:f.article,detail:2})),false)
 f.selection.select('a',f.ev('click',128,117,{target:f.article,detail:1}))
 assert.deepEqual(f.selection.ids.value,['a']);assert.deepEqual(f.commits,[])
}
{
 const f=fixture();cancelledBody(f);f.up(128,117,{target:f.control})
 // A genuine port/control click isn't a common ancestor article tail.
 assert.equal(f.click(128,117,{target:f.control}),false)
 assert.equal(f.click(128,117,{target:f.article,detail:2}),true)
 assert.equal(f.selection.suppressHeaderDouble(f.ev('dblclick',128,117,{target:f.body,detail:2})),false)
 assert.equal(f.selection.suppressHeaderDouble(f.ev('dblclick',129,117,{target:f.article,detail:2})),false)
 assert.equal(f.selection.suppressHeaderDouble(f.ev('dblclick',128,117,{target:f.article,detail:2,pointerId:undefined,pointerType:undefined})),true)
}
{
 const f=fixture();cancelledBody(f)
 const other=markRaw({closest:s=>s==='article[data-node-id]'?other:null})
 f.up(128,117,{target:other})
 assert.equal(f.click(128,117,{target:f.article}),false)
}
for(const before of [true,false]){
 const f=fixture();cancelledBody(f)
 if(before)f.bumpEpoch()
 f.up(128,117,{target:f.body})
 if(!before)f.bumpEpoch()
 assert.equal(f.click(128,117,{target:f.article}),false,'retired page epoch cannot revive a cancelled tail')
}
// Fractional CSS coordinates from genuine pointerup round down on the
// browser's native click, including negative coordinates. Contract doubles
// exercise identity/neighbor/fresh rejection; native proof is a separate QA.
for(const [x,y] of [[753.89453125,380.46307373046875],[-12.125,-8.75],[13,10.75],[-13.25,10]]){
 for(const target of ['header','article']){
   const f=fixture()
   if(target==='article')cancelledBody(f)
   else {started(f,['b','c'],'c');f.selection.cancel()}
   const upTarget=target==='article'?f.body:f.header
   const clickTarget=target==='article'?f.article:f.header
   const click=(a,b,extra={})=>f.click(a,b,{target:clickTarget,...extra})
   const floorX=Math.floor(x),floorY=Math.floor(y)
   f.up(x,y,{target:upTarget})
   for(const [a,b] of [[floorX+1,floorY],[floorX,floorY+1],[floorX-1,floorY],[floorX,floorY-1]])
     assert.equal(click(a,b),false,'neighbor must not consume fractional tail')
   assert.equal(click(floorX,floorY,{pointerId:3}),false)
   assert.equal(click(floorX,floorY,{detail:0}),false)
   assert.equal(click(floorX,floorY,{isTrusted:false}),false)
   assert.equal(click(floorX,floorY,{target:target==='article'?f.body:f.article}),false)
   if(x!==floorX&&y!==floorY){
     assert.equal(click(floorX,y),false,'mixed axes are not a native click representation')
     assert.equal(click(x,floorY),false)
   }
   assert.equal(click(floorX,floorY,{detail:2}),true)
   assert.equal(f.selection.suppressHeaderDouble(f.ev('dblclick',floorX+1,floorY,{target:clickTarget,detail:2})),false)
   assert.equal(f.selection.suppressHeaderDouble(f.ev('dblclick',floorX,floorY,{target:clickTarget,detail:2,pointerId:undefined,pointerType:undefined})),true)
   assert.equal(click(floorX,floorY),false)
   assert.deepEqual(f.selection.ids.value,['b','c']);assert.deepEqual(f.commits,[])
 }
}
{
 const f=fixture();started(f,['b','c'],'c');f.selection.cancel()
 f.up(753.89453125,380.46307373046875)
 assert.equal(f.click(753.89453125,380.46307373046875),true,'subpixel native coordinate pair remains supported')
}
{
 const f=fixture();started(f,['b','c'],'c');f.selection.cancel()
 f.up(753.89453125,380.46307373046875)
 f.down();f.up(101,101)
 assert.equal(f.click(753,380),false,'new trusted input retires the cancelled fractional tail')
}
{
 const f=fixture();started(f,['b','c'],'c');f.selection.cancel()
 f.up(753.89453125,380.46307373046875);f.bumpEpoch()
 assert.equal(f.click(753,380),false,'stale fractional tail cannot cross scope')
}
{
 const f=fixture();started(f,['b','c'],'c');f.selection.cancel()
 f.up(753.89453125,380.46307373046875)
 assert.equal(f.click(753,380),true)
 f.down()
 assert.equal(f.click(100,100,{detail:2}),false,'fresh header click remains normal')
 assert.equal(f.selection.suppressHeaderDouble(f.ev('dblclick',100,100,{detail:2})),true,'mixed header double guard remains exact')
}
delete globalThis.requestAnimationFrame;delete globalThis.cancelAnimationFrame
console.log('PASS: pending-only native-header contract, exact shared actor/selection/edge/snap, ACK identity, retired/cancel/modifiers/capture, scoped native tail click and dblclick')
