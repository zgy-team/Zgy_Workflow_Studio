import assert from 'node:assert/strict'
import {ref,markRaw} from 'vue'
import {useCanvasSelection} from '../src/useCanvasSelection.js'
import {snapshot,position} from '../src/canvasMotion.js'
const graph=ref({nodes:[{id:'a',x:5,y:7},{id:'b',x:37,y:-14},{id:'c',x:-100,y:80}]})
const edges=ref([{link:{source:'b',target:'c'},x1:44,y1:8,x2:-90,y2:85}]),zoom=ref(2),selected=ref(''),notice=ref(''),viewport=ref({focus(){}}),workspace=ref({})
const frames=new Map(),commits=[];let counter=0,snap=true
globalThis.requestAnimationFrame=fn=>{frames.set(++counter,fn);return counter}
globalThis.cancelAnimationFrame=id=>frames.delete(id)
const flush=()=>{for(const [id,fn] of [...frames]){frames.delete(id);fn()}}
const title=markRaw({held:false,setPointerCapture(){this.held=true},hasPointerCapture(){return this.held},releasePointerCapture(){this.held=false}})
const selection=useCanvasSelection({graph,edges,zoom,selected,notice,viewport,workspace,editable:()=>true,preview:()=>false,snapEnabled:()=>snap,measure(){},commit(ops){commits.push(ops[0]);const op=ops[0];position(snapshot(graph.value.nodes,edges.value,op.ids),op.dx,op.dy);return true},groupScope:g=>({ids:g.nodeIds}),currentGroupScope:()=>true})
const event=(x,y,extra={})=>({isTrusted:true,isPrimary:true,button:0,pointerId:1,pointerType:'mouse',buttons:1,clientX:x,clientY:y,type:'pointermove',target:{closest:()=>null},currentTarget:title,preventDefault(){},stopPropagation(){},...extra})
const xy=()=>graph.value.nodes.map(n=>[n.x,n.y])
function begin(id){selection.press(id,event(100,100,{type:'pointerdown'}),true);selection.start(id,event(104,100))}
function end(id,x,y){selection.finish(id,event(x,y,{type:'pointerup',buttons:0}))}
selection.set(['a','b']);begin('b');snap=false // deliberately mutate session setting after down; actor must keep admitted mode
selection.move('b',null,event(112,100));flush();assert.deepEqual(xy(),[[8,7],[40,-14],[-100,80]])
end('b',130,88);assert.deepEqual(commits,[{kind:'translate',ids:['a','b'],dx:23,dy:-6}]);assert.deepEqual(xy(),[[28,1],[60,-20],[-100,80]]);assert.deepEqual([edges.value[0].x1,edges.value[0].y1],[67,2]);assert.equal(frames.size,0)
// Session off keeps exact old fractional physical delta / zoom.
begin('b');end('b',105,103);assert.deepEqual(commits.at(-1),{kind:'translate',ids:['a','b'],dx:2.5,dy:1.5})
const saved=xy(),count=commits.length;snap=true;begin('b');selection.move('b',null,event(140,140));flush();end('b',100,100);assert.deepEqual(xy(),saved);assert.equal(commits.length,count)
begin('b');selection.move('b',null,event(150,130));flush();selection.cancel();assert.deepEqual(xy(),saved);assert.equal(commits.length,count);assert.equal(frames.size,0)
// Group title uses minX/minY, not pointer/title geometry or first arbitrary member.
const group={id:'g',nodeIds:['b','a']};assert.equal(selection.groupPress(group,event(100,100,{type:'pointerdown'})),true);selection.groupMove(group,event(128,126));flush();selection.groupRelease(group,event(128,126,{type:'pointerup',buttons:0}));assert.deepEqual(commits.at(-1),{kind:'translate',ids:['b','a'],dx:9.5,dy:18.5});assert.deepEqual(xy(),[[40,21],[72,0],[-100,80]])
// Whole-selection bound rejects the final release, restores preview and emits no commit.
graph.value.nodes[0].x=99999;graph.value.nodes[1].x=100000;selection.set(['a','b']);const before=xy(),previous=commits.length;begin('a');end('a',116,100);assert.deepEqual(xy(),before);assert.equal(commits.length,previous);assert.match(notice.value,/未保存/)
delete globalThis.requestAnimationFrame;delete globalThis.cancelAnimationFrame
console.log('PASS snap-mode press snapshot, final release, common group delta, off old fraction, return/cancel/bounds zero write.')
