<script setup>
// 节点和连线都使用工作区坐标。观察位置只改变父元素的 CSS 变换，
// 不应因此重新生成整张图的插槽、事件或路径。
import {computed} from 'vue'
import CanvasNodeItem from './CanvasNodeItem.vue'
import CanvasEdgeItem from './CanvasEdgeItem.vue'
import {relatedCanvasEdges} from './wireVisibility.js'
const props=defineProps({
  nodes:Array, edges:Array, enabled:Boolean, busy:Boolean, browsing:Boolean, composing:Boolean,
  composeIds:Array, selectedEdgeKey:String, libraryEdgeKey:String, pendingPort:Object, width:Number, specFor:Function, connected:Function, selection:Object,
  focusWires:Boolean, activeWireVisibility:Object
})
const selected=computed(()=>new Set(props.composeIds))
// This computed is never read by default/all mode. It subscribes only to
// immutable endpoint identities and selection, not reactive x1/y1/x2/y2.
const visibleEdges=computed(()=>relatedCanvasEdges(props.edges,selected.value,props.pendingPort?.id,props.selectedEdgeKey,props.activeWireVisibility))
const emit=defineEmits(['open','insert','socket','select-edge'])
// Kit 的 scale 仅用于增量 drag 参数；selection.move 使用原始指针坐标和按下时的缩放值。
</script>
<template>
 <svg class="wires">
   <CanvasEdgeItem v-for="e in focusWires?visibleEdges:edges" :key="e.key" :e="e" :enabled="enabled" :selected="selectedEdgeKey===e.key" :highlighted="libraryEdgeKey===e.key" @insert="(line,event)=>emit('insert',line,event)" @select="(line,event)=>emit('select-edge',line,event)"/>
 </svg>
 <CanvasNodeItem v-for="n in nodes" :key="n.id" :n="n" :width="width" :selected="selected.has(n.id)"
    :busy="busy" :browsing="browsing" :composing="composing" :pending-port="pendingPort?.id===n.id?pendingPort:null"
    :spec-for="specFor" :connected="connected" :selection="selection"
    @open="(node,event)=>emit('open',node,event)" @socket="(node,port,dir,event)=>emit('socket',node,port,dir,event)"/>
</template>
