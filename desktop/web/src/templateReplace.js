// Narrow explicit same-origin top-level instance replacement. Cold captured
// authority; a preview never invents a graph/manifest candidate.
import {expectedPromotion} from './templatePromotion.js'
import {parseExactTemplateJson} from './templateDraft.js'
import {sameJson} from './edgeSelection.js'
import {validAuthoringReadback} from './authoringReadback.js'
const MAX_PENDING=8
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const exact=(v,names)=>object(v)&&Object.keys(v).length===names.length&&names.every(n=>Object.hasOwn(v,n))
const sha=v=>typeof v==='string'&&v.length===64&&/^[a-f0-9]{64}$/.test(v)
const stored=v=>typeof v==='string'&&v.length===71&&v.startsWith('stored:')&&sha(v.slice(7))
const copy=v=>JSON.parse(JSON.stringify(v))
const freeze=v=>{if(v&&typeof v==='object'){for(const x of Object.values(v))freeze(x);Object.freeze(v)}return v}
const error=()=>Error('同源实例替换结果未确认')
const ref=m=>m.module_id+'@'+m.version
const standard=['api','host','revision','graph','layout','canUndo','canRedo','modules','embedded','moduleLibraryConfigured']
const receiptFields=[...standard,'workspace','baseRevision','replacement','transitionSha256']
const proofFields=[...receiptFields,'undo','workspaceSha256']
const projectPorts=rows=>rows.map(({name,artifact,required})=>({name,artifact,required}))
const dccLabel={maya:'Maya',blender:'Blender',common:'通用',multi:'多宿主'}
const safe=(v,depth=0)=>depth<=128&&(v===null||typeof v==='string'||typeof v==='boolean'||
 typeof v==='number'&&Number.isFinite(v)&&(!Number.isInteger(v)||Number.isSafeInteger(v))||
 Array.isArray(v)&&v.every(x=>safe(x,depth+1))||object(v)&&Object.values(v).every(x=>safe(x,depth+1)))
