<script setup>
import {computed,ref,watch,onMounted} from 'vue'
import CompositeParameterValue from './CompositeParameterValue.vue'
import {TEMPLATE_DRAFT_PAGE_SIZE as size,templateOriginKey} from './templateDraft.js'
import {effectiveValue} from './templateWork.js'
const props=defineProps({index:Object,viewer:Object,busy:Boolean,frozen:Boolean,notice:String,error:String,unknownRows:Array,statusFor:Function,workOpen:Boolean,workBusy:Boolean,workReadBlocked:Boolean,workWriting:Boolean,workValue:Object,workNotice:String,workError:String,workState:String,workStatusFor:Function,workBufferFor:Function,workCatalog:Map,promotionStatus:Object,promotionAvailable:Boolean,promotionRowStatus:Function,promotionNotice:String,promotionError:String,replaceAvailable:Boolean,replaceReverify:Boolean,replaceStatus:Object,replaceProofAvailable:Boolean,replaceNotice:String,replaceError:String})
const emit=defineEmits(['refresh','close','load','close-viewer','work-open','work-refresh','work-close','work-buffer','work-submit','work-change','work-discard','work-adopt','promotion-save','promotion-proof','replace-instance','replace-reverify','replace-proof'])
const panel=ref(null),page=ref(0),formalPage=ref(0),dependencyPage=ref(0),workPage=ref(0),rawOpen=ref(false)
const entries=computed(()=>props.index?.entries||[])
const count=rows=>Math.max(1,Math.ceil(rows.length/size))
const visible=(rows,cursor)=>rows.slice(cursor*size,(cursor+1)*size)
const trusted=e=>e.isTrusted===true&&!props.frozen
function act(e,event,...args){if(trusted(e))emit(event,e,...args)}
function move(e,cursor,rows,delta){
 if(!trusted(e)||props.busy)return
 const target=cursor==='list'?page:cursor==='formal'?formalPage:cursor==='work'?workPage:dependencyPage
 if(target.value+delta>=0&&target.value+delta<count(rows))target.value+=delta
}
function escape(e){if(trusted(e)&&e.key==='Escape'){e.preventDefault();emit('close',e)}}
watch(()=>props.index,()=>{page.value=0})
watch(()=>props.viewer,()=>{formalPage.value=0;dependencyPage.value=0;workPage.value=0;rawOpen.value=false})
watch(()=>props.workOpen,()=>{workPage.value=0})
const workLocked=computed(()=>props.frozen||props.workBusy||props.workReadBlocked||props.workWriting||props.workState==='unknown')
const workField=row=>props.workCatalog?.get(row.ref)?.parameters.find(x=>x.key===row.field)?.label||row.field
const workDisplay=value=>typeof value==='boolean'?value?'开启':'关闭':String(value)
const workInput=row=>props.workBufferFor(row)?.value??effectiveValue(props.workValue,row)
const workStale=row=>Boolean(props.workBufferFor(row)&&props.workBufferFor(row).revision!==props.workValue.revision)
onMounted(()=>panel.value?.focus({preventScroll:true}))
</script>
<template>
 <section ref="panel" tabindex="-1" class="template-draft-overlay" data-testid="template-draft-panel" role="dialog" aria-modal="true" aria-label="模板草稿" @keydown.esc.stop="escape">
  <div class="draft-panel">
   <header class="draft-title">
    <div><h2>模板草稿</h2><p>本机独立快照 · 可编辑内部默认配置与另存本地私有模块 · 不修改原工作流，不会自动添加或执行。</p></div>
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
      <small v-if="workStatusFor(row)==='unknown'" data-testid="template-work-row-unknown">工作副本编辑待核对</small>
      <small v-if="promotionRowStatus(row)==='unknown'" data-testid="template-promotion-row-unknown">另存模块待核对</small>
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
    <button v-if="!workOpen" type="button" data-testid="template-work-open" :disabled="busy||workWriting||frozen" @click="act($event,'work-open')">编辑内部默认配置</button>
    <section v-else class="draft-work" data-testid="template-work-panel" :data-draft-id="viewer.entry.id" aria-label="独立工作副本">
     <header class="draft-title"><div><h4>内部默认配置 · 独立工作副本</h4><p>只编辑白名单内的直接内置节点；不修改原始快照、正式参数、依赖或工作流。其他字段保持只读。</p></div><button type="button" data-testid="template-work-close" :disabled="frozen" @click="act($event,'work-close')">收起编辑</button></header>
     <div class="draft-actions">
       <button type="button" data-testid="template-work-refresh" :disabled="workBusy||workWriting||frozen" @click="act($event,'work-refresh')">重新读取工作副本</button>
       <button type="button" data-testid="template-work-undo" :disabled="workLocked||!workValue?.state.undo.length" @click="act($event,'work-submit',null,'undo')">撤销默认值修改</button>
       <button type="button" data-testid="template-work-redo" :disabled="workLocked||!workValue?.state.redo.length" @click="act($event,'work-submit',null,'redo')">重做默认值修改</button>
     </div>
     <p v-if="workBusy" role="status" class="draft-hint">正在核对本机工作副本…</p>
     <p v-if="workState==='unknown'" data-testid="template-work-unknown" role="alert" class="draft-error">编辑结果未知；请重新读取核对。不会重复提交未确认的操作。</p>
     <p v-if="workNotice" data-testid="template-work-status" role="status" class="draft-hint">{{workNotice}}</p>
     <p v-if="workError" data-testid="template-work-error" role="alert" class="draft-error">{{workError}}</p>
     <section class="draft-promotion" aria-label="另存本地私有模块">
       <h4>另存本地私有模块</h4>
       <p class="draft-hint">须有已保存的有效改动。另存独立模块，不替换原快照、工作副本或工作流，不会自动添加节点、发布或执行。</p>
       <div class="draft-actions">
         <button type="button" data-testid="template-promotion-save" :disabled="!promotionAvailable||workBusy||workWriting||frozen" @click="act($event,'promotion-save')">另存为本地私有模块</button>
         <button v-if="promotionStatus?.state==='unknown'" type="button" data-testid="template-promotion-proof" :disabled="workBusy||workWriting||frozen" @click="act($event,'promotion-proof')">核对原另存结果</button>
       </div>
       <p v-if="promotionStatus?.state==='unknown'" role="alert" class="draft-error" data-testid="template-promotion-unknown">另存结果未知，请核对原提案；不会重发。即使工作副本已改变，也只核对当时的目标。</p>
       <div v-if="promotionStatus?.state==='saved'||promotionStatus?.previous" class="draft-hint" data-testid="template-promotion-receipt">
         <strong>{{promotionStatus.state==='saved'?'此改动已另存并核对':'此前另存已核对'}}</strong>
         <p>返回画布后手动刷新模块库，再按需添加。</p>
       </div>
       <template v-if="promotionStatus?.ref||promotionStatus?.previous">
         <code data-testid="template-promotion-ref" tabindex="0">{{promotionStatus.ref||promotionStatus.previous.ref}}</code>
         <code data-testid="template-promotion-sha" tabindex="0">{{promotionStatus.sha256||promotionStatus.previous.sha256}}</code>
       </template>
       <p v-if="promotionNotice" role="status" class="draft-hint" data-testid="template-promotion-status">{{promotionNotice}}</p>
       <p v-if="promotionError" role="alert" class="draft-error" data-testid="template-promotion-error">{{promotionError}}</p>
       <template v-if="promotionStatus?.state==='saved'||replaceStatus?.state==='unknown'||replaceStatus?.state==='saved'">
        <h4>替换原工作流实例</h4>
        <p class="draft-hint">仅当前草稿的原顶层单选节点。先返回原工作流顶层、选中原节点，再打开此草稿；保留原参数、所有连接及布局，可一次撤销。</p>
        <button type="button" data-testid="template-replace-instance" :disabled="!replaceAvailable||workBusy||workWriting||frozen" @click="act($event,'replace-instance')">用本地副本替换当前实例</button>
        <button v-if="replaceReverify" type="button" data-testid="template-replace-reverify" :disabled="workBusy||workWriting||frozen" @click="act($event,'replace-reverify')">重新核对当前副本</button>
        <template v-if="replaceStatus?.state==='unknown'">
         <p class="draft-error" role="alert" data-testid="template-replace-unknown">替换结果待核对；原工作区暂不能修改或运行，不会再次提交。返回原工作区后明确重新读取。</p>
         <button type="button" data-testid="template-replace-proof" :disabled="!replaceProofAvailable||workBusy||workWriting||frozen" @click="act($event,'replace-proof')">核对替换结果</button>
        </template>
        <p v-if="replaceStatus?.state==='saved'" class="draft-hint" data-testid="template-replace-receipt" role="status">此前替换已核对。返回画布可查看或撤销。</p>
        <p v-if="replaceNotice" class="draft-hint" data-testid="template-replace-status" role="status">{{replaceNotice}}</p>
        <p v-if="replaceError" class="draft-error" data-testid="template-replace-error" role="alert">{{replaceError}}</p>
       </template>
     </section>
     <template v-if="workValue">
       <code tabindex="0" data-testid="template-work-revision">{{workValue.revision}}</code>
       <p v-if="!workValue.eligible.length" class="draft-hint">此快照没有可编辑的白名单字段；原始 JSON 仍可查看。</p>
       <article v-for="row in visible(workValue.eligible,workPage)" :key="row.stepId+':'+row.field" data-testid="template-work-row" :data-step-id="row.stepId" :data-field="row.field" class="draft-work-row">
         <div><strong>{{workCatalog.get(row.ref)?.label||row.ref}} · {{workField(row)}}</strong><code tabindex="0">{{row.stepId}} / {{row.field}} · {{row.ref}}</code></div>
         <div class="draft-work-values"><small>原始值 <strong data-testid="template-work-base">{{workDisplay(row.baseValue)}}</strong></small><small>本机有效值 <strong data-testid="template-work-effective">{{workDisplay(effectiveValue(workValue,row))}}</strong></small></div>
         <label class="draft-work-input"><span>{{row.kind==='boolean'?'修改并保存':'修改（回车或离开输入框保存）'}}</span>
           <input v-if="row.kind==='boolean'" type="checkbox" data-testid="template-work-input" :aria-label="row.stepId+' '+workField(row)" :checked="workInput(row)" :disabled="workLocked" @change="act($event,'work-change',row)"/>
           <input v-else type="text" inputmode="numeric" maxlength="32" data-testid="template-work-input" :aria-label="row.stepId+' '+workField(row)" :value="workInput(row)" :disabled="workLocked" @input="act($event,'work-buffer',row,$event.target.value)" @keydown.enter.prevent.stop="!$event.isComposing&&act($event,'work-submit',row)" @blur="act($event,'work-submit',row)"/>
         </label>
         <small v-if="row.kind==='integer'">允许 {{row.min}}–{{row.max}} 的整数{{row.even?'；必须为偶数':''}}{{row.field==='fps'?'；0 为场景速率':''}}</small>
         <div v-if="workBufferFor(row)" class="draft-actions">
           <small data-testid="template-work-proposal">{{workStale(row)?'未保存输入（来自旧版本）':'未保存输入'}}：{{workDisplay(workBufferFor(row).value)}}</small>
           <button v-if="workStale(row)" type="button" :disabled="workLocked" data-testid="template-work-adopt" @click="act($event,'work-adopt',row)">按当前版本采用输入</button>
           <button type="button" :disabled="workLocked" data-testid="template-work-discard" @click="act($event,'work-discard',row)">放弃本字段输入</button>
         </div>
       </article>
       <div v-if="count(workValue.eligible)>1" class="draft-pagination"><button type="button" data-testid="template-work-prev" :disabled="workBusy||frozen||workPage===0" @click="move($event,'work',workValue.eligible,-1)">上一页</button><span>{{workPage+1}} / {{count(workValue.eligible)}}</span><button type="button" data-testid="template-work-next" :disabled="workBusy||frozen||workPage+1>=count(workValue.eligible)" @click="move($event,'work',workValue.eligible,1)">下一页</button></div>
     </template>
    </section>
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
.draft-work{display:grid;gap:10px;border:1px solid var(--zgy-soft-border,#53606f);border-radius:8px;padding:10px;min-width:0}.draft-promotion{display:grid;gap:6px;padding:9px;border:1px solid var(--zgy-hairline,#53606f);border-radius:7px}.draft-promotion h4,.draft-promotion p{margin:0}.draft-work-row{display:grid;gap:7px;padding:8px 0;border-bottom:1px solid var(--zgy-hairline,#53606f)}.draft-work-row>div:first-child{display:grid;gap:4px}.draft-work-values,.draft-work-input{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.draft-work-input input[type=text]{max-width:140px;border:1px solid var(--zgy-soft-border,#53606f);background:var(--zgy-bg,#171a20);color:inherit;padding:5px;border-radius:5px;font:inherit}.draft-work-input input:focus-visible{outline:1px solid var(--zgy-accent,#81af9e)}
@media(max-width:440px){.draft-row{align-items:flex-start;flex-direction:column}.draft-viewer dl{grid-template-columns:1fr}}
</style>
