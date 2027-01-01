<script setup>
import {computed,ref} from 'vue'
const props=defineProps({kind:String,value:{required:true},testId:String})
const expanded=ref(false)
const content=computed(()=>JSON.stringify(props.value))
const long=computed(()=>content.value.length>240)
function toggle(e){if(e.isTrusted===true)expanded.value=!expanded.value}
</script>
<template>
 <div class="formal-value">
   <button v-if="long" type="button" :aria-expanded="expanded" @click="toggle">{{expanded?'收起完整值':'展开完整值'}} <small>· {{kind}}</small></button>
   <code v-if="!long||expanded" :data-testid="testId" tabindex="0">{{content}}</code>
 </div>
</template>
<style scoped>
.formal-value{display:grid;gap:3px;min-width:0}
.formal-value code{display:block;font:inherit;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;cursor:text}
.formal-value button{border:1px solid var(--zgy-soft-border,#53606f);border-radius:5px;background:transparent;color:inherit;padding:4px 6px;font:inherit;text-align:left;cursor:pointer}
.formal-value :is(button,code):focus-visible{outline:1px solid var(--zgy-accent,#81af9e)}
</style>
