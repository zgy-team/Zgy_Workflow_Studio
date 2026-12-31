<script setup>
// 坐标由此行订阅；拖动仅更新相邻的线段。
import {ZGraphEdge} from '@zgy-ui/vue'
defineProps({e:Object,enabled:Boolean,selected:Boolean,highlighted:Boolean})
const emit=defineEmits(['insert','select'])
</script>
<template>
   <ZGraphEdge :id="e.id" :x1="e.x1" :x2="e.x2" :y1="e.y1" :y2="e.y2"
          :data-edge-source="e.link.source" :data-edge-output="e.link.output" :data-edge-target="e.link.target" :data-edge-input="e.link.input"
          :data-insert-edge="enabled?e.id:null" :selected="selected" :highlighted="highlighted" @select="(_,event)=>emit('select',e,event)" @dblclick.stop="emit('insert',e,$event)" @contextmenu.stop="emit('insert',e,$event)"/>
</template>
