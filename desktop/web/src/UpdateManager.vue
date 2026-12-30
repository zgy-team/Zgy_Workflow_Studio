<script setup>
import {ref, computed, onMounted, onUnmounted} from 'vue'
import {ZButton, ZCard, ZSelect} from '@zgy-ui/vue'
import kit from '../kit-lock.json'
import {resourceManagerEnabled,isCompatibleResource,requestResource,resourceId} from './webResourceClient.js'

const props=defineProps({
  studioVersion:{type:String,required:true}, modeLabel:{type:String,required:true},
  localProject:Boolean, embeddedPreview:Boolean, canAuthor:Boolean,
})
const emit=defineEmits(['close'])
const current=kit.version
const builtTag='v'+current
const versions=ref([]), selected=ref(''), busy=ref(false), error=ref(''), checked=ref(false)
const options=computed(()=>versions.value.map(v=>({value:v.tag,label:v.tag+(v.tag===builtTag?' · 本页使用':'')})))
const release=computed(()=>versions.value.find(v=>v.tag===selected.value))
// Release publication order is not necessarily version order (old branches can
// publish later). Report the highest supported major found in this bounded list.
function compareTags(a,b){
  const av=a.slice(1).split('.').map(Number),bv=b.slice(1).split('.').map(Number)
  for(let i=0;i<3;i++){if(av[i]!==bv[i])return av[i]-bv[i]}
  return 0
}
const latestFound=computed(()=>versions.value[0]?.tag||'')
const releaseSummary=computed(()=>{
  if(busy.value)return '正在读取上游发布记录…'
  if(error.value)return checked.value?'本次检查未成功；下方保留上次读取的结果。':'尚无成功读取的发布记录。'
  if(!checked.value)return '尚未检查上游。'
  if(!latestFound.value)return '本次未找到同一主版本的正式发布记录。'
  return compareTags(latestFound.value,builtTag)>0
    ?`本次找到较新组件库 ${latestFound.value}；当前仍为 ${builtTag}。`
    :`本次未找到高于 ${builtTag} 的同主版本正式发布。`
})
const readVersion=name=>{
  const value=document.querySelector('meta[name="'+name+'"]')?.content||''
  return /^\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?$/.test(value)?value:''
}
const coreVersion=props.canAuthor?readVersion('studio-core-version'):''
const shellVersion=props.localProject?readVersion('studio-shell-version'):''
const resourceLabels=Object.freeze({
  verified_snapshot:'已加载本机验签资源',
  no_selection:'未选择本机资源',
  selection_unavailable:'资源无效，已使用项目界面',
  publisher_unconfigured:'未配置发行者信任根',
  publisher_invalid:'发行者配置无效，已使用项目界面',
  verification_unavailable:'签名校验不可用，已使用项目界面',
  project_requested:'本次使用项目界面',
  readiness_rollback:'资源启动未通过，已回退项目界面',
})
const readMeta=name=>document.querySelector('meta[name="'+name+'"]')?.content||''
const signedState=props.canAuthor?readMeta('studio-resource-status'):''
const resourceState=Object.hasOwn(resourceLabels,signedState)?resourceLabels[signedState]:''
const resourceIdentity=readMeta('studio-resource-version')
const selectedResource=signedState==='verified_snapshot'&&/^web-[1-9]\d{0,8}$/.test(resourceIdentity)?resourceIdentity:''
// Native project mode additionally requires the host-only broker capability.
const trustedNative=props.localProject&&readMeta('studio-native-resource-manager')==='enabled'
const trustedMode=props.canAuthor&&!props.embeddedPreview&&resourceManagerEnabled&&(!props.localProject||trustedNative)
const snapshot=ref(null), resourceError=ref(''), resourceBusy=ref(false), resourceSelected=ref(''),resourceFresh=ref(false),resourceSource=ref('online')
const localSource=computed(()=>resourceSource.value==='local')
const activeEntries=computed(()=>localSource.value?(snapshot.value?.localEntries||[]):(snapshot.value?.entries||[]))
const compatible=item=>isCompatibleResource(item,coreVersion,localSource.value)
const entryLabels=Object.freeze({identity_conflict:'同版本签名身份冲突 · 禁用',local_unverified:'本机资源未通过验证',verified_compatible_local:'本机完整资源已验证',verified_compatible_manifest:'清单验签通过 · 兼容',
  verified_incompatible_core:'Python 核心不兼容',verified_incompatible_api:'原生接口不兼容',unverified:'未通过清单验证'})
