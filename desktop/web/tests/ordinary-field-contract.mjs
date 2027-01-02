import assert from 'node:assert/strict'
import {parseOrdinaryField,ordinaryDirty,ordinaryFieldKey,makeOrdinaryRecord,sameOrdinaryField,firstOrdinaryDraft,ordinaryText,ordinaryParameterOperation,createOrdinaryReceiptVerifier,ordinaryReceiptContext} from '../src/ordinaryField.js'
import {createAuthoringAdmission} from '../src/authoringAdmission.js'
const parse=(k,t)=>parseOrdinaryField(k,t)
for(const [k,t,v] of [['string','  字符  ','  字符  '],['directory','\\\\server\\share ','\\\\server\\share '],['source','',''],['strings','["\ufeff"]',['\ufeff']],['options',' { "b": 2, "a":1 } ',{a:1,b:2}],['integer','1e2',100],['number','-2.5',-2.5]])
 assert.deepEqual(parse(k,t),{valid:true,value:v})
for(const [k,t] of [['string','a\r\nb'],['directory','a\0b'],['strings','[1]'],['strings','["\u0085"]'],['strings','[""]'],['options','{'],['options','[]'],['options','{"a":1e400}'],['options','{"a":9007199254740993}'],['integer','1.5'],['integer','1000001'],['number',' '],['number','Infinity']])
 assert.equal(parse(k,t).valid,false,k+': '+t)
for(const [k,t] of [['string','\ud800'],['source','\udfff'],['strings','["\\ud800"]'],['options','{"x":"\\udfff"}'],['options','{"\\ud800":[1]}']])
 assert.equal(parse(k,t).valid,false)
for(const [k,t] of [['directory','项目/🎬'],['strings','["\\ud83d\\ude00"]'],['options','{"🎬":["\\ud83d\\ude00"]}']])
 assert.equal(parse(k,t).valid,true)
const node={id:'n',ref:'builtin.x@1.0.0',params:{options:{a:1,b:2}}},graph={schema:2,nodes:[node],edges:[],composites:[]}
const scope={workspace:'maya-fbx',host:'maya',id:'n',ref:node.ref,key:'options',kind:'options',base:node.params.options,node,graph}
assert(!ordinaryDirty(scope,' { "b":2,"a":1 }'))
assert(ordinaryDirty(scope,'{'))
assert(ordinaryDirty(scope,'{"a":3,"b":2}'))
const record=makeOrdinaryRecord(scope,'{')
assert.equal(record.valid,false);assert(sameOrdinaryField(scope,record));assert(!sameOrdinaryField({...scope,workspace:'other'},record))
assert.equal(firstOrdinaryDraft({frame:{kind:'frame-draft'},[ordinaryFieldKey(scope)]:record}),record)
assert.equal(ordinaryText('options',scope.base),'{"a":1,"b":2}')
const layout={groups:[],notes:[]},rev='stored:'+'a'.repeat(64),metadata={modules:[{ref:node.ref,parameters:[{key:'options',kind:'options'}]}],embedded:[],moduleLibraryConfigured:false}
const op={kind:'params',id:'n',values:{options:{a:3,b:2}}}
assert(ordinaryParameterOperation([op],scope));assert(!ordinaryParameterOperation([{...op,values:{options:{},other:2}}],scope))
assert(!ordinaryParameterOperation([{...op,values:{range:[5,1]}}],scope));assert(!ordinaryParameterOperation([{...op,values:{range:'bad'}}],scope))
assert(!ordinaryParameterOperation([{...op,values:{options:[5,1]}}],scope))
assert(!ordinaryParameterOperation([{...op,values:{options:'bad'}}],scope))
const verify=createOrdinaryReceiptVerifier(scope,{graph,layout,workspace:scope.workspace,host:scope.host,revision:rev},{graph:structuredClone(graph),layout},metadata,[op])
assert(verify)
const after=structuredClone(graph);after.nodes[0].params.options={a:3,b:2}
const state={api:1,host:'maya',revision:'stored:'+'b'.repeat(64),graph:after,layout,...metadata,canUndo:true,canRedo:false}
assert(verify(state));assert(!verify({...state,graph}));assert(!verify({...state,revision:rev}));assert(!verify({...state,canUndo:false}))
assert.equal(ordinaryReceiptContext(verify,scope.workspace,{revision:rev,operations:[op]}),true)
assert.equal(ordinaryReceiptContext(()=>true,scope.workspace,{revision:rev,operations:[op]}),null)
let calls=0
const admission=createAuthoringAdmission(async(...args)=>{calls++;assert.equal(args.length,3);return state})
const request={revision:rev,operations:[op]}
assert.equal(await admission.ordinary('edit',scope.workspace,request,verify),state)
assert.equal(calls,1)
for(const [ws,req,callback] of [
 ['different',request,verify],[scope.workspace,{...request,revision:'stored:'+'c'.repeat(64)},verify],
 [scope.workspace,{...request,operations:[{...op,id:'different'}]},verify],
 [scope.workspace,{...request,operations:[{...op,values:{other:{a:3,b:2}}}]},verify],
 [scope.workspace,{...request,operations:[{...op,values:{options:{a:4,b:2}}}]},verify],
 [scope.workspace,{...request,operations:[{...op,values:{range:[5,1]}}]},verify],
 [scope.workspace,{...request,operations:[{...op,values:{range:'bad'}}]},verify],
 [scope.workspace,{...request,operations:[{...op,values:{range:[1,5]}}]},verify],
 [scope.workspace,{...request,operations:[{kind:'disconnect',source:'a',output:'x',target:'b',input:'y'}]},verify],
 [scope.workspace,request,()=>true]])
 await assert.rejects(admission.ordinary('edit',ws,req,callback),/验证上下文无效/)
