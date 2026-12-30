import {createAuthoringAdmission} from './authoringAdmission.js'
const token = document.querySelector('meta[name="studio-session"]')?.content || ''
export const canAuthor = Boolean(token)
async function transport(action, workspace, extra = {}) {
  if (!canAuthor) throw new Error('本地工作流基座未连接')
  const response = await fetch('/api/authoring', {
    method:'POST', credentials:'same-origin', cache:'no-store',
    headers:{'Content-Type':'application/json','X-Studio-Session':token},
    body:JSON.stringify({...extra, api:1, action, workspace}),
    signal:AbortSignal.timeout(12000)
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

// Private module-scoped controller; no production close intent calls it yet.
export const authoringAdmission=createAuthoringAdmission(transport)
export const requestAuthoring=authoringAdmission.ordinary
export const requestGestureAuthoring=authoringAdmission.drainGesture
