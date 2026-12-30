<script setup>
import {ZButton} from '@zgy-ui/vue'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

const props = defineProps({
  workspace: { type: String, default: '' },
  revision: { type: String, default: '' },
  disabled: { type: Boolean, default: false }
})
const token = document.querySelector('meta[name="studio-session"]')?.content || ''
const enabled = !!token && document.querySelector('meta[name="studio-execution"]')?.content === 'enabled'
const plan = ref(null), run = ref(null), error = ref(''), pending = ref(false), uncertain = ref(false)
const problemNodes = computed(() => (run.value?.receipt?.nodes || []).filter(n => ['failed','unknown'].includes(n.state)))
const nodeLabels = {pending:'待运行',starting:'启动中',running:'运行中',succeeded:'已验证',failed:'失败',unknown:'待核实',cancelled:'已取消',validated:'已检查',skipped:'未执行'}
const active = computed(() => ['running','cancelling'].includes(run.value?.status))
const labels = {idle:'尚未运行',running:'正在后台运行',cancelling:'正在取消',succeeded:'已验证成功',failed:'运行失败',cancelled:'已取消',unknown:'结果待核实'}
let timer, disposed = false, sequence = 0

async function request(action, fields = {}) {
  const response = await fetch('/api/execution', {
    method:'POST', cache:'no-store', credentials:'same-origin',
    headers:{'Content-Type':'application/json','X-Studio-Session':token},
    body:JSON.stringify({api:1, action, ...fields}), signal:AbortSignal.timeout(12000)
  })
  const value = await response.json()
  if (!response.ok || value.api !== 1 || !value.ok) {
    const err = Error(value.message || '未收到有效的运行回执')
    err.rejected = response.status >= 400 && response.status < 500
    throw err
  }
  return value
}
function later() {
  clearTimeout(timer)
  if (!disposed && (active.value || uncertain.value)) timer = setTimeout(reconcile, 1000)
}
async function reconcile() {
  if (!enabled || disposed || pending.value) return
  const id = ++sequence
  try {
    const value = await request('status')
    if (disposed || id !== sequence) return
    run.value = value
    uncertain.value = false
    error.value = ''
  } catch {
    if (disposed || id !== sequence) return
    error.value = '无法读取运行状态。请检查连接；不要重复启动。'
    uncertain.value = true
  } finally { if (id === sequence) later() }
}
async function perform(action) {
  if (!enabled || pending.value || (action !== 'cancel' && (!props.workspace || !props.revision || props.disabled))) return
  const id = ++sequence, ws = props.workspace, rev = props.revision
  clearTimeout(timer)
  const approval = plan.value
  pending.value = true; error.value = ''; plan.value = null
  try {
    const fields = action === 'cancel' ? {runId:run.value.runId} :
      {workspace:ws, revision:rev, ...(action === 'start' ? {ticket:approval?.ticket} : {})}
    const result = await request(action, fields)
    if (disposed || id !== sequence) return
    if (action === 'prepare') {
      if (props.workspace === ws && props.revision === rev && !props.disabled) plan.value = result
    } else {
      run.value = result
      uncertain.value = false
    }
  } catch (e) {
    if (disposed || id !== sequence) return
    error.value = e.message
    // Never replay a mutation if acknowledgement was lost.
    if (action !== 'prepare' && !e.rejected) uncertain.value = true
  } finally {
    pending.value = false
    if (id === sequence) later()
  }
}
watch(() => [props.workspace, props.revision, props.disabled], () => { plan.value = null })
onMounted(() => { if (enabled) reconcile() })
onUnmounted(() => { disposed = true; ++sequence; clearTimeout(timer) })
</script>

<template>
  <section v-if="enabled" class="local-run" aria-label="后台运行">
    <header><strong>后台运行</strong><small>独立进程 · FBX 导出</small></header>
    <p v-if="!active && !plan">仅执行已保存的工作流，不修改打开的场景或覆盖已有文件。</p>
    <ZButton data-testid="run-prepare" :disabled="disabled || pending || active || uncertain || run?.blocked || !revision" @click="perform('prepare')">预检后台运行</ZButton>
    <div v-if="plan" class="confirm">
      <strong>{{ plan.host }} · {{ plan.taskCount }} 个导出任务</strong>
      <div v-for="p in plan.outputs" :key="p">{{ p }}</div>
      <ZButton data-testid="run-start" :disabled="pending || disabled" @click="perform('start')">确认开始导出</ZButton>
      <ZButton @click="plan=null">放弃</ZButton>
    </div>
    <div data-testid="run-status" :data-state="run?.status || 'idle'" role="status">
      {{ labels[run?.status] || '尚未运行' }}<template v-if="run?.runId">
        · {{ run.progress.done }}/{{ run.progress.total }} 项已验证
        <small v-if="run.workspace !== workspace">工作流：{{ run.workspace }}</small>
      </template>
    </div>
    <small v-if="run?.blocked" role="alert">上次后台执行尚待核实。请人工检查宿主进程、导出文件与运行记录；不会自动重试或解除保护。</small>
    <template v-if="run?.runId">
      <small v-if="run.message && !run.receipt?.verified">{{ run.message }}</small>
      <div v-for="n in problemNodes" :key="n.path.join('/')" role="alert">{{ n.path.join(' › ') }}：{{ n.message || nodeLabels[n.state] }}</div>
      <details v-if="run.receipt?.nodes?.length"><summary>节点运行记录（{{ run.receipt.nodes.length }}）</summary>
        <p v-for="n in run.receipt.nodes" :key="n.path.join('/')">{{ n.path.join(' › ') }} · {{ nodeLabels[n.state] || n.state }}<br><small>{{ n.message }}</small></p>
      </details>
      <div v-for="p in run.outputs" :key="p" data-testid="run-output">{{ p }}</div>
      <ZButton v-if="active" data-testid="run-cancel" :disabled="pending || run.status==='cancelling'" @click="perform('cancel')">取消运行</ZButton>
    </template>
    <small v-if="error" role="alert">{{ error }}</small>
    <ZButton v-if="uncertain || run?.runId || run?.blocked" data-testid="run-reconcile" :disabled="pending" @click="reconcile">读取运行状态</ZButton>
  </section>
</template>

<style scoped>
.local-run{display:grid;gap:.5rem;padding:.8rem;border:1px solid var(--border,#575b66);border-radius:.65rem;overflow-wrap:anywhere}
.local-run header{display:flex;gap:.5rem;align-items:baseline;justify-content:space-between;flex-wrap:wrap}
.local-run p,.local-run small{margin:0;opacity:.8;font-size:.8rem}
.confirm{display:grid;gap:.35rem}
.local-run button{justify-self:start}
</style>
