<script setup>
import {ref, computed} from 'vue'
import {ZButton, ZCard, ZSelect, ZBadge} from '@zgy-ui/vue'
const emit = defineEmits(['close'])
import kit from '../kit-lock.json'
const current = kit.version
const versions = ref([{tag_name:'v'+current, name:'当前 Web 构建基线', assets:[]}])
const selected = ref('v'+current), busy=ref(false), error=ref('')
const options = computed(()=>versions.value.map(v=>({value:v.tag_name,label:v.tag_name+(v.tag_name==='v'+current?' · 当前':'')})))
const release = computed(()=>versions.value.find(v=>v.tag_name===selected.value))
async function check(){
  busy.value=true;error.value=''
  try{
    const response=await fetch('https://api.github.com/repos/zgy-team/Zgy_UI_Kit/releases?per_page=30', {headers:{Accept:'application/vnd.github+json'},credentials:'omit',signal:AbortSignal.timeout(12000)})
    if(!response.ok)throw new Error('GitHub HTTP '+response.status)
    const all=await response.json()
    if(!Array.isArray(all))throw new Error('发布数据格式错误')
    const stable=all.filter(x=>!x.draft&&!x.prerelease&&/^v1\.\d+\.\d+$/.test(x.tag_name))
    versions.value=stable.some(x=>x.tag_name==='v'+current)?stable:[...stable,{tag_name:'v'+current,name:'当前构建基线',assets:[]}]
    selected.value=stable[0]?.tag_name||'v'+current
  }catch(e){error.value=String(e.message||e)}finally{busy.value=false}
}
</script>
<template>
  <section class="update-panel">
    <header class="panel-title"><div><small>版本与资源</small><h2>更新管理</h2></div><ZButton @click="emit('close')">关闭</ZButton></header>
    <ZCard title="Web UI Kit"><div class="version-row"><span>当前构建</span><strong>{{ current }}</strong><ZBadge>已加载</ZBadge></div></ZCard>
    <ZCard title="选择发布版本">
      <div class="release-select"><ZSelect v-model="selected" :options="options" aria-label="选择发布版本"/><ZButton :disabled="busy" @click="check">{{busy?'检查中…':'检查在线版本'}}</ZButton></div>
      <p v-if="error" role="alert" class="warning">{{error}}</p>
      <h3>{{release?.name}}</h3>
      <p class="muted">发布资产 {{release?.assets?.length||0}} 个 · {{selected}}</p>
      <p class="muted">当前 Web 预览按固定 UI Kit 版本构建。正式 Web 更新包与校验清单尚未发布，暂不提供热切换或降级安装，以免破坏运行中的工作流。</p>
      <pre v-if="release?.body" class="notes">{{release.body}}</pre>
      <ZButton disabled>下载并切换（待 Web 发布包）</ZButton>
    </ZCard>
    <ZCard title="生效方式"><p>Web 资源更新：校验、切换后重新加载界面。原生安装包和 Python 核心更新：需要重启。旧 Qt 更新通道保持独立。</p></ZCard>
  </section>
</template>
