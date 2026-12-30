<script setup>
import {nextTick,onMounted,ref} from 'vue'
const props=defineProps({draft:Object,busy:Boolean})
const emit=defineEmits(['submit','cancel','remove'])
const dialog=ref(null),input=ref(null),value=ref(props.draft.value)
const group=props.draft.type==='group'
onMounted(async()=>{dialog.value.showModal();await nextTick();input.value.focus()})
function protectTextHistory(event){
 if(event.isComposing||event.altKey||!(event.ctrlKey||event.metaKey))return
 if(!['z','y'].includes(event.key.toLowerCase()))return
 // Chromium may undo the most recently edited textarea even when a
 // button has focus. Only allow native text history inside an editor.
 if(!event.target?.closest?.('input,textarea,[contenteditable=true]'))event.preventDefault()
}
function submit(){if(!props.busy&&value.value.trim())emit('submit',value.value.trim())}
</script>
<template>
 <dialog ref="dialog" class="annotation-editor" aria-labelledby="annotation-heading" @cancel.prevent="!busy&&emit('cancel')" @keydown="protectTextHistory">
  <form @submit.prevent="submit">
   <small>画布标注</small>
   <h3 id="annotation-heading">{{draft.existing?'编辑':'创建'}}{{group?'可视分组':'注释'}}</h3>
   <label>{{group?'分组名称':'注释内容'}}
    <input v-if="group" ref="input" v-model="value" data-testid="annotation-input" maxlength="80" :disabled="busy"/>
    <textarea v-else ref="input" v-model="value" data-testid="annotation-input" maxlength="1000" rows="5" :disabled="busy"/>
   </label>
   <p>{{group?'分组随成员的位置调整；仅用于整理画布，不封装节点。':'注释只保存在这个 Web 草稿，不参与执行或导出的工作流 JSON。'}}</p>
   <p v-if="draft.error" class="warning" role="alert">{{draft.error}}</p>
   <footer><button v-if="draft.existing" type="button" class="remove" data-testid="annotation-remove" :disabled="busy" @click="emit('remove')">移除{{group?'分组':'注释'}}</button>
   <button type="button" data-testid="annotation-cancel" :disabled="busy" @click="emit('cancel')">取消</button>
   <button type="submit" data-testid="annotation-save" :disabled="busy||!value.trim()">保存</button></footer>
  </form>
 </dialog>
</template>
