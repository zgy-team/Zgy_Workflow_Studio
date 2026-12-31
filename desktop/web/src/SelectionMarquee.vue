<script setup>
import {computed} from 'vue'
// A stable raw presentation state avoids subscribing the shell's theme slot
// to every pointer-frequency rectangle without changing the selection actor.
const props=defineProps({state:{type:Object,required:true}})
const marquee=computed(()=>props.state.rectangle.value)
</script>
<template>
<i v-if="marquee" class="selection-marquee" aria-hidden="true" :style="{left:marquee.left+'px',top:marquee.top+'px',width:marquee.width+'px',height:marquee.height+'px'}"/>
</template>
