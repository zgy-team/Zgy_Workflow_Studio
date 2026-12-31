<script setup>
import {ref,onMounted,nextTick,onBeforeUnmount} from 'vue'
const props=defineProps({point:Object,items:Array})
const emit=defineEmits(['activate','close'])
const menu=ref(null)
let owner,win,observer
function focusAt(i){const rows=[...menu.value.querySelectorAll('button:not(:disabled)')];if(rows.length){const target=rows[(i+rows.length)%rows.length];rows.forEach(b=>b.tabIndex=b===target?0:-1);target.focus({preventScroll:true});const m=menu.value.getBoundingClientRect(),r=target.getBoundingClientRect()
 if(r.top<m.top+menu.value.clientTop)menu.value.scrollTop+=r.top-m.top-menu.value.clientTop
 else if(r.bottom>m.top+menu.value.clientTop+menu.value.clientHeight)menu.value.scrollTop+=r.bottom-m.top-menu.value.clientTop-menu.value.clientHeight}}
function key(e){
 if(e.isComposing||e.keyCode===229)return
 // A menu has its own keyboard scope. Invoke the captured enabled command
 // using this genuine KeyboardEvent; no synthetic click or second actor.
 if(e.isTrusted&&(e.ctrlKey||e.metaKey)&&!e.altKey&&!e.shiftKey&&e.target===document.activeElement&&menu.value?.contains(e.target)){
   const id={c:'copy',d:'duplicate'}[e.key.toLowerCase()]
   if(id){e.preventDefault();e.stopPropagation();if(!e.repeat&&props.items.some(item=>item.id===id&&!item.disabled))emit('activate',id,e);return}
 }
 if(e.key==='Tab')return // native sequential focus; focusout closes without restoring
 if(e.key==='Escape'){e.preventDefault();e.stopPropagation();emit('close',true);return}
 if(!['ArrowDown','ArrowUp','Home','End'].includes(e.key))return
 e.preventDefault();e.stopPropagation()
 const rows=[...menu.value.querySelectorAll('button:not(:disabled)')],i=rows.indexOf(document.activeElement)
 focusAt(e.key==='Home'?0:e.key==='End'?rows.length-1:i+(e.key==='ArrowDown'?1:-1))
}
function dismiss(){emit('close',false)}
function hidden(){if(owner.hidden)dismiss()}
function outside(e){if(!menu.value?.contains(e.target))emit('close',false)}
function lost(e){if(e.relatedTarget&&!menu.value?.contains(e.relatedTarget))emit('close',false)}
onMounted(async()=>{owner=menu.value.ownerDocument;owner.addEventListener('pointerdown',outside,true);owner.addEventListener('visibilitychange',hidden);win=owner.defaultView;win.addEventListener('blur',dismiss);win.addEventListener('resize',dismiss);await nextTick();if(!menu.value)return
 const box=menu.value.getBoundingClientRect(),parent=menu.value.offsetParent
 if(parent){menu.value.style.left=Math.max(4,Math.min(props.point.x,parent.clientWidth-box.width-4))+'px';menu.value.style.top=Math.max(4,Math.min(props.point.y,parent.clientHeight-box.height-4))+'px'}
 focusAt(0)
 if(parent&&win.ResizeObserver){let w=parent.clientWidth,h=parent.clientHeight;observer=new win.ResizeObserver(()=>{if(parent.clientWidth!==w||parent.clientHeight!==h)dismiss()});observer.observe(parent)}
})
onBeforeUnmount(()=>{owner?.removeEventListener('pointerdown',outside,true);owner?.removeEventListener('visibilitychange',hidden);win?.removeEventListener('blur',dismiss);win?.removeEventListener('resize',dismiss);observer?.disconnect()})
</script>
<template>
 <div ref="menu" class="node-context-menu" role="menu" aria-label="节点操作" :style="{left:point.x+'px',top:point.y+'px'}" @keydown.stop="key" @focusout="lost" @pointerdown.stop @click.stop @wheel.stop @contextmenu.prevent.stop>
  <button v-for="item in items" :key="item.id" type="button" role="menuitem" tabindex="-1" :disabled="item.disabled" :title="item.title" :aria-keyshortcuts="item.keyShortcut" :data-testid="'node-menu-'+item.id" :class="{danger:item.id==='delete'}" @click="emit('activate',item.id,$event)"><span>{{item.label}}</span><small v-if="item.shortcut">{{item.shortcut}}</small></button>
 </div>
</template>
<style scoped>
.node-context-menu{position:absolute;z-index:1000;padding:5px;width:min(204px,calc(100% - 8px));min-width:0;max-width:calc(100% - 8px);max-height:calc(100% - 8px);overflow:auto;box-sizing:border-box;border:1px solid var(--zgy-border,#47515f);background:var(--zgy-bg,#252a33);color:var(--zgy-text,#e7ecf4);border-radius:10px;box-shadow:0 8px 22px #0005}
button{display:flex;gap:18px;justify-content:space-between;align-items:center;width:100%;padding:9px 11px;background:transparent;color:inherit;border:0;border-radius:5px;text-align:left;font:inherit;font-size:12px;cursor:pointer}
button span{min-width:0;overflow-wrap:anywhere}button:hover,button:focus-visible{background:var(--zgy-control-bg,#45546a);outline:1px solid var(--zgy-accent,#80a0ba)}
button:disabled{opacity:.45;cursor:default}small{opacity:.7;color:inherit}.danger{color:var(--zgy-danger,#d99090)}
</style>
