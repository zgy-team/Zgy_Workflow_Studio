<script setup>
import {computed,ref,watch,onMounted} from 'vue'
import CompositeParameterValue from './CompositeParameterValue.vue'
import {TEMPLATE_DRAFT_PAGE_SIZE as size,templateOriginKey} from './templateDraft.js'
const props=defineProps({index:Object,viewer:Object,busy:Boolean,frozen:Boolean,notice:String,error:String,unknownRows:Array,statusFor:Function})
const emit=defineEmits(['refresh','close','load','close-viewer'])
const panel=ref(null),page=ref(0),formalPage=ref(0),dependencyPage=ref(0),rawOpen=ref(false)
const entries=computed(()=>props.index?.entries||[])
const count=rows=>Math.max(1,Math.ceil(rows.length/size))
const visible=(rows,cursor)=>rows.slice(cursor*size,(cursor+1)*size)
const trusted=e=>e.isTrusted===true&&!props.frozen
function act(e,event,...args){if(trusted(e))emit(event,e,...args)}
function move(e,cursor,rows,delta){
 if(!trusted(e)||props.busy)return
 const target=cursor==='list'?page:cursor==='formal'?formalPage:dependencyPage
 if(target.value+delta>=0&&target.value+delta<count(rows))target.value+=delta
}
function escape(e){if(trusted(e)&&e.key==='Escape'){e.preventDefault();emit('close',e)}}
watch(()=>props.index,()=>{page.value=0})
watch(()=>props.viewer,()=>{formalPage.value=0;dependencyPage.value=0;rawOpen.value=false})
onMounted(()=>panel.value?.focus({preventScroll:true}))
</script>
<template>
 <section ref="panel" tabindex="-1" class="template-draft-overlay" data-testid="template-draft-panel" role="dialog" aria-modal="true" aria-label="模板草稿" @keydown.esc.stop="escape">
  <div class="draft-panel">
   <header class="draft-title">
    <div><h2>模板草稿</h2><p>本机独立快照 · 只读查看 · 不会改动原工作流、安装或执行模块。</p></div>
    <div class="draft-actions">
     <button type="button" data-testid="template-draft-refresh" :disabled="busy||frozen" @click="act($event,'refresh')">重新读取列表</button>
     <button type="button" data-testid="template-draft-close" :disabled="frozen" @click="act($event,'close')">返回画布</button>
    </div>
   </header>
   <p v-if="busy" class="draft-hint" role="status">正在核对本机草稿…</p>
   <p v-if="notice" class="draft-hint" data-testid="template-draft-receipt" role="status">{{notice}}</p>
   <p v-if="error" class="draft-error" data-testid="template-draft-view-error" role="alert">{{error}}</p>
   <section v-if="unknownRows?.length" class="draft-error" role="status" data-testid="template-draft-unknown">
    <strong>{{unknownRows.length}} 个来源的创建结果尚未确认</strong>
    <p>不会重复创建。请明确重新读取列表，再打开相应条目核对快照；缺少记录不会清除未知状态。</p>
    <ul><li v-for="row in unknownRows" :key="templateOriginKey(row.origin)"><span>{{row.label}}</span> · <code tabindex="0">{{row.origin.workspace}} / {{row.origin.path.join(' / ')}}</code></li></ul>
   </section>
   <section v-if="index" class="draft-list" aria-label="本机草稿列表">
    <div class="draft-title"><strong>已核对列表 · {{entries.length}} 项</strong><small><code tabindex="0">{{index.revision}}</code></small></div>
    <p v-if="!entries.length" class="draft-hint">目前没有已保存的模板草稿。</p>
    <article v-for="row in visible(entries,page)" :key="row.id" data-testid="template-draft-entry" :data-draft-id="row.id" class="draft-row" :class="{current:viewer?.entry.id===row.id}">
     <div class="draft-row-info">
      <strong>{{row.label}}</strong>
      <small>{{row.origin.host==='maya'?'Maya':'Blender'}} · {{row.origin.workspace}} · {{row.size}} 字节</small>
      <code tabindex="0">{{row.origin.ref}}</code>
      <code tabindex="0">{{row.id}}</code>
      <small v-if="statusFor(templateOriginKey(row.origin))==='unknown'">待明确核对</small>
      <small v-if="statusFor(templateOriginKey(row.origin))==='reconciled'">已核对</small>
     </div>
     <button type="button" data-testid="template-draft-load" :disabled="busy||frozen" @click="act($event,'load',row)">查看草稿</button>
    </article>
    <div v-if="count(entries)>1" class="draft-pagination">
     <button type="button" data-testid="template-draft-prev" :disabled="busy||frozen||page===0" @click="move($event,'list',entries,-1)">上一页</button>
     <span>{{page+1}} / {{count(entries)}}</span>
     <button type="button" data-testid="template-draft-next" :disabled="busy||frozen||page+1>=count(entries)" @click="move($event,'list',entries,1)">下一页</button>
    </div>
   </section>
   <section v-if="viewer" class="draft-viewer" data-testid="template-draft-viewer" :data-draft-id="viewer.entry.id" aria-label="只读模板快照">
    <header class="draft-title"><div><h3>{{viewer.entry.label}}</h3><p>原始定义默认值，不是任何实例的当前参数。</p></div><button type="button" data-testid="template-draft-viewer-close" :disabled="frozen||busy" @click="act($event,'close-viewer')">收起已加载内容</button></header>
    <dl>
     <dt>来源工作流 / 路径</dt><dd><code tabindex="0">{{viewer.entry.origin.workspace}} / {{viewer.entry.origin.path.join(' / ')}}</code></dd>
     <dt>原来源版本</dt><dd><code tabindex="0">{{viewer.entry.origin.revision}}</code></dd>
     <dt>定义 / 摘要</dt><dd><code tabindex="0">{{viewer.entry.origin.ref}} / {{viewer.entry.origin.sha256}}</code></dd>
     <dt>快照 SHA-256</dt><dd><code tabindex="0">{{viewer.entry.snapshot_sha256}}</code></dd>
    </dl>
    <h4>公开参数 · {{viewer.envelope.definition.parameters.length}} 项</h4>
    <article v-for="row in visible(viewer.envelope.definition.parameters,formalPage)" :key="row.key" class="draft-formal">
     <strong>{{row.label}}</strong><code tabindex="0">{{row.key}} · {{row.kind}}</code><small>{{row.description}}</small>
     <CompositeParameterValue :kind="row.kind" :value="row.default" test-id="template-draft-default"/>
    </article>
    <div v-if="count(viewer.envelope.definition.parameters)>1" class="draft-pagination">
     <button type="button" data-testid="template-draft-formal-prev" :disabled="busy||frozen||formalPage===0" @click="move($event,'formal',viewer.envelope.definition.parameters,-1)">上一页</button><span>{{formalPage+1}} / {{count(viewer.envelope.definition.parameters)}}</span>
     <button type="button" data-testid="template-draft-formal-next" :disabled="busy||frozen||formalPage+1>=count(viewer.envelope.definition.parameters)" @click="move($event,'formal',viewer.envelope.definition.parameters,1)">下一页</button>
    </div>
    <h4>固定依赖 · {{viewer.envelope.dependencies.length}} 项</h4>
    <article v-for="row in visible(viewer.envelope.dependencies,dependencyPage)" :key="row.module_id+'@'+row.version" class="draft-formal">
      <strong>{{row.name}}</strong><code tabindex="0">{{row.module_id}}@{{row.version}} / {{row.sha256}}</code>
    </article>
    <div v-if="count(viewer.envelope.dependencies)>1" class="draft-pagination">
     <button type="button" data-testid="template-draft-dependency-prev" :disabled="busy||frozen||dependencyPage===0" @click="move($event,'dependency',viewer.envelope.dependencies,-1)">上一页</button><span>{{dependencyPage+1}} / {{count(viewer.envelope.dependencies)}}</span>
     <button type="button" data-testid="template-draft-dependency-next" :disabled="busy||frozen||dependencyPage+1>=count(viewer.envelope.dependencies)" @click="move($event,'dependency',viewer.envelope.dependencies,1)">下一页</button>
    </div>
    <button type="button" data-testid="template-draft-raw-toggle" :aria-expanded="rawOpen" :disabled="frozen" @click="trusted($event)&&(rawOpen=!rawOpen)">{{rawOpen?'收起原始 JSON':'展开原始 JSON（只读）'}}</button>
    <pre v-if="rawOpen" data-testid="template-draft-raw" tabindex="0">{{viewer.text}}</pre>
   </section>
  </div>
 </section>
