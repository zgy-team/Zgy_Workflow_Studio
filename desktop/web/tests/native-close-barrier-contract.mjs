import assert from 'node:assert/strict'
import {createNativeCloseBarrier} from '../src/nativeCloseBarrier.js'

const ID='a'.repeat(32),OTHER='b'.repeat(32),REV='stored:'+'1'.repeat(64),NEXT='stored:'+'2'.repeat(64)
const initial=(fields={})=>({workspace:'maya-fbx',revision:REV,mode:'memory',pending:0,undurable:0,
 active:false,busy:false,drafts:false,unknown:false,fault:false,...fields})
const deferred=()=>{let resolve,reject;const promise=new Promise((r,j)=>{resolve=r;reject=j});return {promise,resolve,reject}}
const tick=()=>new Promise(r=>setImmediate(r))
const reply=(identity,status)=>({api:1,...identity,status})
function fixture(fields={},overrides={}){
 const state=initial(fields),calls=[]
 let frozen=false,sealed=null
 const retired=new Set()
 const gate={
   prepare:i=>{
     calls.push(['prepare',i])
     if(retired.has(i.closeId)||sealed)throw Error('retired or busy')
     sealed=i;return reply(i,'sealed')
   },
   status:i=>{calls.push(['status',i]);return reply(i,sealed?.closeId===i.closeId?'sealed':retired.has(i.closeId)?'released':'not-sealed')},
   cancel:i=>{calls.push(['cancel',i]);if(sealed&&sealed.closeId!==i.closeId)throw Error('wrong close');retired.add(i.closeId);sealed=null;return reply(i,'released')}
 }
 const controller=createNativeCloseBarrier({
    readState:()=>state,
    freeze:v=>{calls.push(['freeze',v]);frozen=v},
    drain:()=>{calls.push(['drain']);return true},
    prepare:i=>overrides.prepare?overrides.prepare(i,gate):gate.prepare(i),
    status:i=>overrides.status?overrides.status(i,gate):gate.status(i),
    cancel:i=>overrides.cancel?overrides.cancel(i,gate):gate.cancel(i),
    ...overrides.options,
 })
 return {controller,state,calls,gate,frozen:()=>frozen,sealed:()=>sealed,retired}
}
const count=(f,name)=>f.calls.filter(row=>row[0]===name).length

