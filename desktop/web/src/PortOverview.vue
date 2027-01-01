<script setup>
import {computed,reactive,watch} from 'vue'
const props=defineProps({projection:Object,multiple:Boolean})
const dirs=['input','output'],labels={input:'输入',output:'输出'},size=16
const page=reactive({input:0,output:0})
const pages=computed(()=>Object.fromEntries(dirs.map(d=>[d,Math.max(1,Math.ceil((props.projection?.[d]?.length||0)/size))])))
function rows(d){return props.projection[d].slice(page[d]*size,(page[d]+1)*size)}
function step(d,delta,e){
 if(e.isTrusted!==true||e.isComposing||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey)return
 const next=page[d]+delta
 if(next>=0&&next<pages.value[d])page[d]=next
}
watch(()=>props.projection,()=>{page.input=0;page.output=0},{flush:'sync'})
</script>
<template>
 <section class="port-overview" data-testid="port-overview" aria-label="端口信息">
   <header><strong>端口信息</strong><small v-if="projection">输入 {{projection.input.length}} · 输出 {{projection.output.length}}</small></header>
   <p v-if="multiple" class="port-overview-hint">当前节点的端口 · 多选不合并其他节点。</p>
   <p v-if="!projection" class="port-overview-hint" role="status">端口定义或连接数据尚未确认。</p>
   <template v-else>
     <p class="port-overview-hint">连接数按当前工作流统计，不受画布连线显示筛选影响。</p>
     <section v-for="d in dirs" :key="d" :data-port-direction="d" :aria-label="labels[d]">
       <div class="port-overview-heading"><strong>{{labels[d]}} <small>{{projection[d].length}}</small></strong></div>
       <p v-if="!projection[d].length" class="port-overview-hint">无{{labels[d]}}端口</p>
       <article v-for="row in rows(d)" :key="row.name" class="port-overview-row" data-testid="port-overview-row" :data-port-id="row.name" :data-port-artifact="row.artifact" :data-connection-count="row.count">
         <div class="port-overview-heading"><strong :title="row.label">{{row.label}}</strong><small :title="row.artifact">{{row.artifactLabel}}</small></div>
         <code tabindex="0" data-testid="port-overview-raw" :aria-label="'机器端口 ID：'+row.name+'；类型：'+row.artifact"><span data-testid="port-overview-id">{{row.name}}</span><span aria-hidden="true"> · </span><span data-testid="port-overview-artifact">{{row.artifact}}</span></code>
         <div class="port-overview-heading port-overview-state"><span v-if="d==='input'" :class="{missing:row.required===true&&row.count===0}">{{row.required===true?'必需':row.required===false?'可选':'未标注'}}</span><span :class="{connected:row.count>0}">{{row.count?'已连接 '+row.count+' 条':'未连接'}}</span></div>
       </article>
       <div v-if="pages[d]>1" class="port-overview-heading"><button type="button" data-testid="ports-prev" :aria-disabled="page[d]===0" @pointerdown.prevent @click="step(d,-1,$event)">上一页</button><small>{{page[d]+1}} / {{pages[d]}}</small><button type="button" data-testid="ports-next" :aria-disabled="page[d]+1>=pages[d]" @pointerdown.prevent @click="step(d,1,$event)">下一页</button></div>
     </section>
   </template>
 </section>
</template>
<style scoped>
.port-overview{display:flex;flex-direction:column;gap:8px;min-width:0;padding:10px;margin:8px 0;border:1px solid var(--zgy-soft-border,#53606f);border-radius:9px;font-size:12px}
.port-overview header,.port-overview-heading{display:flex;align-items:baseline;justify-content:space-between;gap:5px;min-width:0}
.port-overview header small,.port-overview-hint,.port-overview-heading small,.port-overview-state{color:var(--zgy-muted,#aab7c7);font-size:11px;line-height:1.4}
.port-overview-hint{margin:0}.port-overview>section{display:grid;gap:6px;min-width:0}
.port-overview-row{display:grid;gap:3px;min-width:0;border-top:1px solid var(--zgy-hairline,#53606f);padding:6px 0 1px}
.port-overview-heading>strong,.port-overview-heading>small{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.port-overview-row code{font-size:11px;line-height:1.4;min-width:0;overflow-wrap:anywhere;white-space:normal;user-select:text;cursor:text;color:var(--zgy-muted,#aab7c7)}
.port-overview-state span:last-child{margin-left:auto}.port-overview-state .missing{color:var(--zgy-warn,#e0b77c)}.port-overview-state .connected{color:var(--zgy-good,#81af9e)}
.port-overview button{border:1px solid var(--zgy-soft-border,#53606f);border-radius:5px;background:transparent;color:inherit;padding:2px 6px;font:inherit;cursor:pointer}
.port-overview button[aria-disabled=true]{opacity:.48;cursor:default}.port-overview button:focus-visible,.port-overview-row code:focus-visible{outline:1px solid var(--zgy-accent,#81af9e)}
</style>
