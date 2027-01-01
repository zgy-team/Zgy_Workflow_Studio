// Cold, private definition snapshot verification. Never synthesize Python
// numeric spellings: promotion may canonicalize verified original lexical
// tokens without re-encoding numbers.
import {sameJson} from './edgeSelection.js'
import {compositeDefinition} from './compositeDefinition.js'
export const TEMPLATE_DRAFT_PAGE_SIZE=16
const MAX_BYTES=1024*1024,MAX_INDEX_BYTES=256*1024,MAX_ENTRIES=64,MAX_UNKNOWN=8
const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x)
const keys=(x,expected)=>object(x)&&Object.keys(x).length===expected.length&&expected.every(k=>Object.hasOwn(x,k))
const sha=x=>typeof x==='string'&&x.length===64&&/^[a-f0-9]{64}$/.test(x)
const stored=x=>typeof x==='string'&&x.length===71&&/^stored:[a-f0-9]{64}$/.test(x)
const indexRevision=x=>x==='new'||stored(x)
const id=x=>typeof x==='string'&&x.length>=1&&x.length<=64&&!/[^A-Za-z0-9_-]/.test(x)
const originFields=['host','path','ref','revision','sha256','workspace']
const manifestFields=['schema','module_id','version','name','description','author','visibility','capabilities','dependencies','parameters','bindings','steps','sha256']
const refOf=m=>m.module_id+'@'+m.version
function validRef(x){
 if(typeof x!=='string'||x.length>128||/[^a-z0-9.@-]/.test(x)||!/^([a-z][a-z0-9.-]{0,89})@(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$/.test(x))return false
 const [part,version]=x.split('@')
 return part.length<=90&&!part.endsWith('.')&&!part.includes('..')&&!/^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])$/i.test(part.split('.')[0])&&version.length<=32
}
const privateRef=x=>validRef(x)&&x.startsWith('local.graph.')&&!x.startsWith('local.graph.@')
const validString=v=>typeof v==='string'&&!/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/u.test(v)
const nonPythonWhitespace=/[^\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/
const label=v=>validString(v)&&[...v].length<=100&&!v.includes('\0')&&nonPythonWhitespace.test(v)
const clone=v=>JSON.parse(JSON.stringify(v))
function immutable(v){if(v&&typeof v==='object'){for(const x of Object.values(v))immutable(x);Object.freeze(v)}return v}
function safeValues(v,depth=0){
 if(depth>128)return false
 if(v===null||typeof v==='boolean')return true
 if(typeof v==='number')return Number.isFinite(v)&&(!Number.isInteger(v)||Number.isSafeInteger(v))
 if(typeof v==='string')return validString(v)
 if(Array.isArray(v))return v.every(x=>safeValues(x,depth+1))
 return object(v)&&Object.keys(v).every(k=>validString(k)&&safeValues(v[k],depth+1))
}
function originValid(o,workspaces){
 return keys(o,originFields)&&['maya','blender'].includes(o.host)&&typeof o.workspace==='string'&&
   o.workspace.length>=1&&o.workspace.length<=64&&!/[^a-z0-9_-]/.test(o.workspace)&&(o.workspace===o.host+'-blank'||workspaces.get(o.workspace)===o.host)&&
   stored(o.revision)&&Array.isArray(o.path)&&o.path.length>=1&&o.path.length<=8&&o.path.every(id)&&privateRef(o.ref)&&sha(o.sha256)
}
// Only these independently validated ASCII origin fields are canonicalized.
export function templateOriginKey(o){return JSON.stringify(Object.fromEntries(originFields.map(k=>[k,o[k]])))}
async function digest(bytes){return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('')}
const originId=o=>digest(new TextEncoder().encode(templateOriginKey(o)))
const paramKey=x=>typeof x==='string'&&x.length>=1&&x.length<=64&&/^[a-z]/.test(x)&&!/[^a-z0-9_]/.test(x)
const artifact=x=>['Scene','Selection','FrameRange','OutputLocation','GeometryCache','FBX','CSV','Video','Report','FileSet'].includes(x)
const compactText=(v,limit,blank=false)=>validString(v)&&[...v].length<=limit&&!v.includes('\0')&&(blank||nonPythonWhitespace.test(v))
function kindValue(kind,v){
 const line=x=>validString(x)&&!/[\0\r\n]/.test(x)
 const integer=x=>Number.isInteger(x)&&Math.abs(x)<=1000000
 switch(kind){
 case 'host':return v==='maya'||v==='blender'
 case 'source':case 'directory':case 'string':return line(v)
 case 'strings':return Array.isArray(v)&&v.every(x=>line(x)&&nonPythonWhitespace.test(x))
 case 'frames':return v===null||Array.isArray(v)&&v.length===2&&v.every(integer)
 case 'boolean':return typeof v==='boolean'
 case 'options':return object(v)
 case 'integer':return integer(v)
 case 'number':return typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=1000000
 default:return false
 }
}
function validManifest(m){
 if(!object(m)||![1,2].includes(m.schema)||!keys(m,m.schema===2?[...manifestFields,'edges','inputs','outputs','license']:manifestFields)||
  !validRef(refOf(m))||typeof m.module_id!=='string'||typeof m.version!=='string'||m.module_id.startsWith('builtin.')||!sha(m.sha256)||!label(m.name)||
  !['private','unlisted','public'].includes(m.visibility)||!compactText(m.description,1000,true)||!compactText(m.author,100,true)||
  !Array.isArray(m.capabilities)||!m.capabilities.every(v=>typeof v==='string')||new Set(m.capabilities).size!==m.capabilities.length||
  !Array.isArray(m.steps)||m.steps.length<1||m.steps.length>128||!m.steps.every(s=>keys(s,['id','ref','params'])&&id(s.id)&&validRef(s.ref)&&object(s.params))||
  new Set(m.steps.map(s=>s.id)).size!==m.steps.length||!Array.isArray(m.dependencies)||m.dependencies.length>128||
  !m.dependencies.every(d=>keys(d,['ref','sha256'])&&validRef(d.ref)&&sha(d.sha256))||
  new Set(m.dependencies.map(d=>d.ref)).size!==m.dependencies.length||
  !Array.isArray(m.parameters)||m.parameters.length>128||!m.parameters.every(p=>keys(p,['key','kind','label','default','description','parameterize'])&&paramKey(p.key)&&typeof p.parameterize==='boolean'&&compactText(p.label,150)&&compactText(p.description,500,true)&&kindValue(p.kind,p.default))||
  new Set(m.parameters.map(p=>p.key)).size!==m.parameters.length||!Array.isArray(m.bindings)||m.bindings.length>1024||!m.bindings.every(b=>keys(b,['parameter','step_id','field'])&&paramKey(b.parameter)&&id(b.step_id)&&paramKey(b.field)))return false
 if(m.schema===2&&(!Array.isArray(m.edges)||m.edges.length>1024||!Array.isArray(m.inputs)||m.inputs.length>1024||!Array.isArray(m.outputs)||m.outputs.length>1024||!['AGPL-3.0-only','Apache-2.0','MIT','CC-BY-4.0','CC0-1.0','UNLICENSED'].includes(m.license)))return false
 if(m.schema===2&&m.visibility==='public'&&m.license==='UNLICENSED')return false
 return safeValues(m)
}
function closure(raw,manifests,catalog){
 if(!Array.isArray(manifests)||manifests.length>64)return null
 const map=new Map()
 for(const m of manifests){if(!object(m)||!validRef(refOf(m))||map.has(refOf(m)))return null;map.set(refOf(m),m)}
 const found=new Map(),stack=new Set()
 // Validate the declared graph/parameter structure against pinned module
 // specs, without digest recomputation or trusting projected instance values.
 function graphShape(m){
   if(m.schema!==2)return false
   const specs=new Map(),formals=new Map(m.parameters.map(p=>[p.key,p])),covered=new Set(),bound=new Map()
   for(const step of m.steps){
     const spec=step.ref.startsWith('builtin.')?catalog.get(step.ref):map.get(step.ref)
     if(!spec||!Array.isArray(spec.parameters)||!Array.isArray(spec.inputs)||!Array.isArray(spec.outputs)||!step.ref.startsWith('builtin.')&&spec.schema!==2)return false
     const fields=new Map(spec.parameters.map(p=>[p.key,p]))
     if(Object.entries(step.params).some(([k,v])=>!fields.has(k)||!kindValue(fields.get(k).kind,v)))return false
     specs.set(step.id,{step,spec,fields})
   }
   const bindingKey=(step,field)=>step+'.'+field
   for(const b of m.bindings){
     const key=bindingKey(b.step_id,b.field),formal=formals.get(b.parameter),target=specs.get(b.step_id)?.fields.get(b.field)
     if(!formal||!target||formal.kind!==target.kind||bound.has(key))return false
     bound.set(key,formal);covered.add(b.parameter)
   }
   if(covered.size!==formals.size)return false
   const claimed=new Set(),adj=new Map(m.steps.map(s=>[s.id,[]])),degree=new Map(m.steps.map(s=>[s.id,0]))
   const endpoint=(tuple,dir)=>Array.isArray(tuple)&&tuple.length===2&&id(tuple[0])&&typeof tuple[1]==='string'?
     specs.get(tuple[0])?.spec[dir].find(p=>p.name===tuple[1]):null
   function claim(tuple){const k=JSON.stringify(tuple);if(claimed.has(k))return false;claimed.add(k);return true}
   for(const row of m.edges){
     if(!keys(row,['source','output','target','input'])||row.source===row.target)return false
     const a=[row.source,row.output],b=[row.target,row.input],out=endpoint(a,'outputs'),input=endpoint(b,'inputs')
     if(!out||!input||out.artifact!==input.artifact||!claim(b))return false
     adj.get(row.source).push(row.target);degree.set(row.target,degree.get(row.target)+1)
   }
   const ready=[...degree].filter(([,n])=>n===0).map(([k])=>k);let count=0
   while(ready.length){const k=ready.pop();count++;for(const dest of adj.get(k)){degree.set(dest,degree.get(dest)-1);if(!degree.get(dest))ready.push(dest)}}
   if(count!==m.steps.length)return false
   for(const dir of ['inputs','outputs']){
     const seen=new Set(),field=dir==='inputs'?'targets':'source'
     for(const row of m[dir]){
       if(!keys(row,['name','artifact','required',field])||!paramKey(row.name)||!artifact(row.artifact)||typeof row.required!=='boolean'||seen.has(row.name))return false
       seen.add(row.name)
       if(dir==='inputs'){
         if(!Array.isArray(row.targets)||!row.targets.length||row.targets.length>128)return false
         let required=false
         for(const tuple of row.targets){const target=endpoint(tuple,dir);if(!target||target.artifact!==row.artifact||!claim(tuple))return false;required||=target.required}
         if(required!==row.required)return false
       }else{
         const out=endpoint(row.source,dir)
         if(!out||out.artifact!==row.artifact||out.required!==row.required)return false
       }
     }
   }
   const neutral={source:'',directory:'',string:'',strings:[],frames:null,options:{}}
   for(const {step,spec,fields} of specs.values()){
     if(spec.inputs.some(p=>p.required&&!claimed.has(JSON.stringify([step.id,p.name]))))return false
     for(const p of fields.values())if(p.parameterize||Object.hasOwn(neutral,p.kind)){
       const value=Object.hasOwn(neutral,p.kind)?neutral[p.kind]:p.default,formal=bound.get(bindingKey(step.id,p.key))
       if(!formal||!Object.hasOwn(step.params,p.key)||!sameJson(step.params[p.key],value)||!sameJson(formal.default,value))return false
     }
   }
   return true
 }
 function visit(m,depth){
   const ref=refOf(m)
   if(depth>=8||stack.has(ref)||!validManifest(m))return false
   if(found.has(ref))return true
   stack.add(ref)
   const refs=new Set(m.steps.map(s=>s.ref))
   if(refs.size!==m.dependencies.length||!m.dependencies.every(d=>refs.has(d.ref)))return false
   for(const pin of m.dependencies){
     if(pin.ref.startsWith('builtin.')){
       if(catalog.get(pin.ref)?.pinSha256!==pin.sha256)return false
     }else{
       const child=map.get(pin.ref)
       if(!child||child.sha256!==pin.sha256||!visit(child,depth+1))return false
     }
   }
   if(!graphShape(m))return false
   stack.delete(ref);found.set(ref,m);return true
 }
 if(map.get(refOf(raw))!==raw||!visit(raw,0))return null
 found.delete(refOf(raw))
 return [...found.entries()].sort(([a],[b])=>a<b?-1:a>b?1:0).map(([,m])=>m)
}
const captured=new WeakSet()
export function captureTemplateDraft(root,layers,detail,revision,workspace,host,catalog,workspaces){
 const proof=compositeDefinition(root,layers,detail,revision)
 if(!proof)return null
 const origin={workspace,host,revision,path:proof.path,ref:proof.ref,sha256:proof.sha256}
 if(!originValid(origin,workspaces))return null
 const selected=root.composites.filter(m=>refOf(m)===origin.ref)
 if(selected.length!==1)return null
 const definition=selected[0]
 if(definition.schema!==2||definition.visibility!=='private'||definition.sha256!==origin.sha256)return null
 const dependencies=closure(definition,root.composites,catalog)
 if(!dependencies)return null
 const envelope={schema:1,origin,definition,dependencies}
 if(!safeValues(envelope))return null
 const result=immutable(clone(envelope))
 captured.add(result);return result
}
// Strict duplicate-key and numeric-loss check before JSON.parse. Python
// encodes finite doubles with shortest round-tripping text; decimal-equivalent
// spelling differences (1.0/1, 1e-07/1e-7) are allowed, not lossy digits.
function decimalKey(token){
 const m=/^(-?)([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?$/.exec(token)
 if(!m)return null
 const fraction=m[3]||'',power=Number(m[4]||0)-fraction.length
 if(!Number.isSafeInteger(power))return null
 let digits=(m[2]+fraction).replace(/^0+/,'')
 if(!digits)return '0'
 const trimmed=digits.replace(/0+$/,'')
 return m[1]+trimmed+'e'+(power+digits.length-trimmed.length)
}
// A promotion can only canonicalize the original Python number spellings.
// Map objects have no prototype/setter hazards and use an explicit Unicode
// codepoint comparator at serialization; the ordinary parser never retains
// lexical trees. Only cold, verified snapshot/receipt callers use this mode.
class TemplateNumberToken{constructor(token){this.token=token;Object.freeze(this)}}
export function parseExactTemplateJson(text,{integersOnly=false,lexical=false}={}){
 let at=0
 const bad=()=>{throw Error('模板草稿原始 JSON 无法精确验证')}
 const ws=()=>{while(at<text.length&&/[ \t\r\n]/.test(text[at]))at++}
 function str(){
   if(text[at]!=='"')bad()
   const start=at++
   while(at<text.length){
     const c=text[at++]
     if(c==='\\'){at++;continue}
     if(c==='"'){
       const value=JSON.parse(text.slice(start,at))
       if(!validString(value))bad()
       return value
     }
   }
   bad()
 }
 const number=/-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/y
 function value(depth){
   if(depth>128)bad();ws()
   if(text[at]==='{'){
     at++;ws();const result=lexical?new Map():null
     if(text[at]==='}'){at++;return result}
     const seen=new Set()
     while(true){
       ws();const key=str()
       if(seen.has(key))bad();seen.add(key);ws()
       if(text[at++]!==':')bad()
       const child=value(depth+1);if(lexical)result.set(key,child)
       ws();const end=text[at++]
       if(end==='}')return result
       if(end!==',')bad()
     }
   }
   if(text[at]==='['){
     at++;ws();const result=lexical?[]:null
     if(text[at]===']'){at++;return result}
     while(true){const child=value(depth+1);if(lexical)result.push(child);ws();const end=text[at++];if(end===']')return result;if(end!==',')bad()}
   }
   if(text[at]==='"')return str()
   for(const literal of ['true','false','null'])if(text.startsWith(literal,at)){at+=literal.length;return literal==='null'?null:literal==='true'}
   number.lastIndex=at
   const m=number.exec(text)
   if(!m)bad()
   at=number.lastIndex;const n=Number(m[0])
   if(integersOnly&&/[.eE]/.test(m[0])||!Number.isFinite(n)||Number.isInteger(n)&&!Number.isSafeInteger(n)||decimalKey(m[0])!==decimalKey(String(n)))bad()
   if(lexical)return new TemplateNumberToken(m[0])
 }
 const result=value(0);ws();if(at!==text.length)bad()
 return lexical?result:JSON.parse(text)
}
function compareCodepoints(a,b){
 const aa=[...a],bb=[...b]
 for(let i=0;i<Math.min(aa.length,bb.length);i++){
   const d=aa[i].codePointAt(0)-bb[i].codePointAt(0)
   if(d)return d
 }
 return aa.length-bb.length
}
// Mirrors Python canonical formatting from already validated raw lexical
// tokens. New numbers must be explicit safe integer tokens, not arbitrary
// JS IEEE754 serialization. Manifest digest matching is required separately.
export function canonicalTemplateLexical(value){
 if(value instanceof TemplateNumberToken)return value.token
 if(value instanceof Map)return '{'+[...value.keys()].sort(compareCodepoints).map(k=>JSON.stringify(k)+':'+canonicalTemplateLexical(value.get(k))).join(',')+'}'
 if(Array.isArray(value))return '['+value.map(canonicalTemplateLexical).join(',')+']'
 if(value===null||typeof value==='boolean'||validString(value))return JSON.stringify(value)
 if(Number.isSafeInteger(value))return String(value)
 throw Error('模板草稿原始数值无法安全重编码')
}
async function validEntry(entry,workspaces){
 return keys(entry,['id','origin','snapshot_sha256','size','label'])&&sha(entry.id)&&originValid(entry.origin,workspaces)&&
  sha(entry.snapshot_sha256)&&Number.isSafeInteger(entry.size)&&entry.size>0&&entry.size<=MAX_BYTES&&label(entry.label)&&
  entry.id===await originId(entry.origin)
}
function exactBytes(encoded,limit,expectedSize){
 if(typeof encoded!=='string'||encoded.length<4||encoded.length>4*Math.ceil(limit/3)||encoded.length%4!==0||
    !/^[A-Za-z0-9+/]*={0,2}$/.test(encoded))throw Error('模板草稿原始字节无效')
 const decoded=atob(encoded)
 if(decoded.length<1||decoded.length>limit||expectedSize!==undefined&&decoded.length!==expectedSize||btoa(decoded)!==encoded)throw Error('模板草稿原始字节无效')
 return Uint8Array.from(decoded,c=>c.charCodeAt(0))
}
// Index revisions identify the *actual persisted bytes*, not re-serialized
// JSON. A success must prove the exact prior row sequence and single append.
async function verifyIndex(encoded,revision,expectedRows){
 if(revision==='new'){
   if(encoded!==null||expectedRows.length!==0)throw Error('模板草稿索引字节未确认')
   return
 }
 if(!stored(revision)||!Array.isArray(expectedRows)||expectedRows.length>MAX_ENTRIES)throw Error('模板草稿索引未确认')
 const bytes=exactBytes(encoded,MAX_INDEX_BYTES)
 if(revision!=='stored:'+await digest(bytes))throw Error('模板草稿索引摘要不匹配')
 const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes)
 const doc=parseExactTemplateJson(text)
 if(!keys(doc,['schema','entries'])||doc.schema!==1||!sameJson(doc.entries,expectedRows))throw Error('模板草稿索引记录不匹配')
}
async function verifySnapshot(encoded,entry,catalog){
 const bytes=exactBytes(encoded,MAX_BYTES,entry.size)
 if(await digest(bytes)!==entry.snapshot_sha256)throw Error('模板草稿摘要不匹配')
 const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes)
 const envelope=parseExactTemplateJson(text)
 if(!keys(envelope,['schema','origin','definition','dependencies'])||envelope.schema!==1||!sameJson(envelope.origin,entry.origin)||
    !validManifest(envelope.definition)||envelope.definition.schema!==2||envelope.definition.visibility!=='private'||
    refOf(envelope.definition)!==entry.origin.ref||envelope.definition.sha256!==entry.origin.sha256||envelope.definition.name!==entry.label||
    !Array.isArray(envelope.dependencies)||envelope.dependencies.length>=MAX_ENTRIES)throw Error('模板草稿定义身份未确认')
 const deps=closure(envelope.definition,[envelope.definition,...envelope.dependencies],catalog)
 if(!deps||!sameJson(deps,envelope.dependencies))throw Error('模板草稿依赖闭包未确认')
 return Object.freeze({entry,envelope:immutable(envelope),text})
}
export function createTemplateDraftController({transport,ensureOpen,account,snapshot,catalog,workspaces}){
 // No graph state lives here. Each indeterminate write retains its frozen
 // definition, not a mutable view. Only a later explicit trusted list/load
 // can retire uncertainty; no retry of that origin, even after recovery.
 const unknown=new Map(),resolved=new Set(),listAuthority=new WeakMap(),verified=new WeakSet()
 let listEpoch=0,createPending=false
 function state(key){return unknown.has(key)?'unknown':resolved.has(key)?'reconciled':'ready'}
 function unknownRows(){return [...unknown.values()].map(x=>({origin:x.expected.origin,label:x.expected.definition.name}))}
 async function list(){
   ensureOpen();const epoch=++listEpoch
   return account(false,async()=>{
     const value=await transport('template-draft-list',undefined,{})
     if(!keys(value,['api','revision','entries','index_base64'])||value.api!==1||!indexRevision(value.revision)||!Array.isArray(value.entries)||
        value.entries.length>MAX_ENTRIES||value.revision==='new'&&value.entries.length!==0)throw Error('模板草稿列表未确认')
     const seen=new Set()
     for(const row of value.entries){if(!await validEntry(row,workspaces)||seen.has(row.id))throw Error('模板草稿列表未确认');seen.add(row.id)}
     await verifyIndex(value.index_base64,value.revision,value.entries)
     const result=immutable(clone(value));listAuthority.set(result,epoch);return result
   })
 }
 async function create(expected,index,guard){
   ensureOpen()
   if(!captured.has(expected)||!listAuthority.has(index)||typeof guard!=='function'||!guard()||snapshot().ordinaryWrites||createPending||unknown.size>=MAX_UNKNOWN||resolved.size>=MAX_ENTRIES)throw Error('模板草稿来源尚未就绪')
   const key=templateOriginKey(expected.origin)
   if(state(key)!=='ready')throw Error('该来源不可重复创建，请明确读取核对')
   const {workspace,revision,path,ref,sha256}=expected.origin
   const extra={revision,path:[...path],ref,sha256,indexRevision:index.revision}
   createPending=true
   try{
     return await account(true,async()=>{
       try{
         const value=await transport('template-draft-create',workspace,extra)
         if(!keys(value,['api','revision','entry','status','snapshot_base64','index_base64'])||value.api!==1||!stored(value.revision)||
            !['saved','already-saved'].includes(value.status)||!await validEntry(value.entry,workspaces)||
            !sameJson(value.entry.origin,expected.origin))throw Error('模板草稿创建结果未确认')
         const prior=index.entries.find(row=>row.id===value.entry.id)
         if(value.status==='saved'?(prior||value.revision===index.revision||index.entries.length>=MAX_ENTRIES):(!prior||!sameJson(prior,value.entry)||value.revision!==index.revision||value.index_base64!==index.index_base64))throw Error('模板草稿索引提交结果未确认')
         const committedRows=value.status==='saved'?[...index.entries,value.entry]:index.entries
         await verifyIndex(value.index_base64,value.revision,committedRows)

         const result=await verifySnapshot(value.snapshot_base64,immutable(clone(value.entry)),catalog)
         if(!sameJson(result.envelope,expected))throw Error('模板草稿内容与原始定义不同')
         return Object.freeze({...result,status:value.status})
       }catch(error){
         unknown.set(key,{expected,requiredEpoch:listEpoch})
         throw error
       }
     })
   }finally{createPending=false}
 }
 async function load(index,row,guard){
   ensureOpen()
   if(!listAuthority.has(index)||!index.entries.includes(row)||typeof guard!=='function'||!guard())throw Error('请重新读取模板草稿列表')
   return account(false,async()=>{
     const value=await transport('template-draft-load',undefined,{id:row.id,snapshotSha256:row.snapshot_sha256})
     if(!keys(value,['api','entry','snapshot_base64'])||value.api!==1||!sameJson(value.entry,row))throw Error('模板草稿读取结果未确认')
     const result=await verifySnapshot(value.snapshot_base64,row,catalog)
     const key=templateOriginKey(row.origin),pending=unknown.get(key)
     if(pending&&listAuthority.get(index)>pending.requiredEpoch&&guard()&&!snapshot().frozen){
       if(!sameJson(result.envelope,pending.expected))throw Error('模板草稿与未确认来源不匹配')
       unknown.delete(key);resolved.add(key)
     }
     if(guard()&&!snapshot().frozen)verified.add(result);return result
   })
 }
 return {list,create,load,state,isVerified:result=>verified.has(result),unknownRows,unknownCount:()=>unknown.size,isWriting:()=>createPending,capacity:()=>unknown.size<MAX_UNKNOWN&&resolved.size<MAX_ENTRIES}
}
