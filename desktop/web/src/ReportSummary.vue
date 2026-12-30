<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { ZButton } from '@zgy-ui/vue'

const props = defineProps({ run: {type:Object,required:true}, request:{type:Function,required:true} })
const kinds = {'scene@1.1.0':'场景检查','timing@1.0.0':'动画范围','transform@1.0.0':'对象变换','mesh-budget@1.0.0':'基础网格规模','mesh-topology@1.0.0':'基础网格拓扑','mesh-material@1.0.0':'基础网格材质分配','skin-coverage@1.0.0':'基础蒙皮权重覆盖','armature-action@1.0.0':'骨骼 Action 关键帧覆盖'}
const choices = computed(() => (props.run.receipt?.nodes || []).flatMap((node,index) => {
  const match = /^builtin\.(maya|blender)\.inspect\.(.+)$/.exec(node.ref)
  const label = match && (!['mesh-budget@1.0.0','mesh-topology@1.0.0','mesh-material@1.0.0','skin-coverage@1.0.0','armature-action@1.0.0'].includes(match[2])||match[1]==='blender') && Object.hasOwn(kinds,match[2]) && kinds[match[2]]
  return label && node.state==='succeeded' ? [{index,label,path:node.path.join(' › ')}] : []
}))
const data=ref(null), error=ref(''), selected=ref(null)
let seq=0
async function show(index) {
  const turn=++seq, id=props.run.runId
  selected.value=index; data.value=null; error.value=''
  try {
    const value=await props.request('reportPreview',{runId:id,nodeIndex:index})
    if (turn!==seq) return
    if (value.runId!==id || value.nodeIndex!==index) throw Error('报告与所选节点不一致')
    data.value=value
  } catch(e) { if(turn===seq) error.value=e.message }
}
onUnmounted(()=>{++seq})
</script>

<template>
  <section v-if="choices.length" aria-label="报告概要">
    <div v-for="n in choices" :key="n.index">
      <ZButton data-testid="report-preview" :title="n.path" @click="show(n.index)">查看{{ n.label }}概要 · {{ n.path }}</ZButton>
      <template v-if="selected===n.index">
        <small v-if="error" role="alert">{{ error }}</small>
        <small v-else-if="!data" role="status">正在核对报告…</small>
        <dl v-else data-testid="report-summary"><template v-for="row in data.rows" :key="row.label"><dt>{{ row.label }}</dt><dd>{{ row.value }}</dd></template></dl>
      </template>
    </div>
  </section>
</template>
<style scoped>
dl{display:grid;grid-template-columns:max-content auto;gap:.2rem .7rem;margin:.35rem 0}dd{margin:0;font-variant-numeric:tabular-nums}
</style>
