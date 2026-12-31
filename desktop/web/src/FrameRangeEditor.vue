<script setup>
import {computed,ref} from 'vue'
import {frameRangeDraft,isFrameRangeDraft,parseFrameRangeDraft} from './frameRange.js'
const props=defineProps({value:{default:null},draft:Object,scope:Object,readonly:Boolean,disabled:Boolean})
const emit=defineEmits(['draft','commit','cancel'])
const root=ref(null)
const local=computed(()=>isFrameRangeDraft(props.draft)?props.draft:frameRangeDraft(props.value))
const parsed=computed(()=>parseFrameRangeDraft(local.value))
function update(field,e){
 if(props.disabled||props.readonly||e.isTrusted!==true)return
 emit('draft',props.scope,{...local.value,[field]:e.target.value,blocked:false})
}
function commit(){
 if(!props.disabled&&!props.readonly&&props.draft&&!local.value.blocked)emit('commit',props.scope,props.draft)
}
function exit(e){
 if(!e.isTrusted||!root.value||root.value.contains(e.relatedTarget))return
 if(e.relatedTarget){commit();return}
 const el=root.value,scope=props.scope,draft=props.draft
 // Null relatedTarget may mean a native control focus transition or OS blur.
 // A microtask can distinguish actual focus within the compound editor.
 queueMicrotask(()=>{if(!el.contains(el.ownerDocument.activeElement)&&el.ownerDocument.hasFocus()&&
   draft&&!draft.blocked)emit('commit',scope,draft)})
}
function key(e){
 if(!e.isTrusted||e.isComposing||e.keyCode===229||props.readonly||props.disabled)return
 if(e.key==='Escape'){e.preventDefault();e.stopPropagation();emit('cancel',props.scope);return}
 if(e.key==='Enter'&&e.target?.matches?.('input')){e.preventDefault();e.stopPropagation();commit()}
}
</script>
<template>
 <div ref="root" class="frame-range-editor" data-testid="frame-range-editor" @focusout="exit" @keydown="key">
   <template v-if="!readonly">
    <select aria-label="时间范围来源" :value="local.mode" :disabled="disabled" @change="update('mode',$event)">
      <option value="scene">使用源场景时间范围</option><option value="custom">自定义帧范围</option>
    </select>
    <div v-if="local.mode==='custom'" class="frame-range-fields">
      <label>起始帧<input aria-label="起始帧" type="text" inputmode="numeric" maxlength="8" :disabled="disabled" :value="local.start" @input="update('start',$event)"/></label>
      <label>结束帧<input aria-label="结束帧" type="text" inputmode="numeric" maxlength="8" :disabled="disabled" :value="local.end" @input="update('end',$event)"/></label>
    </div>
   </template>
   <p v-else class="frame-range-readonly">{{local.mode==='scene'?'使用源场景时间范围':'自定义 '+local.start+' 至 '+local.end}}</p>
   <small v-if="local.blocked" role="status" class="frame-range-error">上次保存未确认，请重新读取并核对，修改后才会再次保存。</small>
   <small v-else-if="!parsed.valid" role="status" class="frame-range-error">{{parsed.error}}</small>
   <small v-else-if="parsed.value===null">运行时解析场景播放范围；后台读取源场景，不读取当前打开的其它场景。</small>
   <small v-else>共 {{parsed.count.toLocaleString('zh-CN')}} 帧（包含起止帧）</small>
 </div>
</template>
<style scoped>
.frame-range-editor{display:flex;flex-direction:column;gap:6px;min-width:0}.frame-range-editor select,.frame-range-fields input{font:inherit;color:inherit;background:var(--zgy-control-bg,transparent);border:1px solid var(--zgy-border,rgba(145,160,180,.3));border-radius:5px;padding:5px 6px;min-width:0;width:100%}
.frame-range-editor select option{color:CanvasText;background:Canvas}.frame-range-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}.frame-range-fields label{display:flex;flex-direction:column;gap:3px}.frame-range-error{color:var(--zgy-warning,#efbe7c)}.frame-range-readonly{margin:0}
</style>
