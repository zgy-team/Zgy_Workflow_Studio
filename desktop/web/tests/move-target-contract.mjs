import assert from 'node:assert/strict'
import {captureMoveTarget,planMoveTarget,createMoveTargetReceiptVerifier,isMoveTargetOperations,isMoveTargetPress,isMoveTargetRelease} from '../src/moveTarget.js'
import {createAuthoringAdmission} from '../src/authoringAdmission.js'
import {wireActivityVisibility} from '../src/wireVisibility.js'
const clone=v=>JSON.parse(JSON.stringify(v)),rev='stored:'+'a'.repeat(64),rev2='stored:'+'b'.repeat(64)
const p=(name,artifact='scene')=>({name,artifact,required:true})
const modules=[{ref:'io@1',inputs:[p('in'),p('other'),p('wrong','file')],outputs:[p('out')]}]
const old={source:'a',output:'out',target:'b',input:'in'},occupied={source:'a',output:'out',target:'c',input:'other'},cycle={source:'d',output:'out',target:'a',input:'in'}
const graph={schema:2,name:'fixture',nodes:['a','b','c','d'].map(id=>({id,ref:'io@1',params:{},x:10,y:20})),edges:[old,occupied,cycle],composites:[]}
const layout={groups:[],notes:[]},authority={graph,workspace:'maya-fbx',host:'maya',rev},metadata={modules,embedded:[],moduleLibraryConfigured:true},checkpoint={graph:clone(graph),layout:clone(layout)}
const origin={id:'b',port:'in',direction:'input',artifact:'scene'},dest={...origin,id:'c',port:'in'}
const scope=captureMoveTarget(origin,authority,modules);assert(scope)
const planned=planMoveTarget(scope,dest,authority,modules);assert(planned)
assert.deepEqual(planned.ops,[{kind:'disconnect',...old},{kind:'connect',source:'a',output:'out',target:'c',input:'in',replace:false}])
assert(isMoveTargetOperations(planned.ops));assert(Object.isFrozen(planned.ops)&&planned.ops.every(Object.isFrozen))
for(const x of [{...dest,id:'d'},{...dest,id:'a',port:'other'},{...dest,id:'b',port:'in'},{...dest,port:'other'},{...dest,port:'wrong',artifact:'file'},{...dest,direction:'output'},{...dest,id:'missing'},{...dest,artifact:'file'}])assert.equal(planMoveTarget(scope,x,authority,modules),null,JSON.stringify(x))
assert(planMoveTarget(scope,{...dest,id:'b',port:'other'},authority,modules))
for(const changed of [{graph:clone(graph)},{workspace:'other'},{rev:rev2},{host:'blender'}])assert.equal(planMoveTarget(scope,dest,{...authority,...changed},modules),null)
assert.equal(planMoveTarget(scope,dest,authority,clone(modules)),null)
assert.equal(captureMoveTarget({...origin,direction:'output'},authority,modules),null)
assert.equal(captureMoveTarget(dest,authority,modules),null)
assert.equal(captureMoveTarget(origin,authority,[...modules,...modules]),null)
const verify=createMoveTargetReceiptVerifier(scope,dest,authority,layout,metadata,checkpoint,planned.ops);assert(verify)
const next={source:'a',output:'out',target:'c',input:'in'}
const receipt={api:1,host:'maya',revision:rev2,graph:{...clone(graph),edges:[occupied,cycle,next]},layout:clone(layout),canUndo:true,canRedo:false,...clone(metadata)}
assert(verify(receipt));for(const patch of [{graph},{graph:{...receipt.graph,edges:[old,occupied,cycle,next]}},{graph:{...receipt.graph,edges:[next,occupied,cycle]}},{graph:{...receipt.graph,nodes:[]}},{revision:rev},{host:'blender'},{layout:{groups:[],notes:[{id:'x'}]}},{modules:[]},{embedded:[{}]},{moduleLibraryConfigured:false},{canUndo:false},{canRedo:true}])assert(!verify({...receipt,...patch}),JSON.stringify(patch))
assert.equal(createMoveTargetReceiptVerifier(scope,dest,authority,layout,metadata,{...checkpoint,layout:{groups:[],notes:[{}]}},planned.ops),null)
let result=receipt,calls=0
const admission=createAuthoringAdmission(async(...args)=>{calls++;assert.equal(args.length,3);return result})
await admission.ordinary('edit',authority.workspace,{revision:rev,operations:planned.ops},verify)
for(const ops of [[planned.ops[1],planned.ops[0]],[planned.ops[0],{...planned.ops[1],source:'x'}],[planned.ops[0],{...planned.ops[1],replace:true}],[planned.ops[0],{...planned.ops[1],target:'b',input:'in'}],[planned.ops[0],{...planned.ops[1],output:'different'}]]){assert(!isMoveTargetOperations(ops));await assert.rejects(admission.ordinary('edit',authority.workspace,{revision:rev,operations:ops},verify),/验证上下文/)}
assert.equal(calls,1)
result={...receipt,graph};await assert.rejects(admission.ordinary('edit',authority.workspace,{revision:rev,operations:planned.ops},verify),/未确认/);assert(admission.snapshot().ordinaryUnknown)
const active=wireActivityVisibility(true,{o:{id:'a'},move:{scope}},null);assert.equal(active.edgeKey,scope.edge.key);assert.equal(active.origin,'a');assert.equal(active.showAll,false)
const press={isTrusted:true,type:'pointerdown',pointerType:'mouse',isPrimary:true,button:0,buttons:1,altKey:true,pointerId:1}
assert(isMoveTargetPress(press));for(const patch of [{isTrusted:false},{pointerType:'touch'},{isPrimary:false},{altKey:false},{metaKey:true},{shiftKey:true},{ctrlKey:true},{button:1},{buttons:3}])assert(!isMoveTargetPress({...press,...patch}))
const target={},button={isConnected:true,hasPointerCapture:id=>id===1,contains:e=>e===target},gesture={pointer:1,button,down:{x:0,y:0}}
const release={...press,type:'pointerup',buttons:0,altKey:false,clientX:5,clientY:0,target}
assert(isMoveTargetRelease(release,gesture));assert(isMoveTargetRelease({...release,altKey:true},gesture))
for(const patch of [{isTrusted:false},{pointerId:2},{target:{}},{ctrlKey:true},{buttons:1},{clientX:4},{pointerType:'pen'},{type:'pointercancel'}])assert(!isMoveTargetRelease({...release,...patch},gesture))
button.isConnected=false;assert(!isMoveTargetRelease(release,gesture))
console.log('typed move target: exact atomic operations, immutable receipt, strict native terminal, hidden old edge, malformed admission and unknown passed')
