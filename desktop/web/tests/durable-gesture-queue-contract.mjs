import assert from 'node:assert/strict'
import {createDurableGestureQueue,capturePosition} from '../src/durableGestureQueue.js'
import {applyPosition} from '../src/gestureQueue.js'
const copy=x=>JSON.parse(JSON.stringify(x))
const rev=i=>'stored:'+String(i).padStart(64,'0')
const initial=()=>({workspace:'maya-blank',revision:rev(0),graph:{nodes:[{id:'a',x:0,y:0},{id:'b',x:10,y:5}]},layout:{notes:[{id:'n',x:0,y:0}],groups:[]}})
const operation={kind:'translate',ids:['a','b'],dx:10,dy:2}
const tick=()=>new Promise(r=>setImmediate(r))
function setup(faultAction=null,mode='after'){
 let checkpoint=initial(),authoritative=initial(),visual=initial(),i=0,seq=0,sessionSeq=0,token=null,rows=[],next=1
 const calls=[],errors=[],proofs=new Map(),release=[]
 let hold=false,faulted=false,closed=0
 const snapshot=(workspace,sessionId)=>({api:1,workspace,sessionId,journalRevision:token,entries:copy(rows),nextSequence:next,halted:false})
 const advance=()=>{token=String(++i).padStart(64,'0')}
 const request=async(action,workspace,payload={})=>{
   calls.push({action,workspace,payload:copy(payload)})
   const {sessionId,sequence}=payload
   if(action==='load')return copy(authoritative)
   if(action==='gesture-receipt')return copy(proofs.get(payload.gestureId)||{api:1,workspace,status:'unknown'})
   if(action==='journal-load')return snapshot(workspace,sessionId)
   assert.equal(payload.journalRevision,token)
   const fail=action===faultAction&&!faulted
   if(fail){faulted=true;if(mode==='before')throw Error('lost before mutation')}
   if(action==='journal-append'){
     assert.equal(sequence,next++)
     rows.push({sequence,gestureId:payload.gestureId,operation:copy(payload.operation),before:copy(payload.before),after:copy(payload.after),revision:null,attempted:false})
   }else if(action==='journal-dispatch'){
     assert.equal(sequence,rows[0].sequence);assert.equal(payload.revision,authoritative.revision)
     rows[0].revision=payload.revision
   }else if(action==='journal-commit'){
     assert.equal(sequence,rows[0].sequence);assert(!rows[0].attempted);rows[0].attempted=true
     advance()
     if(mode==='attempted'&&fail)throw Error('crash before graph CAS')
     const {operation,revision,gestureId}=rows[0]
     applyPosition(authoritative.graph,authoritative.layout,operation)
     authoritative.revision=rev(++i)
     const receipt={api:1,workspace,gestureId,status:'current',revision:authoritative.revision,requestDigest:'a'.repeat(64),
       receipt:{id:gestureId,baseRevision:revision,requestDigest:'a'.repeat(64),resultGeneration:'b'.repeat(32)}}
     proofs.set(gestureId,receipt)
     if(hold){hold=false;await new Promise(r=>release.push(r))}
     if(fail)throw Error('lost after CAS')
     return {...receipt,journalRevision:token}
   }else if(action==='journal-confirm'){
     assert.equal(sequence,rows[0].sequence)
     const confirmation=proofs.get(rows[0].gestureId)
     assert(confirmation);rows.shift();advance()
     if(fail)throw Error('lost after confirm')
     return {...snapshot(workspace,sessionId),confirmation}
   }else if(action==='journal-close'){
     assert.equal(rows.length,0);closed++;token=null;next=1
     if(fail)throw Error('lost after close')
     return {api:1,workspace,sessionId,status:'closed'}
   }else throw Error('Unexpected action '+action)
   advance()
   if(fail)throw Error('lost after mutation')
   return snapshot(workspace,sessionId)
 }
 const actor=createDurableGestureQueue({request,readCheckpoint:()=>checkpoint,capture:op=>capturePosition(visual.graph,visual.layout,op),
    project:op=>applyPosition(visual.graph,visual.layout,op),ack:s=>checkpoint=s,changed:()=>{},failed:e=>errors.push(e),
    id:()=>String(++seq).padStart(32,'0'),sessionId:()=>String(++sessionSeq).padStart(32,'0')})
 return {actor,calls,errors,checkpoint:()=>checkpoint,visual:()=>visual,hold:()=>{hold=true},release,closed:()=>closed}
}
{
 const {actor,calls,errors,checkpoint,visual,hold,release,closed}=setup()
 hold();assert(actor.enqueue('maya-blank',operation))
 while(!release.length)await tick()
 assert(actor.enqueue('maya-blank',operation));assert(actor.enqueue('maya-blank',{kind:'move-note',id:'n',x:22,y:14}))
 assert.equal(visual().graph.nodes[0].x,20);assert.equal(calls.filter(c=>c.action==='journal-commit').length,1)
 release.shift()();assert(await actor.barrier());assert.equal(errors.length,0)
 assert.deepEqual(checkpoint().graph,visual().graph);assert.deepEqual(checkpoint().layout,visual().layout)
 const writes=calls.filter(c=>c.action==='journal-append')
 assert.deepEqual(writes.map(c=>c.payload.sequence),[1,2,3])
 assert.deepEqual(writes[1].payload.before,writes[0].payload.after)
 assert(calls.findIndex(c=>c.action==='journal-confirm')>calls.indexOf(writes[2]))
 assert.equal(closed(),1)
}
for(const action of ['journal-append','journal-dispatch','journal-commit','journal-confirm','journal-close']){
 const {actor,calls,errors}=setup(action)
 assert(actor.enqueue('maya-blank',operation));assert(await actor.barrier(),action);assert.equal(errors.length,0,action)
 assert.equal(calls.filter(c=>c.action===action).length,1,action)
 assert(calls.some(c=>c.action==='journal-load'),action)
}
for(const [action,mode] of [['journal-append','before'],['journal-dispatch','before'],['journal-commit','before'],['journal-commit','attempted']]){
 const {actor,calls,errors,checkpoint,visual}=setup(action,mode)
 assert(actor.enqueue('maya-blank',operation));assert(!(await actor.barrier()),action+mode)
 assert.equal(errors.length,1)
 assert.equal(calls.filter(c=>c.action===action).length,1)
 assert.equal(calls.filter(c=>c.action==='journal-confirm').length,0)
 assert.equal(checkpoint().graph.nodes[0].x,0);assert.equal(visual().graph.nodes[0].x,10)
 assert.equal(actor.recovery().length,1)
 assert.equal(actor.recovery()[0].durable,action!=='journal-append')
}
console.log('durable gesture actor: FIFO, exact readback, lost ACK/no write retry and uncertain CAS all passed')
