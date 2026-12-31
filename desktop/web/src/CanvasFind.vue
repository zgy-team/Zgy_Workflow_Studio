<script setup>
import {ref,computed,watch,nextTick,onMounted,onBeforeUnmount} from 'vue'
import {findCanvasNodes} from './canvasFind.js'
const props=defineProps({rows:Array,readonly:Boolean})
const emit=defineEmits(['choose','close'])
const panel=ref(null),input=ref(null),list=ref(null),query=ref(''),highlight=ref(0)
const rows=computed(()=>findCanvasNodes(props.rows,query.value))
const indexId=i=>'studio-canvas-find-option-'+i
let owner,win,observer,composing=false
function reveal(){
 const box=list.value,option=box?.children[highlight.value];if(!option)return
 // Only the result list is scrolled, never the transformed canvas or page.
 const b=box.getBoundingClientRect(),r=option.getBoundingClientRect()
 if(r.top<b.top)box.scrollTop+=r.top-b.top
 else if(r.bottom>b.bottom)box.scrollTop+=r.bottom-b.bottom
}
watch(query,()=>{highlight.value=0;nextTick(()=>{if(list.value)list.value.scrollTop=0})},{flush:'sync'})
function choose(row,e){if(!e.isTrusted||composing||!row)return;emit('choose',row.id,e)}
function key(e){
 if(!e.isTrusted||e.isComposing||e.keyCode===229||composing)return
 if(e.key==='Escape'){e.preventDefault();emit('close',true);return}
 // Repeating the find shortcut in this specific input is a conventional
 // select-all/refocus action, not native browser Find or a second panel.
 if(e.target===input.value&&(e.ctrlKey||e.metaKey)&&!e.altKey&&!e.shiftKey&&e.key.toLowerCase()==='f'){e.preventDefault();if(!e.repeat)input.value.select();return}
 if(e.target!==input.value||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return
 if(e.key==='ArrowDown'||e.key==='ArrowUp'){
   e.preventDefault();if(rows.value.length){highlight.value=(highlight.value+(e.key==='ArrowDown'?1:-1)+rows.value.length)%rows.value.length;nextTick(reveal)}
 }else if(e.key==='Enter'){
   e.preventDefault();if(!e.repeat)choose(rows.value[highlight.value],e)
 }
}
function dismiss(){emit('close',false)}
function outside(e){if(!panel.value?.contains(e.target))dismiss()}
function lost(e){if(e.relatedTarget&&!panel.value?.contains(e.relatedTarget))dismiss()}
function hidden(){if(owner.hidden)dismiss()}
onMounted(async()=>{
 owner=panel.value.ownerDocument;win=owner.defaultView
 owner.addEventListener('pointerdown',outside,true);owner.addEventListener('visibilitychange',hidden);win.addEventListener('blur',dismiss);win.addEventListener('resize',dismiss)
 const parent=panel.value.offsetParent
 if(parent&&win.ResizeObserver){const w=parent.clientWidth,h=parent.clientHeight;observer=new win.ResizeObserver(()=>{if(parent.clientWidth!==w||parent.clientHeight!==h)dismiss()});observer.observe(parent)}
 await nextTick();input.value?.focus({preventScroll:true})
})
onBeforeUnmount(()=>{owner?.removeEventListener('pointerdown',outside,true);owner?.removeEventListener('visibilitychange',hidden);win?.removeEventListener('blur',dismiss);win?.removeEventListener('resize',dismiss);observer?.disconnect()})
</script>
<template>
 <section ref="panel" class="canvas-find" role="search" aria-label="查找当前画布节点" @keydown.stop="key" @keyup.stop @focusout="lost" @pointerdown.stop @click.stop @dblclick.stop @contextmenu.stop @wheel.stop>
  <header><strong>查找当前画布节点</strong><button type="button" aria-label="关闭画布查找" title="Esc" @click="emit('close',true)">×</button></header>
  <input ref="input" v-model="query" role="combobox" aria-label="查找已有节点" placeholder="名称、ID、分类、分组" aria-expanded="true" aria-autocomplete="list" aria-controls="studio-canvas-find-options" :aria-activedescendant="rows.length?indexId(highlight):undefined" maxlength="256" @compositionstart="composing=true" @compositionend="composing=false"/>
  <small role="status" class="find-status">{{rows.length}} / {{props.rows.length}} 个节点 · {{readonly?'当前层只读 · ':''}}↑↓ 选择 · Enter 定位 · Esc 关闭</small>
  <div ref="list" id="studio-canvas-find-options" role="listbox" aria-label="当前画布查找结果" class="find-results">
   <div v-for="(row,i) in rows" :id="indexId(i)" :key="row.id" role="option" :aria-selected="i===highlight" :data-find-node="row.id" class="find-result" @pointerdown.prevent @click="choose(row,$event)"><strong>{{row.label}}</strong><small>{{row.id}}<template v-if="row.category"> · {{row.category}}</template><template v-if="row.groupNames.length"> · {{row.groupNames.join(' / ')}}</template></small></div>
  </div>
  <p v-if="!rows.length" role="status" class="find-empty">{{props.rows.length?'没有匹配的节点':'当前画布没有节点'}}</p>
 </section>
</template>
<style scoped>
.canvas-find{position:absolute;z-index:1000;right:8px;top:8px;width:min(340px,calc(100% - 16px));max-height:calc(100% - 16px);min-width:0;display:flex;flex-direction:column;gap:7px;padding:9px;overflow:auto;overscroll-behavior:contain;touch-action:pan-y;border:1px solid var(--zgy-border,#47515f);border-radius:10px;background:var(--zgy-bg,#252a33);color:var(--zgy-text,#e7ecf4);box-shadow:0 8px 22px #0005;font-size:12px}
header{display:flex;align-items:center;justify-content:space-between;gap:8px}header strong{min-width:0;overflow-wrap:anywhere}button{padding:0 5px;border:0;background:transparent;color:inherit;font:inherit;font-size:18px;cursor:pointer}input{width:100%;min-width:0;padding:7px 8px;border:1px solid var(--zgy-border,#47515f);border-radius:6px;font:inherit;color:inherit;background:var(--zgy-control-bg,#313641)}input:focus-visible,button:focus-visible{outline:2px solid var(--zgy-accent,#80a0ba);outline-offset:-2px}.find-status{line-height:1.4;overflow-wrap:anywhere}.find-results{min-height:0;max-height:230px;overflow:auto;overscroll-behavior:contain;display:flex;flex-direction:column;gap:2px}.find-result{flex:none;display:flex;flex-direction:column;gap:3px;padding:6px 8px;border:1px solid transparent;border-radius:5px;cursor:pointer;overflow-wrap:anywhere}.find-result[aria-selected=true]{border-color:var(--zgy-accent,#80a0ba);background:var(--zgy-control-bg,#45546a)}.find-result:hover{background:var(--zgy-control-bg,#45546a)}.find-result small{font-size:11px;line-height:1.35}.find-empty{margin:4px 0;color:inherit;opacity:.72}
</style>