function unicodeCompare(a,b){
 const aa=[...a],bb=[...b]
 for(let i=0;i<Math.min(aa.length,bb.length);i++){const d=aa[i].codePointAt(0)-bb[i].codePointAt(0);if(d)return d}
 return aa.length-bb.length
}
const sortEmbedded=(a,b)=>unicodeCompare(a.label,b.label)||unicodeCompare(a.ref,b.ref)
function moduleSpec(m){return {ref:ref(m),label:m.name,description:m.description,category:'组合',inputs:projectPorts(m.inputs),outputs:projectPorts(m.outputs),parameters:m.parameters,composite:true}}
function embeddedSpec(m,dcc){return {ref:ref(m),sha256:m.sha256,label:m.name,category:'组合',dcc:dccLabel[dcc],inputs:projectPorts(m.inputs),outputs:projectPorts(m.outputs),canSave:m.visibility==='private'}}
export function captureReplacementBasis(viewer,basis){
 const o=viewer?.entry?.origin,s=basis?.state
 if(!o||o.path.length!==1||!basis||!validAuthoringReadback(s,o.host)||!safe(s)||!stored(s.revision)||
    basis.workspace!==o.workspace||!s.moduleLibraryConfigured||basis.selected!==o.path[0]||!sameJson(basis.ids,o.path)||
    !sameJson(s.graph,basis.checkpoint?.graph)||!sameJson(s.layout,basis.checkpoint?.layout))return null
 const nodes=s.graph.nodes.filter(n=>n.id===o.path[0]),source=s.graph.composites.filter(m=>ref(m)===o.ref)
 if(nodes.length!==1||nodes[0].ref!==o.ref||source.length!==1||source[0].schema!==2||source[0].visibility!=='private'||
    source[0].sha256!==o.sha256||!sameJson(source[0],viewer.envelope.definition))return null
 return freeze(copy({workspace:basis.workspace,state:s,selected:basis.selected,ids:basis.ids}))
}
export async function expectedReplacement(viewer,work,witness,basis,catalog){
 const captured=captureReplacementBasis(viewer,basis)
 if(!captured||!witness||witness.revision!==work?.revision)throw error()
 const promoted=await expectedPromotion(viewer,work,catalog)
 if(witness.id!==promoted.id||witness.snapshotSha256!==promoted.snapshotSha256||witness.proposal!==promoted.proposal||
    witness.ref!==promoted.ref||witness.sha256!==promoted.sha256||witness.revision!==promoted.revision)throw error()
 const before=captured.state,o=viewer.entry.origin,graph=copy(before.graph),original=graph.composites.find(m=>ref(m)===o.ref)
 const installed=promoted.closure.find(m=>m.ref===promoted.ref)
 if(!installed||!dccLabel[installed.dcc]||installed.dcc!==o.host||installed.sha256!==promoted.sha256)throw error()
 const target=parseExactTemplateJson(installed.canonical),targetSpec=moduleSpec(target),targetEmbedded=embeddedSpec(target,installed.dcc)
 if(target.schema!==2||target.visibility!=='private'||!sameJson(target.parameters,original.parameters)||!sameJson(target.inputs,original.inputs)||
    !sameJson(target.outputs,original.outputs)||!sameJson(target.bindings,original.bindings))throw error()
 const existing=new Map(graph.composites.map(m=>[ref(m),m]))
 for(const m of promoted.closure){
   const raw=parseExactTemplateJson(m.canonical),old=existing.get(m.ref)
   if(old){if(!sameJson(old,raw))throw error()}
   else{
     // The exact original root already requires its entire pinned closure;
     // only the independently derived root can legitimately be missing.
     if(m.ref!==promoted.ref||graph.composites.length>=64)throw error()
     graph.composites.push(raw);existing.set(m.ref,raw)
   }
 }
 graph.nodes.find(n=>n.id===captured.selected).ref=promoted.ref
 const specifications=new Map(before.modules.map(m=>[m.ref,m]))
 if(!sameJson(specifications.get(o.ref),moduleSpec(original)))throw error()
 if(specifications.has(promoted.ref)&&!sameJson(specifications.get(promoted.ref),targetSpec))throw error()
 specifications.set(promoted.ref,targetSpec)
 const modules=[...new Set(graph.nodes.map(n=>n.ref))].map(r=>specifications.get(r))
 if(modules.some(m=>!m))throw error()
 const embedded=copy(before.embedded),already=embedded.find(m=>m.ref===promoted.ref)
 if(already){if(!sameJson(already,targetEmbedded))throw error()}
 else embedded.push(targetEmbedded)
 embedded.sort(sortEmbedded)
 const after={...copy(before),graph,modules,embedded,canUndo:true,canRedo:false}
 if(!validAuthoringReadback(after,o.host)||!safe(after))throw error()
 const request={revision:before.revision,id:promoted.id,snapshotSha256:promoted.snapshotSha256,workRevision:promoted.revision,
   overrides:promoted.overrides,nodeId:captured.selected,ref:promoted.ref,sha256:promoted.sha256}
 const replacement={id:request.id,snapshotSha256:request.snapshotSha256,workRevision:request.workRevision,nodeId:request.nodeId,
   sourceRef:o.ref,sourceSha256:o.sha256,ref:request.ref,sha256:request.sha256,overrides:request.overrides}
 return freeze({workspace:captured.workspace,before,after,request,replacement})
}
const plain=value=>Object.fromEntries(standard.map(k=>[k,value[k]]))
function sameState(state,basis,rev){
 return validAuthoringReadback(state,basis.host)&&state.revision===rev&&sameJson(state,{...basis,revision:rev})
}
function receipt(value,expected,mode){
 const write=mode!=='preview',proof=mode==='proof'
 if(!exact(value,proof?proofFields:receiptFields)||value.workspace!==expected.workspace||value.baseRevision!==expected.before.revision||
    !sameJson(value.replacement,expected.replacement)||!sha(value.transitionSha256)||
    write&&value.transitionSha256!==expected.transitionSha256||
    (write?(!stored(value.revision)||value.revision===expected.before.revision):value.revision!==expected.before.revision)||
    !sameState(plain(value),expected.after,value.revision))throw error()
 if(proof&&(!sha(value.workspaceSha256)||value.revision!=='stored:'+value.workspaceSha256||
    !exact(value.undo,['graph','layout'])||!sameJson(value.undo.graph,expected.before.graph)||!sameJson(value.undo.layout,expected.before.layout)))throw error()
 return freeze({state:copy(plain(value)),transitionSha256:value.transitionSha256})
}
export function createTemplateReplacementController({transport,ensureOpen,account,snapshot,catalog,isVerified,isWorkCurrent,witness}){
 const pending=new Map()
 let preparing=false,writing=false,reading=false,writeWorkspace=null
 const blocked=workspace=>pending.has(workspace)
 function intent(workspace){const r=pending.get(workspace);return r?{workspace,host:r.expected.before.host,id:r.expected.request.id,nodeId:r.expected.request.nodeId,
   snapshotSha256:r.expected.request.snapshotSha256,ref:r.expected.request.ref,sha256:r.expected.request.sha256,kind:'template-replace'}:null}
 const prior=workspace=>pending.get(workspace)?.expected.before||null
 function available(viewer,work,basis){
   const proof=witness(viewer,work)
   return Boolean(isVerified(viewer)&&isWorkCurrent(viewer,work)&&proof&&proof.revision===work.revision&&
     !blocked(basis?.workspace)&&pending.size<MAX_PENDING&&!preparing&&!writing&&!reading)
 }
 async function replace(viewer,work,basis,guard){
   ensureOpen()
   const proof=witness(viewer,work)
   if(!guard()||!available(viewer,work,basis)||snapshot().ordinaryWrites)throw error()
   preparing=true
   let expected
   try{
     expected=await expectedReplacement(viewer,work,proof,basis,catalog)
     ensureOpen()
     if(!guard()||witness(viewer,work)!==proof||snapshot().ordinaryWrites)throw error()
     const preview=await account(false,async()=>receipt(await transport('template-draft-work-replace-preview',expected.workspace,expected.request),expected,'preview'))
     ensureOpen()
     if(!guard()||witness(viewer,work)!==proof||snapshot().ordinaryWrites||blocked(expected.workspace)||!sameJson(preview.state,expected.after))throw error()
     // The full server candidate's history/receipts/executables commitment is
     // domain-separated and omits only the new unpredictable generation.
     // Freeze it at preview and require it on both later requests/receipts.
     expected=freeze({...expected,transitionSha256:preview.transitionSha256,
       request:{...expected.request,transitionSha256:preview.transitionSha256}})
   }finally{preparing=false}
   writing=true;writeWorkspace=expected.workspace
   try{
     const ack=await account(true,async()=>receipt(await transport('template-draft-work-replace-instance',expected.workspace,expected.request),expected,'commit'))
     // A syntactically perfect ACK is not committed evidence. The second,
     // independent read-only route must prove actual bytes, the frozen
     // whole-history digest, and the exact latest undo against the prior.
     // An admitted write's proof may settle detached, never while frozen.
     pending.set(expected.workspace,Object.freeze({expected,revision:null,state:null}))
     ensureOpen()
     const observed=await account(false,async()=>receipt(await transport('template-draft-work-replace-proof',expected.workspace,expected.request),expected,'proof'))
     if(observed.state.revision!==ack.state.revision)throw error()
     const record=Object.freeze({expected,revision:observed.state.revision,state:observed.state})
     pending.set(expected.workspace,record);return record
   }catch(e){
     // An unproved ACK revision is NOT authoritative and must not pin
     // future explicitly requested proof to a possibly forged revision.
     pending.set(expected.workspace,Object.freeze({expected,revision:null,state:null}));throw e
   }finally{writing=false;writeWorkspace=null}
 }
 function adopt(record,guard,apply){
   const id=record?.expected?.workspace
   if(!id||pending.get(id)!==record||!record.state||snapshot().frozen||!guard())return false
   apply(copy(record.state));pending.delete(id);return true
 }
 async function readback(workspace,guard,apply){
   ensureOpen()
   const r=pending.get(workspace)
   if(!r||!guard()||writing||preparing||reading||snapshot().ordinaryWrites)throw error()
   reading=true
   try{return await account(false,async()=>{
     const expected=r.expected,observed=receipt(await transport('template-draft-work-replace-proof',workspace,expected.request),expected,'proof')
     if(!guard()||snapshot().frozen||pending.get(workspace)!==r)return 'retired'
     if(r.revision&&observed.state.revision!==r.revision)return 'mismatch'
     apply(copy(observed.state));pending.delete(workspace);return 'matched'
   })}finally{reading=false}
 }
 return {replace,available,adopt,readback,blocked,intent,prior,inFlight:workspace=>writeWorkspace===workspace,isWriting:()=>writing,unknownCount:()=>pending.size}
}
