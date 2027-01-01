<script setup>
import {computed,ref,watch,onMounted,onBeforeUnmount} from 'vue'
import {minimapViewport,minimapPoint,minimapOutside} from './canvasMinimap.js'
const props=defineProps({model:Object,size:Object,pan:Object,zoom:Number,allowed:Boolean})
const emit=defineEmits(['navigate','close'])
const surface=ref(null),svg=ref(null)
const marker=computed(()=>minimapViewport(props.pan,props.zoom,props.size))
const outside=computed(()=>minimapOutside(props.model,marker.value))
let press=null
function cancel(){const old=press;press=null;if(old)try{if(surface.value?.hasPointerCapture(old.id))surface.value.releasePointerCapture(old.id)}catch{/* retired element */}}
function down(e){
 if(!e.isTrusted||!e.isPrimary||e.button!==0||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||!props.allowed||!props.model||!svg.value||press)return
 const r=svg.value.getBoundingClientRect();if(!minimapPoint(props.model,r,e.clientX,e.clientY))return
 try{surface.value.setPointerCapture(e.pointerId)}catch{return}
 press={id:e.pointerId,x:e.clientX,y:e.clientY,rect:r,model:props.model,size:props.size,pan:props.pan,zoom:props.zoom,invalid:false}
}
function move(e){if(press?.id!==e.pointerId)return;if(!surface.value?.hasPointerCapture(press.id)){cancel();return}if(!(e.buttons&1)||Math.hypot(e.clientX-press.x,e.clientY-press.y)>=4)press.invalid=true}
function up(e){
 const p=press;if(!p||e.pointerId!==p.id)return
 const valid=surface.value?.hasPointerCapture(p.id)===true&&e.isTrusted&&e.isPrimary&&e.button===0&&props.allowed&&!p.invalid&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey&&Math.hypot(e.clientX-p.x,e.clientY-p.y)<4&&p.model===props.model&&p.size===props.size&&p.pan===props.pan&&p.zoom===props.zoom
 cancel();if(!valid)return
 const point=minimapPoint(p.model,p.rect,e.clientX,e.clientY);if(point)emit('navigate',point,p.model)
}
function keyboard(e){
 if(!e.isTrusted||e.isComposing||e.keyCode===229||e.repeat||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return
 if(e.key==='Escape'){e.preventDefault();cancel();emit('close');return}
 if(e.key==='Enter'||e.key===' '){e.preventDefault();if(props.allowed&&props.model&&!press)emit('navigate',{x:props.model.x+props.model.w/2,y:props.model.y+props.model.h/2},props.model)}
}
function visibility(){if(document.hidden)cancel()}
watch(()=>[props.model,props.size,props.pan,props.zoom,props.allowed],cancel,{flush:'sync'})
onMounted(()=>{window.addEventListener('blur',cancel);window.addEventListener('resize',cancel);document.addEventListener('visibilitychange',visibility)})
onBeforeUnmount(()=>{cancel();window.removeEventListener('blur',cancel);window.removeEventListener('resize',cancel);document.removeEventListener('visibilitychange',visibility)})
</script>
<template>
 <section class="canvas-minimap" data-testid="canvas-minimap" aria-label="当前画布小地图" @pointerdown.stop.prevent @pointermove.stop @pointerup.stop @pointercancel.stop @lostpointercapture.stop @click.stop @dblclick.stop.prevent @contextmenu.stop.prevent @wheel.stop.prevent @keydown.stop @keyup.stop>
   <button ref="surface" type="button" class="minimap-surface" :disabled="!allowed||!model" aria-label="小地图：点击定位，键盘 Enter 或空格回到节点中心，Esc 收起" title="点击定位 · Enter 回到节点中心 · Esc 收起（不支持拖动）" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="cancel" @lostpointercapture="cancel" @keydown="keyboard" @blur="cancel">
     <svg v-if="model" ref="svg" data-testid="canvas-minimap-map" :viewBox="`${model.x} ${model.y} ${model.w} ${model.h}`" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
       <path :d="model.path" class="minimap-nodes"/>
       <rect v-if="marker" data-testid="canvas-minimap-viewport" class="minimap-view" :x="marker.x" :y="marker.y" :width="marker.w" :height="marker.h"/>
     </svg>
     <span v-else class="minimap-empty">当前无节点或尚未就绪</span>
   </button>
   <small>{{outside?'视野在图外 · 点击返回':'小地图 · 点击定位'}}</small>
 </section>
</template>
<style scoped>
.canvas-minimap{position:absolute;right:8px;bottom:8px;z-index:7;width:176px;height:108px;display:flex;flex-direction:column;overflow:hidden;box-sizing:border-box;border:1px solid var(--zgy-border,#47515f);border-radius:9px;background:var(--zgy-bg,#252a33);color:var(--zgy-text,#e7ecf4);touch-action:none;user-select:none}
.minimap-surface{position:relative;display:block;flex:1;min-height:0;width:100%;padding:0;border:0;background:transparent;color:inherit;cursor:crosshair;overflow:hidden}
.minimap-surface:focus-visible{outline:2px solid var(--zgy-accent,#81af9e);outline-offset:-2px}
.minimap-surface:disabled{cursor:default}.minimap-surface svg{display:block;width:100%;height:100%;overflow:hidden;pointer-events:none}.minimap-nodes{fill:var(--zgy-muted,#8396a9);fill-opacity:.65}.minimap-view{fill:var(--zgy-focus-ring,#81af9e24);stroke:var(--zgy-accent,#81af9e);stroke-width:1.5;vector-effect:non-scaling-stroke}.canvas-minimap small{flex:none;padding:3px 5px;font:inherit;font-size:10px;line-height:14px;text-align:center;white-space:nowrap;opacity:.8}.minimap-empty{font-size:11px;opacity:.7}
</style>
