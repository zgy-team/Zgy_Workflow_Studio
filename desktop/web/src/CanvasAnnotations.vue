<script setup>
// Canvas furniture is a Web workspace view, never a workflow node or port.
import {computed,ref,watch,onBeforeUnmount,onMounted} from 'vue'
import CanvasVisualGroup from './CanvasVisualGroup.vue'
import {visualGroupRows} from './visualGroupGeometry.js'
const props=defineProps({layout:Object,nodes:Array,heights:Object,zoom:Number,enabled:Boolean,revision:String,commit:Function,selection:Object})
const emit=defineEmits(['open','gesture'])
const positions=computed(()=>new Map(props.nodes.map(node=>[node.id,node])))
const groups=computed(previous=>visualGroupRows(props.layout.groups,positions.value,previous))
const heightFor=id=>props.heights[id]
const ghost=ref(null)
let motion=null,skip='',frame=null
function cancel(){
 if(frame!==null){cancelAnimationFrame(frame);frame=null}
 const m=motion;motion=null;ghost.value=null;if(m)emit('gesture',false)
 if(m?.el.hasPointerCapture(m.p))m.el.releasePointerCapture(m.p)
}
function start(note,e){
 if(e.button!==0||!e.isPrimary||!props.enabled)return
 cancel();skip='';e.stopPropagation()
 motion={id:note.id,p:e.pointerId,el:e.currentTarget,x:note.x,y:note.y,px:e.clientX,py:e.clientY,z:props.zoom}
 emit('gesture',true);motion.el.setPointerCapture(e.pointerId)
}
function move(e){
 const m=motion
 if(!m||m.p!==e.pointerId)return
 const dx=e.clientX-m.px,dy=e.clientY-m.py
 if(!m.position&&Math.hypot(dx,dy)<4)return
 m.position={id:m.id,x:Math.round(m.x+dx/m.z),y:Math.round(m.y+dy/m.z)}
 if(frame===null)frame=requestAnimationFrame(()=>{frame=null;if(motion===m)ghost.value=m.position})
}
async function finish(e){
 const m=motion
 if(!m||m.p!==e.pointerId)return
 move(e);const pos=m.position
 if(pos)skip=m.id
 cancel()
 if(pos&&(pos.x!==m.x||pos.y!==m.y))props.commit({kind:'move-note',...pos})
}
function openNote(note,e){
 if(e.detail!==0&&skip===note.id){skip='';return}
 if(props.enabled)emit('open','note',note)
}
function escape(e){if(e.key==='Escape'&&motion){skip=motion.id;cancel()}}
watch(()=>[props.enabled,props.zoom],cancel,{flush:'sync'})
onMounted(()=>{window.addEventListener('blur',cancel);window.addEventListener('keydown',escape)})
onBeforeUnmount(()=>{cancel();window.removeEventListener('blur',cancel);window.removeEventListener('keydown',escape)})
function notePosition(n){
 const pos=ghost.value?.id===n.id?ghost.value:n
 return {transform:'translate3d('+pos.x+'px,'+pos.y+'px,0)'}
}
</script>
<template>
 <CanvasVisualGroup v-for="{group,members} in groups" :key="group.id" :group="group" :members="members"
  :height-for="heightFor" :enabled="enabled" :selection="selection" @open="(type,row)=>emit('open',type,row)"/>
 <button v-for="n in layout.notes" :key="n.id" type="button" :data-annotation-id="n.id" data-testid="note-label"
  class="canvas-note" :disabled="!enabled" :title="n.text" :aria-label="'编辑注释：'+n.text"
  :style="notePosition(n)"
  @pointerdown="start(n,$event)" @pointermove="move" @pointerup="finish" @pointercancel="cancel" @lostpointercapture="cancel"
  @click.stop="openNote(n,$event)">
  <small>画布注释 · 拖动定位</small><span>{{n.text}}</span>
 </button>
</template>
