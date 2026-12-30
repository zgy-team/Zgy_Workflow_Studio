import assert from 'node:assert/strict'
import {createGestureQueue,applyPosition} from '../src/gestureQueue.js'
const copy=x=>JSON.parse(JSON.stringify(x))
const rev=i=>'stored:'+String(i).padStart(64,'0')
const initial=()=>({workspace:'maya-blank',revision:rev(0),graph:{nodes:[{id:'a',x:0,y:0},{id:'b',x:10,y:5}]},layout:{notes:[{id:'n',x:0,y:0}],groups:[]}})
const operation={kind:'translate',ids:['a','b'],dx:10,dy:2}
const tick=()=>new Promise(r=>setImmediate(r))
function setup(mode='normal'){
 let checkpoint=initial(),authoritative=initial(),visual=initial(),i=0,seq=0
 const release=[],calls=[],errors=[]
 const ackFor=(workspace,payload,baseRevision)=>({api:1,workspace,gestureId:payload.gestureId,revision:authoritative.revision,status:'current',requestDigest:'a'.repeat(64),receipt:{id:payload.gestureId,baseRevision,requestDigest:'a'.repeat(64),resultGeneration:'b'.repeat(32)}})
 let lastReceipt
 const request=async(action,workspace,payload)=>{
   calls.push({action,workspace,payload:payload&&copy(payload)})
   if(action==='load'){
     const result=copy(authoritative)
     if(mode==='external') result.revision=rev(999)
     return result
   }
   if(action==='gesture-receipt')return mode!=='conflict'?lastReceipt:{api:1,workspace,status:'unknown'}
   await new Promise(r=>release.push(r))
   if(mode==='conflict')throw Object.assign(Error('conflict'),{status:409})
   const base=authoritative.revision
   authoritative.revision=rev(++i)
   applyPosition(authoritative.graph,authoritative.layout,payload.operation)
   lastReceipt=ackFor(workspace,payload,base)
   if(mode==='lost')throw Error('lost acknowledgement')
   if(mode==='wrong-id')return {...lastReceipt,gestureId:'f'.repeat(32)}
   return lastReceipt
 }
 const actor=createGestureQueue({request,readCheckpoint:()=>checkpoint,project:op=>applyPosition(visual.graph,visual.layout,op),ack:s=>checkpoint=s,changed:()=>{},failed:e=>errors.push(e),id:()=>String(++seq).padStart(32,'0')})
 return {actor,calls,release,errors,checkpoint:()=>checkpoint,visual:()=>visual}
}
{
 const {actor,calls,release,errors,checkpoint,visual}=setup()
 assert(actor.enqueue('maya-blank',operation)); assert(actor.enqueue('maya-blank',operation))
 assert(actor.enqueue('maya-blank',{kind:'move-note',id:'n',x:60,y:70}))
 assert.equal(visual().graph.nodes[0].x,20);assert.equal(calls.length,1)
 for(let i=0;i<3;i++){release.shift()();await tick()}
 assert(await actor.barrier());assert.equal(errors.length,0)
 assert.deepEqual(checkpoint().graph,visual().graph);assert.deepEqual(checkpoint().layout,visual().layout)
 assert.deepEqual(calls.map(c=>c.action),['gesture-commit','gesture-receipt','load','gesture-commit','gesture-receipt','load','gesture-commit','gesture-receipt','load'])
 assert.deepEqual(calls.filter(c=>c.action==='gesture-commit').map(c=>c.payload.revision),[rev(0),rev(1),rev(2)])
}
for(const mode of ['conflict','wrong-id','external']){
 const {actor,calls,release,errors,checkpoint,visual}=setup(mode)
 assert(actor.enqueue('maya-blank',operation));assert(actor.enqueue('maya-blank',operation))
 release.shift()();await tick()
 assert(!(await actor.barrier()));assert(actor.blocked());assert.equal(errors.length,1)
 assert.equal(calls.filter(c=>c.action==='gesture-commit').length,1)
 assert.equal(checkpoint().revision,rev(0));assert.equal(visual().graph.nodes[0].x,20)
 assert.equal(actor.recovery().length,2)
}
{
 const {actor,calls,release}=setup('lost')
 assert(actor.enqueue('maya-blank',operation))
 release.shift()();await tick();assert(await actor.barrier())
 assert.deepEqual(calls.map(c=>c.action),['gesture-commit','gesture-receipt','load'])
 assert.deepEqual(calls[0].payload,calls[1].payload)
}
// A close barrier may be requested twice by the window manager while an
// edit is in flight. Both wait on the same actor, with no extra mutation.
// A later released gesture is still captured by that barrier.
for(const mode of ['normal','conflict']){
 const {actor,calls,release,checkpoint,visual}=setup(mode)
 assert(actor.enqueue('maya-blank',operation))
 let firstDone=false,secondDone=false
 const first=actor.barrier().then(result=>{firstDone=true;return result})
 const second=actor.barrier().then(result=>{secondDone=true;return result})
 await tick()
 assert(!firstDone&&!secondDone)
 assert(actor.enqueue('maya-blank',operation))
 assert.equal(calls.filter(c=>c.action==='gesture-commit').length,1)
 release.shift()();await tick()
 if(mode==='normal'){
   assert(!firstDone&&!secondDone)
   assert.equal(calls.filter(c=>c.action==='gesture-commit').length,2)
   release.shift()();assert(await first);assert(await second)
   assert.deepEqual(checkpoint().graph,visual().graph)
 }else{
   assert(!(await first));assert(!(await second))
   assert(actor.blocked());assert.equal(actor.recovery().length,2)
   assert.equal(calls.filter(c=>c.action==='gesture-commit').length,1)
 }
}
console.log('gesture queue contract: FIFO, loss recovery, conflict, invalid receipt, external revision passed.')
