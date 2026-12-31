<script setup>
import ReportSummary from './ReportSummary.vue'
import ArtifactIntegrity from './ArtifactIntegrity.vue'
import {ZButton} from '@zgy-ui/vue'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

const props = defineProps({
  workspace: { type: String, default: '' },
  revision: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
  blockedReason: { type: String, default: '' },
  visible: { type: Boolean, default: true }
})
const token = document.querySelector('meta[name="studio-session"]')?.content || ''
const enabled = !!token && document.querySelector('meta[name="studio-execution"]')?.content === 'enabled'
const plan = ref(null), run = ref(null), error = ref(''), pending = ref(false), uncertain = ref(false)
const problemNodes = computed(() => (run.value?.receipt?.nodes || []).filter(n => ['failed','unknown'].includes(n.state)))
const nodeLabels = {pending:'待运行',starting:'启动中',running:'运行中',succeeded:'已验证',failed:'失败',unknown:'待核实',cancelled:'已取消',validated:'已检查',skipped:'未执行'}
const active = computed(() => ['running','cancelling'].includes(run.value?.status))
const labels = {idle:'尚未运行',running:'正在后台运行',cancelling:'正在取消',succeeded:'已验证成功',failed:'运行失败',cancelled:'已取消',unknown:'结果待核实'}
const historyOpen = ref(false), history = ref([]), nextCursor = ref(null), loadingHistory = ref(false)
const historyError = ref(''), selectedId = ref(null), detail = ref(null), detailError = ref('')
const logId = ref(null), logData = ref(null), logError = ref('')
const logFollow = ref(false)
let logSequence = 0, logTimer
const taskRows = computed(() => (run.value?.receipt?.nodes || []).filter(n => n.outputs?.length))
const currentNode = computed(() => active.value && taskRows.value.find(n => ['starting','running'].includes(n.state)))
const breakdown = computed(() => {
  const counts = {}
  for (const n of taskRows.value) {
    const observed = !active.value && ['starting','running'].includes(n.state) ? 'unknown' : n.state
    counts[observed] = (counts[observed] || 0) + 1
  }
  return Object.entries(counts).map(([state, count]) => (nodeLabels[state] || state) + ' ' + count).join(' · ')
})
const followAllowed = computed(() => props.visible && !!logId.value && active.value && logId.value === run.value?.runId)
function stopFollow() { clearTimeout(logTimer); logFollow.value = false }
watch(followAllowed, ok => {
  if (ok) return
  const finalId = props.visible && logFollow.value && !disposed && logId.value === run.value?.runId &&
    ['succeeded','failed','cancelled','unknown'].includes(run.value?.status) ? logId.value : null
  stopFollow()
  // Status polling can observe the terminal receipt before the next tail.
  // One final read of this same opted-in run, with no further scheduling.
  if (finalId) readLog(finalId)
})
function toggleFollow() {
  if (logFollow.value) stopFollow()
  else if (followAllowed.value) { logFollow.value = true; readLog(logId.value) }
}
const queue = ref(null), queueError = ref(''), queueBusy = ref(false)
const queuedCount = computed(() => queue.value?.items.filter(i => i.status === 'pending').length || 0)
const retryPlan = ref(null)
let queueSequence = 0
let timer, disposed = false, sequence = 0, pageSequence = 0, detailSequence = 0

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
async function readLog(id) {
  if (disposed || !props.visible) return
  const seq = ++logSequence
  clearTimeout(logTimer)
  if (logId.value !== id) { stopFollow(); logData.value = null }
  logId.value = id; logError.value = ''
  try {
    const data = await request('log', {runId:id})
    if (!disposed && seq === logSequence && data.runId === id) logData.value = data
  } catch (e) {
    if (!disposed && seq === logSequence) { logError.value = e.message; stopFollow() }
  } finally {
    if (!disposed && seq === logSequence && logFollow.value && followAllowed.value)
      logTimer = setTimeout(() => readLog(id), 2500)
  }
}
function closeLog() { stopFollow(); ++logSequence; logId.value = null; logData.value = null; logError.value = '' }
async function readQueue() {
  if (!enabled || disposed || queueBusy.value) return
  const id = ++queueSequence
  try {
    const value = await request('queue')
    if (!disposed && id === queueSequence) {
      if (retryPlan.value?.queueRevision !== value.queueRevision) retryPlan.value = null
      queue.value = value; queueError.value = ''
      if (value.active) later()
    }
  } catch (e) {
    if (!disposed && id === queueSequence) { retryPlan.value = null; queue.value = null; queueError.value = e.message }
  }
}
async function queueAction(action, item) {
  if (!enabled || disposed || pending.value || queueBusy.value) return
  const approval = plan.value
  if (action === 'enqueue' && (!approval || props.disabled || approval.revision !== props.revision ||
                               approval.workspace !== props.workspace)) return
  if (action !== 'enqueue' && !queue.value) return
  const retry = retryPlan.value
  if (action === 'queueReenqueue' && (!retry || retry.id !== item?.id ||
      retry.queueRevision !== queue.value.queueRevision || active.value || uncertain.value || run.value?.blocked || queue.value.active)) return
  retryPlan.value = null
  const fields = action === 'enqueue' ? {workspace:approval.workspace, revision:approval.revision, ticket:approval.ticket}
    : action === 'queuePause' ? {batchId:queue.value.batchId}
      : {queueRevision:queue.value.queueRevision, ...(item ? {id:item.id} : {}), ...(action === 'queueReconcile' ? {runId:item.runId} : {}), ...(action === 'queueReenqueue' ? {ticket:retry.ticket} : {})}
  ++queueSequence
  queueBusy.value = true; queueError.value = ''
  if (action === 'enqueue') plan.value = null
  try {
    const result = await request(action, fields)
    if (!disposed) {
      if (action === 'queueReprepare') retryPlan.value = result
      else queue.value = result
    }
  } catch (e) {
    if (!disposed) {
      queue.value = null
      queueError.value = e.rejected ? e.message : '未收到确认。请刷新队列核实，不要重复提交。'
    }
  } finally {
    queueBusy.value = false
    if (['queueStart','queuePause','queueReconcile'].includes(action) && !disposed) await reconcile()
  }
}
// History reads never touch the live status, its confirmation ticket, polling,
// or its cancellation target. Late replies to a closed view are discarded.
async function readHistory(append = false) {
  if (!enabled || disposed || !historyOpen.value) return
  const seq = ++pageSequence, cursor = append ? nextCursor.value : null
  loadingHistory.value = true; historyError.value = ''
  try {
    const result = await request('history', cursor ? {cursor} : {})
    if (disposed || seq !== pageSequence) return
    const known = new Set(append ? history.value.map(item => item.runId) : [])
    const items = result.items.filter(item => !known.has(item.runId))
    history.value = append ? [...history.value, ...items] : items
    nextCursor.value = result.nextCursor
  } catch (e) {
    if (!disposed && seq === pageSequence) historyError.value = e.message
  } finally {
    if (seq === pageSequence) loadingHistory.value = false
  }
}
function toggleHistory() {
  historyOpen.value = !historyOpen.value
  ++pageSequence; ++detailSequence
  selectedId.value = null; detail.value = null; detailError.value = ''
  history.value = []; nextCursor.value = null; loadingHistory.value = false
  if (historyOpen.value) readHistory()
}
async function readDetail(id) {
  const seq = ++detailSequence
  selectedId.value = id; detail.value = null; detailError.value = ''
  try {
    const result = await request('status', {runId:id})
    if (!disposed && seq === detailSequence && result.runId === id) detail.value = result
  } catch (e) {
    if (!disposed && seq === detailSequence) detailError.value = e.message
  }
}
function later() {
  clearTimeout(timer)
  if (!disposed && (active.value || uncertain.value || queue.value?.active)) timer = setTimeout(reconcile, 1000)
}
async function reconcile() {
  if (!enabled || disposed || pending.value) return
  const id = ++sequence
  try {
    const value = await request('status')
    if (disposed || id !== sequence) return
    if (active.value || queue.value?.active || value.status === 'running') await readQueue()
    if (disposed || id !== sequence) return
    const previousStatus = run.value?.status
    run.value = value
    if (historyOpen.value && previousStatus !== value.status) readHistory()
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
  if (action === 'cancel' && (!active.value || !run.value?.runId)) return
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
      if (historyOpen.value) readHistory()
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
watch(() => props.visible, visible => { if (!visible) closeLog() }, {flush: 'sync'})
watch(() => [props.workspace, props.revision, props.disabled], () => { plan.value = null })
onMounted(() => { if (enabled) { readQueue(); reconcile() } })
onUnmounted(() => { disposed = true; ++sequence; closeLog(); clearTimeout(timer) })
</script>

<template>
  <section v-if="enabled" class="local-run" aria-label="后台运行">
    <header><strong>后台运行</strong><small>独立进程 · FBX / 指定帧 OBJ / 场景检查、动画范围与对象变换采样 JSON</small></header>
    <p v-if="!active && !plan">仅执行已保存的工作流，不修改打开的场景或覆盖已有文件。</p>
    <p v-if="blockedReason" class="warning" role="status">{{ blockedReason }}</p>
    <ZButton data-testid="run-prepare" :disabled="disabled || pending || queueBusy || uncertain || run?.blocked || !revision" @click="perform('prepare')">预检后台运行</ZButton>
    <div v-if="plan" class="confirm">
      <strong>{{ plan.host }} · {{ plan.taskCount }} 个导出任务</strong>
      <div v-for="p in plan.outputs" :key="p">{{ p }}</div>
      <ZButton data-testid="run-start" :disabled="pending || queueBusy || disabled || active || queue?.active" @click="perform('start')">确认开始导出</ZButton>
      <ZButton data-testid="queue-add" :disabled="pending || queueBusy || disabled" @click="queueAction('enqueue')">加入队列</ZButton>
      <ZButton @click="plan=null">放弃</ZButton>
    </div>
    <div data-testid="run-status" :data-state="run?.status || 'idle'" role="status">
      {{ labels[run?.status] || '尚未运行' }}<template v-if="run?.runId">
        · {{ run.progress.done }}/{{ run.progress.total }} 项已验证
        <small v-if="run.workspace !== workspace">工作流：{{ run.workspace }}</small>
      </template>
    </div>
    <small v-if="run?.blocked" role="alert">上次后台执行尚待核实。请人工检查宿主进程、导出文件与运行记录；有已封存回执时可在对应队列项核对，不会重新导出。</small>
    <template v-if="run?.runId">
      <small data-testid="run-task-progress">{{ breakdown || '暂无任务回执' }}</small>
      <small v-if="currentNode" data-testid="run-current-node">当前节点：{{ currentNode.path.join(' › ') }} · 节点内进度未知</small>
      <small data-testid="run-elapsed">已用时间：{{ Number.isInteger(run.elapsedSeconds) ? run.elapsedSeconds + ' 秒' : '未知' }}<template v-if="active"> · 剩余时间未知</template></small>
      <ZButton data-testid="run-open-log" @click="readLog(run.runId)">查看本次宿主日志</ZButton>
      <small v-if="run.message && !run.receipt?.verified">{{ run.message }}</small>
      <div v-for="n in problemNodes" :key="n.path.join('/')" role="alert">{{ n.path.join(' › ') }}：{{ n.message || nodeLabels[n.state] }}</div>
      <details v-if="run.receipt?.nodes?.length"><summary>节点运行记录（{{ run.receipt.nodes.length }}）</summary>
        <p v-for="n in run.receipt.nodes" :key="n.path.join('/')">{{ n.path.join(' › ') }} · {{ nodeLabels[n.state] || n.state }}<br><small>{{ n.message }}</small></p>
      </details>
      <ReportSummary v-if="run.receipt?.verified" :key="run.runId" :run="run" :request="request" />
      <ArtifactIntegrity v-if="run.receipt?.verified" :key="'artifact-'+run.runId" :run="run" :request="request" />
      <div v-for="p in run.outputs" :key="p" data-testid="run-output">{{ p }}</div>
      <ZButton v-if="active" data-testid="run-cancel" :disabled="pending || run.status==='cancelling'" @click="perform('cancel')">取消运行</ZButton>
    </template>
    <small v-if="error" role="alert">{{ error }}</small>
    <ZButton v-if="uncertain || run?.runId || run?.blocked" data-testid="run-reconcile" :disabled="pending" @click="reconcile">读取运行状态</ZButton>
    <div class="history" aria-label="导出队列">
      <header><strong>导出队列</strong><small>{{ queuedCount }} 项待运行</small>
        <ZButton :disabled="queueBusy" @click="readQueue">刷新队列</ZButton>
      </header>
      <small>入队保存预检时的工作流，不会立即导出。启动后依次运行本次已确认的项目；失败、取消或重启后不会自动继续。</small>
      <small v-if="queueError" role="alert">{{ queueError }}</small>
      <div v-if="queue?.batchProgress" data-testid="queue-batch-progress">
        <strong>{{ queue.batchProgress.active ? '当前批次' : '最近批次' }} · 已验证 {{ queue.batchProgress.counts.succeeded }}/{{ queue.batchProgress.total }} 项</strong>
        <small v-for="(count, state) in queue.batchProgress.counts" :key="state"><template v-if="count"> · {{ state === 'removed' ? '已移出' : state === 'pending' && !queue.batchProgress.active ? '本批未启动' : (nodeLabels[state] || state) }} {{ count }}</template></small>
      </div>
      <ul data-testid="queue-list">
        <li v-for="item in queue?.items || []" :key="item.id" :data-state="item.status" class="queue-row">
          <strong>{{ item.workspace }} · {{ nodeLabels[item.status] || item.status }}</strong>
          <small v-for="out in item.outputs" :key="out">{{ out }}</small>
          <small v-if="item.message && ['unknown','failed','cancelled'].includes(item.status)">{{ item.message }}</small>
          <ZButton v-if="item.canReconcile" data-testid="queue-reconcile" :disabled="queueBusy || pending"
            title="只核对原运行的回执，不会重新导出或继续批次" @click="queueAction('queueReconcile',item)">核对中断回执</ZButton>
          <ZButton v-if="['failed','cancelled'].includes(item.status) && !item.canReconcile" data-testid="queue-reprepare"
            :disabled="queueBusy || pending || active || uncertain || run?.blocked || queue?.active"
            title="使用原队列快照重新检查，不启动导出，也不修改原记录" @click="queueAction('queueReprepare',item)">重新预检</ZButton>
          <div v-if="retryPlan?.id===item.id" class="confirm" data-testid="queue-retry-plan">
            <strong>{{ retryPlan.host }} · {{ retryPlan.taskCount }} 个任务</strong>
            <small v-for="out in retryPlan.outputs" :key="out">{{ out }}</small>
            <small>保留原记录。确认后新增一项待运行任务，仍需手动启动队列。</small>
            <ZButton data-testid="queue-reenqueue" :disabled="queueBusy || pending || active || uncertain || run?.blocked || queue?.active" @click="queueAction('queueReenqueue',item)">确认作为新任务入队</ZButton>
            <ZButton @click="retryPlan=null">放弃</ZButton>
          </div>
          <ZButton v-if="item.runId" data-testid="queue-log" @click="readLog(item.runId)">查看宿主日志</ZButton>
          <ZButton v-if="!item.canReconcile && !['running','unknown'].includes(item.status)" data-testid="queue-remove" :disabled="queueBusy || pending" @click="queueAction('queueRemove',item)">移除</ZButton>
        </li>
      </ul>
      <ZButton data-testid="queue-start" :disabled="!queuedCount || queueBusy || pending || queue?.active || active || uncertain || run?.blocked" @click="queueAction('queueStart')">启动队列（{{ queuedCount }}）</ZButton>
      <ZButton v-if="queue?.active" data-testid="queue-pause" :disabled="queueBusy || pending" @click="queueAction('queuePause')">取消当前项并暂停本批次</ZButton>
    </div>
    <div class="history">
      <ZButton data-testid="run-history-toggle" :aria-expanded="historyOpen" @click="toggleHistory">最近运行</ZButton>
      <template v-if="historyOpen">
        <header><strong>最近运行记录</strong><small>只读 · 最近 100 条</small>
          <ZButton :disabled="loadingHistory" @click="readHistory(false)">刷新列表</ZButton>
        </header>
        <small v-if="historyError" role="alert">{{ historyError }}</small>
        <small v-else-if="loadingHistory" role="status">正在读取记录…</small>
        <small v-else-if="!history.length">还没有运行记录。</small>
        <ul v-if="history.length"><li v-for="item in history" :key="item.runId">
          <button type="button" data-testid="run-history-item" :data-run-id="item.runId"
            :aria-pressed="selectedId===item.runId" @click="readDetail(item.runId)">
            <strong>{{ item.workspace || '记录待核实' }}</strong>
            <span>{{ labels[item.status] || item.status }} · {{ item.runId.slice(0,8) }}</span>
          </button>
        </li></ul>
        <ZButton v-if="nextCursor" data-testid="run-history-more" :disabled="loadingHistory" @click="readHistory(true)">更多记录</ZButton>
        <div v-if="selectedId" class="history-detail" data-testid="run-history-detail" :data-run-id="selectedId">
          <strong>运行详情 · {{ selectedId.slice(0,8) }}</strong>
          <small v-if="detailError" role="alert">{{ detailError }}</small>
          <small v-else-if="!detail" role="status">正在读取回执…</small>
          <template v-else>
            <p>{{ detail.workspace }} · {{ labels[detail.status] || detail.status }} · {{ detail.progress.done }}/{{ detail.progress.total }} 项已验证</p>
            <small>{{ detail.message }}</small>
            <ZButton @click="readLog(detail.runId)">查看宿主日志</ZButton>
            <p v-for="n in detail.receipt?.nodes || []" :key="n.path.join('/')">
              {{ n.path.join(' › ') }} · {{ nodeLabels[n.state] || n.state }}<br><small>{{ n.message }}</small>
            </p>
            <ReportSummary v-if="detail.receipt?.verified" :key="detail.runId" :run="detail" :request="request" />
            <ArtifactIntegrity v-if="detail.receipt?.verified" :key="'artifact-'+detail.runId" :run="detail" :request="request" />
            <p v-for="path in detail.outputs" :key="path">{{ path }}</p>
          </template>
        </div>
      </template>
    </div>
    <section v-if="logId" class="history" aria-label="宿主日志">
      <header><strong>宿主日志 · {{ logId.slice(0,8) }}</strong><ZButton @click="closeLog">关闭日志</ZButton></header>
      <small v-if="logError" role="alert">{{ logError }}</small>
      <small v-else-if="!logData">正在读取日志…</small>
      <template v-else>
        <small v-if="logData.truncated">仅显示最近 16 KiB</small>
        <pre data-testid="run-log-text">{{ logData.text || '暂无宿主日志输出。' }}</pre>
      </template>
      <ZButton v-if="followAllowed" data-testid="run-log-follow" :aria-pressed="logFollow" @click="toggleFollow">{{ logFollow ? '停止跟随' : '跟随当前日志' }}</ZButton>
      <ZButton @click="readLog(logId)">刷新日志</ZButton>
    </section>
  </section>
</template>

<style scoped>
.local-run{display:grid;gap:.5rem;padding:.8rem;border:1px solid var(--border,#575b66);border-radius:.65rem;overflow-wrap:anywhere}
.local-run header{display:flex;gap:.5rem;align-items:baseline;justify-content:space-between;flex-wrap:wrap}
.local-run p,.local-run small{margin:0;opacity:.8;font-size:.8rem}
.confirm{display:grid;gap:.35rem}
.local-run button{justify-self:start}
.history,.history-detail{display:grid;gap:.4rem;border-top:1px solid var(--border,#575b66);padding-top:.55rem}
.history ul{display:grid;gap:.2rem;list-style:none;margin:0;padding:0}
.history li button{display:flex;width:100%;gap:.45rem;align-items:baseline;justify-content:space-between;flex-wrap:wrap;text-align:left;font:inherit;color:inherit;background:transparent;border:1px solid transparent;border-radius:.4rem;padding:.35rem .45rem;cursor:pointer}
.history li button:hover,.history li button[aria-pressed="true"]{border-color:var(--border,#575b66)}
.local-run pre{white-space:pre-wrap;max-height:12rem;overflow:auto;margin:0;font-size:.75rem}
.queue-row{display:grid;gap:.18rem;padding:.35rem 0;border-bottom:1px solid var(--border,#575b66)}
.history li span{font-size:.75rem;opacity:.78}
</style>
