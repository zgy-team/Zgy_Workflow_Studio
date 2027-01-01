<script setup>
// Canvas furniture is a Web workspace view, never a workflow node or port.
import {computed,ref,watch,onBeforeUnmount,onMounted} from 'vue'
import CanvasVisualGroup from './CanvasVisualGroup.vue'
import {visualGroupRows} from './visualGroupGeometry.js'
import {currentNotePointer,noteClickScope,suppressNoteClick,noteWindowScope,sameNoteWindow} from './canvasNoteGesture.js'
const props=defineProps({layout:Object,nodes:Array,heights:Object,zoom:Number,enabled:Boolean,revision:String,commit:Function,selection:Object})
const emit=defineEmits(['open','gesture'])
const positions=computed(()=>new Map(props.nodes.map(node=>[node.id,node])))
const groups=computed(previous=>visualGroupRows(props.layout.groups,positions.value,previous))
const heightFor=id=>props.heights[id]
const ghost=ref(null)
let motion=null,skip=null,frame=null
function cancel(){
 if(frame!==null){cancelAnimationFrame(frame);frame=null}
 const m=motion;motion=null;ghost.value=null;if(m)emit('gesture',false)
 if(m)try{if(m.el.hasPointerCapture(m.p))m.el.releasePointerCapture(m.p)}catch{/* native button already retired */}
}
function retire(){
 // Keep the click suppression until the actual trailing click or the next
 // valid pointer press. A keyboard click is never consumed.
 if(motion)skip=noteClickScope(motion)
 cancel()
}
function cancelPointer(e){
 if(currentNotePointer(motion,e)&&(e.type==='pointercancel'||e.type==='lostpointercapture'))retire()
}
function start(note,e){
 if(e.isTrusted!==true||e.button!==0||!e.isPrimary||!props.enabled)return
 const view=noteWindowScope(window)
 if(!view)return
 cancel();skip=null;e.stopPropagation()
 motion={id:note.id,p:e.pointerId,el:e.currentTarget,x:note.x,y:note.y,px:e.clientX,py:e.clientY,z:props.zoom,view}
 emit('gesture',true);motion.el.setPointerCapture(e.pointerId)
}
function move(e){
 const m=motion
 if(!currentNotePointer(m,e))return
 const dx=e.clientX-m.px,dy=e.clientY-m.py
 if(!m.position&&Math.hypot(dx,dy)<4)return
 m.position={id:m.id,x:Math.round(m.x+dx/m.z),y:Math.round(m.y+dy/m.z)}
 if(frame===null)frame=requestAnimationFrame(()=>{frame=null;if(motion===m)ghost.value=m.position})
}
async function finish(e){
 const m=motion
 if(!currentNotePointer(m,e)||e.type!=='pointerup'||e.button!==0)return
 // The resize event may still be queued. Read the window size once at the
 // real terminal event as well, never on pointer-move or an animation frame.
 if(!sameNoteWindow(m.view,window)){retire();return}
 move(e);const pos=m.position
 if(pos)skip=noteClickScope(m)
 cancel()
 if(pos&&(pos.x!==m.x||pos.y!==m.y))props.commit({kind:'move-note',...pos})
}
function openNote(note,e){
 if(suppressNoteClick(skip,note,e)){skip=null;return}
 if(props.enabled)emit('open','note',note)
}
function escape(e){if(e.key==='Escape'&&motion)retire()}
watch(()=>[props.enabled,props.zoom],retire,{flush:'sync'})
onMounted(()=>{window.addEventListener('blur',retire);window.addEventListener('resize',retire);window.addEventListener('keydown',escape)})
onBeforeUnmount(()=>{cancel();window.removeEventListener('blur',retire);window.removeEventListener('resize',retire);window.removeEventListener('keydown',escape)})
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
  @pointerdown="start(n,$event)" @pointermove="move" @pointerup="finish" @pointercancel="cancelPointer" @lostpointercapture="cancelPointer"
  @click.stop="openNote(n,$event)">
  <small>画布注释 · 拖动定位</small><span>{{n.text}}</span>
 </button>
</template>
