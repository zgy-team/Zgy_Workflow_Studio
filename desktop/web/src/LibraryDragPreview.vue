<script setup>
import {computed} from 'vue'
// The stable raw state box is deliberately read inside this render boundary.
// Ghost position/text changes do not subscribe the canvas shell to each frame.
const props=defineProps({state:{type:Object,required:true}})
const libraryPreview=computed(()=>props.state.preview.value)
</script>
<template>
<div v-if="libraryPreview" data-testid="library-drag-preview" class="library-drag-preview" :class="{'invalid':!libraryPreview.valid,'checking':libraryPreview.phase==='dwell'||libraryPreview.phase==='checking'}"
  :data-drop-mode="libraryPreview.mode" :data-wire-phase="libraryPreview.phase" :style="libraryPreview.style" aria-hidden="true">
  <strong>{{libraryPreview.label}}</strong><small>{{libraryPreview.mode==='wire'?(libraryPreview.phase==='ready'?'释放插入':libraryPreview.phase==='dwell'||libraryPreview.phase==='checking'?'正在核对兼容端口…':'此连线无法直接插入'):libraryPreview.valid?'释放添加':'此处无法放置'}}</small>
</div>
</template>
