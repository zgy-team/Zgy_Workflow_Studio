// Read-only projection of persisted intents. Never append, dispatch, confirm,
// replay or close another journal session from the recovery panel.
import {canAuthor,requestAuthoring} from './authoringClient.js'

export const durableGestureRecoveryEnabled=Boolean(canAuthor&&
  document.querySelector('meta[name="studio-durable-gestures"]')?.content==='enabled')
const sessionId=value=>typeof value==='string'&&/^[0-9a-f]{32}$/.test(value)
const revision=value=>typeof value==='string'&&/^[0-9a-f]{64}$/.test(value)
function checkWorkspace(value,workspace){
  if(value?.api!==1||value.workspace!==workspace)throw Error('恢复记录身份不匹配')
}
export async function listRecoverySessions(workspace){
  if(!durableGestureRecoveryEnabled)throw Error('本次启动未启用持久手势试验')
  const value=await requestAuthoring('journal-list',workspace)
  checkWorkspace(value,workspace)
  if(!Array.isArray(value.sessions)||value.sessions.length>128)throw Error('恢复会话列表无效')
  const seen=new Set()
  for(const row of value.sessions){
    if(!sessionId(row?.sessionId)||seen.has(row.sessionId)||!['pending','empty','invalid'].includes(row.status)||
       (row.status!=='invalid'&&(!Number.isInteger(row.count)||row.count<0||row.count>128||
          ((row.status==='pending')!==(row.count>0)))))throw Error('恢复会话列表格式错误')
    seen.add(row.sessionId)
  }
  return value.sessions
}
export async function loadRecoverySession(workspace,session){
  if(!durableGestureRecoveryEnabled||!sessionId(session))throw Error('恢复会话身份无效')
  const value=await requestAuthoring('journal-load',workspace,{sessionId:session})
  checkWorkspace(value,workspace)
  if(value.sessionId!==session||(!revision(value.journalRevision)&&value.journalRevision!==null)||
     !Array.isArray(value.entries)||value.entries.length>128||!Number.isSafeInteger(value.nextSequence)||
     value.nextSequence<1||typeof value.halted!=='boolean')throw Error('恢复记录格式无效')
  if(value.journalRevision===null)throw Error('会话记录已不存在，请刷新列表')
  return value
}
