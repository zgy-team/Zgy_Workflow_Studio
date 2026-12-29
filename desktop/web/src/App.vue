<script setup>
import {computed, nextTick, onMounted, onBeforeUnmount, ref} from 'vue'
import {ZThemeProvider,ZButton,ZBadge,ZGraphNode,ZGraphPort,ZGraphEdge,ZSearchField,ZSelect,ZCard} from '@zgy-ui/vue'
import data from './snapshot.json'
import kit from '../kit-lock.json'
import UpdateManager from './UpdateManager.vue'
const host=ref('maya'), theme=ref('liquid-dark'), search=ref(''), active=ref(''), graph=ref(null), selected=ref(''), page=ref('graph'), zoom=ref(1), pan=ref({x:36,y:40}), viewport=ref(null), workspace=ref(null)
const nativeHost=Boolean(window.__TAURI__?.core?.invoke)
const catalog=new Map(data.modules.map(m=>[m.ref,m]))
const choices=computed(()=>data.templates.filter(t=>t.host===host.value))
const filtered=computed(()=>data.modules.filter(m=>(m.hosts.length===0||m.hosts.includes(host.value))&&[m.label,m.ref,m.category].join(' ').toLowerCase().includes(search.value.toLowerCase())))
const current=computed(()=>graph.value?.nodes.find(n=>n.id===selected.value))
const selectedSpec=computed(()=>current.value?catalog.get(current.value.ref):null)
const width=248
const edges=ref([])
let observer, frame=0, drag=null, nativeReady=false
function load(id){
  const t=data.templates.find(x=>x.id===id);if(!t)return
  graph.value=JSON.parse(JSON.stringify(t.graph));active.value=id;selected.value=graph.value.nodes[0]?.id||'';zoom.value=1;pan.value={x:36,y:40};nextTick(fit)
}
function switchHost(value){host.value=value;load(data.templates.find(t=>t.host===value)?.id)}
function move(id,delta){const n=graph.value.nodes.find(n=>n.id===id);if(n){n.x+=delta.dx;n.y+=delta.dy;scheduleEdges()}}
function scheduleEdges(){if(frame)return;frame=requestAnimationFrame(()=>{frame=0;measureEdges()})}
function measureEdges(){
 if(!workspace.value||!graph.value)return
 const root=workspace.value.getBoundingClientRect(), sockets=new Map()
 workspace.value.querySelectorAll('[data-node-id]').forEach(el=>{
   el.querySelectorAll('[data-port-id]').forEach(port=>{
     const socket=port.querySelector('button');if(!socket)return;const r=socket.getBoundingClientRect()
     sockets.set(el.dataset.nodeId+'|'+port.dataset.portDirection+'|'+port.dataset.portId,{x:(r.left+r.width/2-root.left)/zoom.value,y:(r.top+r.height/2-root.top)/zoom.value})
   })
 })
 edges.value=graph.value.edges.flatMap((e,i)=>{
   const a=sockets.get(e.source+'|output|'+e.output),b=sockets.get(e.target+'|input|'+e.input)
   return a&&b?[{id:'edge-'+i,x1:a.x,y1:a.y,x2:b.x,y2:b.y}]:[]
 })
 if(!nativeReady && window.__TAURI__?.core?.invoke && graph.value.nodes.length===4 && edges.value.length===5){
   nativeReady=true
   nextTick(()=>window.__TAURI__.core.invoke('studio_ready',{
     productVersion:data.productVersion,kitVersion:kit.version,
     nodes:workspace.value.querySelectorAll('.zgy-gnode').length,
     edges:workspace.value.querySelectorAll('.zgy-gedge').length
   }).catch(e=>{nativeReady=false;console.error('Native readiness:',e)}))
 }
}
function fit(){
 if(!viewport.value||!graph.value)return
 const x=Math.max(...graph.value.nodes.map(n=>n.x+width)),y=Math.max(...graph.value.nodes.map(n=>n.y+210))
 const minX=Math.min(0,...graph.value.nodes.map(n=>n.x)),minY=Math.min(0,...graph.value.nodes.map(n=>n.y))
 const rect=viewport.value.getBoundingClientRect()
 zoom.value=Math.max(.25,Math.min(1,(rect.width-65)/(x-minX),(rect.height-65)/(y-minY)))
 pan.value={x:Math.max(32,(rect.width-(x-minX)*zoom.value)/2)-minX*zoom.value,y:Math.max(32,(rect.height-(y-minY)*zoom.value)/2)-minY*zoom.value};nextTick(scheduleEdges)
}
function wheel(e){const r=viewport.value.getBoundingClientRect(),px=e.clientX-r.left,py=e.clientY-r.top,old=zoom.value
 const z=Math.max(.25,Math.min(2.5,old*Math.exp(-e.deltaY*.0015)))
 pan.value={x:px-(px-pan.value.x)*z/old,y:py-(py-pan.value.y)*z/old};zoom.value=z;nextTick(scheduleEdges)}
