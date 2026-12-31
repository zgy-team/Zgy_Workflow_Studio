<script setup>
// Group decoration, not an editable node: observe only this group's members.
import {computed} from 'vue'
import {visualGroupStyle} from './visualGroupGeometry.js'
const props=defineProps({group:Object,members:Array,heightFor:Function,enabled:Boolean,selection:Object})
const emit=defineEmits(['open'])
const style=computed(previous=>visualGroupStyle(props.members,props.heightFor,previous))
function open(e){
 if(!props.selection.suppressGroupClick(props.group,e))emit('open','group',props.group)
}
</script>
<template>
 <div class="visual-group" :style="style" :data-annotation-id="group.id">
  <button type="button" data-testid="group-label" :disabled="!enabled" @pointerdown="selection.groupPress(group,$event)" @pointermove="selection.groupMove(group,$event)"
   @pointerup="selection.groupRelease(group,$event)" @pointercancel="selection.groupCaptureLost(group,$event)"
   @lostpointercapture="selection.groupCaptureLost(group,$event)" @click.stop="open" :title="group.title+' · 点击编辑，拖动移动组内节点'">{{group.title}} <small>{{group.nodeIds.length}}</small></button>
 </div>
</template>