function entryLabel(item){
  if(['verified_compatible_local','verified_compatible_manifest'].includes(item?.state)&&!compatible(item))
    return '与当前核心不兼容或身份数据缺失'
  if(item?.prepared&&compatible(item))return '已准备 · 兼容'
  return entryLabels[item?.state]||'未知状态'
}
const resourceOptions=computed(()=>activeEntries.value.map(item=>({
  value:item.version,label:item.version+' · '+(item.kitVersion?'UI Kit '+item.kitVersion+' · ':'')+
    entryLabel(item)
})))
const chosen=computed(()=>activeEntries.value.find(item=>item.version===resourceSelected.value))
const verifiedPending=computed(()=>snapshot.value?.selectionState==='verified_pending'?snapshot.value.selection:null)
const matchesPending=computed(()=>chosen.value&&verifiedPending.value?.version===chosen.value.version&&
  verifiedPending.value?.manifestSha256===chosen.value.manifestSha256)
const canPrepare=computed(()=>!localSource.value&&resourceFresh.value&&!resourceBusy.value&&!resourceError.value&&compatible(chosen.value)&&!chosen.value.prepared)
const canSelect=computed(()=>!resourceBusy.value&&!resourceError.value&&compatible(chosen.value)&&chosen.value.prepared&&!matchesPending.value)
const running=computed(()=>snapshot.value?.state==='running'||resourceBusy.value)
let resourceRequest=null,request=null,freshnessTimer=null
function updateFreshness(){
  clearTimeout(freshnessTimer);freshnessTimer=null
  const remain=(snapshot.value?.validUntil||0)-performance.now()
  resourceFresh.value=remain>0
  if(remain>0)freshnessTimer=setTimeout(()=>{resourceFresh.value=false;freshnessTimer=null},remain)
}
function applySnapshot(value){
  snapshot.value=value;updateFreshness()
  if(!activeEntries.value.some(item=>item.version===resourceSelected.value))
    resourceSelected.value=activeEntries.value.find(item=>compatible(item))?.version||activeEntries.value[0]?.version||''
}
function delay(ms,signal){
  return new Promise((resolve,reject)=>{
    let timer
    const cancel=()=>{clearTimeout(timer);reject(Error('已停止等待'))}
    if(signal.aborted){cancel();return}
    timer=setTimeout(()=>{signal.removeEventListener('abort',cancel);resolve()},ms)
    signal.addEventListener('abort',cancel,{once:true})
  })
}
async function resourceAction(action,entry=null){
  if(!trustedMode||resourceBusy.value)return
  // A background tab may defer its timer; recheck freshness on actual click.
  if(action==='check'||action==='check-local'){resourceSource.value=action==='check-local'?'local':'online';resourceSelected.value=''}
  if(action==='prepare')updateFreshness()
  if((action==='prepare'&&!canPrepare.value)||(['select','select-local'].includes(action)&&!canSelect.value))return
  const controller=new AbortController()
  resourceRequest=controller;resourceBusy.value=true;resourceError.value=''
  try{
    let value=await requestResource(action,entry,controller.signal)
    applySnapshot(value)
    // Only poll during a real operation, never an idle panel. Closing the
    // panel stops the observer, not the server's already accepted work.
    const collided=value.collision&&value.state==='running'&&action!=='status'
    const deadline=Date.now()+120000
    while(value.state==='running'){
      if(Date.now()>=deadline)throw Error('后台操作尚未结束，请手动刷新状态')
      await delay(700,controller.signal)
      value=await requestResource('status',null,controller.signal)
      applySnapshot(value)
    }
    if(collided)resourceError.value='已有其他资源操作，本次请求未启动；请核对最新状态。'
  }catch(e){if(!controller.signal.aborted)resourceError.value=String(e.message||e)+'。当前界面和草稿不受影响。'}
  finally{if(resourceRequest===controller){resourceRequest=null;resourceBusy.value=false}}
}
onMounted(()=>{if(trustedMode)resourceAction('status')})
onUnmounted(()=>{request?.abort();resourceRequest?.abort();clearTimeout(freshnessTimer)})
async function check(){
  if(busy.value)return
  const controller=new AbortController()
  request=controller
  const timer=setTimeout(()=>controller.abort(),12000)
  busy.value=true;error.value=''
  try{
    const response=await fetch('https://api.github.com/repos/zgy-team/Zgy_UI_Kit/releases?per_page=30',{
      headers:{Accept:'application/vnd.github+json'},credentials:'omit',referrerPolicy:'no-referrer',
      redirect:'error',signal:controller.signal,
    })
    if(!response.ok)throw new Error('GitHub HTTP '+response.status)
    const all=await response.json()
    if(!Array.isArray(all))throw new Error('发布数据格式错误')
    const seen=new Set(), items=[]
    for(const value of all.slice(0,30)){
      if(!value||value.draft||value.prerelease||typeof value.tag_name!=='string'||!/^v1\.\d{1,8}\.\d{1,8}$/.test(value.tag_name)||seen.has(value.tag_name))continue
      seen.add(value.tag_name)
      items.push({tag:value.tag_name,name:String(value.name||value.tag_name).slice(0,200),
        notes:typeof value.body==='string'?value.body.slice(0,12000):'',
        date:typeof value.published_at==='string'&&/^\d{4}-\d{2}-\d{2}T/.test(value.published_at)?value.published_at.slice(0,10):''})
    }
    items.sort((a,b)=>compareTags(b.tag,a.tag))
    versions.value=items
    selected.value=items[0]?.tag||''
    checked.value=true
  }catch(e){error.value='未能读取组件库发布记录：'+(controller.signal.aborted?'请求超时或已取消':String(e.message||e))+'。当前界面不受影响。'}
  finally{clearTimeout(timer);request=null;busy.value=false}
}
</script>
<template>
  <section class="update-panel" aria-label="更新管理">
    <header class="panel-title"><div><small>工作台设置</small><h2>更新管理</h2></div><ZButton @click="emit('close')">关闭</ZButton></header>
    <ZCard title="正在使用">
      <dl class="runtime-versions">
        <div><dt>工作台界面</dt><dd data-testid="studio-web-version">{{studioVersion}}</dd></div>
        <div><dt>界面组件库</dt><dd data-testid="kit-version">{{current}}</dd></div>
        <div><dt>运行方式</dt><dd>{{modeLabel}}</dd></div>
        <div><dt>Python 核心</dt><dd>{{coreVersion||(canAuthor?'已连接 · 版本未上报':'未连接')}}</dd></div>
        <div v-if="selectedResource"><dt>独立界面资源</dt><dd data-testid="studio-resource-version">{{selectedResource}}</dd></div>
        <div v-if="localProject"><dt>原生启动器</dt><dd>{{shellVersion||'版本未上报'}}</dd></div>
      </dl>
    </ZCard>
    <ZCard title="工作台更新">
      <template v-if="trustedMode">
        <p data-testid="studio-update-status" role="status"><strong>可信工作台资源</strong> · 完整前端包</p>
        <p class="muted">仅下载与当前核心兼容、发布者签名通过的完整工作台资源。选择后下次{{trustedNative?'可信原生工作台':'可信浏览器'}}启动才使用；本页不热更新。</p>
        <div class="release-select">
          <ZButton :disabled="running" @click="resourceAction('check')">检查可安装资源</ZButton>
          <ZButton :disabled="running" @click="resourceAction('check-local')">检查本机已下载资源</ZButton>
          <ZButton :disabled="resourceBusy" @click="resourceAction('status')">刷新状态</ZButton>
        </div>
        <p v-if="snapshot?.message" :role="snapshot.state==='failed'?'alert':'status'" data-testid="resource-operation-status">{{snapshot.message}}</p>
        <p v-if="resourceError" role="alert" class="warning">{{resourceError}}</p>
        <p v-if="snapshot?.conflictTrackingFull" class="warning" role="alert">本次检查身份记录已达上限，请重开工作台再检查，资源未切换。</p>
        <p v-if="localSource" class="muted">本机资源独立复验，不需要联网。选择后仅记录下次启动版本。</p>
        <p v-if="localSource?snapshot?.localTruncated:snapshot?.truncated" class="muted">仅列出本次检查范围内的最新资源。</p>
        <div v-if="resourceOptions.length" class="release-select">
          <ZSelect v-model="resourceSelected" :options="resourceOptions" :disabled="running" aria-label="选择工作台资源版本"/>
        </div>
        <template v-if="chosen">
          <dl class="runtime-versions">
            <div><dt>资源版本</dt><dd>{{chosen.version}}</dd></div>
            <div><dt>对应 UI Kit</dt><dd>{{chosen.kitVersion||'未验证'}}</dd></div>
            <div><dt>要求核心</dt><dd>{{chosen.coreVersion||'未验证'}}</dd></div>
            <div><dt>兼容性</dt><dd>{{entryLabel(chosen)}}</dd></div>
          </dl>
          <p v-if="!localSource&&compatible(chosen)&&!chosen.prepared&&!resourceFresh" class="warning" data-testid="resource-index-expired">签名索引已过期，请重新检查可安装资源后再下载。</p>
          <p v-if="chosen.manifestSha256" class="muted">清单摘要：<code>{{chosen.manifestSha256}}</code></p>
          <div class="release-select">
            <ZButton v-if="!localSource" :disabled="!canPrepare||running" @click="resourceAction('prepare',chosen)">下载并验证</ZButton>
            <ZButton :disabled="!canSelect||running" @click="resourceAction(localSource?'select-local':'select',chosen)">选择下次启动</ZButton>
          </div>
        </template>
        <p v-else-if="snapshot&&!running" class="muted">尚无已列出的签名工作台资源。</p>
        <p v-if="verifiedPending" data-testid="resource-pending-selection" role="status">
          下次启动待选：{{verifiedPending.version}}<template v-if="verifiedPending.kitVersion"> · UI Kit {{verifiedPending.kitVersion}}</template>。<template v-if="!resourceId(verifiedPending.version)">这是历史格式的待选记录。</template>当前页面仍使用上方显示的实际版本。
        </p>
        <p v-else-if="snapshot?.selectionState==='incompatible_pending'" class="warning" role="alert">待选资源 {{snapshot.selection?.version}} 与当前 Python 核心不兼容，不能启用；请选择兼容的已准备资源。</p>
        <p v-else-if="snapshot?.selectionState==='unverified'" class="warning" role="alert">已有待选记录未通过验证，不能启用。</p>
        <p v-if="resourceState" data-testid="studio-resource-status" role="status">{{resourceState}}</p>
        <p v-if="trustedNative" class="muted">关闭并重新打开工作台后核对实际版本。若待选资源不通过启动验证，工作台继续使用项目界面。</p>
        <p v-else class="muted">需要时可用可信启动器的 <code>--project</code> 选项绕过待选记录，继续使用项目界面。</p>
      </template>
      <template v-else>
        <p data-testid="studio-update-status" role="status"><strong>暂无可安装的工作台更新包</strong></p>
        <p v-if="resourceState" data-testid="studio-resource-status" role="status">{{resourceState}}</p>
        <p class="muted">在线安装需要签名的完整前端包。下方列出的是 UI Kit 组件库，不是工作台安装包。</p>
        <p v-if="localProject">本机项目版：保存当前编辑，关闭工作台，更新项目代码，再运行 <code>launchers/windows/StartNativeStudio.cmd</code>。</p>
        <p v-else-if="embeddedPreview">内置离线预览不能单独更新。要使用新版，请获取完整项目，再运行 <code>launchers/windows/StartNativeStudio.cmd</code>，不要直接打开 EXE。</p>
        <p v-else>浏览器版：本次启动未配置可信资源管理。更新完整项目后，用原来的 Web 启动入口重新打开工作台。<template v-if="canAuthor">请先保存正在编辑的内容。</template></p>
      </template>
    </ZCard>
    <ZCard title="组件库发布记录">
      <p class="muted">查看上游最近 30 条发布记录中的同主版本正式版。它不是工作台更新包，选择版本不会改变本页 UI Kit。</p>
      <p role="status" data-testid="kit-release-summary">{{releaseSummary}}</p>
      <div class="release-select">
        <ZSelect v-if="options.length" v-model="selected" :options="options" aria-label="选择发布版本"/>
        <ZButton :disabled="busy" @click="check">{{busy?'检查中…':'检查在线版本'}}</ZButton>
      </div>
      <p v-if="error" role="alert" class="warning">{{error}}</p>
      <template v-if="release"><h3>{{release.name}}</h3><p class="muted">{{release.tag}}<template v-if="release.date"> · 发布于 {{release.date}}</template></p>
        <pre v-if="release.notes" class="notes">{{release.notes}}</pre></template>
      <p v-else-if="checked" class="muted">没有找到正式版发布记录。</p>
    </ZCard>
  </section>
</template>
<style scoped>
.runtime-versions{display:grid;grid-template-columns:repeat(auto-fit,minmax(10rem,1fr));gap:.8rem 1rem;margin:.4rem 0}
.runtime-versions div{min-width:0}.runtime-versions dt{font-size:.82rem;color:var(--zgy-muted,inherit)}
.runtime-versions dd{margin:.25rem 0 0;font-weight:600;overflow-wrap:anywhere}
.update-panel code{overflow-wrap:anywhere}.notes{white-space:pre-wrap;overflow-wrap:anywhere}
</style>
