import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {OUTPUT_REF as ref,outputBatchSelection as select,isOutputBatchOperations as accepts,createOutputBatchReceiptVerifier as verifier,outputBatchDraft as draft,parseOutputBatchDraft as parse,validOutputBatchReadback as readback} from '../src/outputBatch.js'
import {createAuthoringAdmission} from '../src/authoringAdmission.js'
const builtins=JSON.parse(readFileSync(new URL('../src/snapshot.json',import.meta.url))).modules,pin=builtins.find(m=>m.ref===ref)
const {label,category,description,inputs,outputs,parameters}=pin
const modules=[{ref,label,category,description,inputs,outputs,parameters,composite:false}]
const rev='stored:'+'0'.repeat(64),updated='stored:'+'1'.repeat(64)
const layout={groups:[],notes:[{id:'keep',text:'保持',x:12,y:14}]}
const op=(id,value)=>({kind:'params',id,values:{directory:value}})
const make=n=>({schema:2,name:'mixed outputs',nodes:Array.from({length:n},(_,i)=>({id:'output_'+i,ref,x:i,y:12,params:{directory:i%2?'B':'A',name:'基名'+i}})),edges:[],composites:[]})
for(const value of ['','   ','  相对/测试  ',String.raw`\\server\动画\缓存`,String.raw`T:\a b\雪`]){
 assert.equal(accepts([op('a',value),op('b',value)]),true)
}
for(const value of [null,1,[],{},'a\0b','a\nb','a\rb'])assert.equal(accepts([op('a',value),op('b',value)]),false)
assert.equal(accepts([op('a','x')]),false);assert.equal(accepts([op('a','x'),op('a','x')]),false);assert.equal(accepts([op('a','x'),op('b','y')]),false)
assert.equal(accepts([op('a','x'),{...op('b','x'),values:{directory:'x',name:'oops'}}]),false)
assert.equal(parse({text:'',clear:false}).valid,false);assert.deepEqual(parse({text:'',clear:true}),{valid:true,value:''})
assert.equal(parse({text:'private',clear:true}).valid,false)
for(const host of ['maya','blender'])for(const n of [2,64]){
 const graph=make(n+1),ids=graph.nodes.slice(0,n).map(n=>n.id),sel=select(graph,ids,host,modules,builtins);assert.equal(sel.key,'directory');assert.equal(sel.mixed,true);assert.equal(sel.pin,pin.pinSha256)
 assert.deepEqual(draft(sel),{text:'',clear:false})
 const value='  字面/../草案  ',ops=ids.map(id=>op(id,value)),authority={graph,host,workspace:'a',layout,revision:rev}
 const metadata={modules,embedded:[],moduleLibraryConfigured:true},scope={...authority,selection:sel},checkpoint=structuredClone({graph,layout})
 const verify=verifier(scope,authority,checkpoint,metadata,ops,builtins);assert.equal(typeof verify,'function')
 const expected=structuredClone(graph);for(const n of expected.nodes)if(ids.includes(n.id))n.params.directory=value
 const ack={api:1,...metadata,host,graph:expected,layout,revision:updated,canUndo:true,canRedo:false}
 assert.equal(verify(ack),true)
 for(const partial of [{layout:{groups:[],notes:[]}},{revision:rev},{host:'unknown'},{canUndo:false},{canRedo:true},{moduleLibraryConfigured:false}])assert.equal(verify({...ack,...partial}),false)
 for(const change of [g=>g.nodes[0].params.name='x',g=>g.nodes.at(-1).params.directory='alien',g=>g.nodes[0].x++,g=>g.edges.push({})]){
  const copy=structuredClone(ack);change(copy.graph);assert.equal(verify(copy),false)
 }
 assert.equal(verifier(scope,authority,checkpoint,metadata,ops.slice(1),builtins),null)
 const good=createAuthoringAdmission(async()=>ack);await good.ordinary('edit','a',{revision:rev,operations:ops},verify);assert.equal(good.snapshot().ordinaryUnknown,false)
 const malformed=structuredClone(ack);malformed.graph.nodes[0].params.name+='bad'
 const bad=createAuthoringAdmission(async()=>malformed);await assert.rejects(bad.ordinary('edit','a',{revision:rev,operations:ops},verify));assert.equal(bad.snapshot().ordinaryUnknown,true)
 assert.equal(readback(ack,host,builtins),true)
 for(const value of ['a\0b','a\rb','a\nb']){const invalid=structuredClone(ack);invalid.graph.nodes[0].params.directory=value;assert.equal(readback(invalid,host,builtins),false)}
 assert.equal(readback({...ack,graph:{...graph,nodes:[]},modules:[]},host,builtins),true)
 const forged=builtins.map(m=>m.ref===ref?{...m,pinSha256:'e'.repeat(64)}:m);assert.equal(select(graph,ids,host,modules,forged),null);assert.equal(readback(ack,host,forged),false)
 const uniform=select(expected,ids,host,modules,builtins);assert.equal(uniform.mixed,false);assert.equal(draft(uniform).text,value)
 assert.equal(verifier({...scope,graph:expected,selection:uniform},{...authority,graph:expected},{graph:expected,layout},metadata,ops,builtins),null)
 const changed=structuredClone(graph);changed.nodes[0].ref='builtin.context.output@2.0.0';assert.equal(select(changed,ids,host,modules,builtins),null)
}
const graph=make(65),ids=graph.nodes.map(n=>n.id);assert.equal(select(graph,ids,'maya',modules,builtins),null);assert.equal(select(graph,ids.slice(0,2),'other',modules,builtins),null)
console.log('PASS fixed output batch: 2/64, both hosts, exact pin/path intent, no-op, strict CAS receipt and readback.')
