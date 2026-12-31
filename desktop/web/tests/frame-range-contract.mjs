import assert from 'node:assert/strict'
import {createAuthoringAdmission} from '../src/authoringAdmission.js'
import {frameRangeDraft,parseFrameRangeDraft,storedFrameRange,validFrameRange,frameFieldKey,makeFrameDraftRecord,displayFrameDraft,
 restoreFrameReadbackDrafts,frameParameterOperation,createFrameRangeReceiptVerifier,unresolvedFrameDraft,validFrameReadback} from '../src/frameRange.js'
const draft=(start,end,mode='custom')=>({mode,start:String(start),end:String(end),blocked:false})
const parsed=(a,b)=>parseFrameRangeDraft(draft(a,b))
assert.deepEqual(frameRangeDraft(null),draft('','','scene'))
assert.deepEqual(parseFrameRangeDraft(frameRangeDraft(null)),{valid:true,value:null,count:null})
assert.deepEqual(parseFrameRangeDraft({...frameRangeDraft(null),mode:'custom'}),{valid:false,error:'请填写起始帧和结束帧'})
assert.deepEqual(parsed(-1000000,1000000),{valid:true,value:[-1000000,1000000],count:2000001})
assert.deepEqual(parsed(0,0),{valid:true,value:[0,0],count:1})
assert.deepEqual(parsed(-20,-10),{valid:true,value:[-20,-10],count:11})
for(const [a,b] of [['',1],[1,''],['-',5],[1,0],[1.5,2],['1e2',200],[-1000001,0],[0,1000001],['NaN',50],['0x1',2]])
 assert.equal(parsed(a,b).valid,false)
assert.equal(storedFrameRange([4,1]),true);assert.equal(validFrameRange([4,1]),false)
for(const value of [undefined,{},[1],['1',2],[true,2],[1.1,2],[0,1000001]])assert.equal(validFrameRange(value),false)
const rev='stored:'+'1'.repeat(64),newRev='stored:'+'2'.repeat(64)
const graph={schema:2,name:'frame fixture',nodes:[{id:'f',ref:'builtin.frames@1.0.0',x:0,y:0,params:{range:null,other:''}},
 {id:'second',ref:'builtin.frames@1.0.0',x:10,y:20,params:{range:[10,20],other:'original'}}],edges:[],composites:[]}
const layout={groups:[],notes:[]},metadata={modules:[],embedded:[],moduleLibraryConfigured:false}
const scope={graph,node:graph.nodes[0],workspace:'maya-blank',host:'maya',revision:rev,id:'f',ref:graph.nodes[0].ref,key:'range',base:null}
const authority={graph,layout,workspace:scope.workspace,host:scope.host,revision:rev}
const checkpoint={graph:structuredClone(graph),layout:structuredClone(layout)}
const ops=[{kind:'params',id:'f',values:{range:[-10,10]}}]
assert.deepEqual(frameParameterOperation(ops),{id:'f',key:'range',value:[-10,10]})
for(const operations of [[{...ops[0],values:{range:[10,-10]}}],[{...ops[0],values:{range:[1,2],extra:3}}],[{...ops[0],kind:'move'}],
 [...ops,...ops],[{...ops[0],unknown:true}],[{...ops[0],values:{range:'text'}}]])assert.equal(frameParameterOperation(operations),null)
const verify=createFrameRangeReceiptVerifier(scope,authority,checkpoint,metadata,ops)
assert.equal(typeof verify,'function')
const saved=structuredClone(graph);saved.nodes[0].params.range=[-10,10]
const receipt={api:1,host:'maya',revision:newRev,canUndo:true,canRedo:false,graph:saved,layout,...metadata}
assert.equal(verify(receipt),true)
assert.equal(verify({...receipt,canUndo:false}),true,'history capacity may trim undo without invalidating exact ACK')
for(const wrong of [
 {...receipt,revision:rev},{...receipt,host:'blender'},{...receipt,canUndo:'yes'},{...receipt,canRedo:true},
 {...receipt,graph},{...receipt,graph:{...saved,nodes:[saved.nodes[0],{...saved.nodes[1],x:99}]}},
 {...receipt,layout:{groups:[],notes:[{id:'x'}]}},{...receipt,modules:[{}]}])assert.equal(verify(wrong),false)
