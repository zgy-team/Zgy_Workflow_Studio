<script setup>
// Group decoration, not an editable node: observe only this group's members.
import {computed} from 'vue'
import {visualGroupStyle} from './visualGroupGeometry.js'
const props=defineProps({group:Object,members:Array,heightFor:Function,enabled:Boolean})
const emit=defineEmits(['open'])
const style=computed(previous=>visualGroupStyle(props.members,props.heightFor,previous))
</script>
<template>
 <div class="visual-group" :style="style" :data-annotation-id="group.id">
  <button type="button" data-testid="group-label" :disabled="!enabled" @click.stop="emit('open','group',group)" :title="'编辑分组：'+group.title">{{group.title}} <small>{{group.nodeIds.length}}</small></button>
 </div>
</template>
