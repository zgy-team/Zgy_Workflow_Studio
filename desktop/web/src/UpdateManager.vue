<script setup>
import {ref, computed, onUnmounted} from 'vue'
import {ZButton, ZCard, ZSelect} from '@zgy-ui/vue'
import kit from '../kit-lock.json'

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
let request=null
onUnmounted(()=>request?.abort())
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
      <p data-testid="studio-update-status" role="status"><strong>暂无可安装的工作台更新包</strong></p>
      <p v-if="resourceState" data-testid="studio-resource-status" role="status">{{resourceState}}</p>
      <p class="muted">在线安装需要签名的完整前端包。下方列出的是 UI Kit 组件库，不是工作台安装包。</p>
      <p v-if="localProject">本机项目版：保存当前编辑，关闭工作台，更新项目代码，再运行 <code>launchers/windows/StartNativeStudio.cmd</code>。</p>
      <p v-else-if="embeddedPreview">内置离线预览不能单独更新。要使用新版，请获取完整项目，再运行 <code>launchers/windows/StartNativeStudio.cmd</code>，不要直接打开 EXE。</p>
      <p v-else>浏览器版：更新完整项目后，用原来的 Web 启动入口重新打开工作台。<template v-if="canAuthor">请先保存正在编辑的内容。</template></p>
    </ZCard>
    <ZCard title="组件库发布记录">
      <p class="muted">可查看上游更新了什么。选择版本只查看说明，不会更改当前界面。</p>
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
