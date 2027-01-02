import assert from 'node:assert/strict'
import {socketMiddlePanTarget,trySocketPanCapture,releaseSocketPanCapture} from '../src/cameraSocketPan.js'

// Minimal deterministic DOM identity adapter: no fabricated browser input
// claims. Actual connected/disabled/left/Space behavior is tested in Web QA.
function fixture(direction='input'){
 const view={},root={parentElement:view},anchor={parentElement:root,dataset:{nodeId:'node'},matches:s=>s==='.node-anchor[data-node-id]'}
 const article={parentElement:anchor,dataset:{nodeId:'node'}}
 const socket={disabled:false,matches:s=>s===':disabled'&&socket.disabled},row={
   dataset:{portDirection:direction,portId:'a'},querySelector:s=>s==='button.zgy-gport__socket'?socket:null,
   closest:s=>s==='article[data-node-id]'?article:null
 }
 socket.closest=s=>s==='button.zgy-gport__socket'?socket:s==='[data-port-id][data-port-direction]'?row:null
 const target={closest:s=>s==='button.zgy-gport__socket'?socket:null}
 view.contains=element=>element===socket
 const graph={nodes:[{id:'node',ref:'builtin.test@1.0.0'}]},spec={ref:'builtin.test@1.0.0',inputs:[{name:'a'}],outputs:[{name:'a'}]}
 const e={target,button:1,isTrusted:true,isPrimary:true,pointerType:'mouse'}
 const find=()=>socketMiddlePanTarget(e,view,root,graph,ref=>ref===spec.ref?spec:null)
 return {view,root,anchor,article,row,socket,graph,spec,e,find}
}
for(const direction of ['input','output']){
 const f=fixture(direction)
 assert.equal(f.find(),f.socket)
}
for(const modify of [
 f=>f.e.button=0,f=>f.e.button=2,f=>f.e.isTrusted=false,f=>f.e.isPrimary=false,
 f=>f.e.pointerType='touch',f=>f.e.pointerType='pen',f=>f.e.target={closest:()=>null},
 f=>f.socket.disabled=true,f=>f.socket.matches=()=>true,f=>f.row.dataset.portDirection='bogus',
 f=>f.row.dataset.portId='missing',f=>f.row.querySelector=()=>({}),f=>f.row.closest=()=>null,
 f=>f.root.parentElement={},f=>f.anchor.parentElement={},f=>f.view.contains=()=>false,
 f=>f.anchor.dataset.nodeId='different',f=>f.article.dataset.nodeId='stale',
 f=>f.graph.nodes=[],f=>f.graph.nodes.push({...f.graph.nodes[0]}),f=>f.graph.nodes[0].ref='stale',
 f=>f.spec.inputs=[],f=>f.spec.inputs.push({name:'a'})
]){
 const f=fixture();modify(f);assert.equal(f.find(),null,modify.toString())
}
function owner({held=false,failed=false,throwSet=false,throwAfter=false,throwInitial=false}={}){
 const calls=[],v={
   hasPointerCapture(pointer){calls.push(['has',pointer]);if(throwInitial&&calls.length===1)throw Error('initial');return held},
   setPointerCapture(pointer){calls.push(['set',pointer]);if(throwSet)throw Error('capture');if(!failed)held=true;if(throwAfter)throw Error('late error')},
   releasePointerCapture(pointer){calls.push(['release',pointer]);held=false}
 }
 return {v,calls,held:()=>held}
}
{
 const o=owner();assert.equal(trySocketPanCapture(o.v,7),true);assert(o.held())
 releaseSocketPanCapture(o.v,7);assert(!o.held())
 assert.deepEqual(o.calls,[['has',7],['set',7],['has',7],['has',7],['release',7]])
}
{
 const o=owner({held:true});assert.equal(trySocketPanCapture(o.v,7),false);assert(o.held())
 assert.deepEqual(o.calls,[['has',7]])
}
for(const options of [{failed:true},{throwSet:true},{throwAfter:true},{throwInitial:true}]){
 const o=owner(options);assert.equal(trySocketPanCapture(o.v,7),false);assert(!o.held())
 assert.equal(o.calls.filter(c=>c[0]==='release').length,options.throwAfter?1:0)
 assert(o.calls.every(c=>c[1]===7))
}
console.log('PASS: trusted current enabled socket middle-only admission, capture before actor, refuse prior owner and safe partial-capture release')
