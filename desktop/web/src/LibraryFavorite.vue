<script setup>
defineProps({module:Object,source:String,pressed:Boolean})
defineEmits(['toggle'])
</script>
<template>
  <button type="button" class="library-star" :data-favorite-ref="module.ref" :data-source="source" :aria-pressed="pressed"
    :title="(pressed?'取消收藏 ':'收藏 ')+module.label" :aria-label="(pressed?'取消收藏 ':'收藏 ')+module.label"
    @dblclick.stop @click.stop="$emit('toggle',module,source)">{{pressed?'★':'☆'}}</button>
</template>
<style scoped>
.library-star{flex:none;background:transparent;border:0;border-radius:5px;min-width:24px;min-height:28px;color:inherit;font-size:16px;cursor:pointer}
.library-star:hover,.library-star[aria-pressed=true]{color:var(--z-accent,currentColor);background:rgba(140,150,160,.14)}
</style>
