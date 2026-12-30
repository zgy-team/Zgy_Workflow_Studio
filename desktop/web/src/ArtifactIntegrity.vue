<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import { ZButton } from '@zgy-ui/vue'

const props = defineProps({run:{type:Object,required:true},request:{type:Function,required:true}})
const kinds = {'builtin.blender.export.fbx@1.0.0':'FBX','builtin.blender.export.obj-snapshot@1.0.0':'OBJ'}
const choices = computed(() => (props.run.receipt?.nodes || []).flatMap((n,index) => {
  const label = Object.hasOwn(kinds,n.ref) && kinds[n.ref]
  return label && n.state==='succeeded' && n.outputs?.length===1 ? [{index,label,path:n.path.join(' › ')}] : []
}))
const selected=ref(null), data=ref(null), error=ref(''), checking=ref(false)
let seq=0
function reset(){++seq;selected.value=null;data.value=null;error.value='';checking.value=false}
watch(()=>props.run.runId,reset)
onUnmounted(reset)
async function verify(n) {
  if(checking.value)return
  const ticket=++seq,id=props.run.runId
  selected.value=n.index;data.value=null;error.value='';checking.value=true
  try {
    const value=await props.request('artifactVerify',{runId:id,nodeIndex:n.index})
    if(ticket!==seq || id!==props.run.runId)return
    if(value.runId!==id || value.nodeIndex!==n.index || value.kind!==n.label || value.verified!==true ||
      value.port!=='file' || value.artifactType!==(n.label==='FBX'?'FBX':'FileSet') ||
      !Number.isSafeInteger(value.bytes) || value.bytes<=0 || value.bytes>32*1024*1024 ||
      typeof value.sha256!=='string' || !/^[a-f0-9]{64}$/.test(value.sha256))
        throw Error('产物与所选运行节点不一致')
    data.value=value
  } catch(e) { if(ticket===seq && id===props.run.runId) error.value=e.message }
  finally{if(ticket===seq)checking.value=false}
}
</script>

<template>
  <section v-if="choices.length" aria-label="产物完整性">
    <small>仅核对本次导出文件的身份及内容摘要（每文件不超过 32 MiB），不重新导出或判断模型质量。</small>
    <div v-for="n in choices" :key="n.index" class="artifact-row">
      <ZButton data-testid="artifact-verify" :title="n.path" :disabled="checking" @click="verify(n)">校验 {{n.label}} 产物 · {{n.path}}</ZButton>
      <template v-if="selected===n.index">
        <small v-if="error" role="alert">{{error}}</small>
        <small v-else-if="checking" role="status">正在校验既有产物…</small>
        <div v-else-if="data" data-testid="artifact-integrity">
          <strong>本次完整性已核对</strong> · {{data.bytes.toLocaleString()}} 字节
          <details><summary>SHA-256</summary><code>{{data.sha256}}</code></details>
        </div>
      </template>
    </div>
  </section>
</template>
<style scoped>
.artifact-row{display:grid;gap:.25rem;margin:.3rem 0;justify-items:start}
code{overflow-wrap:anywhere;word-break:break-all}
</style>
