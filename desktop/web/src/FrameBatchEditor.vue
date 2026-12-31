<script setup>
import {computed} from 'vue'
import {parseFrameRangeDraft} from './frameRange.js'
const props=defineProps({scope:Object,draft:Object,disabled:Boolean})
const emit=defineEmits(['update','apply','cancel'])
const parsed=computed(()=>parseFrameRangeDraft(props.draft))
const current=computed(()=>props.scope.selection.mixed?'混合值':props.scope.selection.values[0]===null?'源场景时间范围':props.scope.selection.values[0].join(' – '))
function update(field,e){if(!props.disabled&&e.isTrusted===true)emit('update',{...props.draft,[field]:e.target.value})}
function cancel(e){if(!props.disabled&&e.isTrusted===true){e.preventDefault();e.stopPropagation();emit('cancel')}}
function key(e){if(e.target?.matches?.('input,select')){e.preventDefault();e.stopPropagation()}}
function apply(e){if(!props.disabled&&e.isTrusted===true&&parsed.value.valid)emit('apply')}
</script>
<template>
 <section data-testid="frame-batch-editor" class="frame-batch" @keydown.esc="cancel" @keydown.enter="key">
   <strong>批量时间范围 · {{scope.selection.ids.length}} 个节点</strong>
   <small>当前：{{current}}。仅手动应用，切换选区取消本次提案。</small>
   <select aria-label="批量时间范围来源" :value="draft.mode" :disabled="disabled" @change="update('mode',$event)"><option value="">请选择要应用的时间范围</option><option value="scene">使用源场景时间范围</option><option value="custom">自定义帧范围</option></select>
   <template v-if="draft.mode==='custom'"><label>批量起始帧<input aria-label="批量起始帧" inputmode="numeric" type="text" maxlength="8" :value="draft.start" :disabled="disabled" @input="update('start',$event)"/></label><label>批量结束帧<input aria-label="批量结束帧" inputmode="numeric" type="text" maxlength="8" :value="draft.end" :disabled="disabled" @input="update('end',$event)"/></label></template>
   <small v-if="draft.mode&&!parsed.valid" role="status">{{parsed.error}}</small><small v-else-if="parsed.valid&&parsed.value!==null">共 {{parsed.count.toLocaleString('zh-CN')}} 帧</small>
   <button class="batch-apply" type="button" :disabled="disabled||!parsed.valid" @click="apply">应用到 {{scope.selection.ids.length}} 个节点</button><button type="button" :disabled="disabled" @click="cancel">取消批量设置</button>
 </section>
</template>
<style scoped>.frame-batch{display:flex;flex-direction:column;gap:8px;min-width:0;padding:10px;border:1px solid var(--zgy-soft-border,rgba(145,160,180,.2));border-radius:9px}.frame-batch label{display:flex;flex-direction:column;gap:3px}.frame-batch input,.frame-batch select,.frame-batch button{font:inherit;color:inherit;background:var(--zgy-control-bg,transparent);border:1px solid var(--zgy-border,rgba(145,160,180,.3));border-radius:5px;padding:5px 6px;min-width:0;width:100%}.frame-batch option{color:CanvasText;background:Canvas}.frame-batch button{min-height:30px;cursor:pointer}.frame-batch .batch-apply:not(:disabled){border-color:var(--zgy-accent,#81af9e);background:color-mix(in srgb,var(--zgy-accent,#81af9e) 16%,var(--zgy-control-bg,transparent))}.frame-batch button:not(:disabled):hover{border-color:var(--zgy-accent,#81af9e)}.frame-batch button:disabled{opacity:.46;cursor:default}.frame-batch :is(button,input,select):focus-visible{outline:2px solid var(--zgy-accent,#81af9e);outline-offset:-2px}</style>