assert.equal(createFrameRangeReceiptVerifier({...scope,ref:'different'},authority,checkpoint,metadata,ops),null)
assert.equal(createFrameRangeReceiptVerifier({...scope,graph:structuredClone(graph)},authority,checkpoint,metadata,ops),null)
assert.equal(createFrameRangeReceiptVerifier(scope,{...authority,workspace:'other'},checkpoint,metadata,ops),null)
assert.equal(createFrameRangeReceiptVerifier(scope,authority,checkpoint,metadata,[{kind:'params',id:'second',values:{range:[1,2]}}]),null)
assert.equal(createFrameRangeReceiptVerifier(scope,authority,checkpoint,metadata,[{kind:'params',id:'f',values:{range:null}}]),null)
const frameDraft=makeFrameDraftRecord(scope,draft(-10,10)),field=frameFieldKey(scope)
assert.equal(field,'f|range')
assert.deepEqual(displayFrameDraft(scope,frameDraft),draft(-10,10))
assert.equal(displayFrameDraft({...scope,ref:'other'},frameDraft),null)
assert.equal(displayFrameDraft({...scope,base:[1,2]},frameDraft).blocked,true)
const rawDrafts={[field]:frameDraft,'f|other':'new raw value','second|other':'another local value'}
assert.equal(unresolvedFrameDraft(rawDrafts,graph,scope.workspace,scope.host),frameDraft)
assert.equal(unresolvedFrameDraft({'f|other':'raw only'},graph,scope.workspace,scope.host),null)
const noOp=makeFrameDraftRecord(scope,frameRangeDraft(null))
assert.equal(unresolvedFrameDraft({[field]:noOp},graph,scope.workspace,scope.host),null)
assert.equal(unresolvedFrameDraft({[field]:makeFrameDraftRecord(scope,{...frameRangeDraft(null),blocked:true})},graph,scope.workspace,scope.host).draft.blocked,true)
assert.equal(unresolvedFrameDraft({[field]:makeFrameDraftRecord(scope,draft('',''))},graph,scope.workspace,scope.host).draft.mode,'custom')
assert.equal(unresolvedFrameDraft({[field]:noOp},graph,'other',scope.host),noOp)
assert.equal(validFrameReadback(receipt,'maya'),true)
assert.equal(validFrameReadback(receipt,'blender'),false)
assert.equal(validFrameReadback({...receipt,revision:'bad'},'maya'),false)
assert.deepEqual(restoreFrameReadbackDrafts(graph,saved,rawDrafts,scope.workspace,scope.host),{'f|other':'new raw value','second|other':'another local value'})
const conflict=structuredClone(graph);conflict.nodes[0].params.range=[30,40]
const kept=restoreFrameReadbackDrafts(graph,conflict,rawDrafts,scope.workspace,scope.host)
assert.equal(kept[field].draft.blocked,true);assert.deepEqual(kept[field].base,[30,40]);assert.equal(kept['f|other'],'new raw value')
assert.equal(displayFrameDraft({...scope,base:[30,40]},kept[field]).blocked,true)
conflict.nodes[0].ref='different'
assert.deepEqual(restoreFrameReadbackDrafts(graph,conflict,rawDrafts,scope.workspace,scope.host),{'second|other':'another local value'})
let calls=0,result=receipt
const admission=createAuthoringAdmission(async(...args)=>{calls++;assert.equal(args.length,3);return result})
assert.equal(await admission.ordinary('edit','maya-blank',{revision:rev,operations:ops},verify),receipt)
assert.equal(calls,1);assert.equal(admission.snapshot().ordinaryUnknown,false)
result={...receipt,graph}
await assert.rejects(admission.ordinary('edit','maya-blank',{revision:rev,operations:ops},verify),/未确认/)
assert.equal(calls,2);assert.equal(admission.snapshot().ordinaryUnknown,true)
for(const badOps of [[{kind:'params',id:'f',values:{range:[5,1]}}],[{kind:'params',id:'f',values:{range:'bad'}}],[{kind:'params',id:'f',values:{range:null,other:'abc'}}]])
 await assert.rejects(admission.ordinary('edit','maya-blank',{revision:rev,operations:badOps},verify))
admission.freeze(true)
await assert.rejects(admission.ordinary('edit','maya-blank',{revision:rev,operations:ops},verify),/关闭检查/)
assert.equal(calls,2);assert.equal(admission.snapshot().ordinaryUnknown,true)
// Freeze after admission must not turn the later exact accepted receipt
// into ordinaryUnknown. No retry, no change to the admitted write context.
let settle
const delayed=createAuthoringAdmission(()=>new Promise(resolve=>{settle=resolve}))
const accepted=delayed.ordinary('edit','maya-blank',{revision:rev,operations:ops},verify)
assert.equal(delayed.snapshot().ordinaryWrites,1)
delayed.freeze(true);settle(receipt)
assert.equal(await accepted,receipt)
assert.equal(delayed.snapshot().ordinaryWrites,0);assert.equal(delayed.snapshot().ordinaryUnknown,false);assert.equal(delayed.snapshot().frozen,true)
console.log('PASS: typed range normalization, exact one field receipt, readback draft retention/no implicit replay, frozen and unknown admission.')
