import {createAuthoringAdmission} from './authoringAdmission.js'
import data from './snapshot.json' with {type:'json'}
const token = document.querySelector('meta[name="studio-session"]')?.content || ''
export const canAuthor = Boolean(token)
async function fetchAuthoring(action, workspace, extra, signal) {
  if (!canAuthor) throw new Error('本地工作流基座未连接')
  const response = await fetch('/api/authoring', {
    method:'POST', credentials:'same-origin', cache:'no-store',
    headers:{'Content-Type':'application/json','X-Studio-Session':token},
    body:JSON.stringify({...extra, api:1, action, workspace}),
    signal
  })
  const value = await response.json()
  if (!response.ok) {
    const e=new Error(value.message || '工作流请求失败：'+response.status)
    e.status=response.status
    throw e
  }
  if(value.api!==1)throw new Error('工作流协议版本不兼容')
  return value
}

function transport(action,workspace,extra={}){
  return fetchAuthoring(action,workspace,extra,AbortSignal.timeout(12000))
}
// Separate fixed-action read transport; compose the external abort with the
// existing 12s timeout without requiring AbortSignal.any in older WebViews.
async function insertChoicesTransport(workspace,extra,signal){
  const controller=new AbortController(),timeout=AbortSignal.timeout(12000)
  const externalAbort=()=>controller.abort(signal.reason)
  const timeoutAbort=()=>controller.abort(timeout.reason)
  if(signal.aborted)throw signal.reason
  signal.addEventListener('abort',externalAbort,{once:true})
  timeout.addEventListener('abort',timeoutAbort,{once:true})
  try{
    return await fetchAuthoring('insert-choices',workspace,extra,controller.signal)
  }finally{
    signal.removeEventListener('abort',externalAbort)
    timeout.removeEventListener('abort',timeoutAbort)
  }
}

// Private module-scoped controller; no production close intent calls it yet.
export const authoringAdmission=createAuthoringAdmission(transport,insertChoicesTransport,{catalog:new Map(data.modules.map(m=>[m.ref,m])),workspaces:new Map(data.templates.map(t=>[t.id,t.host]))})
export const requestAuthoring=authoringAdmission.ordinary
export const requestGestureAuthoring=authoringAdmission.drainGesture
