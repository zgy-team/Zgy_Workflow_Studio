<script setup>
import {computed,ref} from 'vue'
import {COMPOSITE_DEFINITION_PAGE_SIZE as size,compositeDefinition} from './compositeDefinition.js'
import CompositeParameterValue from './CompositeParameterValue.vue'
const props=defineProps({rootGraph:Object,layers:Array,detail:Object,revision:String,focusedId:String,disabled:Boolean})
const open=ref(false),formalPage=ref(0),bindingPage=ref(0)
// No graph walk, JSON formatting, history or event listener while closed.
const projection=computed(()=>open.value?compositeDefinition(props.rootGraph,props.layers,props.detail,props.revision):null)
const count=rows=>Math.max(1,Math.ceil(rows.length/size))
const visibleRows=(rows,page)=>rows.slice(page*size,(page+1)*size)
const focusedBindings=computed(()=>projection.value?.bindings.filter(b=>b.stepId===props.focusedId)||[])
function toggle(e){if(e.isTrusted!==true||props.disabled)return;open.value=!open.value;formalPage.value=0;bindingPage.value=0}
function move(page,rows,delta,e){
 if(e.isTrusted!==true||props.disabled)return
 const cursor=page==='formal'?formalPage:bindingPage
 if(cursor.value+delta>=0&&cursor.value+delta<count(rows))cursor.value+=delta
}
</script>
<template>
 <button class="definition-toggle" data-testid="composite-definition-toggle" type="button" :aria-expanded="open" :disabled="disabled" @click="toggle">{{open?'收起定义与实例':'定义默认值 / 实例当前值'}}</button>
 <section v-if="open" class="definition-inspector" data-testid="composite-definition-inspector" aria-label="模块定义与实例">
  <p v-if="!projection" role="status">无法确认当前复合模块的定义与实例数据，请返回上一级重新进入。</p>
  <template v-else>
   <p class="definition-hint">只读对照。当前值来自直接父图中此实例的已保存参数，不会改变原模块或父工作流。</p>
   <code tabindex="0" data-testid="composite-definition-ref">{{projection.ref}}</code>
   <code tabindex="0" data-testid="composite-definition-sha">{{projection.sha256}}</code>
   <div class="definition-title"><strong>公开参数</strong><small>{{projection.rows.length}} 项</small></div>
   <p v-if="!projection.rows.length" class="definition-hint">无公开参数</p>
   <article v-for="row in visibleRows(projection.rows,formalPage)" :key="row.key" class="formal-row" data-testid="composite-formal-row" :data-formal-key="row.key">
    <strong>{{row.label}}</strong>
    <code tabindex="0">{{row.key}} · {{row.kind}}</code>
    <small v-if="row.description">{{row.description}}</small>
    <label>定义默认值</label>
    <CompositeParameterValue :kind="row.kind" :value="row.defaultValue" test-id="composite-formal-default"/>
    <label>实例当前值</label>
    <CompositeParameterValue :kind="row.kind" :value="row.currentValue" test-id="composite-formal-current"/>
   </article>
   <div v-if="count(projection.rows)>1" class="definition-title"><button type="button" data-testid="composite-formal-prev" :disabled="disabled||formalPage===0" @click="move('formal',projection.rows,-1,$event)">上一页</button><small>{{formalPage+1}} / {{count(projection.rows)}}</small><button type="button" data-testid="composite-formal-next" :disabled="disabled||formalPage+1>=count(projection.rows)" @click="move('formal',projection.rows,1,$event)">下一页</button></div>
   <div class="definition-title"><strong>参数绑定</strong><small>{{projection.bindings.length}} 条</small></div>
   <p v-if="!projection.bindings.length" class="definition-hint">无绑定目标</p>
   <p v-if="focusedBindings.length" class="definition-hint">当前所选节点有 {{focusedBindings.length}} 个公开参数绑定。</p>
   <article v-for="b in visibleRows(projection.bindings,bindingPage)" :key="b.stepId+'.'+b.field" class="formal-binding" :class="{focused:b.stepId===focusedId}" data-testid="composite-formal-binding" :data-formal-key="b.parameter" :data-step-id="b.stepId" :data-field="b.field">
     <code tabindex="0">{{b.parameter}} → {{b.stepId}}.{{b.field}}</code><small>{{b.ref}}</small>
     <small v-if="b.stepId===focusedId">当前所选节点</small>
   </article>
   <div v-if="count(projection.bindings)>1" class="definition-title"><button type="button" data-testid="composite-binding-prev" :disabled="disabled||bindingPage===0" @click="move('binding',projection.bindings,-1,$event)">上一页</button><small>{{bindingPage+1}} / {{count(projection.bindings)}}</small><button type="button" data-testid="composite-binding-next" :disabled="disabled||bindingPage+1>=count(projection.bindings)" @click="move('binding',projection.bindings,1,$event)">下一页</button></div>
  </template>
 </section>
</template>
<style scoped>
.definition-inspector{display:grid;gap:8px;min-width:0;border:1px solid var(--zgy-soft-border,#53606f);border-radius:9px;padding:9px;font-size:12px}
.definition-inspector .definition-hint{margin:0;color:var(--zgy-muted,#aab7c7);line-height:1.5}
.definition-title{display:flex;justify-content:space-between;align-items:center;gap:5px}
.definition-inspector code{user-select:text;cursor:text;white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}
.definition-inspector small{color:var(--zgy-muted,#aab7c7);overflow-wrap:anywhere}
.formal-row,.formal-binding{display:grid;gap:5px;min-width:0;border-top:1px solid var(--zgy-hairline,#53606f);padding-top:7px}
.formal-row label{color:var(--zgy-muted,#aab7c7);font-size:11px}
.formal-binding.focused{border-inline-start:2px solid var(--zgy-accent,#81af9e);padding-inline-start:6px}
.definition-toggle,.definition-title button{border:1px solid var(--zgy-soft-border,#53606f);border-radius:5px;background:transparent;color:inherit;padding:4px 6px;font:inherit;cursor:pointer}
.definition-toggle{width:100%;margin:6px 0}
.definition-title button:disabled,.definition-toggle:disabled{opacity:.48;cursor:default}
.definition-inspector :is(button,code):focus-visible,.definition-toggle:focus-visible{outline:1px solid var(--zgy-accent,#81af9e)}
</style>
