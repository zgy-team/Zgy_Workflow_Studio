import {sameJson} from './edgeSelection.js'
const integer=v=>Number.isInteger(v)&&Math.abs(v)<=1000000
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const exact=(v,keys)=>object(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k))
const revision=v=>typeof v==='string'&&/^(?:stored|new):[a-f0-9]{64}$/.test(v)
const clone=v=>JSON.parse(JSON.stringify(v))
// The manifest normalizer accepts a reversed integer pair; show it as
// invalid but allow the user to correct it. Never write a reversed range.
export const storedFrameRange=v=>v===null||Array.isArray(v)&&v.length===2&&integer(v[0])&&integer(v[1])
export const validFrameRange=v=>storedFrameRange(v)&&(v===null||v[0]<=v[1])
export function frameRangeDraft(value){
 return Array.isArray(value)&&value.length===2?{mode:'custom',start:String(value[0]),end:String(value[1]),blocked:false}:
   {mode:'scene',start:'',end:'',blocked:false}
}
export const isFrameRangeDraft=d=>exact(d,['mode','start','end','blocked'])&&['scene','custom'].includes(d.mode)&&
  typeof d.start==='string'&&typeof d.end==='string'&&typeof d.blocked==='boolean'
const parsedInteger=s=>/^-?\d{1,7}$/.test(s.trim())?Number(s.trim()):NaN
export function parseFrameRangeDraft(draft){
 if(!isFrameRangeDraft(draft))return {valid:false,error:'时间范围无效'}
 if(draft.mode==='scene')return {valid:true,value:null,count:null}
 if(!draft.start.trim()||!draft.end.trim())return {valid:false,error:'请填写起始帧和结束帧'}
 const start=parsedInteger(draft.start),end=parsedInteger(draft.end)
 if(!integer(start)||!integer(end))return {valid:false,error:'请输入 -1000000 至 1000000 的整数帧'}
 if(start>end)return {valid:false,error:'结束帧不能小于起始帧'}
 return {valid:true,value:[start,end],count:end-start+1}
}
export const frameFieldKey=scope=>scope.id+'|'+scope.key
export function makeFrameDraftRecord(scope,draft){
 return {kind:'frame-draft',workspace:scope.workspace,host:scope.host,id:scope.id,ref:scope.ref,key:scope.key,base:clone(scope.base),draft:{...draft}}
}
export function sameFrameDraftField(scope,record){
 return record?.kind==='frame-draft'&&scope.workspace===record.workspace&&scope.host===record.host&&
  scope.id===record.id&&scope.ref===record.ref&&scope.key===record.key&&isFrameRangeDraft(record.draft)
}
export function displayFrameDraft(scope,record){
 if(!sameFrameDraftField(scope,record))return null
 return sameJson(scope.base,record.base)?record.draft:{...record.draft,blocked:true}
}
// Only a pending typed draft which differs from the exact current field
// (or is invalid/blocked/stale) prevents an unrelated graph replacement.
// A valid no-op draft never forces the user to revisit a field.
export function unresolvedFrameDraft(drafts,graph,workspace,host){
 for(const [field,record] of Object.entries(drafts)){
   if(record?.kind!=='frame-draft')continue
   const node=graph?.nodes?.find(n=>n.id===record.id),scope={workspace,host,id:record.id,ref:node?.ref,key:record.key,base:node?.params?.[record.key]}
   const parsed=parseFrameRangeDraft(record.draft)
   if(field!==frameFieldKey(scope)||!sameFrameDraftField(scope,record)||!storedFrameRange(scope.base)||
      !sameJson(scope.base,record.base)||record.draft.blocked||!parsed.valid||!sameJson(parsed.value,scope.base))return record
 }
 return null
}
export function validFrameReadback(state,host){
 return state?.api===1&&state.host===host&&revision(state.revision)&&state.graph?.schema===2&&
  Array.isArray(state.graph.nodes)&&Array.isArray(state.graph.edges)&&Array.isArray(state.graph.composites)&&
  Array.isArray(state.layout?.groups)&&Array.isArray(state.layout?.notes)&&
  Array.isArray(state.modules)&&Array.isArray(state.embedded)&&typeof state.moduleLibraryConfigured==='boolean'&&
  typeof state.canUndo==='boolean'&&typeof state.canRedo==='boolean'
}
export function restoreFrameReadbackDrafts(oldGraph,newGraph,drafts,workspace,host){
 const prior=new Map(oldGraph.nodes.map(n=>[n.id,n])),next=new Map(newGraph.nodes.map(n=>[n.id,n])),kept={}
 for(const [field,draft] of Object.entries(drafts)){
   const delimiter=field.indexOf('|'),id=field.slice(0,delimiter),key=field.slice(delimiter+1),before=prior.get(id),after=next.get(id)
   if(delimiter<1||!before||!after||before.ref!==after.ref||!Object.hasOwn(before.params,key)||!Object.hasOwn(after.params,key))continue
   if(draft?.kind==='frame-draft'){
     const basis={workspace,host,id,ref:after.ref,key,base:after.params[key]}
     if(!sameFrameDraftField(basis,draft)||!storedFrameRange(basis.base))continue
     const parsed=parseFrameRangeDraft(draft.draft)
     if(parsed.valid&&sameJson(parsed.value,basis.base))continue
     kept[field]=makeFrameDraftRecord(basis,{...draft.draft,blocked:true})
   }else kept[field]=draft
 }
 return kept
}
export function frameParameterOperation(operations){
 if(!Array.isArray(operations)||operations.length!==1)return null
 const op=operations[0]
 if(!exact(op,['kind','id','values'])||op.kind!=='params'||typeof op.id!=='string'||!op.id||
    !object(op.values)||Object.keys(op.values).length!==1)return null
 const key=Object.keys(op.values)[0],value=op.values[key]
 return key&&validFrameRange(value)?{id:op.id,key,value}:null
}
// Exact one-parameter receipt for the normalized current graph layer;
// no guesses about missing defaults or a successful HTTP response.
export function createFrameRangeReceiptVerifier(scope,authority,checkpoint,metadata,operations){
 const op=frameParameterOperation(operations)
 if(!op||!scope||!authority||!metadata||scope.graph!==authority.graph||scope.workspace!==authority.workspace||scope.host!==authority.host||
    scope.revision!==authority.revision||!revision(scope.revision)||op.id!==scope.id||op.key!==scope.key||
    !checkpoint||!sameJson(checkpoint.graph,authority.graph)||!sameJson(checkpoint.layout,authority.layout)||
    !Array.isArray(metadata.modules)||!Array.isArray(metadata.embedded)||typeof metadata.moduleLibraryConfigured!=='boolean')return null
 const nodes=authority.graph?.nodes?.filter(n=>n.id===scope.id)
 if(nodes?.length!==1||nodes[0]!==scope.node||nodes[0].ref!==scope.ref||!Object.hasOwn(nodes[0].params,scope.key)||
    !storedFrameRange(nodes[0].params[scope.key])||!sameJson(nodes[0].params[scope.key],scope.base)||sameJson(scope.base,op.value))return null
 const expected=clone(authority.graph)
 expected.nodes.find(n=>n.id===scope.id).params[scope.key]=clone(op.value)
 const layout=clone(authority.layout),meta=clone(metadata),rev=scope.revision,host=scope.host
 return value=>Boolean(value?.api===1&&revision(value.revision)&&value.revision.startsWith('stored:')&&value.revision!==rev&&value.host===host&&
  typeof value.canUndo==='boolean'&&value.canRedo===false&&sameJson(value.graph,expected)&&sameJson(value.layout,layout)&&
  sameJson(value.modules,meta.modules)&&sameJson(value.embedded,meta.embedded)&&value.moduleLibraryConfigured===meta.moduleLibraryConfigured)
}
