import assert from 'node:assert/strict'
import fs from 'node:fs'
import {webcrypto,createHash} from 'node:crypto'
import {deriveEligible,transition,effectiveValue,createTemplateWorkController} from '../src/templateWork.js'
import {parseExactTemplateJson} from '../src/templateDraft.js'
import {classifyTrustedCloseState} from '../src/authoringAdmission.js'
if(!globalThis.crypto)Object.defineProperty(globalThis,'crypto',{value:webcrypto})
const data=JSON.parse(fs.readFileSync(new URL('../src/snapshot.json',import.meta.url),'utf8'))
const catalog=new Map(data.modules.map(m=>[m.ref,m]))
const all={maya:['abc','fbx','selection-fbx','hair-fbx','csv'],blender:['abc','fbx']}
const clone=x=>JSON.parse(JSON.stringify(x))
function viewer(host,id){
 const steps=all[host].map((name,i)=>({id:'step'+i,ref:'builtin.'+host+'.export.'+name+'@1.0.0',params:{zip:false}}))
 steps.push({id:'camera',ref:'builtin.'+host+'.capture.camera-preview@1.0.0',params:{width:1280,height:720,fps:0,mp4:false}})
 const blocked=clone(steps[0]);blocked.id='bound';steps.push(blocked)
 const old={id:'old',ref:'builtin.export.abc@1.0.0',params:{zip:false}};steps.push(old)
 const nested={id:'nested',ref:'local.graph.inner@1.0.0',params:{zip:false}};steps.push(nested)
 const dependencies=[...new Set(steps.map(s=>s.ref))].map(ref=>({ref,sha256:catalog.get(ref)?.pinSha256||'b'.repeat(64)}))
 return {entry:{id:id.repeat(64),snapshot_sha256:'c'.repeat(64),origin:{host}},envelope:{definition:{steps,dependencies,parameters:[{key:'bound',default:true},{key:'boundMp4',default:true}],bindings:[{step_id:'bound',field:'zip',parameter:'bound'},...(host==='maya'?[{step_id:'camera',field:'mp4',parameter:'boundMp4'}]:[])]}}}
}
const maya=viewer('maya','a'),blender=viewer('blender','b'),eligible=deriveEligible(maya,catalog)
assert.equal(eligible.length,8);assert.equal(deriveEligible(blender,catalog).length,5)
assert.equal(eligible.find(x=>x.field==='width').even,true)
assert.equal(deriveEligible(blender,catalog).find(x=>x.field==='width').even,false)
assert(!eligible.some(x=>['bound','old','nested'].includes(x.stepId)||x.field==='mp4'))
const bad=clone(maya);bad.envelope.definition.dependencies.find(x=>x.ref.includes('export.abc@')&&x.ref.startsWith('builtin.maya')).sha256='f'.repeat(64)
assert.equal(deriveEligible(bad,catalog).length,7)
const malformed=clone(maya);malformed.envelope.definition.steps.find(x=>x.id==='camera').params.width=1279;assert.throws(()=>deriveEligible(malformed,catalog))
assert.throws(()=>parseExactTemplateJson('{"schema":1.0}',{integersOnly:true}))
let frozen=false,writes=0,inFlight=0,requests=[],transport,release
const controller=createTemplateWorkController({transport:(action,workspace,extra)=>{requests.push({action,workspace,extra});return transport(action,extra)},ensureOpen:()=>{if(frozen)throw Error('frozen')},
 account:async(write,invoke)=>{inFlight++;if(write)writes++;try{return await invoke()}finally{inFlight--;if(write)writes--}},
 snapshot:()=>({frozen,ordinaryWrites:writes}),catalog,isVerified:v=>v===maya||v===blender})
