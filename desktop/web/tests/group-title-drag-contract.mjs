import assert from 'node:assert/strict'
import {ref,markRaw} from 'vue'
import {useCanvasSelection} from '../src/useCanvasSelection.js'
import {snapshot,position} from '../src/canvasMotion.js'
const graph=ref({nodes:[{id:'a',x:0,y:0},{id:'b',x:100,y:50},{id:'c',x:300,y:100}]})
const edges=ref([{link:{source:'a',target:'b'},x1:20,y1:30,x2:110,y2:80,revision:'r1'},
 {link:{source:'b',target:'c'},x1:120,y1:90,x2:330,y2:130,revision:'r1'}])
const notes=[{id:'note',x:30,y:30}],group={id:'g',nodeIds:['a','b']},other={id:'other',nodeIds:['b','c']}
const focused=[]
const selected=ref(''),zoom=ref(2),viewport=ref({focus:options=>focused.push(options)}),workspace=ref({}),notice=ref('')
const held=new Map(),frame=new Map(),commits=[];let next=0,enabled=true,epoch=0,revision='r1',measures=0,workspaceTag='workspace-1'
globalThis.requestAnimationFrame=fn=>{frame.set(++next,fn);return next}
globalThis.cancelAnimationFrame=id=>frame.delete(id)
function flush(){for(const [id,fn] of [...frame]){frame.delete(id);fn()}}
function title(id){return markRaw({id,isConnected:true,setPointerCapture:p=>held.set(p,id),hasPointerCapture:p=>held.get(p)===id,
 releasePointerCapture:p=>{if(held.get(p)===id)held.delete(p)}})}
const one=title('one'),two=title('two')
const groupScope=(g,el)=>el.isConnected?{g,el,ids:[...g.nodeIds],graph:graph.value,edges:edges.value,zoom:zoom.value,epoch,workspaceTag}:null
const sameGroupGraphScope=s=>s.graph===graph.value&&s.workspaceTag===workspaceTag
const currentGroupScope=s=>sameGroupGraphScope(s)&&enabled&&s.el.isConnected&&s.graph===graph.value&&s.edges===edges.value&&s.zoom===zoom.value&&s.epoch===epoch&&
 s.ids.length===s.g.nodeIds.length&&s.ids.every((id,i)=>id===s.g.nodeIds[i])
const selection=useCanvasSelection({graph,selected,viewport,workspace,zoom,edges,notice,editable:()=>enabled,preview:()=>false,
 commit:ops=>{commits.push(ops);const op=ops[0];position(snapshot(graph.value.nodes,edges.value,op.ids),op.dx,op.dy);return true},
 measure:()=>measures++,groupScope,currentGroupScope,sameGroupGraphScope})
function event(x,y,extra={}){
 const e={isTrusted:true,isPrimary:true,button:0,pointerType:'mouse',pointerId:1,buttons:1,detail:1,
   clientX:x,clientY:y,type:'pointermove',currentTarget:one,target:one,
   prevented:false,stopped:false,preventDefault(){this.prevented=true},stopPropagation(){this.stopped=true},...extra}
 return e
}
function nodeXY(){return graph.value.nodes.map(({x,y})=>[x,y])}
function edgeXY(){return edges.value.map(({x1,y1,x2,y2})=>[x1,y1,x2,y2])}
const begin=(g=group,extra={})=>selection.groupPress(g,event(100,100,{type:'pointerdown',...extra}))
const move=(x,y,g=group,extra={})=>selection.groupMove(g,event(x,y,extra))
const end=(x,y,g=group,extra={})=>selection.groupRelease(g,event(x,y,{type:'pointerup',buttons:0,...extra}))
const click=(g=group,extra={})=>selection.suppressGroupClick(g,event(100,100,{type:'click',...extra}))
selection.only('c')
for(const extra of [{isTrusted:false},{button:1},{pointerType:'touch'},{isPrimary:false},{shiftKey:true},{ctrlKey:true},{metaKey:true},{altKey:true}])assert.equal(begin(group,extra),false)
assert.equal(selection.active(),false)
assert.equal(begin(),true);assert.equal(selection.active(),true)
move(101,101);assert.deepEqual(selection.ids.value,['c']);assert.equal(frame.size,0);assert.equal(focused.length,0)
assert.equal(end(101,101),true);assert.equal(selection.active(),false);assert.equal(held.size,0)
assert.equal(click(),false,'below threshold native click still edits title')
assert.equal(commits.length,0)
// Actual movement selects exact membership, moves shared edge endpoint only
// once, and leaves external node/note untouched. No preview writes.
begin();move(120,90);move(140,80);assert.equal(frame.size,1)
assert.deepEqual(selection.ids.value,['a','b']);assert.deepEqual(focused,[{preventScroll:true}]);flush()
assert.deepEqual(nodeXY(),[[20,-10],[120,40],[300,100]])
assert.deepEqual(edgeXY(),[[40,20,130,70],[140,80,330,130]])
assert.deepEqual(notes,[{id:'note',x:30,y:30}]);assert.equal(commits.length,0)
end(140,80);assert.deepEqual(commits,[[{kind:'translate',ids:['a','b'],dx:20,dy:-10}]])
assert.deepEqual(nodeXY(),[[20,-10],[120,40],[300,100]])
assert.equal(selection.active(),false);assert.equal(held.size,0)
assert.equal(click(other,{currentTarget:two}),false);assert.equal(click(group,{pointerId:2}),false)
assert.equal(click(group,{detail:0,pointerId:-1}),false,'keyboard activation is not consumed')
assert.equal(click(),true);assert.equal(click(),false)
// A second group drag may continue while the prior exact ACK only advances
// revision, never replaces graph/edge objects. The overlapping member moves once.
assert.equal(begin(other,{currentTarget:two}),true)
move(110,120,other,{currentTarget:two});flush()
revision='r2';for(const edge of edges.value)edge.revision=revision
end(120,140,other,{currentTarget:two})
assert.deepEqual(commits[1],[{kind:'translate',ids:['b','c'],dx:10,dy:20}])
assert.deepEqual(nodeXY(),[[20,-10],[130,60],[310,120]])
assert.deepEqual(selection.ids.value,['b','c'])
// Fresh legitimate press clears old click token even when no old click fired.
begin(other,{currentTarget:two});end(100,100,other,{currentTarget:two})
assert.equal(click(other,{currentTarget:two}),false)
const saved=nodeXY(),savedEdges=edgeXY(),count=commits.length
function assertCancelled(){assert.deepEqual(nodeXY(),saved);assert.deepEqual(edgeXY(),savedEdges)
 assert.deepEqual(selection.ids.value,['b','c']);assert.equal(selection.active(),false)
 assert.equal(held.size,0);assert.equal(frame.size,0);assert.equal(commits.length,count)}
