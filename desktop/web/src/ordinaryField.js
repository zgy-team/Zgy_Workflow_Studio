import {sameJson} from './edgeSelection.js'

const kinds=new Set(['source','directory','string','strings','options','integer','number'])
// A JSON escape can produce a lone UTF-16 surrogate. Python's canonical
// UTF-8 encoder cannot serialize it; retain that input instead of sending it.
function unicodeString(value){
 if(typeof value!=='string')return false
 for(let i=0;i<value.length;i++){
   const unit=value.charCodeAt(i)
   if(unit>=0xd800&&unit<=0xdbff){
     if(++i===value.length)return false
     const low=value.charCodeAt(i)
     if(low<0xdc00||low>0xdfff)return false
   }else if(unit>=0xdc00&&unit<=0xdfff)return false
 }
 return true
}
const rawString=v=>unicodeString(v)&&!/[\0\r\n]/.test(v)
// Python str.strip() whitespace, not JavaScript trim() (e.g. U+FEFF).
const nonWhitespace=/[^\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const finiteJson=v=>typeof v==='number'?Number.isFinite(v)&&(!Number.isInteger(v)||Number.isSafeInteger(v)):
 typeof v==='string'?unicodeString(v):Array.isArray(v)?v.every(finiteJson):object(v)?Object.entries(v).every(([k,x])=>unicodeString(k)&&finiteJson(x)):true
const clone=v=>JSON.parse(JSON.stringify(v))
export const ordinaryKind=kind=>kinds.has(kind)
export function parseOrdinaryField(kind,text){
 if(typeof text!=='string'||!ordinaryKind(kind))return {valid:false}
 try{
   if(['source','directory','string'].includes(kind))return {valid:rawString(text),value:text}
   if(kind==='integer'||kind==='number'){
     const value=Number(text)
     return {valid:text.trim()!==''&&Number.isFinite(value)&&Math.abs(value)<=1000000&&(kind!=='integer'||Number.isInteger(value)),value}
   }
   const value=JSON.parse(text)
   if(kind==='strings')return {valid:Array.isArray(value)&&value.every(s=>rawString(s)&&nonWhitespace.test(s)),value}
   return {valid:object(value)&&finiteJson(value),value}
 }catch{return {valid:false}}
}
export const ordinaryFieldKey=scope=>scope.id+'|'+scope.key
export const ordinaryRecord=r=>r?.kind==='ordinary-draft'
export function sameOrdinaryField(scope,record){
 return ordinaryRecord(record)&&scope.workspace===record.workspace&&scope.host===record.host&&scope.id===record.id&&scope.ref===record.ref&&scope.pin===record.pin&&scope.key===record.key&&scope.kind===record.fieldKind
}
export function makeOrdinaryRecord(scope,text,state='draft'){
 return Object.freeze({kind:'ordinary-draft',workspace:scope.workspace,host:scope.host,id:scope.id,ref:scope.ref,pin:scope.pin,key:scope.key,fieldKind:scope.kind,base:clone(scope.base),text,state,valid:parseOrdinaryField(scope.kind,text).valid})
}
export function ordinaryText(kind,value){return ['options','strings'].includes(kind)?JSON.stringify(value??null):String(value??'')}
export const firstOrdinaryDraft=drafts=>Object.values(drafts).find(ordinaryRecord)||null
export function ordinaryDirty(scope,text){
 const parsed=parseOrdinaryField(scope.kind,text)
 return !parsed.valid||!sameJson(scope.base,parsed.value)
}
// Only an exact verifier minted for one typed field may use the new
// ordinary admission path. A frame/move/batch verifier never gets here
// merely because its malformed request happens to contain one params key.
const ordinaryReceipts=new WeakMap()
const exact=(v,keys)=>object(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k))
const revision=v=>typeof v==='string'&&/^(?:stored|new):[a-f0-9]{64}$/.test(v)
function typedValue(kind,value){
 if(kind==='boolean')return typeof value==='boolean'
 if(!ordinaryKind(kind))return false
 try{
   const parsed=parseOrdinaryField(kind,ordinaryText(kind,value))
   return parsed.valid&&sameJson(parsed.value,value)
 }catch{return false}
}
export function ordinaryParameterOperation(operations,scope){
 if(!scope||!Array.isArray(operations)||operations.length!==1)return false
 const op=operations[0]
 return exact(op,['kind','id','values'])&&op.kind==='params'&&op.id===scope.id&&typeof op.id==='string'&&
   exact(op.values,[scope.key])&&typedValue(scope.kind,op.values[scope.key])
}
export function ordinaryReceiptContext(verify,workspace,extra){
 const context=ordinaryReceipts.get(verify)
 // null distinguishes an existing classifier's unbranded verifier from a
 // branded verifier used with the wrong request; never fall back in that case.
 if(!context)return null
 return context.workspace===workspace&&context.revision===extra.revision&&sameJson(context.operations,extra.operations)
}
export function createOrdinaryReceiptVerifier(scope,authority,checkpoint,metadata,operations){
 if(!ordinaryParameterOperation(operations,scope)||!authority||authority.graph!==scope.graph||authority.workspace!==scope.workspace||authority.host!==scope.host||
    !revision(authority.revision)||!checkpoint||!sameJson(checkpoint.graph,authority.graph)||!sameJson(checkpoint.layout,authority.layout)||
    !metadata||!Array.isArray(metadata.modules)||!Array.isArray(metadata.embedded)||typeof metadata.moduleLibraryConfigured!=='boolean')return null
 const value=operations[0].values[scope.key]
 const schemas=metadata.modules.filter(m=>m.ref===scope.ref)
 if(schemas.length!==1||!schemas[0].parameters?.some(p=>p.key===scope.key&&p.kind===scope.kind)||sameJson(scope.base,value))return null
 const nodes=authority.graph.nodes.filter(n=>n.id===scope.id)
 if(nodes.length!==1||nodes[0]!==scope.node||nodes[0].ref!==scope.ref||!Object.hasOwn(nodes[0].params,scope.key)||!sameJson(nodes[0].params[scope.key],scope.base))return null
 const expected=clone(authority.graph),layout=clone(authority.layout),meta=clone(metadata),rev=authority.revision,host=scope.host
 expected.nodes.find(n=>n.id===scope.id).params[scope.key]=clone(value)
 const verify=state=>Boolean(state?.api===1&&state.host===host&&/^stored:[a-f0-9]{64}$/.test(state.revision)&&state.revision!==rev&&state.canUndo===true&&state.canRedo===false&&
   sameJson(state.graph,expected)&&sameJson(state.layout,layout)&&sameJson(state.modules,meta.modules)&&sameJson(state.embedded,meta.embedded)&&state.moduleLibraryConfigured===meta.moduleLibraryConfigured)
 ordinaryReceipts.set(verify,{workspace:scope.workspace,revision:rev,operations:clone(operations)})
 return verify
}
