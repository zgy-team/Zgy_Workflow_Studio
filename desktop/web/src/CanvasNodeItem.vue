<script setup>
// 行组件直接订阅当前节点坐标；其它节点的位置变化不会重新执行本节点插槽。
import {computed} from 'vue'
import {ZGraphNode,ZGraphPort} from '@zgy-ui/vue'
const props=defineProps({n:Object,width:Number,selected:Boolean,busy:Boolean,browsing:Boolean,composing:Boolean,pendingPort:Object,specFor:Function,connected:Function,selection:Object})
const spec=computed(()=>props.specFor(props.n.ref))
const emit=defineEmits(['open','socket'])
// Kit >=1.16 emits drag-start only after movement exceeds its threshold.
// Keep the original header pointerdown for Studio's absolute delta calculation.
function rememberOrigin(e){
  props.selection.press(props.n.id,e,!props.busy&&!props.browsing&&!props.composing&&
     e.target?.closest('.zgy-gnode__header')&&!e.target?.closest('button,input,label'))
}
function releaseOrigin(e){props.selection.releasePending(props.n.id,e)}
</script>
<template>
 <div :data-node-id="n.id" class="node-anchor" @pointerdown.capture="rememberOrigin" @pointerup.capture="releaseOrigin" @pointercancel.capture="releaseOrigin" @lostpointercapture.capture="releaseOrigin" @dblclick="emit('open',n,$event)">
   <ZGraphNode :style="{transform:'translate3d('+n.x+'px,'+n.y+'px,0)'}" :id="n.id" :title="spec?.label||n.ref" :subtitle="spec?.category" :x="n.x" :y="n.y" :width="width" :selected="selected" :draggable="!busy&&!browsing&&!composing" @select="(id,e)=>{if(!composing)selection.select(id,e)}" @drag-start="selection.start" @drag="selection.move" @drag-end="selection.finish">
     <label v-if="composing" class="compose-choice" @pointerdown.stop @click.stop><input type="checkbox" :checked="selected" :disabled="busy" :aria-label="'选择 '+(spec?.label||n.ref)" @change="!busy && composing && selection.toggle(n.id)"/> 加入复合节点</label>
     <div class="ports"><div class="port-side"><ZGraphPort v-for="p in spec?.inputs||[]" :key="p.name" :id="p.name" direction="input" :label="p.name" :type-label="p.artifact" :disabled="browsing||composing" :connected="connected(n.id,p.name,'input')" :compatible="pendingPort?.id===n.id&&pendingPort?.port===p.name&&pendingPort?.direction==='input'" @connect-start="(_,event)=>emit('socket',n,p,'input',event)"/></div>
     <div class="port-side"><ZGraphPort v-for="p in spec?.outputs||[]" :key="p.name" :id="p.name" direction="output" :label="p.name" :type-label="p.artifact" :disabled="browsing||composing" :connected="connected(n.id,p.name,'output')" :compatible="pendingPort?.id===n.id&&pendingPort?.port===p.name&&pendingPort?.direction==='output'" @connect-start="(_,event)=>emit('socket',n,p,'output',event)"/></div></div>
   </ZGraphNode>
 </div>
</template>
