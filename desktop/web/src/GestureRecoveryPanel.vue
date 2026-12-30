<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {ZButton} from '@zgy-ui/vue'
import {durableGestureRecoveryEnabled,listRecoverySessions,loadRecoverySession} from './gestureRecoveryClient.js'
const props=defineProps({workspace:{type:String,required:true},currentSessionId:String})
const sessions=ref([]),detail=ref(null),error=ref(''),busy=ref(false),checked=ref(false)
let generation=0
const statusText={pending:'待确认',invalid:'记录无效 · 原文件保留',empty:'空会话'}
function reset(){generation++;busy.value=false;checked.value=false;sessions.value=[];detail.value=null;error.value=''}
async function refresh(){
 if(!durableGestureRecoveryEnabled||!props.workspace||busy.value)return
 const workspace=props.workspace,ticket=++generation
 busy.value=true;error.value='';detail.value=null
 try{
   const rows=await listRecoverySessions(workspace)
   if(ticket!==generation||props.workspace!==workspace)return
   sessions.value=rows;checked.value=true
 }catch(e){if(ticket===generation){error.value=String(e.message||e)+'；未修改任何已有记录。';checked.value=false;sessions.value=[]}}
 finally{if(ticket===generation)busy.value=false}
}
async function inspect(row){
 if(!durableGestureRecoveryEnabled||busy.value||!sessions.value.includes(row)||row.status==='invalid')return
 const workspace=props.workspace,ticket=++generation
 busy.value=true;detail.value=null;error.value=''
 try{
   const value=await loadRecoverySession(workspace,row.sessionId)
   if(ticket===generation&&props.workspace===workspace)detail.value=value
 }catch(e){if(ticket===generation)error.value=String(e.message||e)+'；未修改原记录，请刷新列表核对。'}
 finally{if(ticket===generation)busy.value=false}
}
function exportDetail(){
 const data=detail.value
 if(!data||data.workspace!==props.workspace||busy.value)return
 const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'}))
 const link=document.createElement('a')
 link.href=url;link.download='gesture-recovery-'+data.sessionId+'.json';link.click()
 setTimeout(()=>URL.revokeObjectURL(url),1000)
}
watch(()=>props.workspace,()=>{reset();refresh()},{immediate:true})
onBeforeUnmount(reset)
</script>
<template>
 <section v-if="durableGestureRecoveryEnabled" class="gesture-recovery" data-testid="gesture-recovery-panel" aria-label="持久手势恢复记录">
  <header><div><small>实验功能 · 当前工作区</small><h3>手势恢复记录</h3></div>
    <ZButton size="sm" :disabled="busy" @click="refresh" data-testid="gesture-recovery-refresh">刷新恢复记录</ZButton>
  </header>
  <p class="muted">仅查看和导出已保存的手势意图。不会自动重放、删除或清理其他会话；列表为最近一次读取的状态。</p>
  <p v-if="error" class="warning" role="alert">{{error}}</p>
  <p v-else-if="busy" role="status">正在读取恢复记录…</p>
  <p v-else-if="checked&&!sessions.length" role="status">当前工作区没有恢复记录。</p>
  <ul v-if="sessions.length" class="recovery-list">
   <li v-for="row in sessions" :key="row.sessionId" data-testid="gesture-recovery-session" :data-session-id="row.sessionId">
    <div><strong>{{statusText[row.status]}}</strong>
      <small v-if="row.status!=='invalid'"> · {{row.count}} 项</small>
      <small v-if="row.sessionId===currentSessionId"> · 本窗口</small>
      <code>{{row.sessionId}}</code>
    </div>
    <ZButton v-if="row.status!=='invalid'" size="sm" :disabled="busy" data-testid="gesture-recovery-inspect" @click="inspect(row)">查看记录</ZButton>
   </li>
  </ul>
  <template v-if="detail">
   <p class="muted">以下为服务器校验后可读取的记录及原始手势意图（JSON 投影，不是原文件副本）。{{detail.halted?'该日志已停止；':''}}未知结果仍须人工核对。</p>
   <div class="recovery-details-controls"><ZButton size="sm" :disabled="busy" data-testid="gesture-recovery-export" @click="exportDetail">导出记录</ZButton>
    <ZButton size="sm" @click="detail=null">收起记录</ZButton></div>
   <pre data-testid="gesture-recovery-details" class="recovery-details">{{JSON.stringify(detail,null,2)}}</pre>
  </template>
  <p v-if="sessions.some(row=>row.status==='invalid')" class="muted">无效记录不可读取或导出；原文件保留，需人工检查。空会话也不会在此处删除，因为它可能属于仍在运行的窗口。</p>
 </section>
</template>
<style scoped>
.gesture-recovery{margin:14px 0;padding:12px 10px;border:1px solid var(--zgy-soft-border);border-radius:10px;min-width:0}
.gesture-recovery header{display:flex;flex-wrap:wrap;align-items:center;gap:6px;justify-content:space-between}
.gesture-recovery header h3{font-size:14px;margin:3px 0 0}
.gesture-recovery header small{color:var(--zgy-muted)}
.recovery-list{list-style:none;margin:8px 0;padding:0;max-height:240px;overflow:auto}
.recovery-list li{display:flex;align-items:flex-start;justify-content:space-between;flex-wrap:wrap;gap:6px;padding:8px 0;border-bottom:1px solid var(--zgy-soft-border)}
.recovery-list code{display:block;font-size:11px;overflow-wrap:anywhere}
.recovery-details-controls{display:flex;flex-wrap:wrap;gap:5px}
.recovery-details{max-height:240px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;font-size:11px}
</style>
