<script setup>
// 节点和连线都使用工作区坐标。观察位置只改变父元素的 CSS 变换，
// 不应因此重新生成整张图的插槽、事件或路径。
import {ZGraphNode,ZGraphPort,ZGraphEdge} from '@zgy-ui/vue'
defineProps({
  nodes:Array, edges:Array, enabled:Boolean, busy:Boolean, browsing:Boolean, composing:Boolean,
  composeIds:Array, pendingPort:Object, width:Number, specFor:Function, connected:Function, selection:Object
})
const emit=defineEmits(['open','insert','socket'])
// Kit 的 scale 仅用于增量 drag 参数；selection.move 使用原始指针坐标和按下时的缩放值。
</script>
<template>
 <svg class="wires">
   <ZGraphEdge v-for="e in edges" :key="e.id" :id="e.id" :x1="e.x1" :x2="e.x2" :y1="e.y1" :y2="e.y2"
          :data-insert-edge="enabled?e.id:null" @dblclick.stop="emit('insert',e,$event)" @contextmenu.stop="emit('insert',e,$event)"/>
 </svg>
 <div v-for="n in nodes" :key="n.id" :data-node-id="n.id" class="node-anchor" @dblclick="emit('open',n,$event)">
   <ZGraphNode :id="n.id" :title="specFor(n.ref)?.label||n.ref" :subtitle="specFor(n.ref)?.category" :x="n.x" :y="n.y" :width="width" :selected="composeIds.includes(n.id)" :draggable="!busy&&!browsing&&!composing" @select="(id,e)=>{if(!composing)selection.select(id,e)}" @drag-start="selection.start" @drag="selection.move" @drag-end="selection.finish">
     <label v-if="composing" class="compose-choice" @pointerdown.stop @click.stop><input type="checkbox" :checked="composeIds.includes(n.id)" :disabled="busy" :aria-label="'选择 '+(specFor(n.ref)?.label||n.ref)" @change="!busy && composing && selection.toggle(n.id)"/> 加入复合节点</label>
     <div class="ports"><div class="port-side"><ZGraphPort v-for="p in specFor(n.ref)?.inputs||[]" :key="p.name" :id="p.name" direction="input" :label="p.name" :type-label="p.artifact" :disabled="browsing||composing" :connected="connected(n.id,p.name,'input')" :compatible="pendingPort?.id===n.id&&pendingPort?.port===p.name&&pendingPort?.direction==='input'" @connect-start="(_,event)=>emit('socket',n,p,'input',event)"/></div>
     <div class="port-side"><ZGraphPort v-for="p in specFor(n.ref)?.outputs||[]" :key="p.name" :id="p.name" direction="output" :label="p.name" :type-label="p.artifact" :disabled="browsing||composing" :connected="connected(n.id,p.name,'output')" :compatible="pendingPort?.id===n.id&&pendingPort?.port===p.name&&pendingPort?.direction==='output'" @connect-start="(_,event)=>emit('socket',n,p,'output',event)"/></div></div>
   </ZGraphNode>
 </div>
</template>