const response=(v,state=null)=>{const bytes=state&&Buffer.from(JSON.stringify(state,null,2)+'\n');return {api:1,id:v.entry.id,snapshotSha256:v.entry.snapshot_sha256,revision:bytes?'stored:'+createHash('sha256').update(bytes).digest('hex'):'new',working_base64:bytes?bytes.toString('base64'):null,eligible:deriveEligible(v,catalog)}}
const state=(payload,generation='a'.repeat(32))=>({...payload,generation})
const op={kind:'set-step-default',stepId:'step0',field:'zip',value:true}
transport=()=>response(maya)
let initial=await controller.load(maya,()=>true)
assert.equal(initial.revision,'new')
const noRequest=requests.length
assert.equal(await controller.edit(maya,initial,{...op,value:false},()=>true),initial);assert.equal(requests.length,noRequest)
assert.throws(()=>transition(initial,{kind:'set-step-default',stepId:'camera',field:'width',value:1001}))
const first=state(transition(initial,op))
transport=()=>new Promise(r=>{release=r})
const held=controller.edit(maya,initial,op,()=>true);assert(controller.isWriting());assert.equal(writes,1);assert.equal(inFlight,1)
await assert.rejects(controller.edit(maya,initial,op,()=>true))
frozen=true;await assert.rejects(controller.load(maya,()=>true));release({...response(maya,first),status:'saved'})
let current=await held;frozen=false
assert.equal(effectiveValue(current,eligible.find(x=>x.stepId==='step0')),true);assert(!controller.isWriting())
assert.deepEqual(requests.at(-1),{action:'template-draft-work-edit',workspace:undefined,extra:{id:maya.entry.id,snapshotSha256:maya.entry.snapshot_sha256,revision:'new',operation:op}})
const undo={kind:'undo'},undoState=state(transition(current,undo),'b'.repeat(32))
transport=()=>({...response(maya,undoState),status:'saved'})
current=await controller.edit(maya,current,undo,()=>true);assert.deepEqual(current.state.overrides,[]);assert.equal(current.state.redo.length,1)
const redo={kind:'redo'},redoState=state(transition(current,redo),'d'.repeat(32))
// Undo/redo requires a fresh generation even when content is identical.
transport=()=>({...response(maya,first),status:'saved'})
await assert.rejects(controller.edit(maya,current,redo,()=>true));assert.equal(controller.status(maya),'unknown')
let attempts=requests.length
await assert.rejects(controller.edit(maya,current,redo,()=>true));assert.equal(requests.length,attempts)
transport=()=>response(maya,undoState)
await controller.load(maya,()=>true);assert.equal(controller.status(maya),'unknown')
for(const replay of [response(maya,first),response(maya),response(maya,{...redoState,generation:undoState.generation})]){
 transport=()=>replay;await assert.rejects(controller.load(maya,()=>true));assert.equal(controller.status(maya),'unknown')
}
transport=()=>response(blender)
assert(await controller.load(blender,()=>true));assert.equal(controller.status(maya),'unknown')
transport=()=>response(maya,redoState)
await controller.load(maya,()=>false).catch(()=>{});assert.equal(controller.status(maya),'unknown')
let guard=true
transport=()=>new Promise(r=>{release=r})
const detached=controller.load(maya,()=>guard);guard=false;release(response(maya,redoState))
await detached;assert.equal(controller.status(maya),'unknown')
transport=()=>response(maya,redoState)
current=await controller.load(maya,()=>true);assert.equal(controller.status(maya),'matched')
transport=()=>response(maya,redoState);current=await controller.load(maya,()=>true);assert.equal(controller.status(maya),'matched')
const external={...redoState,generation:'f'.repeat(32)}
transport=()=>response(maya,external);current=await controller.load(maya,()=>true);assert.equal(controller.status(maya),'ready')
const bogus=state(transition(current,{...op,value:false}),'a'.repeat(32))
transport=()=>({...response(maya,bogus),status:'saved'})
await assert.rejects(controller.edit(maya,current,{...op,value:false},()=>true));assert.equal(controller.status(maya),'unknown')
const actualDifferent=state(transition(current,{kind:'undo'}),'e'.repeat(32))
transport=()=>response(maya,actualDifferent)
await controller.load(maya,()=>true);assert.equal(controller.status(maya),'unmatched')
assert.equal(controller.unknownCount(),0)
transport=()=>response(maya,{...actualDifferent,generation:'1'.repeat(32)});current=await controller.load(maya,()=>true);assert.equal(controller.status(maya),'ready')
for(const replay of [response(maya),response(maya,redoState),response(maya,{...actualDifferent,generation:redoState.generation})]){
 transport=()=>replay;await assert.rejects(controller.load(maya,()=>true));assert.equal(controller.status(maya),'ready')
}
transport=()=>({...response(maya,state(transition(current,op),'2'.repeat(32))),status:'saved',revision:'stored:'+'f'.repeat(64)})
await assert.rejects(controller.edit(maya,current,op,()=>true));assert.equal(controller.status(maya),'unknown')
// Bound is fail-closed; exact latest raw remains readable and old evidence
// is retained instead of being evicted to accept stale data.
const boundViewer=viewer('maya','9');let boundCalls=0,boundResponse
const bounded=createTemplateWorkController({transport:()=>{boundCalls++;return boundResponse},ensureOpen:()=>{},account:async(_,invoke)=>invoke(),snapshot:()=>({ordinaryWrites:0,frozen:false}),catalog,isVerified:v=>v===boundViewer})
const basePayload={schema:1,base:{id:boundViewer.entry.id,snapshot_sha256:boundViewer.entry.snapshot_sha256},overrides:[],undo:[],redo:[]}
let boundWork
for(let n=1;n<=1024;n++){boundResponse=response(boundViewer,state(basePayload,n.toString(16).padStart(32,'0')));boundWork=await bounded.load(boundViewer,()=>true)}
const lastResponse=boundResponse;boundWork=await bounded.load(boundViewer,()=>true)
const callsBeforeCap=boundCalls;await assert.rejects(bounded.edit(boundViewer,boundWork,op,()=>true));assert.equal(boundCalls,callsBeforeCap)
boundResponse=response(boundViewer,state(basePayload,'a'.repeat(32)));await assert.rejects(bounded.load(boundViewer,()=>true))
boundResponse=response(boundViewer,state(basePayload,'1'.padStart(32,'0')));await assert.rejects(bounded.load(boundViewer,()=>true))
boundResponse=lastResponse;assert.equal((await bounded.load(boundViewer,()=>true)).revision,boundWork.revision)
assert(!classifyTrustedCloseState({pending:[],admission:{templateDraftUnknown:false}}).unknown)
console.log('template work: all nine pins, host/bound/old/MP4 gates, exact receipts, unknown isolation, stale scope, trusted-close accounting verified')
