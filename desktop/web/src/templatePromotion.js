// Explicit private installed-module promotion from a verified working copy.
// Identity and expected raw closure are independently derived before sending
// the one write; no client-provided manifest or destination reaches storage.
import {parseExactTemplateJson,canonicalTemplateLexical} from './templateDraft.js'
import {deriveEligible,workKey} from './templateWork.js'
import {sameJson} from './edgeSelection.js'
const MAX_BODY=1024*1024,MAX_INDEX=256*1024,MAX_MODULES=64,MAX_UNKNOWN=8,MAX_KNOWN=128
const COMMON=new Set(['builtin.context.output','builtin.media.transcode','builtin.files.organize','builtin.archive.zip'])
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const keys=(v,names)=>object(v)&&Object.keys(v).length===names.length&&names.every(n=>Object.hasOwn(v,n))
const sha=v=>typeof v==='string'&&v.length===64&&/^[a-f0-9]{64}$/.test(v)
const digest=async text=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',typeof text==='string'?new TextEncoder().encode(text):text))].map(x=>x.toString(16).padStart(2,'0')).join('')
const numericCompare=(a,b)=>a.stepId<b.stepId?-1:a.stepId>b.stepId?1:a.field<b.field?-1:a.field>b.field?1:0
const failure=()=>Error('本地私有模块另存结果未确认')
const freeze=v=>{if(object(v)||Array.isArray(v)){for(const x of Object.values(v))freeze(x);Object.freeze(v)}return v}
function refValid(ref){
 if(typeof ref!=='string'||ref.length>128||/[^a-z0-9.@-]/.test(ref)||!/^([a-z][a-z0-9.-]{0,89})@(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$/.test(ref))return false
 const [name,version]=ref.split('@')
 return !name.includes('..')&&!name.endsWith('.')&&!/^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])$/i.test(name.split('.')[0])&&version.length<=32
}
const proposalKey=rows=>JSON.stringify(rows.map(r=>[r.stepId,r.field,r.value]))
function decode(encoded,limit){
 if(typeof encoded!=='string'||encoded.length<4||encoded.length>4*Math.ceil(limit/3)||encoded.length%4||!/^[A-Za-z0-9+/]*={0,2}$/.test(encoded))throw failure()
 const raw=atob(encoded)
 if(!raw.length||raw.length>limit||btoa(raw)!==encoded)throw failure()
 const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0))
 return {bytes,text:new TextDecoder('utf-8',{fatal:true,ignoreBOM:false}).decode(bytes)}
}
const lexical=v=>parseExactTemplateJson(v,{lexical:true})
const canonical=canonicalTemplateLexical
const lexicalRef=m=>m.get('module_id')+'@'+m.get('version')
async function checkOld(m,parsed){
 if(!(m instanceof Map)||lexicalRef(m)!==parsed.module_id+'@'+parsed.version||m.get('sha256')!==parsed.sha256||!sha(parsed.sha256))throw failure()
 const body=new Map(m);body.delete('sha256')
 if(await digest(canonical(body))!==parsed.sha256)throw failure()
}
function scopeTags(ref,mods,catalog,stack=[],budget={left:128*9+1}){
 if(--budget.left<0||stack.includes(ref)||stack.length>8)throw failure()
 if(ref.startsWith('builtin.')){
   const spec=catalog.get(ref)
   if(!spec||!Array.isArray(spec.hosts)||!spec.hosts.length||!spec.hosts.every(h=>h==='maya'||h==='blender'))throw failure()
   return new Set(COMMON.has(ref.split('@')[0])?['common']:spec.hosts)
 }
 const manifest=mods.get(ref)
 if(!manifest)throw failure()
 const tags=new Set()
 for(const step of manifest.steps)for(const t of scopeTags(step.ref,mods,catalog,[...stack,ref],budget))tags.add(t)
 if(tags.size>1)tags.delete('common')
 return tags.size?tags:new Set(['common'])
}
function dccOf(ref,mods,catalog){
 const tags=scopeTags(ref,mods,catalog)
 return tags.size===1?[...tags][0]:'multi'
}
export async function expectedPromotion(viewer,work,catalog){
 if(!viewer||!work||work.id!==viewer.entry.id||work.snapshotSha256!==viewer.entry.snapshot_sha256||!/^stored:[a-f0-9]{64}$/.test(work.revision)||
    work.revision.length!==71||!Array.isArray(work.state?.overrides)||!work.state.overrides.length||work.state.overrides.length>384)throw failure()
 const eligible=deriveEligible(viewer,catalog),overrides=work.state.overrides.map(r=>JSON.parse(JSON.stringify(r)))
 if(!sameJson(work.eligible,eligible)||!overrides.every((r,i)=>{
   if(!keys(r,['kind','stepId','field','value'])||r.kind!=='set-step-default'||i&&numericCompare(overrides[i-1],r)>=0)return false
   const e=eligible.find(x=>x.stepId===r.stepId&&x.field===r.field)
   return e&&r.value!==e.baseValue&&(e.kind==='boolean'?typeof r.value==='boolean':Number.isSafeInteger(r.value)&&r.value>=e.min&&r.value<=e.max&&(!e.even||r.value%2===0))
 }))throw failure()
 // Snapshot SHA and authority were already verified before the viewer was
 // constructed. Independently match its complete lexical content and all
 // old manifest digests before computing a new root digest.
 const parsed=parseExactTemplateJson(viewer.text),document=lexical(viewer.text)
 if(!sameJson(parsed,viewer.envelope)||!(document instanceof Map)||!sha(viewer.entry.id)||!sha(viewer.entry.snapshot_sha256))throw failure()
 const root=document.get('definition'),deps=document.get('dependencies')
 if(!(root instanceof Map)||!Array.isArray(deps)||deps.length!==parsed.dependencies.length)throw failure()
 await checkOld(root,parsed.definition)
 for(let i=0;i<deps.length;i++)await checkOld(deps[i],parsed.dependencies[i])
 const token={domain:'template-work-module-v1',id:work.id,snapshotSha256:work.snapshotSha256,overrides}
 // Only this bounded token has freshly encoded safe integers/booleans and
 // ASCII identities. Every untouched manifest number remains lexical.
 const moduleId='local.graph.'+await digest(canonical(lexical(JSON.stringify(token))))
 const next=new Map(root),steps=next.get('steps')
 const suffix=' · 副本 '+moduleId.slice(-64,-56)
 next.set('module_id',moduleId);next.set('version','1.0.0');next.set('name',[...root.get('name')].slice(0,100-[...suffix].length).join('')+suffix);next.delete('sha256')
 for(const op of overrides){
   const targets=steps.filter(s=>s.get('id')===op.stepId)
   if(targets.length!==1||!targets[0].get('params').has(op.field))throw failure()
   targets[0].get('params').set(op.field,op.value)
 }
 const rootSha=await digest(canonical(next));next.set('sha256',rootSha)
 const ref=moduleId+'@1.0.0'
 // Host scopes are derived using the exact pinned builtin catalog and
 // preserved definition references; neither index nor HTTP claims decides it.
 const promoted=parseExactTemplateJson(canonical(next))
 const mods=new Map([promoted,...parsed.dependencies].map(m=>[m.module_id+'@'+m.version,m]))
 if(mods.size!==deps.length+1||ref===parsed.definition.module_id+'@'+parsed.definition.version||parsed.definition.visibility!=='private'||promoted.visibility!=='private')throw failure()
 const closure=[next,...deps].map(m=>{
   const r=lexicalRef(m)
   return {ref:r,sha256:m.get('sha256'),dcc:dccOf(r,mods,catalog),canonical:canonical(m)}
 }).sort((a,b)=>a.ref<b.ref?-1:a.ref>b.ref?1:0)
 if(closure.length>MAX_MODULES||new TextEncoder().encode(closure.map(x=>x.canonical).join('')).length>MAX_BODY)throw failure()
 return freeze({id:work.id,snapshotSha256:work.snapshotSha256,revision:work.revision,overrides,proposal:proposalKey(overrides),ref,sha256:rootSha,closure})
}
async function verifyProof(value,expected,write){
 if(!keys(value,['api','id','snapshotSha256','ref','sha256','status','indexRevision','index_base64','closure',...(write?['revision','added']:[])])||
    value.api!==1||value.id!==expected.id||value.snapshotSha256!==expected.snapshotSha256||value.ref!==expected.ref||value.sha256!==expected.sha256||
    !Array.isArray(value.closure)||value.closure.length>MAX_MODULES)throw failure()
 if(write){
   if(value.revision!==expected.revision||!Number.isSafeInteger(value.added)||value.added<0||value.added>expected.closure.length||
      value.status!==(value.added?'saved':'already-saved'))throw failure()
 }else if(!['available','not-found'].includes(value.status))throw failure()
 let entries=[]
 if(value.indexRevision==='new'){
   if(value.index_base64!==null)throw failure()
 }else{
   if(typeof value.indexRevision!=='string'||value.indexRevision.length!==71||!value.indexRevision.startsWith('stored:')||!sha(value.indexRevision.slice(7)))throw failure()
   const {bytes,text}=decode(value.index_base64,MAX_INDEX)
   if(value.indexRevision!=='stored:'+await digest(bytes))throw failure()
   const index=parseExactTemplateJson(text,{integersOnly:true})
   if(!keys(index,['schema','legacy_sha256','entries'])||index.schema!==1||index.legacy_sha256!==null&&!sha(index.legacy_sha256)||
      !Array.isArray(index.entries)||index.entries.length>MAX_MODULES)throw failure()
   const seen=new Set()
   for(const r of index.entries){
     if(!keys(r,['ref','dcc','sha256'])||!refValid(r.ref)||r.ref.startsWith('builtin.')||seen.has(r.ref)||!['maya','blender','common','multi'].includes(r.dcc)||!sha(r.sha256))throw failure()
     seen.add(r.ref)
   }
   entries=index.entries
 }
 if(value.status==='not-found'){
   if(value.closure.length||entries.some(r=>r.ref===expected.ref))throw failure()
   return null
 }
 if(value.indexRevision==='new'||value.closure.length!==expected.closure.length)throw failure()
 let total=0
 for(let i=0;i<expected.closure.length;i++){
   const e=expected.closure[i],r=value.closure[i]
   if(!keys(r,['ref','sha256','dcc','body_base64'])||r.ref!==e.ref||r.sha256!==e.sha256||r.dcc!==e.dcc||
      !entries.some(x=>x.ref===e.ref&&x.sha256===e.sha256&&x.dcc===e.dcc))throw failure()
   const {bytes,text}=decode(r.body_base64,MAX_BODY-total);total+=bytes.length
   // The service strictly reads actual installed bytes twice, then returns
   // the complete Python canonical manifest (including its sha256). Only
   // the index proof retains raw on-disk formatting/BOM.
   const parsed=lexical(text)
   if(bytes.length!==new TextEncoder().encode(e.canonical).length||text!==e.canonical||!(parsed instanceof Map)||canonical(parsed)!==e.canonical)throw failure()
   const body=new Map(parsed);body.delete('sha256')
   if(await digest(canonical(body))!==e.sha256)throw failure()
 }
 return freeze({id:expected.id,snapshotSha256:expected.snapshotSha256,ref:expected.ref,sha256:expected.sha256,revision:expected.revision,proposal:expected.proposal,status:value.status})
}
export function createTemplatePromotionController({transport,ensureOpen,account,snapshot,catalog,isVerified,isWorkCurrent}){
 const unknown=new Map(),known=new Map(),last=new Map()
 let writing=false,preparing=false,proofing=false,knownCount=0
 function status(viewer,work){
   const key=workKey(viewer),pending=unknown.get(key),result=last.get(key)
   if(pending)return {state:'unknown',ref:pending.ref,sha256:pending.sha256,revision:pending.revision}
   if(work?.state.overrides.length){
     const exact=known.get(key)?.get(proposalKey(work.state.overrides))
     if(exact)return {state:'saved',...exact}
   }
   if(result)return {state:'ready',previous:result}
   return {state:'ready'}
 }
 function record(key,result){
   const results=known.get(key)||new Map()
   if(!results.has(result.proposal))knownCount++
   results.set(result.proposal,result);known.set(key,results);last.set(key,result)
 }
 function capacity(){return unknown.size<MAX_UNKNOWN&&knownCount+unknown.size<MAX_KNOWN}
 function canSave(viewer,work){
   return Boolean(isVerified(viewer)&&isWorkCurrent(viewer,work)&&work.state.overrides.length&&!unknown.has(workKey(viewer))&&
      !known.get(workKey(viewer))?.has(proposalKey(work.state.overrides))&&capacity()&&!writing&&!preparing&&!proofing)
 }
 async function save(viewer,work,guard){
   ensureOpen()
   if(!guard()||!canSave(viewer,work)||snapshot().ordinaryWrites)throw failure()
   const key=workKey(viewer)
   preparing=true
   let expected
   try{expected=await expectedPromotion(viewer,work,catalog)}finally{preparing=false}
   ensureOpen()
   if(!guard()||!canSave(viewer,work)||snapshot().ordinaryWrites)throw failure()
   writing=true
   try{return await account(true,async()=>{
     try{
       const value=await transport('template-draft-work-save-module',undefined,{id:expected.id,snapshotSha256:expected.snapshotSha256,revision:expected.revision})
       const result=await verifyProof(value,expected,true)
       record(key,result);return result
     }catch(error){unknown.set(key,expected);throw error}
   })}finally{writing=false}
 }
 async function proof(viewer,guard){
   ensureOpen()
   if(!isVerified(viewer)||!guard()||writing||preparing||proofing)throw failure()
   const key=workKey(viewer),expected=unknown.get(key)
   if(!expected)throw failure()
   proofing=true
   try{return await account(false,async()=>{
     const value=await transport('template-draft-work-module-proof',undefined,{id:expected.id,snapshotSha256:expected.snapshotSha256,overrides:expected.overrides})
     const result=await verifyProof(value,expected,false)
     if(result&&guard()&&!snapshot().frozen&&unknown.get(key)===expected){unknown.delete(key);record(key,result)}
     return result
   })}finally{proofing=false}
 }
 // A positive witness is the existing privately verified local receipt, not
 // a displayed status or a new network assertion. Reverification after a
 // fresh working generation is strictly read-only.
 function witness(viewer,work){
   if(!isVerified(viewer)||!isWorkCurrent(viewer,work)||!work.state.overrides.length||unknown.has(workKey(viewer)))return null
   return known.get(workKey(viewer))?.get(proposalKey(work.state.overrides))||null
 }
 async function confirmCurrent(viewer,work,guard){
   ensureOpen()
   const prior=witness(viewer,work)
   if(!prior||prior.revision===work.revision||!guard()||writing||preparing||proofing)throw failure()
   proofing=true
   try{
     const expected=await expectedPromotion(viewer,work,catalog)
     ensureOpen()
     if(!guard()||witness(viewer,work)!==prior||prior.ref!==expected.ref||prior.sha256!==expected.sha256||prior.proposal!==expected.proposal)throw failure()
     return await account(false,async()=>{
       const value=await transport('template-draft-work-module-proof',undefined,{id:expected.id,snapshotSha256:expected.snapshotSha256,overrides:expected.overrides})
       const result=await verifyProof(value,expected,false)
       if(!result)throw failure()
       if(guard()&&!snapshot().frozen&&witness(viewer,work)===prior)record(workKey(viewer),result)
       return result
     })
   }finally{proofing=false}
 }
 return {save,proof,confirmCurrent,witness,canSave,status,isWriting:()=>writing,unknownCount:()=>unknown.size}
}
