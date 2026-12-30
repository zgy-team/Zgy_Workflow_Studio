<script setup>
// 坐标由此行订阅；拖动仅更新相邻的线段。
import {ZGraphEdge} from '@zgy-ui/vue'
defineProps({e:Object,enabled:Boolean})
const emit=defineEmits(['insert'])
</script>
<template>
   <ZGraphEdge :id="e.id" :x1="e.x1" :x2="e.x2" :y1="e.y1" :y2="e.y2"
          :data-insert-edge="enabled?e.id:null" @dblclick.stop="emit('insert',e,$event)" @contextmenu.stop="emit('insert',e,$event)"/>
</template>