</template>
<style scoped>
.template-draft-overlay{position:fixed;inset:0;z-index:40;display:grid;place-items:center;background:var(--zgy-bg,#171a20);color:var(--zgy-text,#e5e9f0);padding:clamp(8px,3vw,34px);min-width:0}
.draft-panel{width:min(100%,900px);height:100%;overflow:auto;display:flex;flex-direction:column;gap:12px;padding:clamp(10px,3vw,25px);border:1px solid var(--zgy-soft-border,#53606f);border-radius:14px;background:var(--zgy-surface,#20252d)}
.draft-title,.draft-actions,.draft-pagination{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}
.draft-title h2,.draft-title h3,.draft-title p,.draft-hint,.draft-error p{margin:0}.draft-title h2{font-size:20px}.draft-title p,.draft-hint,.draft-row small{font-size:12px;color:var(--zgy-muted,#aab7c7)}
.draft-list,.draft-viewer,.draft-error{display:grid;gap:9px;min-width:0;padding:12px;border:1px solid var(--zgy-soft-border,#53606f);border-radius:9px}
.draft-error{color:var(--zgy-warning,#e8aa8c)}.draft-error ul{margin:0;padding-left:20px}
.draft-row{display:flex;align-items:center;justify-content:space-between;gap:8px;border-bottom:1px solid var(--zgy-hairline,#53606f);padding:7px 0;min-width:0}
.draft-row.current{border-inline-start:2px solid var(--zgy-accent,#81af9e);padding-inline-start:8px}.draft-row-info,.draft-formal{display:grid;gap:5px;min-width:0}.draft-formal{border-bottom:1px solid var(--zgy-hairline,#53606f);padding:7px 0}
.draft-viewer dl{margin:0;display:grid;grid-template-columns:auto minmax(0,1fr);gap:5px;font-size:12px}.draft-viewer dd{margin:0}.draft-viewer dt,.draft-viewer h4{font-size:12px;color:var(--zgy-muted,#aab7c7);margin:0}
.draft-panel code,.draft-panel pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;cursor:text}.draft-panel code{font-size:11px}.draft-panel pre{max-height:250px;overflow:auto;padding:9px;margin:0;border:1px solid var(--zgy-hairline,#53606f)}
.draft-panel button{border:1px solid var(--zgy-soft-border,#53606f);border-radius:6px;background:transparent;color:inherit;padding:6px 9px;font:inherit;font-size:12px;cursor:pointer;flex:none}
.draft-panel button:disabled{opacity:.48;cursor:default}.draft-panel :is(button,code,pre):focus-visible{outline:1px solid var(--zgy-accent,#81af9e)}
@media(max-width:440px){.draft-row{align-items:flex-start;flex-direction:column}.draft-viewer dl{grid-template-columns:1fr}}
</style>