assert.equal(calls,1);assert.equal(admission.snapshot().ordinaryUnknown,false)
// A preserving immediate boolean must also carry actual typed schema and
// exact request; using a text verifier or an arbitrary callback is not enough.
const bnode={id:'b',ref:'builtin.bool@1.0.0',params:{flag:false}},bgraph={schema:2,nodes:[bnode,node],edges:[],composites:[]}
const bs={...scope,id:'b',ref:bnode.ref,key:'flag',kind:'boolean',base:false,node:bnode,graph:bgraph},bmeta={...metadata,modules:[{ref:bnode.ref,parameters:[{key:'flag',kind:'boolean'}]},...metadata.modules]}
const bop={kind:'params',id:'b',values:{flag:true}},ba={graph:bgraph,layout,workspace:bs.workspace,host:bs.host,revision:rev}
assert.equal(createOrdinaryReceiptVerifier({...bs,kind:'string'},ba,{graph:bgraph,layout},bmeta,[{...bop,values:{flag:'true'}}]),null)
const bv=createOrdinaryReceiptVerifier(bs,ba,{graph:bgraph,layout},bmeta,[bop]);assert(bv)
const bafter=structuredClone(bgraph);bafter.nodes[0].params.flag=true
const bstate={...state,graph:bafter,...bmeta}
const bwrong=structuredClone(bstate);bwrong.graph.nodes[1].params.options={a:99}
assert(!bv(bwrong),'boolean receipt must preserve the buffered sibling base exactly')
let bresult=bstate
const badmission=createAuthoringAdmission(async()=>bresult)
assert.equal(await badmission.ordinary('edit',bs.workspace,{revision:rev,operations:[bop]},bv),bstate)
bresult=bwrong
await assert.rejects(badmission.ordinary('edit',bs.workspace,{revision:rev,operations:[bop]},bv),/未确认/)
await assert.rejects(badmission.ordinary('edit',bs.workspace,{revision:rev,operations:[bop]},()=>true),/验证上下文无效/)
console.log('PASS ordinary typed validation, semantic zero-op, exact scope/receipt, branded admission and unchanged legacy classifier isolation')
