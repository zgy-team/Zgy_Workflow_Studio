// Isolated working defaults: only exact canonical fixed DCC pins, never
// projected instance parameters or arbitrary manifest content.
import {sameJson} from './edgeSelection.js'
import {parseExactTemplateJson} from './templateDraft.js'
const PINS={
 'builtin.maya.export.abc@1.0.0':'95083ea9e68dbe81119ac97a349e29f0db5b46caaed459b9c6a58d96fba69650',
 'builtin.maya.export.fbx@1.0.0':'ea224a03d6d1763967f52fcedb066b9e285ecc8ee4028231323811ad4bd4edb8',
 'builtin.maya.export.selection-fbx@1.0.0':'94996943c8cb22d27e3ac914bed2a0a9eb5f78ee2854089994ff1db8f58d9099',
 'builtin.maya.export.hair-fbx@1.0.0':'45200ef83c4294f53fcdd07e1cf2252bfa3f6f26f129d43eff46941f49df0907',
 'builtin.maya.export.csv@1.0.0':'9bac02f588d46e848acf839ce3ddf93e185e973e951adf37ebd342f3278f7363',
 'builtin.blender.export.abc@1.0.0':'bf441202e4af11d453986f1d12f37448b545a4e2d9dc0646798e8278d5c680d9',
 'builtin.blender.export.fbx@1.0.0':'4802e592069a2ebbab8f1be3866366134c9fcd77e1f73d8ee67f0b8250e851ef',
 'builtin.maya.capture.camera-preview@1.0.0':'f3a9b10ab0c90a49a72855a422ce5737baa4aece46f63a424db0d24b2252f6c1',
 'builtin.blender.capture.camera-preview@1.0.0':'799b39a56813c448e73159e3675cb0e298131b97cf0ab21867e7e89ac6136c66'
}
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const keys=(v,names)=>object(v)&&Object.keys(v).length===names.length&&names.every(n=>Object.hasOwn(v,n))
const digest=async bytes=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('')
const immutable=v=>{if(object(v)||Array.isArray(v)){for(const x of Object.values(v))immutable(x);Object.freeze(v)}return v}
const copy=v=>JSON.parse(JSON.stringify(v))
const validGeneration=g=>typeof g==='string'&&g.length===32&&/^[a-f0-9]{32}$/.test(g)
const stored=r=>typeof r==='string'&&r.length===71&&/^stored:[a-f0-9]{64}$/.test(r)
const compare=(a,b)=>a.stepId<b.stepId?-1:a.stepId>b.stepId?1:a.field<b.field?-1:a.field>b.field?1:0
const rowKey=(step,field)=>JSON.stringify([step,field])
export const workKey=viewer=>JSON.stringify([viewer.entry.id,viewer.entry.snapshot_sha256])
const failure=()=>Error('模板工作副本结果未确认')
const valid=(row,value)=>row.kind==='boolean'?typeof value==='boolean':Number.isSafeInteger(value)&&value>=row.min&&value<=row.max&&(!row.even||value%2===0)
export function deriveEligible(viewer,catalog){
 const m=viewer.envelope.definition,host=viewer.entry.origin.host,rows=[]
 const formals=new Map(m.parameters.map(p=>[p.key,p.default])),bound=new Map(m.bindings.map(b=>[rowKey(b.step_id,b.field),formals.get(b.parameter)]))
 for(const step of m.steps){
   const pin=PINS[step.ref],spec=catalog.get(step.ref)
   if(!pin||!spec||!step.ref.startsWith('builtin.'+host+'.')||spec.pinSha256!==pin||!sameJson(spec.hosts,[host])||spec.visible!==true||spec.enabled!==true||
      !m.dependencies.some(d=>d.ref===step.ref&&d.sha256===pin))continue
   const camera=step.ref.includes('.capture.camera-preview@')
   const fields=camera?[['width',64,1920],['height',64,1080],['fps',0,240]]:[['zip',null,null]]
   // MP4 stays readonly, including if exposed through a formal. Use the
   // manifest's raw original default, never an instance or working override.
   const original=field=>bound.has(rowKey(step.id,field))?bound.get(rowKey(step.id,field)):Object.hasOwn(step.params,field)?step.params[field]:spec.parameters.find(p=>p.key===field)?.default
   const mp4=original('mp4')
   if(camera&&typeof mp4!=='boolean')throw failure()
   for(const [field,min,max] of fields){
     const param=spec.parameters.find(p=>p.key===field),kind=camera?'integer':'boolean'
     const row={stepId:step.id,ref:step.ref,field,kind,baseValue:original(field),min,max,even:camera&&field!=='fps'&&mp4===true}
     if(!valid(row,row.baseValue))throw failure()
     if(bound.has(rowKey(step.id,field))||!Object.hasOwn(step.params,field)||!param||param.kind!==kind||param.parameterize)continue
     rows.push(row)
   }
 }
 return immutable(rows.sort(compare))
}
export function effectiveValue(work,row){return work.state.overrides.find(x=>x.stepId===row.stepId&&x.field===row.field)?.value??row.baseValue}
function validOverrides(rows,eligible){
 if(!Array.isArray(rows)||rows.length>384)return false
 return rows.every((r,i)=>{
   if(!keys(r,['kind','stepId','field','value'])||r.kind!=='set-step-default'||i&&compare(rows[i-1],r)>=0)return false
   const e=eligible.find(x=>x.stepId===r.stepId&&x.field===r.field)
   return e&&valid(e,r.value)&&r.value!==e.baseValue
 })
}
const initial=viewer=>({schema:1,base:{id:viewer.entry.id,snapshot_sha256:viewer.entry.snapshot_sha256},generation:null,overrides:[],undo:[],redo:[]})
function validState(state,viewer,eligible){
 const validShape=keys(state,['schema','base','generation','overrides','undo','redo'])&&state.schema===1&&sameJson(state.base,initial(viewer).base)&&validGeneration(state.generation)&&
  validOverrides(state.overrides,eligible)&&Array.isArray(state.undo)&&Array.isArray(state.redo)&&state.undo.length+state.redo.length<=40&&
  [...state.undo,...state.redo].every(x=>validOverrides(x,eligible))
 if(!validShape)return false
 const timeline=[...state.undo,state.overrides,...[...state.redo].reverse()]
 return timeline.every((rows,i)=>i===0||!sameJson(rows,timeline[i-1]))
}
const comparable=s=>({schema:s.schema,base:s.base,overrides:s.overrides,undo:s.undo,redo:s.redo})
// Compute exact expected state, excluding only unpredictable fresh generation.
export function transition(work,operation){
 const s=work.state,next=comparable(copy(s))
 if(keys(operation,['kind','stepId','field','value'])&&operation.kind==='set-step-default'){
   const r=work.eligible.find(x=>x.stepId===operation.stepId&&x.field===operation.field)
   if(!r||!valid(r,operation.value))throw failure()
   if(effectiveValue(work,r)===operation.value)return null
   next.undo=[...next.undo,next.overrides].slice(-40);next.redo=[]
   next.overrides=next.overrides.filter(x=>x.stepId!==r.stepId||x.field!==r.field)
   if(operation.value!==r.baseValue)next.overrides.push(copy(operation))
   next.overrides.sort(compare)
 }else if(keys(operation,['kind'])&&operation.kind==='undo'&&next.undo.length){
   next.redo.push(next.overrides);next.overrides=next.undo.pop()
 }else if(keys(operation,['kind'])&&operation.kind==='redo'&&next.redo.length){
   next.undo.push(next.overrides);next.overrides=next.redo.pop()
 }else throw failure()
 return immutable(next)
}
async function verify(value,viewer,eligible,edit=false){
 if(!keys(value,['api','id','snapshotSha256','revision','working_base64','eligible',...(edit?['status']:[])])||value.api!==1||
    value.id!==viewer.entry.id||value.snapshotSha256!==viewer.entry.snapshot_sha256||!sameJson(value.eligible,eligible))throw failure()
 let state
 if(value.revision==='new'&&value.working_base64===null)state=initial(viewer)
 else{
   const b64=value.working_base64
   if(!stored(value.revision)||typeof b64!=='string'||b64.length>4*Math.ceil(1048576/3)||b64.length%4||!/^[A-Za-z0-9+/]*={0,2}$/.test(b64))throw failure()
   const raw=atob(b64)
   if(!raw.length||raw.length>1048576||btoa(raw)!==b64)throw failure()
   const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0))
   if(value.revision!=='stored:'+await digest(bytes))throw failure()
   state=parseExactTemplateJson(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes),{integersOnly:true})
   if(!validState(state,viewer,eligible))throw failure()
 }
 return immutable({id:value.id,snapshotSha256:value.snapshotSha256,revision:value.revision,eligible,state,raw:value.working_base64})
}
export function createTemplateWorkController({transport,ensureOpen,account,snapshot,catalog,isVerified}){
 const verified=new WeakMap(),latest=new Map(),readEpoch=new Map(),unknown=new Map(),resolved=new Map(),seen=new Map()
 const MAX_SEEN_PER_DRAFT=1024,MAX_SEEN_TOTAL=4096
 let writing=false,count=0,seenTotal=0
 function status(viewer){
   const key=workKey(viewer),record=resolved.get(key)
   return unknown.has(key)?'unknown':record&&record.revision===latest.get(key)?.revision?record.status:'ready'
 }
 // Working generations are non-ABA per session. Remember all accepted
 // stored identities, not merely the most recent one. A read of exact
 // current bytes is allowed at the bound; never evict evidence to accept
 // an older generation. Reserve room for an admitted write while unrelated
 // already-started reads finish.
 function capacity(key,reserve=0){
   return (seen.get(key)?.revisions.size||0)<MAX_SEEN_PER_DRAFT&&seenTotal+reserve<MAX_SEEN_TOTAL
 }
 function observe(key,result,write=false){
   const prior=latest.get(key),history=seen.get(key)
   if(prior?.revision===result.revision){
     if(write||prior.raw!==result.raw||prior.state.generation!==result.state.generation)throw failure()
   }else if(result.revision==='new'){
     if(write||history?.revisions.size)throw failure()
   }else{
     if(!stored(result.revision)||!validGeneration(result.state.generation)||
        history?.revisions.has(result.revision)||history?.generations.has(result.state.generation)||
        !capacity(key,!write&&writing?1:0))throw failure()
     const record=history||{revisions:new Set(),generations:new Set()}
     record.revisions.add(result.revision);record.generations.add(result.state.generation)
     seen.set(key,record);seenTotal++
   }
   if(prior?.revision!==result.revision)resolved.delete(key)
   latest.set(key,result)
 }
 async function load(viewer,guard){
   ensureOpen()
   if(!isVerified(viewer)||!guard()||writing)throw failure()
   const key=workKey(viewer),epoch=++count
   readEpoch.set(key,epoch)
   const eligible=deriveEligible(viewer,catalog)
   return account(false,async()=>{
     const result=await verify(await transport('template-draft-work-load',undefined,{id:viewer.entry.id,snapshotSha256:viewer.entry.snapshot_sha256}),viewer,eligible)
     if(!guard()||snapshot().frozen)return result
     if(readEpoch.get(key)!==epoch)throw failure()
     observe(key,result)
     const pending=unknown.get(key)
     if(pending&&epoch>pending.epoch&&result.revision!==pending.old.revision&&validGeneration(result.state.generation)&&result.state.generation!==pending.old.state.generation){
       unknown.delete(key);resolved.set(key,{revision:result.revision,status:sameJson(comparable(result.state),pending.expected)?'matched':'unmatched'})
     }
     verified.set(result,viewer)
     return result
   })
 }
 async function edit(viewer,work,operation,guard){
   ensureOpen()
   const key=workKey(viewer)
   if(!isVerified(viewer)||verified.get(work)!==viewer||latest.get(key)!==work||unknown.has(key)||unknown.size>=8||writing||snapshot().ordinaryWrites||!guard())throw failure()
   const expected=transition(work,operation)
   if(!expected)return work
   if(!capacity(key))throw failure()
   writing=true;readEpoch.set(key,++count);resolved.delete(key)
   try{return await account(true,async()=>{
     try{
       const value=await transport('template-draft-work-edit',undefined,{id:work.id,snapshotSha256:work.snapshotSha256,revision:work.revision,operation})
       const result=await verify(value,viewer,work.eligible,true)
       if(value.status!=='saved'||result.revision===work.revision||!validGeneration(result.state.generation)||result.state.generation===work.state.generation||!sameJson(comparable(result.state),expected))throw failure()
       observe(key,result,true);verified.set(result,viewer);return result
     }catch(error){unknown.set(key,{old:work,expected,epoch:count});throw error}
   })}finally{writing=false}
 }
 return {load,edit,status,isCurrent:(viewer,work)=>Boolean(isVerified(viewer)&&verified.get(work)===viewer&&latest.get(workKey(viewer))===work&&!unknown.has(workKey(viewer))),isWriting:()=>writing,unknownCount:()=>unknown.size}
}
