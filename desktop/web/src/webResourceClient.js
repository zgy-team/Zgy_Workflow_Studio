import {authoringAdmission} from './authoringClient.js'
// Dedicated same-origin resource-manager protocol. Upstream UI Kit release
// listings are not installable resources and never pass through this client.
const meta=name=>document.querySelector('meta[name="'+name+'"]')?.content||''
const token=meta('studio-session')
export const resourceManagerEnabled=Boolean(token&&meta('studio-resource-manager')==='enabled')
export const resourceId=value=>typeof value==='string'&&/^web-[1-9]\d{0,8}$/.test(value)
const version=value=>typeof value==='string'&&/^\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?$/.test(value)
const digest=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value)
const states=['verified_compatible_manifest','verified_incompatible_core','verified_incompatible_api','unverified','identity_conflict']
export function isCompatibleResource(entry,core,local=false){
  return Boolean(entry&&resourceId(entry.version)&&entry.state===(local?'verified_compatible_local':'verified_compatible_manifest')&&
    version(entry.coreVersion)&&entry.coreVersion===core&&version(entry.kitVersion)&&
    typeof entry.kitCommit==='string'&&/^[a-f0-9]{40}$/.test(entry.kitCommit)&&digest(entry.manifestSha256))
}
function validateSnapshot(value){
  if(value?.api!==1||!['idle','running','complete','failed'].includes(value.state)||
     ![null,'check','prepare','select','check-local','select-local'].includes(value.operation)||
     !Array.isArray(value.entries)||value.entries.length>30||
     !Number.isInteger(value.validForSeconds)||value.validForSeconds<0||value.validForSeconds>60||
     !['none','verified_pending','incompatible_pending','unverified'].includes(value.selectionState))throw Error('资源管理协议不兼容')
  const entries=value.entries.map(entry=>{
    if(!entry||!resourceId(entry.version)||!states.includes(entry.state)||typeof entry.prepared!=='boolean')
      throw Error('资源列表格式错误')
    return entry
  })
  if(new Set(entries.map(entry=>entry.version)).size!==entries.length)throw Error('资源列表存在重复版本')
  if(['verified_pending','incompatible_pending'].includes(value.selectionState)&&(!value.selection||(!resourceId(value.selection.version)&&!version(value.selection.version))||!digest(value.selection.manifestSha256)))
    throw Error('待选资源格式错误')
  if(!Array.isArray(value.localEntries)||value.localEntries.length>8||
     !['idle','checking','checked','unavailable'].includes(value.localState)||typeof value.localTruncated!=='boolean'||typeof value.conflictTrackingFull!=='boolean')throw Error('本机资源列表协议不兼容')
  if(new Set(value.localEntries.map(entry=>entry?.version)).size!==value.localEntries.length||value.localEntries.some(entry=>!entry||!resourceId(entry.version)||!['verified_compatible_local','verified_incompatible_core','local_unverified','identity_conflict'].includes(entry.state)||typeof entry.prepared!=='boolean'))throw Error('本机资源列表格式错误')
  return value
}
export async function requestResource(action,entry,signal){
  if(!resourceManagerEnabled)throw Error('本次启动未启用可信资源管理')
  if(!['status','check','prepare','select','check-local','select-local'].includes(action))throw Error('不支持的资源操作')
  const body={api:1,action}
  if(action==='prepare'||action==='select'||action==='select-local'){
    if(!resourceId(entry?.version)||!digest(entry?.manifestSha256))throw Error('资源标识无效')
    body.version=entry.version;body.manifestSha256=entry.manifestSha256
  }
  return authoringAdmission.resource(action,async()=>{
  const controller=new AbortController(), cancel=()=>controller.abort()
  if(signal?.aborted)cancel()
  else signal?.addEventListener('abort',cancel,{once:true})
  const timer=setTimeout(cancel,12000), started=performance.now()
  try{
    const response=await fetch('/api/web-resources',{method:'POST',credentials:'same-origin',cache:'no-store',
      headers:{'Content-Type':'application/json','X-Studio-Session':token},body:JSON.stringify(body),
      redirect:'error',signal:controller.signal})
    if(!response.ok&&response.status!==409)throw Error('本机资源管理 HTTP '+response.status)
    const value=validateSnapshot(await response.json())
    // Bound advisory freshness conservatively from the request start. The
    // server independently enforces its own clock at prepare time.
    return {...value,validUntil:started+value.validForSeconds*1000,collision:response.status===409}
  }finally{
    clearTimeout(timer);signal?.removeEventListener('abort',cancel)
  }
  })
}
