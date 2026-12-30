import assert from 'node:assert/strict'
import {createDurableGestureQueue,capturePosition} from '../src/durableGestureQueue.js'
import {applyPosition} from '../src/gestureQueue.js'
const copy=x=>JSON.parse(JSON.stringify(x))
const rev=i=>'stored:'+String(i).padStart(64,'0')
const initial=()=>({api:1,workspace:'maya-blank',host:'maya',canUndo:false,canRedo:false,moduleLibraryConfigured:false,modules:[],embedded:[],revision:rev(0),graph:{nodes:[{id:'a',x:0,y:0},{id:'b',x:10,y:5}]},layout:{notes:[{id:'n',x:0,y:0}],groups:[]}})
const operation={kind:'translate',ids:['a','b'],dx:10,dy:2}
const tick=()=>new Promise(r=>setImmediate(r))
function setup(faultAction=null,mode='after',faultNth=1){
 let checkpoint=initial(),authoritative=initial(),visual=initial(),i=0,seq=0,sessionSeq=0,token=null,rows=[],next=1
 const calls=[],errors=[],proofs=new Map(),release=[]
 let hold=false,holdClose=false,faulted=false,closed=0
 const snapshot=(workspace,sessionId)=>({api:1,workspace,sessionId,journalRevision:token,entries:copy(rows),nextSequence:next,halted:false})
 const advance=()=>{token=String(++i).padStart(64,'0')}
 const request=async(action,workspace,payload={})=>{
   calls.push({action,workspace,payload:copy(payload)})
   const {sessionId,sequence}=payload
   if(action==='load'||action==='gesture-receipt')throw Error('durable actor must use one pinned proof-state read')
   if(action==='journal-proof-state'){
     const proof=copy(proofs.get(payload.gestureId)||{api:1,workspace,status:'unknown'})
     proof.state=proof.status==='current'?copy(authoritative):null
     if(faultAction===action&&!faulted){
       faulted=true
       if(mode==='lost')throw Error('lost proof-state response')
       if(mode==='historical'){proof.status='historical';proof.state=null}
       if(mode==='unknown'){proof.status='unknown';proof.state=null}
       if(mode==='revision')proof.state.revision=rev(999)
       if(mode==='graph')proof.state.graph.nodes[0].x++
       if(mode==='metadata')delete proof.state.canUndo
       if(mode==='host')proof.state.host='blender'
       if(mode==='receipt')proof.requestDigest='c'.repeat(64)
     }
     return proof
   }
   if(action==='journal-load')return snapshot(workspace,sessionId)
   assert.equal(payload.journalRevision,token)
   const fail=action===faultAction&&!faulted&&calls.filter(c=>c.action===action).length===faultNth
   if(fail){faulted=true;if(mode==='before')throw Error('lost before mutation')}
   if(action==='journal-append-batch'){
     assert(payload.entries.length>=1&&payload.entries.length<=16)
     const append=fail&&mode==='partial'?payload.entries.slice(0,1):payload.entries
     for(const row of append){assert.equal(row.sequence,next++);rows.push({...copy(row),revision:null,attempted:false})}
   }else if(action==='journal-dispatch'){
     assert.equal(sequence,rows[0].sequence);assert.equal(payload.revision,authoritative.revision)
     rows[0].revision=payload.revision
   }else if(action==='journal-commit-with-marker'){
     assert.equal(sequence,rows[0].sequence);assert(!rows[0].attempted);rows[0].attempted=true
     advance()
     if(mode==='attempted'&&fail)throw Error('crash before graph CAS')
     const {operation,revision,gestureId}=rows[0]
     applyPosition(authoritative.graph,authoritative.layout,operation)
     authoritative.revision=rev(++i);authoritative.canUndo=true;authoritative.canRedo=false
     const receipt={api:1,workspace,gestureId,status:'current',revision:authoritative.revision,requestDigest:'a'.repeat(64),
       receipt:{id:gestureId,baseRevision:revision,requestDigest:'a'.repeat(64),resultGeneration:'b'.repeat(32)}}
     proofs.set(gestureId,receipt)
     if(hold){hold=false;await new Promise(r=>release.push(r))}
     if(fail&&mode==='after')throw Error('lost after CAS')
     const response={...receipt,journalRevision:token,journal:snapshot(workspace,sessionId)}
     if(fail&&mode==='missing-marker')delete response.journal
     if(fail&&mode==='marker-token')response.journal.journalRevision='f'.repeat(64)
     if(fail&&mode==='attempted-false')response.journal.entries[0].attempted=false
     if(fail&&mode==='marker-prefix')response.journal.entries=[]
     if(fail&&mode==='marker-sequence')response.journal.nextSequence++
     if(fail&&mode==='marker-session')response.journal.sessionId='f'.repeat(32)
     if(fail&&mode==='marker-halted')response.journal.halted=true
     if(fail&&mode==='receipt-id')response.receipt.id='f'.repeat(32)
     if(fail&&mode==='receipt-base')response.receipt.baseRevision=rev(999)
     if(fail&&mode==='receipt-token')response.journalRevision='f'.repeat(64)
     return response
   }else if(action==='journal-confirm'){
     assert.equal(sequence,rows[0].sequence)
     const confirmation=proofs.get(rows[0].gestureId)
     assert(confirmation);rows.shift();advance()
     if(fail)throw Error('lost after confirm')
     return {...snapshot(workspace,sessionId),confirmation}
   }else if(action==='journal-close'){
     assert.equal(rows.length,0)
     if(holdClose){holdClose=false;await new Promise(r=>release.push(r))}
     if(fail&&mode==='retain')throw Error('close outcome unknown; journal remains')
     closed++;token=null;next=1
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
 return {actor,calls,errors,checkpoint:()=>checkpoint,visual:()=>visual,hold:()=>{hold=true},holdClose:()=>{holdClose=true},release,closed:()=>closed}
}
{
 const {actor,calls,errors,checkpoint,visual,hold,release,closed}=setup()
 hold();assert(actor.enqueue('maya-blank',operation))
 while(!release.length)await tick()
 assert(actor.enqueue('maya-blank',operation));assert(actor.enqueue('maya-blank',{kind:'move-note',id:'n',x:22,y:14}))
 assert.equal(visual().graph.nodes[0].x,20);assert.equal(calls.filter(c=>c.action==='journal-commit-with-marker').length,1)
 release.shift()();assert(await actor.barrier());assert.equal(errors.length,0)
 assert.deepEqual(checkpoint().graph,visual().graph);assert.deepEqual(checkpoint().layout,visual().layout)
 const writes=calls.filter(c=>c.action==='journal-append-batch')
 assert.deepEqual(writes.map(c=>c.payload.entries.length),[1,2])
 const entries=writes.flatMap(c=>c.payload.entries)
 assert.deepEqual(entries.map(c=>c.sequence),[1,2,3])
 assert.deepEqual(entries[1].before,entries[0].after)
 assert(calls.findIndex(c=>c.action==='journal-confirm')>calls.indexOf(writes[1]))
 assert.equal(closed(),1)
 assert.equal(calls.filter(c=>c.action==='journal-proof-state').length,3)
 assert.equal(calls.filter(c=>c.action==='journal-load').length,0)
 assert.equal(calls.filter(c=>['gesture-receipt','load'].includes(c.action)).length,0)
}
for(const action of ['journal-append-batch','journal-dispatch','journal-commit-with-marker','journal-confirm','journal-close']){
 const {actor,calls,errors}=setup(action)
 assert(actor.enqueue('maya-blank',operation));assert(await actor.barrier(),action);assert.equal(errors.length,0,action)
 assert.equal(calls.filter(c=>c.action===action).length,1,action)
 assert(calls.some(c=>c.action==='journal-load'),action)
}
for(const [action,mode] of [['journal-append-batch','before'],['journal-dispatch','before'],['journal-commit-with-marker','before'],['journal-commit-with-marker','attempted']]){
 const {actor,calls,errors,checkpoint,visual}=setup(action,mode)
 assert(actor.enqueue('maya-blank',operation));assert(!(await actor.barrier()),action+mode)
 assert.equal(errors.length,1)
 assert.equal(calls.filter(c=>c.action===action).length,1)
 assert.equal(calls.filter(c=>c.action==='journal-confirm').length,0)
 assert.equal(checkpoint().graph.nodes[0].x,0);assert.equal(visual().graph.nodes[0].x,10)
 assert.equal(actor.recovery().length,1)
 assert.equal(actor.recovery()[0].durable,action!=='journal-append-batch')
}
// A held first ACK must not debounce the first write. Later queued positions
// freeze at each token boundary and are split into bounded immutable batches.
{
 const {actor,calls,hold,release,errors}=setup()
 hold();assert(actor.enqueue('maya-blank',operation))
 assert.equal(calls[0].action,'journal-append-batch')
 while(!release.length)await tick()
 for(let i=0;i<21;i++)assert(actor.enqueue('maya-blank',operation))
 release.shift()();assert(await actor.barrier());assert.equal(errors.length,0)
 const writes=calls.filter(c=>c.action==='journal-append-batch')
 assert.deepEqual(writes.map(c=>c.payload.entries.length),[1,16,5])
 assert.deepEqual(writes.flatMap(c=>c.payload.entries.map(e=>e.sequence)),Array.from({length:22},(_,i)=>i+1))
 assert.equal(calls.filter(c=>c.action==='journal-commit-with-marker').length,22)
}
for(const mode of ['after','before','partial']){
 const {actor,calls,hold,release,errors}=setup('journal-append-batch',mode,2)
 hold();assert(actor.enqueue('maya-blank',operation))
 while(!release.length)await tick()
 assert(actor.enqueue('maya-blank',operation));assert(actor.enqueue('maya-blank',operation))
 release.shift()()
 const clean=await actor.barrier()
 assert.equal(clean,mode==='after')
 assert.deepEqual(calls.filter(c=>c.action==='journal-append-batch').map(c=>c.payload.entries.length),[1,2])
 assert.equal(calls.filter(c=>c.action==='journal-commit-with-marker').length,mode==='after'?3:1)
 if(mode!=='after'){
   assert.equal(errors.length,1)
   assert.deepEqual(actor.recovery().map(e=>e.durable),[true,false,false])
   assert.deepEqual(actor.recovery().map(e=>e.sequence),[1,2,3])
 }
}
{
 const {actor,calls,hold,release,errors}=setup()
 hold();assert(actor.enqueue('maya-blank',operation))
 while(!release.length)await tick()
 for(let i=1;i<128;i++)assert(actor.enqueue('maya-blank',operation))
 assert(!actor.enqueue('maya-blank',operation))
 release.shift()();assert(!(await actor.barrier()))
 assert(actor.blocked());assert.equal(actor.recovery().length,128);assert(errors.length>0)
 assert.equal(calls.filter(c=>c.action==='journal-append-batch').length,1)
 assert.equal(calls.filter(c=>c.action==='journal-commit-with-marker').length,1)
}
for(const mode of ['lost','historical','unknown','revision','graph','metadata','host','receipt']){
 const {actor,calls,errors,checkpoint,visual,hold,release}=setup('journal-proof-state',mode)
 hold();assert(actor.enqueue('maya-blank',operation))
 while(!release.length)await tick()
 assert(actor.enqueue('maya-blank',operation))
 release.shift()()
 assert(!(await actor.barrier()),mode)
 assert.equal(errors.length,1)
 assert.equal(calls.filter(c=>c.action==='journal-commit-with-marker').length,1)
 assert.equal(calls.filter(c=>c.action==='journal-proof-state').length,1)
 assert.equal(calls.filter(c=>c.action==='journal-confirm').length,0)
 assert.equal(calls.filter(c=>['gesture-receipt','load'].includes(c.action)).length,0)
 assert.equal(checkpoint().graph.nodes[0].x,0);assert.equal(visual().graph.nodes[0].x,20)
}
for(const mode of ['missing-marker','marker-token','attempted-false','marker-prefix','marker-sequence','marker-session','marker-halted','receipt-token','receipt-id','receipt-base']){
 const {actor,calls,errors,checkpoint,visual}=setup('journal-commit-with-marker',mode)
 assert(actor.enqueue('maya-blank',operation))
 assert(!(await actor.barrier()),mode)
 assert.equal(errors.length,1)
 assert.equal(calls.filter(c=>c.action==='journal-commit-with-marker').length,1)
 assert.equal(calls.filter(c=>c.action==='journal-load').length,0)
 assert.equal(calls.filter(c=>c.action==='journal-proof-state').length,0)
 assert.equal(calls.filter(c=>c.action==='journal-confirm').length,0)
 assert.equal(checkpoint().graph.nodes[0].x,0);assert.equal(visual().graph.nodes[0].x,10)
}
console.log('durable gesture actor: FIFO, exact readback, lost ACK/no write retry and uncertain CAS all passed')


// The final durable journal close may still be in flight after the last
// gesture is confirmed and pending()==false. A real close guard must wait
// for barrier(), not use pending() alone; unknown cleanup fails closed.
for(const mode of ['normal','retain']){
 const {actor,calls,holdClose,release,closed}=setup(mode==='retain'?'journal-close':null,mode)
 holdClose();assert(actor.enqueue('maya-blank',operation))
 while(!release.length)await tick()
 assert(!actor.pending());assert(!actor.blocked());assert.equal(closed(),0)
 let settled=false
 const barrier=actor.barrier().then(result=>{settled=true;return result})
 await tick();assert(!settled)
 release.shift()()
 assert.equal(await barrier,mode==='normal')
 assert.equal(calls.filter(c=>c.action==='journal-close').length,1)
 if(mode==='retain'){
   assert(actor.blocked());assert.equal(closed(),0)
   assert(calls.some(c=>c.action==='journal-load'))
 }else{
   assert(!actor.blocked());assert.equal(closed(),1)
 }
}
console.log('close barrier: pending=false does not imply durable session is closed; exact readback required')
