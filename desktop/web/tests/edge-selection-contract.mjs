import assert from 'node:assert/strict'
import {captureEdgeSelection,sameEdgeSelection,disconnectEdgeOperation,createDisconnectReceiptVerifier,isEdgeCommand,isEdgeSelectEvent} from '../src/edgeSelection.js'
import {createAuthoringAdmission} from '../src/authoringAdmission.js'
const rev='stored:'+'a'.repeat(64),link={source:'a',output:'scene',target:'b',input:'scene'},other={source:'a',output:'scene',target:'c',input:'scene'},graph={edges:[other,link]}
const authority={graph,workspace:'maya-fbx',host:'maya',rev},line={id:'edge-1',key:JSON.stringify(['a','scene','b','scene']),revision:rev,link}
const prior=['a','b'],scope=captureEdgeSelection(line,authority,prior,'b');assert(scope);prior.push('c');assert.deepEqual(scope.priorIds,['a','b']);assert.equal(scope.priorFocus,'b');assert(Object.isFrozen(scope)&&Object.isFrozen(scope.tuple));assert.deepEqual(disconnectEdgeOperation(scope,authority),{kind:'disconnect',...link})
assert(sameEdgeSelection(scope,authority));assert(captureEdgeSelection({...line,id:'edge-99'},authority));assert.equal(captureEdgeSelection({...line,link:{...link}},authority),null)
for(const extra of [{workspace:'maya-blank'},{rev:'stored:'+'b'.repeat(64)},{host:'blender'},{graph:{edges:[link]}}])assert.equal(disconnectEdgeOperation(scope,{...authority,...extra}),null)
assert.equal(captureEdgeSelection({...line,key:'wrong'},authority),null);graph.edges=[other];assert.equal(disconnectEdgeOperation(scope,authority),null);graph.edges=[other,link];link.target='c';assert.equal(disconnectEdgeOperation(scope,authority),null)
const hit={matches:s=>s==='.zgy-gedge__hit'},viewport={contains:x=>x===hit},click={isTrusted:true,type:'click',button:0,detail:1,target:hit}
assert(isEdgeSelectEvent(click,viewport));for(const extra of [{isTrusted:false},{defaultPrevented:true},{type:'contextmenu'},{button:2},{detail:0},{detail:2},{shiftKey:true},{altKey:true},{ctrlKey:true},{metaKey:true},{target:viewport}])assert(!isEdgeSelectEvent({...click,...extra},viewport))
const command={isTrusted:true,key:'Delete',target:viewport};assert(isEdgeCommand(command,viewport,viewport,'Delete'));assert(isEdgeCommand({...command,key:'Escape'},viewport,viewport,'Escape'))
for(const extra of [{isTrusted:false},{defaultPrevented:true},{isComposing:true},{keyCode:229},{shiftKey:true},{altKey:true},{ctrlKey:true},{metaKey:true},{target:hit}])assert(!isEdgeCommand({...command,...extra},viewport,viewport,'Delete'))
assert(!isEdgeCommand(command,viewport,hit,'Delete'))
console.log('edge selection current authority, immutable exact tuple, stale scope, native focused keyboard/hit contract passed')

// A shape-valid old/wrong graph or old revision is not evidence of disconnect.
const l1={source:'a',output:'scene',target:'b',input:'scene'},l2={source:'a',output:'scene',target:'c',input:'scene'},g={schema:2,name:'fixture',nodes:[{id:'a',params:{x:1}},{id:'b'},{id:'c'}],edges:[l1,l2],composites:[]},layout={groups:[{id:'g',nodeIds:['a']}],notes:[]},metadata={modules:[],embedded:[],moduleLibraryConfigured:true}
const auth={graph:g,workspace:'maya-fbx',host:'maya',rev},cap=captureEdgeSelection({key:JSON.stringify(['a','scene','b','scene']),revision:rev,link:l1},auth),checkpoint={graph:JSON.parse(JSON.stringify(g)),layout:JSON.parse(JSON.stringify(layout))}
const verify=createDisconnectReceiptVerifier(cap,auth,layout,metadata,checkpoint);assert(verify)
const receipt={api:1,host:'maya',revision:'stored:'+'b'.repeat(64),graph:{...checkpoint.graph,edges:[l2]},layout:checkpoint.layout,canUndo:true,canRedo:false,...metadata}
assert(verify(receipt));assert(verify({...receipt,graph:{...receipt.graph,nodes:[{params:{x:1},id:'a'},{id:'b'},{id:'c'}]}}))
const invalid=[{graph:checkpoint.graph},{graph:{...receipt.graph,edges:[l1]}},{revision:rev},{revision:'new:'+'b'.repeat(64)},{host:'blender'},{canUndo:false},{canRedo:true},{layout:{...layout,notes:[{id:'n'}]}},{graph:{...receipt.graph,name:'wrong'}},{graph:{...receipt.graph,nodes:[{id:'a'},{id:'b'},{id:'c'}]}},{modules:[{ref:'wrong'}]},{embedded:[{ref:'wrong'}]},{moduleLibraryConfigured:false}]
for(const extra of invalid)assert(!verify({...receipt,...extra}),JSON.stringify(extra))
assert.equal(createDisconnectReceiptVerifier(cap,auth,layout,metadata,{...checkpoint,graph:{...g,name:'different'}}),null)
let result=receipt,calls=0
const admission=createAuthoringAdmission(async(...args)=>{calls++;assert.equal(args.length,3,'verifier must never enter transport');return result})
const request={revision:rev,operations:[{kind:'disconnect',...l1}]}
await admission.ordinary('edit','maya-fbx',request,verify);assert(!admission.snapshot().ordinaryUnknown)
for(const extra of invalid){result={...receipt,...extra};await assert.rejects(admission.ordinary('edit','maya-fbx',request,verify),/未确认/);assert(admission.snapshot().ordinaryUnknown)}
const n=calls;await assert.rejects(admission.ordinary('load','maya-fbx',{},verify),/验证上下文/);await assert.rejects(admission.ordinary('edit','maya-fbx',{revision:rev,operations:[{kind:'add'}]},verify),/验证上下文/);assert.equal(calls,n)
result=receipt;await admission.ordinary('edit','maya-fbx',request);assert(admission.snapshot().ordinaryUnknown,'a later ordinary success must not erase uncertainty')
console.log('strict disconnect receipt, immutable graph/layout/metadata, additive admission and sticky unknown passed')
