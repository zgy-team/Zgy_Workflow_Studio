import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {frameBatchSelection,isFrameBatchOperations,createFrameBatchReceiptVerifier} from '../src/frameBatch.js'
import {createAuthoringAdmission} from '../src/authoringAdmission.js'
const builtins=JSON.parse(readFileSync(new URL('../src/snapshot.json',import.meta.url))).modules
const ref='builtin.maya.context.frames@1.0.0',pin=builtins.find(m=>m.ref===ref)
const {ref:r,label,category,description,inputs,outputs,parameters}=pin,modules=[{ref:r,label,category,description,inputs,outputs,parameters,composite:false}]
const make=(count=2)=>({schema:2,name:'test',nodes:Array.from({length:count},(_,i)=>({id:'n'+i,ref,params:{frames:i%2?null:[-5,0]},x:0,y:0})),edges:[],composites:[]})
for(const n of [2,64]){
 const graph=make(n),ids=graph.nodes.map(x=>x.id),selected=frameBatchSelection(graph,ids,'maya',modules,builtins);assert.equal(selected.ids.length,n);assert.equal(selected.mixed,true);assert.equal(selected.pin,pin.pinSha256)
 const layout={groups:[],notes:[]},revision='stored:'+'0'.repeat(64),authority={graph,layout,workspace:'w',host:'maya',revision},scope={...authority,selection:selected},metadata={modules,embedded:[],moduleLibraryConfigured:false},ops=ids.map(id=>({kind:'params',id,values:{frames:[-5,0]}})),checkpoint=structuredClone({graph,layout})
 const verify=createFrameBatchReceiptVerifier(scope,authority,checkpoint,metadata,ops,builtins);assert.equal(typeof verify,'function')
 const expected=structuredClone(graph);expected.nodes.forEach(n=>{n.params.frames=[-5,0]});const ack={api:1,host:'maya',revision:'stored:'+'1'.repeat(64),graph:expected,layout,canUndo:true,canRedo:false,...metadata}
 assert.equal(verify(ack),true);for(const bad of [{...ack,host:'blender'},{...ack,graph},{...ack,canUndo:false},{...ack,canRedo:true},{...ack,revision},{...ack,layout:{groups:[],notes:[1]}}])assert.equal(verify(bad),false)
 const admission=createAuthoringAdmission(async()=>ack);assert.equal(await admission.ordinary('edit','w',{revision,operations:ops},verify),ack)
 assert.equal(isFrameBatchOperations(ops),true);assert.equal(isFrameBatchOperations([ops[0],ops[0]]),false)
 assert.equal(createFrameBatchReceiptVerifier(scope,authority,checkpoint,metadata,ops.slice(1),builtins),null)
 assert.equal(frameBatchSelection(graph,ids,'blender',modules,builtins),null);assert.equal(frameBatchSelection(graph,[ids[0],ids[0]],'maya',modules,builtins),null)
 assert.equal(frameBatchSelection(graph,ids.slice(0,1),'maya',modules,builtins),null);assert.equal(frameBatchSelection(graph,ids,'maya',[{...modules[0],composite:true}],builtins),null)
 const changed=structuredClone(graph);changed.nodes[0].ref='builtin.blender.context.frames@1.0.0';assert.equal(frameBatchSelection(changed,ids,'maya',modules,builtins),null)
 const uniform=make(n);uniform.nodes.forEach(x=>{x.params.frames=[-5,0]});const same=frameBatchSelection(uniform,ids,'maya',modules,builtins);assert.equal(same.mixed,false);const uniformAuthority={...authority,graph:uniform};assert.equal(createFrameBatchReceiptVerifier({...uniformAuthority,selection:same},uniformAuthority,{graph:uniform,layout},metadata,ops,builtins),null)
}
const graph=make(65),ids=graph.nodes.map(n=>n.id);assert.equal(frameBatchSelection(graph,ids,'maya',modules,builtins),null)
console.log('PASS: same fixed builtin frame selection, 2/64 bound, mixed and no-op, exact immutable receipt and admission.')