// Explicit Escape/blur clearGesture route, capture loss and frozen admission
// retire the local actor only, restore original selection/edges and don't write.
for(const cancel of [()=>selection.cancel(),()=>selection.cancelGroup(),()=>selection.captureLost(event(150,130,{type:'pointercancel'})),
 ()=>{held.clear();selection.checkCapture(event(150,130,{type:'pointerup'}))},
 ()=>{enabled=false;move(150,130);enabled=true},()=>{epoch++;end(150,130)}]){
 begin();move(150,130);flush();assert.notDeepEqual(nodeXY(),saved)
 cancel();assertCancelled();assert.equal(click(),true)
}
begin();selection.cancelGroup();assertCancelled();assert.equal(click(),true,'canceled pending press must not edit title')
begin();move(130,130);flush();const oldIds=group.nodeIds;group.nodeIds=['a'];end(130,130)
group.nodeIds=oldIds;assertCancelled()
begin();move(130,130);flush();selection.groupCaptureLost(group,event(130,130,{type:'lostpointercapture'}));assertCancelled()
begin();move(130,130);flush();end(130,130,group,{pointerId:2});assert.equal(selection.active(),true)
selection.cancelGroup();assertCancelled()
// Capture-phase Escape works even after focus moved to an editor input.
// Synthetic keys and unrelated pointers must not suppress normal operations.
begin();move(140,120);flush()
const fakeEsc=event(0,0,{key:'Escape',isTrusted:false,target:{tagName:'INPUT'}})
selection.groupEscape(fakeEsc);assert.equal(selection.active(),true);assert.equal(fakeEsc.prevented,false)
const esc=event(0,0,{key:'Escape',target:{tagName:'INPUT'}})
selection.groupEscape(esc);assertCancelled();assert.equal(esc.prevented,true);assert.equal(esc.stopped,true)
const idleEsc=event(0,0,{key:'Escape'});selection.groupEscape(idleEsc);assert.equal(idleEsc.prevented,false)
begin();move(140,120);flush()
const fakeOther=event(0,0,{pointerId:2,isTrusted:false});selection.groupOtherPointer(fakeOther)
assert.equal(selection.active(),true)
const secondPointer=event(0,0,{pointerId:2,pointerType:'touch'})
selection.groupOtherPointer(secondPointer);assertCancelled();assert.equal(secondPointer.prevented,false);assert.equal(secondPointer.stopped,false)
begin();move(140,120);flush();const secondButton=event(0,0,{button:1})
selection.groupOtherPointer(secondButton);assertCancelled();assert.equal(secondButton.prevented,false);assert.equal(secondButton.stopped,false)
// Once a structural graph or workspace identity changes, cancel reverts
// only old preview proxies. It must not overwrite the new selection.
begin();move(140,120);flush()
graph.value={nodes:[{id:'a',x:900,y:900},{id:'c',x:800,y:800}]}
selection.only('a');selection.cancelGroup()
assert.deepEqual(selection.ids.value,['a']);assert.deepEqual(nodeXY(),[[900,900],[800,800]])
assert.equal(commits.length,count);assert.equal(held.size,0)
graph.value={nodes:[{id:'a',x:0,y:0},{id:'b',x:100,y:50},{id:'c',x:300,y:100}]}
selection.only('c');begin();move(140,120);flush()
workspaceTag='workspace-2';selection.only('b');selection.cancelGroup()
assert.deepEqual(selection.ids.value,['b']);assert.deepEqual(nodeXY(),[[0,0],[100,50],[300,100]])
assert.equal(commits.length,count);assert.equal(held.size,0)
assert.ok(measures>0)
delete globalThis.requestAnimationFrame;delete globalThis.cancelAnimationFrame
console.log('PASS: group native click threshold, single shared translate actor, exact members/overlap/edges, ACK continuity, cancel/freeze/capture/scope and click suppression.')