// Clean path: no user-facing blocker, no duplicate close/prepare/graph write.
{
 const f=fixture(),p=f.controller.request(ID)
 assert.equal(f.controller.request(ID),p)
 assert.equal((await f.controller.request(OTHER)).status,'blocked')
 assert.equal((await p).status,'sealed')
 assert(f.frozen());assert.equal(count(f,'prepare'),1);assert.equal(count(f,'status'),0)
 assert.deepEqual(f.controller.current().identity,{closeId:ID,workspace:'maya-fbx',revision:REV})
 assert.equal((await f.controller.cancel(OTHER)).status,'blocked');assert(f.frozen())
 assert.equal((await f.controller.cancel(ID)).status,'cancelled');assert(!f.frozen())
 assert.equal((await f.controller.request(ID)).status,'blocked');assert.equal(count(f,'prepare'),1)
}
for(const blocker of ['active','busy','drafts','unknown','fault']){
 const f=fixture({[blocker]:true})
 assert.equal((await f.controller.request(ID)).status,'blocked')
 assert.deepEqual(f.calls,[]);assert(!f.frozen())
}
// B pending: freeze before drain, bind to new confirmed revision afterwards.
{
 const pending=deferred(),f=fixture({pending:2,undurable:2},{options:{drain:()=>pending.promise}})
 const p=f.controller.request(ID);await tick();assert(f.frozen());assert.equal(count(f,'prepare'),0)
 f.state.pending=0;f.state.undurable=0;f.state.revision=NEXT
 pending.resolve(true);assert.equal((await p).status,'sealed')
 assert.equal(f.controller.current().identity.revision,NEXT)
 await f.controller.cancel(ID)
}
// C queue count can already be zero while final journal-close is in flight.
{
 const pending=deferred(),f=fixture({mode:'durable'},{options:{drain:()=>pending.promise}})
 const p=f.controller.request(ID);await tick();assert(f.frozen());assert.equal(count(f,'prepare'),0)
 pending.resolve(true);assert.equal((await p).status,'sealed');await f.controller.cancel(ID)
}
// Mutable adapter objects cannot hide a workspace switch or execution-mode change.
for(const [key,value] of [['workspace','maya-blank'],['mode','durable']]){
 const pending=deferred(),f=fixture({pending:1,undurable:1},{options:{drain:()=>pending.promise}})
 const p=f.controller.request(ID);await tick()
 f.state[key]=value;f.state.pending=0;f.state.undurable=0
 pending.resolve(true);assert.equal((await p).status,'blocked')
 assert.equal(count(f,'prepare'),0);assert(!f.frozen())
}
// Cancelling an in-flight drain does not replay or prepare if it resolves later.
{
 const pending=deferred(),f=fixture({pending:1,undurable:1},{options:{drain:()=>pending.promise}})
 const p=f.controller.request(ID);await tick()
 const cancelled=f.controller.cancel(ID)
 assert.equal((await cancelled).status,'cancelled');assert.equal((await p).status,'cancelled')
 assert(!f.frozen());pending.resolve(true);await tick()
 assert.equal(count(f,'prepare'),0);assert.equal(count(f,'cancel'),0)
}
// A drain deadline has no sidecar mutation: later resolution is harmless.
{
 const pending=deferred(),f=fixture({pending:1,undurable:1},{options:{drain:()=>pending.promise,timeoutMs:10}})
 assert.equal((await f.controller.request(ID)).status,'blocked');assert(!f.frozen())
 pending.resolve(true);await tick();assert.equal(count(f,'prepare'),0)
}
// Lost prepare ACK and lost cancellation ACK recover only via exact status.
{
 const f=fixture({},{
   prepare:(i,g)=>{g.prepare(i);throw Error('ACK lost')},
   cancel:(i,g)=>{g.cancel(i);throw Error('release ACK lost')},
 })
 assert.equal((await f.controller.request(ID)).status,'sealed');assert(f.frozen())
 assert.equal(count(f,'prepare'),1);assert.equal(count(f,'status'),1)
 assert.equal((await f.controller.cancel(ID)).status,'cancelled');assert(!f.frozen())
 assert.equal(count(f,'cancel'),1);assert.equal(count(f,'status'),2)
}
// A malformed sealed reply can only be rescued by independent exact status.
{
 const f=fixture({},{
   prepare:(i,g)=>{g.prepare(i);return reply({...i,revision:NEXT},'sealed')},
 })
 assert.equal((await f.controller.request(ID)).status,'sealed');assert.equal(count(f,'status'),1)
 await f.controller.cancel(ID)
}
{
 const f=fixture({},{
   prepare:(i,g)=>{g.prepare(i);return reply({...i,closeId:OTHER},'sealed')},
   status:(i,g)=>{g.status(i);return reply({...i,workspace:'maya-blank'},'sealed')},
 })
 assert.equal((await f.controller.request(ID)).status,'blocked');assert(!f.frozen())
 assert.equal(count(f,'prepare'),1);assert.equal(count(f,'cancel'),1)
}
// Deadline expires before prepare reaches the service. A confirmed cancel
// retires this exact identity before the simulated late prepare arrives.
{
 const late=deferred(),f=fixture({},{
   prepare:async(i,g)=>{await late.promise;return g.prepare(i)},
   options:{timeoutMs:10},
 })
 const outcome=await f.controller.request(ID)
 assert.equal(outcome.status,'blocked');assert(!f.frozen());assert(f.retired.has(ID))
 late.resolve();await tick()
 assert.equal(f.sealed(),null);assert.equal(count(f,'prepare'),1);assert.equal(count(f,'cancel'),1)
}
// Explicit cancellation during prepare also retires the delayed request.
{
 const late=deferred(),started=deferred(),f=fixture({},{
   prepare:async(i,g)=>{started.resolve();await late.promise;return g.prepare(i)},
 })
 const p=f.controller.request(ID);await started.promise;assert(f.frozen())
 const cancelled=f.controller.cancel(ID)
 assert.equal((await cancelled).status,'cancelled');assert.equal((await p).status,'cancelled')
 assert(!f.frozen());assert(f.retired.has(ID));late.resolve();await tick()
 assert.equal(f.sealed(),null);assert.equal(count(f,'prepare'),1)
}
// "not-sealed" is NOT proof of nonce retirement; editing stays frozen when
// cancellation is unknown until the user explicitly retries exact cancel.
{
 let reachable=false
 const f=fixture({},{
   prepare:()=>{throw Error('prepare connection lost')},
   cancel:(i,g)=>{if(!reachable)throw Error('cancel connection lost');return g.cancel(i)},
 })
 assert.equal((await f.controller.request(ID)).status,'unknown');assert(f.frozen())
 assert.equal(f.controller.current().phase,'uncertain')
 assert.equal((await f.controller.request(OTHER)).status,'blocked')
 reachable=true;assert.equal((await f.controller.cancel(ID)).status,'cancelled')
 assert(!f.frozen());assert(f.retired.has(ID))
}
// Unknown state discovered after a real drain prevents prepare.
{
 const pending=deferred(),f=fixture({pending:1,undurable:1},{options:{drain:()=>pending.promise}})
 const p=f.controller.request(ID);await tick();f.state.unknown=true
 pending.resolve(true);assert.equal((await p).status,'blocked');assert.equal(count(f,'prepare'),0)
}
for(const fields of [{mode:'foreign'},{pending:-1},{pending:1,undurable:0},{active:1},{revision:'bad'}]){
 const f=fixture(fields);assert.equal((await f.controller.request(ID)).status,'blocked');assert.deepEqual(f.calls,[])
}
{
 const f=fixture({active:true})
 for(let i=0;i<128;i++)assert.equal((await f.controller.request(i.toString(16).padStart(32,'0'))).status,'blocked')
 assert.equal((await f.controller.request(ID)).status,'blocked');assert.deepEqual(f.calls,[])
}
console.log('Native close controller direct contract passed: B/C drain, exact seal/release, lost/malformed ACK, cancellation, late prepare, mutable state and frozen unknown.')
