import assert from 'node:assert/strict'
import {effect,ref,markRaw,isReactive,stop} from 'vue'
import {useCanvasSelection} from '../src/useCanvasSelection.js'
const selected=ref('outside'),graph=ref({nodes:[{id:'outside'},{id:'inside'},{id:'touch'}]}),zoom=ref(1),edges=ref([])
const held=new Set(),released=[],commits=[]
const viewport=ref(markRaw({
 getBoundingClientRect:()=>({left:100,top:50}),
 setPointerCapture:id=>held.add(id),hasPointerCapture:id=>held.has(id),
 releasePointerCapture:id=>{held.delete(id);released.push(id)}
}))
const node=(id,rect)=>({dataset:{nodeId:id},getBoundingClientRect:()=>rect})
const workspace=ref(markRaw({querySelectorAll:s=>{
 assert.equal(s,'article[data-node-id]')
 return [node('outside',{left:0,right:50,top:0,bottom:40}),node('inside',{left:120,right:140,top:80,bottom:100}),
         node('touch',{left:170,right:190,top:110,bottom:130})]
}}))
let editable=true
const selection=useCanvasSelection({graph,selected,viewport,workspace,zoom,edges,editable:()=>editable,
 preview:()=>false,commit:ops=>{commits.push(ops);return true},measure:()=>{},notice:ref('')})
const state=selection.marqueeState
assert.equal(isReactive(state),false)
selection.only('outside')
const shell=[],child=[]
const shellEffect=effect(()=>shell.push({active:selection.active(),ids:[...selection.ids.value],state}))
const childEffect=effect(()=>child.push(state.rectangle.value))
const event=(x,y,extra={})=>({clientX:x,clientY:y,pointerId:1,isPrimary:true,button:0,shiftKey:true,target:viewport.value,preventDefault(){},type:'pointermove',...extra})
assert.equal(selection.active(),false);assert.equal(child.at(-1),null)
assert.equal(selection.beginBox(event(110,60,{shiftKey:false})),false)
assert.equal(selection.beginBox(event(110,60,{target:{}})),false)
editable=false;assert.equal(selection.beginBox(event(110,60)),false);editable=true
assert.equal(selection.beginBox(event(110,60)),true);assert.equal(held.has(1),true)
assert.equal(selection.active(),true);assert.deepEqual(child.at(-1),{left:10,top:10,width:0,height:0})
const shellDuring=shell.length,childDuring=child.length
for(let i=1;i<=64;i++){
 assert.equal(selection.updateBox(event(110+i,60+i)),true)
 assert.deepEqual(state.rectangle.value,{left:10,top:10,width:i,height:i})
}
assert.equal(shell.length,shellDuring,'pointer frames must not trigger shell active/selection subscriptions')
assert.equal(child.length,childDuring+64)
assert.equal(isReactive(state.rectangle.value),false)
assert.equal(selection.updateBox(event(170,110,{pointerId:2})),false)
assert.equal(selection.finishBox(event(170,110,{pointerId:2,type:'pointerup'})),false)
assert.equal(selection.finishBox(event(170,110,{type:'pointerup'})),true)
assert.deepEqual(selection.ids.value,['outside','inside','touch'])
assert.equal(selected.value,'touch');assert.equal(selection.active(),false);assert.equal(state.rectangle.value,null)
assert.equal(held.has(1),false);assert.deepEqual(released,[1])
// Reverse-direction geometry is screen/viewport-local, no camera transform.
assert.equal(selection.beginBox(event(160,120)),true)
selection.updateBox(event(110,80))
assert.deepEqual(state.rectangle.value,{left:10,top:30,width:50,height:40})
const prior=[...selection.ids.value]
selection.cancel()
assert.equal(selection.active(),false);assert.equal(state.rectangle.value,null);assert.deepEqual(selection.ids.value,prior)
selection.beginBox(event(160,120));selection.updateBox(event(110,80))
selection.captureLost(event(110,80,{type:'lostpointercapture'}))
assert.equal(selection.active(),false);assert.equal(state.rectangle.value,null)
selection.beginBox(event(160,120));selection.updateBox(event(110,80))
selection.finishBox(event(110,80,{type:'pointercancel'}))
assert.equal(selection.active(),false);assert.equal(state.rectangle.value,null)
selection.beginBox(event(110,60));selection.finishBox(event(111,61,{type:'pointerup'}))
assert.deepEqual(selection.ids.value,prior);assert.equal(state.rectangle.value,null)
selection.beginBox(event(110,60));selection.updateBox(event(170,110))
selection.cancelBox()
assert.equal(selection.finishBox(event(170,110,{type:'pointerup'})),false)
assert.deepEqual(selection.ids.value,prior);assert.equal(selection.active(),false)
selection.press('outside',event(1,1,{target:{closest:()=>null}}),true)
assert.equal(selection.active(),true)
selection.cancelBox();assert.equal(selection.active(),true,'box cancel is not a node gesture cancel')
selection.releasePending('outside',event(1,1,{type:'pointerup'}));assert.equal(selection.active(),false)
assert.equal(held.size,0);assert.equal(commits.length,0,'marquee selection never writes document')
assert.equal(shell.every(row=>row.state===state),true)
stop(shellEffect);stop(childEffect)
console.log('PASS: real selection controller rectangle child isolation, stable active boundaries, reverse and inclusive hits, terminal cancel, no edit.')
