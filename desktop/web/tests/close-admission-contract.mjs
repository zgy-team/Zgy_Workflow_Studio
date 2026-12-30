import assert from 'node:assert/strict'
import {createAuthoringAdmission,classifyTrustedCloseState} from '../src/authoringAdmission.js'
const REV='stored:'+'1'.repeat(64)
const state=()=>({api:1,revision:REV,host:'maya',graph:{schema:2,nodes:[],edges:[],composites:[]},
 layout:{groups:[],notes:[]},canUndo:true,canRedo:false,modules:[],embedded:[],moduleLibraryConfigured:false})
const deferred=()=>{let resolve,reject;const promise=new Promise((r,j)=>{resolve=r;reject=j});return {promise,resolve,reject}}
const fixture=transport=>{
 const calls=[],admission=createAuthoringAdmission((...args)=>{calls.push(args);return transport?.(...args)||Promise.resolve(state())})
 return {calls,admission,close:(extra={})=>classifyTrustedCloseState({workspace:'maya-fbx',revision:REV,durable:false,
   pending:[],admission:admission.snapshot(),active:false,busy:false,drafts:false,fault:false,executionEnabled:false,...extra})}
}
{
 const hold=deferred(),f=fixture(()=>hold.promise)
 const request=f.admission.ordinary('edit','maya-fbx',{revision:REV,operations:[]})
 assert.equal(f.admission.snapshot().ordinaryWrites,1);assert(f.close().busy);assert(!f.close().unknown)
 hold.reject(Error('lost ordinary ACK'));await assert.rejects(request)
 assert.equal(f.admission.snapshot().ordinaryInFlight,0);assert(f.close().unknown)
}
{
 const f=fixture((action)=>action==='edit'?Promise.reject(Object.assign(Error('conflict'),{status:409})):Promise.resolve(state()))
 await assert.rejects(f.admission.ordinary('edit','maya-fbx',{}))
 await f.admission.ordinary('load','maya-fbx')
 assert(f.close().unknown,'unrelated successful load cannot prove a failed ordinary write')
}
{
 const f=fixture(()=>Promise.resolve({api:1,revision:REV}))
 await assert.rejects(f.admission.ordinary('layout','maya-fbx',{}),/未确认/)
 assert(f.close().unknown)
}
{
 const f=fixture(),observed=[]
 const unsubscribe=f.admission.subscribeFrozen(value=>observed.push(value))
 f.admission.freeze(true);assert.deepEqual(observed,[true])
 for(const action of ['load','edit','layout','expand','compose','undo','redo','save-embedded','favorite-set','journal-list']){
   await assert.rejects(f.admission.ordinary(action,'maya-fbx',{}),/关闭检查/)
 }
 assert.equal(f.calls.length,0);assert(!f.close().unknown)
 // The already-admitted gesture actor can still acquire and reconcile every
 // exact receipt; ordinary UI cannot reach this separate route.
 for(const action of ['gesture-commit','gesture-receipt','load','journal-append-batch','journal-dispatch',
                      'journal-commit-with-marker','journal-proof-state','journal-load','journal-confirm','journal-close'])
   await f.admission.drainGesture(action,'maya-fbx',{})
 await assert.rejects(f.admission.drainGesture('edit','maya-fbx',{}))
 await assert.rejects(f.admission.resource('prepare',()=>{throw Error('should not run')}),/关闭检查/)
 assert.equal(f.calls.length,10)
 f.admission.freeze(false);await f.admission.ordinary('edit','maya-fbx',{})
 unsubscribe();f.admission.freeze(true);assert.deepEqual(observed,[true,false])
}
{
 const f=fixture()
 for(const extra of [{action:'edit'},{workspace:'blender-blank'},{api:9},null,[]])
   await assert.rejects(f.admission.ordinary('load','maya-fbx',extra))
 await assert.rejects(f.admission.ordinary('journal-commit-with-marker','maya-fbx',{}))
 assert.equal(f.calls.length,0);assert(!f.close().unknown)
}
{
 const f=fixture((action)=>Promise.resolve(action==='save-embedded'?{api:1,revision:REV,ref:'fixture@1.0.0',sha256:'a'.repeat(64),status:'saved',added:1}
   :action==='favorite-set'?{api:1,pins:[['maya','builtin','fixture@1.0.0','']]}:state()))
 await f.admission.ordinary('save-embedded','maya-fbx',{revision:REV,ref:'fixture@1.0.0',sha256:'a'.repeat(64)})
 await f.admission.ordinary('favorite-set',undefined,{pin:['maya','builtin','fixture@1.0.0',''],selected:true})
 assert(!f.close().unknown)
}
{
 const f=fixture(),held=deferred()
 const initiated=f.admission.resource('prepare',()=>held.promise)
 assert(f.close().busy)
 held.resolve({state:'running'});await initiated
 assert(f.close().busy,'accepted background job stays active after HTTP ACK')
 await f.admission.resource('status',()=>Promise.resolve({state:'complete'}))
 assert(!f.close().busy);assert(!f.close().unknown)
 await f.admission.resource('prepare',()=>Promise.resolve({state:'running'}))
 await f.admission.resource('status',()=>Promise.resolve({state:'failed'}))
 assert(!f.close().busy);assert(f.close().unknown,'failed terminal background observation remains unknown')
 await f.admission.resource('status',()=>Promise.resolve({state:'idle'}))
 assert(f.close().unknown)
}
{
 const f=fixture(),old=deferred()
 const older=f.admission.resource('status',()=>old.promise)
 await f.admission.resource('prepare',()=>Promise.resolve({state:'running'}))
 old.resolve({state:'idle'});await older
 assert(f.close().busy,'stale status cannot clear newer running observation')
 await assert.rejects(f.admission.resource('status',()=>Promise.reject(Error('lost active resource status'))))
 assert(f.close().unknown);assert(f.close().busy)
}
{
 const f=fixture()
 assert.deepEqual(f.close({pending:[{},{}]}),{workspace:'maya-fbx',revision:REV,mode:'memory',
   pending:2,undurable:2,active:false,busy:false,drafts:false,unknown:false,fault:false})
 assert.deepEqual(f.close({durable:true,pending:[{durable:true},{durable:false},{}]}),{
   workspace:'maya-fbx',revision:REV,mode:'durable',pending:3,undurable:2,active:false,busy:false,drafts:false,unknown:false,fault:false})
 for(const name of ['active','busy','drafts','fault'])assert(f.close({[name]:true})[name])
 assert(f.close({executionEnabled:true}).busy,'execution mode has no tested native close protocol')
}
{
 const f=fixture(),oldCheck=deferred()
 const old=f.admission.resource('check',()=>oldCheck.promise)
 await f.admission.resource('status',()=>Promise.resolve({state:'idle'}))
 oldCheck.resolve({state:'running'});await old
 assert(f.close().busy,'late accepted running must survive newer early idle status')
 const stale=deferred(),earlier=f.admission.resource('status',()=>stale.promise)
 await f.admission.resource('prepare',()=>Promise.resolve({state:'running'}))
 stale.resolve({state:'complete'});await earlier
 assert(f.close().busy,'terminal status started before newer running evidence cannot clear it')
 await f.admission.resource('status',()=>Promise.resolve({state:'complete'}))
 assert(!f.close().busy)
}
{
 const f=fixture(()=>Promise.resolve({api:1,pins:[]}))
 await assert.rejects(f.admission.ordinary('favorite-set',undefined,{pin:['maya','builtin','fixture@1.0.0',''],selected:true}),/未确认/)
 assert(f.close().unknown)
}
for(const state of ['idle','complete']){
 const f=fixture()
 await f.admission.resource('status',()=>Promise.resolve({state,selectionState:'unverified'}))
 assert(f.close().unknown,'unverified selection prohibits future close even without active resource job')
 await f.admission.resource('status',()=>Promise.resolve({state:'idle',selectionState:'none'}))
 assert(f.close().unknown,'unrelated clean status cannot erase unknown prior result')
}
console.log('Trusted close admission contract passed: user freeze, actor drain, ordinary unknown, resource background, exact state.')
