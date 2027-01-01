<script setup>
import {computed,nextTick,ref,watch} from 'vue'
const props=defineProps({projection:Object,scope:Object,canLocate:Boolean,multiple:Boolean})
const emit=defineEmits(['locate'])
const expanded=ref(''),page=ref(0),root=ref(null)
const directions=['incoming','outgoing']
const labels={incoming:'上游 · 输入',outgoing:'下游 · 输出'}
const pages=computed(()=>Object.fromEntries(directions.map(d=>[d,Math.max(1,Math.ceil((props.projection?.[d]?.length||0)/16))])))
const rows=d=>props.projection[d].slice(expanded.value===d?page.value*16:0,expanded.value===d?(page.value+1)*16:3)
// A rendered row and its original scope are captured at actual activation
// start, not reconstructed from the live inspector on a delayed click.
let press=null
const simple=e=>e.isTrusted===true&&!e.isComposing&&e.keyCode!==229&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.shiftKey
function arm(row,e){
 if(e.type==='pointerdown'){
   e.preventDefault();press=null
   if(!simple(e)||e.button!==0||e.isPrimary===false||!props.canLocate)return
   press={row,scope:props.scope,projection:props.projection,element:e.currentTarget,kind:'pointer'}
 }else if(e.key==='Enter'||e.key===' '){
   press=null
   if(e.repeat){e.preventDefault();return}
   if(simple(e)&&props.canLocate)press={row,scope:props.scope,projection:props.projection,element:e.currentTarget,kind:'keyboard'}
 }
}
function locate(row,e){
 const p=press;press=null
 if(!simple(e)||!props.canLocate||!props.scope)return
 if(!p||p.row!==row||p.scope!==props.scope||p.projection!==props.projection||p.element!==e.currentTarget||
    (p.kind==='pointer')!==(e.detail>0)||(p.kind==='keyboard'&&document.activeElement!==e.currentTarget))return
 emit('locate',row,props.scope,e)
}
function cancelPress(){press=null}
function toggle(d,e){if(!simple(e))return;expanded.value=expanded.value===d?'':d;page.value=0}
function changePage(d,delta,e){if(!simple(e)||expanded.value!==d)return;page.value=Math.max(0,Math.min(pages.value[d]-1,page.value+delta))}
function escape(e){
 if(e.key!=='Escape'||!simple(e)||!expanded.value)return
 e.preventDefault();e.stopPropagation();cancelPress();const d=expanded.value;expanded.value='';page.value=0
 nextTick(()=>root.value?.querySelector(`[data-connection-direction="${d}"] [data-testid="connections-expand"]`)?.focus({preventScroll:true}))
}
watch(()=>props.projection,()=>{expanded.value='';page.value=0},{flush:'sync'})
</script>
<template>
 <section v-if="projection" ref="root" class="connection-overview" data-testid="connection-overview" aria-label="连接一览" @keydown="escape">
   <header><strong>连接一览</strong><small>直连 {{projection.incoming.length+projection.outgoing.length}} 条</small></header>
   <p v-if="multiple" class="connection-hint">当前节点的连接 · 先单选后定位对端。</p>
   <p v-else-if="!canLocate" class="connection-hint">当前可查看；结束编辑或画布操作后定位。</p>
   <section v-for="d in directions" :key="d" :data-connection-direction="d" class="connection-direction" :aria-label="labels[d]">
     <div class="connection-heading"><span>{{labels[d]}} <small>{{projection[d].length}}</small></span><button v-if="projection[d].length>3" type="button" data-testid="connections-expand" :aria-expanded="expanded===d" @pointerdown.prevent @click="toggle(d,$event)">{{expanded===d?'收起':'展开'}}</button></div>
     <p v-if="!projection[d].length" class="connection-empty">暂无直连</p>
     <div v-for="row in rows(d)" :key="row.key" class="connection-row" data-testid="connection-overview-row" :data-edge-key="row.key" :data-peer-id="row.peerId">
       <div class="connection-flow"><span class="connection-port" :title="row.ownPort">{{row.ownPort}}</span><span aria-hidden="true">{{d==='incoming'?'←':'→'}}</span><strong :title="row.peerLabel">{{row.peerLabel}}</strong><span class="connection-peer-port" :title="row.peerPort">· {{row.peerPort}}</span></div>
       <div class="connection-row-bottom"><code data-testid="connection-peer-id" :title="row.peerId" tabindex="0" :aria-label="'对端节点 ID：'+row.peerId">{{row.peerId}}</code><button type="button" data-testid="connection-locate" :aria-disabled="!canLocate" :aria-label="'定位并选择对端 '+row.peerId" :title="canLocate?'定位并选择对端（保持缩放）':multiple?'先单选一个节点':'请先结束编辑或画布操作'" @pointerdown="arm(row,$event)" @pointercancel="cancelPress" @keydown="arm(row,$event)" @blur="cancelPress" @click="locate(row,$event)">定位</button></div>
     </div>
     <div v-if="expanded===d&&pages[d]>1" class="connection-pagination"><button type="button" data-testid="connections-prev" :aria-disabled="page===0" @pointerdown.prevent @click="changePage(d,-1,$event)">上一页</button><small>{{page+1}} / {{pages[d]}}</small><button type="button" data-testid="connections-next" :aria-disabled="page+1>=pages[d]" @pointerdown.prevent @click="changePage(d,1,$event)">下一页</button></div>
   </section>
 </section>
</template>
<style scoped>
.connection-overview{display:flex;flex-direction:column;gap:8px;min-width:0;padding:10px;margin:8px 0;border:1px solid var(--zgy-soft-border,#53606f);border-radius:9px;font-size:12px}
.connection-overview header,.connection-heading,.connection-row-bottom,.connection-pagination{display:flex;align-items:center;justify-content:space-between;gap:5px;min-width:0}
.connection-overview header small,.connection-heading small,.connection-hint,.connection-empty{color:var(--zgy-muted,#aab7c7);font-size:11px}.connection-hint,.connection-empty{margin:0;line-height:1.4}.connection-direction{display:flex;flex-direction:column;gap:5px;min-width:0}.connection-heading{font-weight:600}
.connection-row{padding:5px 0;border-top:1px solid var(--zgy-hairline,#53606f);min-width:0}.connection-flow{display:flex;flex-wrap:wrap;align-items:baseline;gap:3px;line-height:1.4;min-width:0;overflow-wrap:anywhere}.connection-flow strong{font-weight:600;max-width:100%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.connection-port,.connection-peer-port{color:var(--zgy-muted,#aab7c7)}
.connection-row-bottom{align-items:flex-start;margin-top:3px}.connection-row-bottom code{font-size:10px;line-height:1.4;min-width:0;flex:1;user-select:text;overflow-wrap:anywhere;white-space:normal;color:var(--zgy-muted,#aab7c7);cursor:text}.connection-row-bottom code:focus-visible{outline:1px solid var(--zgy-accent,#81af9e)}
.connection-overview button{flex:none;border:1px solid var(--zgy-soft-border,#53606f);border-radius:5px;background:transparent;color:inherit;padding:2px 6px;font:inherit;cursor:pointer;white-space:nowrap}.connection-overview button:not([aria-disabled=true]):hover,.connection-overview button:focus-visible{outline:1px solid var(--zgy-accent,#81af9e);outline-offset:-1px}.connection-overview button[aria-disabled=true]{opacity:.48;cursor:default}
</style>