function startPan(e){if(e.button!==1&&!(e.button===0&&e.target===viewport.value))return;e.preventDefault();drag={x:e.clientX,y:e.clientY,px:pan.value.x,py:pan.value.y};viewport.value.setPointerCapture(e.pointerId)}
function movePan(e){if(drag)pan.value={x:drag.px+e.clientX-drag.x,y:drag.py+e.clientY-drag.y}}
function endPan(){drag=null}
function exportGraph(){
 const a=document.createElement('a');const url=URL.createObjectURL(new Blob([JSON.stringify(graph.value,null,2)],{type:'application/json'}));a.href=url;a.download=active.value+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function connected(id,port,dir){return graph.value.edges.some(e=>dir==='input'?e.target===id&&e.input===port:e.source===id&&e.output===port)}
onMounted(()=>{observer=new ResizeObserver(scheduleEdges);observer.observe(viewport.value);load(choices.value[0].id);if(nativeHost)setTimeout(()=>{if(!nativeReady)measureEdges()},250)})
onBeforeUnmount(()=>{observer?.disconnect();cancelAnimationFrame(frame)})
</script>
<template>
<ZThemeProvider :theme="theme">
<div class="studio-shell">
  <header class="topbar"><div class="brand-mark">Z</div><div class="brand"><strong>Workflow Studio</strong><small>{{data.productVersion}} · {{nativeHost?'原生桌面':'Web 预览'}}</small></div><div class="spacer"/>
  <ZSelect :model-value="host" :options="[{value:'maya',label:'Maya'},{value:'blender',label:'Blender'}]" @update:model-value="switchHost"/>
  <ZSelect v-model="theme" :options="[{value:'liquid-dark',label:'液态玻璃'},{value:'daiqing-dark',label:'黛青 · 扁平'},{value:'heritage',label:'国风 · 扁平'}]"/>
  <ZButton @click="page=page==='updates'?'graph':'updates'">更新管理</ZButton></header>
  <div v-show="page==='graph'" class="workbench">
    <aside class="library pane"><div class="pane-heading"><small>WORKSPACE</small><h2>工作流</h2></div>
      <div class="templates"><button v-for="t in choices" :key="t.id" :class="{active:active===t.id}" @click="load(t.id)"><span>{{t.name}}</span><small>{{t.nodes}} 节点</small></button></div>
      <div class="pane-heading"><small>MODULES</small><h2>基础节点 <ZBadge>{{filtered.length}}</ZBadge></h2></div>
      <ZSearchField v-model="search" placeholder="搜索节点"/>
      <div class="module-list"><div v-for="m in filtered" :key="m.ref" class="module-row"><span class="module-dot"/><div><strong>{{m.label}}</strong><small>{{m.category}} · {{m.inputs.length}}入 / {{m.outputs.length}}出</small></div></div></div>
    </aside>
    <main class="canvas-pane"><div class="canvas-toolbar"><div><small>{{host.toUpperCase()}}</small><strong>{{graph?.name}}</strong></div><div class="spacer"/><ZButton @click="fit">适应画布</ZButton><ZButton @click="exportGraph">导出布局 JSON</ZButton></div>
    <div ref="viewport" class="viewport" @wheel.prevent="wheel" @pointerdown="startPan" @pointermove="movePan" @pointerup="endPan" @pointercancel="endPan">
      <div v-if="graph" ref="workspace" class="workspace" :style="{transform:'translate('+pan.x+'px,'+pan.y+'px) scale('+zoom+')'}">
        <svg class="wires"><ZGraphEdge v-for="e in edges" :key="e.id" v-bind="e"/></svg>
        <div v-for="n in graph.nodes" :key="n.id" :data-node-id="n.id" class="node-anchor">
          <ZGraphNode :id="n.id" :title="catalog.get(n.ref)?.label||n.ref" :subtitle="catalog.get(n.ref)?.category" :x="n.x" :y="n.y" :width="width" :scale="zoom" :selected="selected===n.id" @select="selected=n.id" @drag-start="selected=n.id" @drag="move">
            <div class="ports"><div class="port-side"><ZGraphPort v-for="p in catalog.get(n.ref)?.inputs||[]" :key="p.name" :id="p.name" direction="input" :label="p.name" :type-label="p.artifact" :connected="connected(n.id,p.name,'input')"/></div>
            <div class="port-side"><ZGraphPort v-for="p in catalog.get(n.ref)?.outputs||[]" :key="p.name" :id="p.name" direction="output" :label="p.name" :type-label="p.artifact" :connected="connected(n.id,p.name,'output')"/></div></div>
          </ZGraphNode>
        </div>
      </div>
    </div><footer class="canvas-footer">中键平移 · 滚轮缩放 · 拖动节点调整布局 <span>{{Math.round(zoom*100)}}%</span></footer></main>
    <aside class="inspector pane"><div class="pane-heading"><small>INSPECTOR</small><h2>节点属性</h2></div>
      <template v-if="current&&selectedSpec"><ZCard :title="selectedSpec.label"><p class="muted">{{selectedSpec.description}}</p><small class="ref-label">{{current.ref}}</small></ZCard>
      <div class="property" v-for="p in selectedSpec.parameters" :key="p.key"><label>{{p.label||p.key}}</label><code>{{JSON.stringify(current.params[p.key]??null)}}</code><small>{{p.description}}</small></div>
      <p class="muted">迁移预览：真实模板和参数只读，节点布局可调整。执行与保存到正式工作流库尚未接入。</p></template>
    </aside>
  </div>
  <UpdateManager v-if="page==='updates'" @close="page='graph'"/>
  <footer class="statusbar"><span class="status-dot"/>Web UI Kit {{kit.version}} <span>·</span> Python 核心目录 <strong>{{data.modules.length}} 节点 / {{data.templates.length}} 模板</strong><div class="spacer"/>独立渲染预览 · 未连接 DCC</footer>
</div>
</ZThemeProvider>
</template>
