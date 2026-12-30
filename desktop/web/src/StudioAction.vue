<script setup>
import {ZButton} from '@zgy-ui/vue'
const props=defineProps({disabled:Boolean,blocked:Boolean,native:Boolean})
const emit=defineEmits(['click'])
function activate(event){
  if(props.disabled||props.blocked){event?.preventDefault();event?.stopPropagation();return}
  emit('click',event)
}
</script>
<template>
  <component :is="native?'button':ZButton" :type="'button'" :disabled="disabled"
    :aria-disabled="blocked&&!disabled?'true':undefined"
    :data-save-blocked="blocked&&!disabled?'true':undefined" @click="activate">
    <slot/>
  </component>
</template>
