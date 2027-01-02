<script setup>
// Transient controller: pointer movement updates only this overlay, never a draft.
import {computed,nextTick,onBeforeUnmount,onMounted,ref,shallowRef,watch} from 'vue'
import {requestAuthoring} from './authoringClient.js'
import {makeSpliceOps} from './insertReceipt.js'
import {isMoveTargetRelease} from './moveTarget.js'
import {wireActivityVisibility} from './wireVisibility.js'
import {claimWireCapture,ownsWireCapture,releaseWireCapture} from './wireCapture.js'

const props=defineProps({
  viewport:Object, workspace:String, revision:String, graph:Object, zoom:Number, pan:Object,
  enabled:Boolean, describe:Function, commit:Function, moveTarget:Function, isFavorite:{type:Function,required:true}
})
const emit=defineEmits(['pending','notice','created'])
const panel=shallowRef(null), preview=shallowRef(null), panelEl=ref(null), searchEl=ref(null)
const query=ref(''), highlight=ref(0), onlyFavorites=ref(false)
const wireDown=ref(false),interactionActive=computed(()=>wireDown.value||Boolean(panel.value))
let gesture=null, pending=null, token=0, frame=0, lastPoint=null
// Pure identity, only requested by the opt-in selected-wire presentation.
// Replacement confirmation clears pendingPort, so retain the exact old edge.
const visibilityScope=computed(()=>wireActivityVisibility(wireDown.value,gesture,panel.value))
const origin=(id,port,direction,artifact)=>({id,port,direction,artifact})
const snapshot=()=>({workspace:props.workspace,revision:props.revision,graph:props.graph})
const valid=s=>props.enabled&&s&&s.workspace===props.workspace&&s.revision===props.revision&&s.graph===props.graph
function setPending(o){pending=o;emit('pending',o)}
function clear(){
  const g=gesture
  ++token;gesture=null;wireDown.value=false;lastPoint=null;cancelAnimationFrame(frame);frame=0
  if(g)releaseWireCapture(g.button,g.pointer)
  preview.value=null;panel.value=null;setPending(null)
}
function cancel(focus=false){
  const button=gesture?.button||panel.value?.button
  const active=Boolean(gesture||panel.value||pending)
  clear()
  if(active)emit('notice','')
  if(focus&&button?.isConnected)button.focus({preventScroll:true})
}
watch(()=>[props.workspace,props.revision,props.enabled,props.zoom,props.pan?.x,props.pan?.y],()=>clear(),{flush:'sync'})

function begin(o,e,move=null){
  if(!props.enabled||e.button!==0||e.isPrimary===false||gesture||!props.viewport)return
  if(panel.value)clear()
  const button=e.currentTarget, viewport=props.viewport
  // The pending capture may be revoked before the browser emits got/lost.
  // Admit only the exact captured source; drop target still uses hit testing.
  if(!claimWireCapture(button,e.pointerId,viewport))return
  const r=button.getBoundingClientRect(), view=viewport.getBoundingClientRect()
  gesture={...snapshot(),o,button,viewport,pointer:e.pointerId,down:{x:e.clientX,y:e.clientY},
    anchor:move?{x:move.anchor.x-view.left,y:move.anchor.y-view.top}:{x:r.left+r.width/2-view.left,y:r.top+r.height/2-view.top},view,moved:false,move};wireDown.value=true
}
function currentCapture(g){
  return g.viewport===props.viewport&&ownsWireCapture(g.button,g.pointer,g.viewport)
}
function motion(e){
  const g=gesture
  if(!g||g.pointer!==e.pointerId)return
  if(!valid(g)||!currentCapture(g)||(e.pointerType==='mouse'&&(e.buttons&1)===0)){clear();return}
  if(!g.moved&&Math.hypot(e.clientX-g.down.x,e.clientY-g.down.y)<5)return
  if(!g.moved){g.moved=true;setPending(g.o)}
  lastPoint={x:e.clientX-g.view.left,y:e.clientY-g.view.top}
  if(!frame)frame=requestAnimationFrame(()=>{
    frame=0
    if(g!==gesture||!lastPoint)return
    const [a,b]=g.o.direction==='output'?[g.anchor,lastPoint]:[lastPoint,g.anchor]
    const d=Math.max(34,Math.abs(b.x-a.x)*.43)
    preview.value='M '+a.x+' '+a.y+' C '+(a.x+d)+' '+a.y+', '+(b.x-d)+' '+b.y+', '+b.x+' '+b.y
  })
}
function socketAt(el){
  const button=el?.closest('button'), port=button?.closest('[data-port-direction]'), node=port?.closest('[data-node-id]')
  if(!node||!props.viewport.contains(node)||button.disabled)return null
  const id=node.dataset.nodeId,d=port.dataset.portDirection,name=port.dataset.portId
  const spec=props.describe(props.graph.nodes.find(n=>n.id===id)?.ref)
  const p=spec?.[d==='input'?'inputs':'outputs']?.find(p=>p.name===name)
  return p?origin(id,name,d,p.artifact):null
}
function tap(o,button,point){
  if(!props.enabled)return
  const old=pending
  if(!old||o.direction===old.direction){setPending(o);emit('notice','点选另一方向的端口，或拖至空白处添加节点');return}
  clear();link(old,o,snapshot(),point,button)
}
function keyClick(e){
  if(!props.enabled||e.detail!==0)return
  const port=socketAt(e.target)
  if(!port)return
  const btn=e.target.closest('button'),r=btn.getBoundingClientRect()
  tap(port,btn,{x:r.left+r.width/2,y:r.bottom})
}
function release(e){
  const g=gesture
  if(!g||g.pointer!==e.pointerId)return
  const pt={x:e.clientX,y:e.clientY}
  if(!valid(g)||!currentCapture(g)){clear();return}
  if(g.move){
    // A move never falls through to tap/link/palette or replacement, even
    // after Alt is released. Only the native captured terminal can submit.
    const admitted=isMoveTargetRelease(e,g)
    const hit=admitted?document.elementFromPoint(pt.x,pt.y):null
    const button=hit?.closest?.('button.zgy-gport__socket'),row=button?.closest?.('[data-port-direction="input"]')
    const article=row?.closest?.('article[data-node-id]')
    const other=article&&props.viewport.contains(article)&&button===row.querySelector('button.zgy-gport__socket')?socketAt(button):null
    clear()
    if(other?.direction==='input')props.moveTarget?.(g.move,other)
    return
  }
  const hit=document.elementFromPoint(pt.x,pt.y)
  if(!g.moved&&Math.hypot(pt.x-g.down.x,pt.y-g.down.y)<5){
    gesture=null;wireDown.value=false
    if(hit&&g.button.contains(hit)){tap(g.o,g.button,pt);return}
    clear();return
  }
  clear()
  const other=socketAt(hit)
  if(other){link(g.o,other,g,pt,g.button);return}
  if(hit!==props.viewport)return
  showChoices(g,pt)
}
function locate(pt){
  const r=props.viewport.getBoundingClientRect(), px=pt.x-r.left,py=pt.y-r.top
  const w=Math.max(0,Math.min(310,r.width-12)),h=Math.max(0,Math.min(302,r.height-12))
  return {x:Math.round((px-props.pan.x)/props.zoom),y:Math.round((py-props.pan.y)/props.zoom),
    style:{width:w+'px',maxHeight:h+'px',left:Math.max(6,Math.min(px+6,r.width-w-6))+'px',
      top:Math.max(6,Math.min(py+6,r.height-h-6))+'px'}}
}
// Blank search is authoring-only and never triggered by a drop on a node/port.
function openPalette(event){
  if(!props.enabled||event.target!==props.viewport||gesture||panel.value?.type==='pick')return
  event.preventDefault()
  clear()
  showChoices({button:props.viewport,o:null},{x:event.clientX,y:event.clientY})
}
function openInsert(edge,pt,button){
  if(!props.enabled||gesture||!edge||!props.viewport)return
  clear()
  showChoices({button,o:null,edge:{...edge}},pt)
}
async function showChoices(g,pt){
  const t=++token
  const state={...snapshot(),button:g.button,o:g.o,edge:g.edge,pt,...locate(pt),type:g.edge?'insert':g.o?'pick':'palette',choices:[],loading:true,message:''}
  query.value='';highlight.value=0;onlyFavorites.value=false;panel.value=state;setPending(g.o)
  await nextTick()
  if(token!==t||!valid(state))return
  searchEl.value?.focus({preventScroll:true})
  try{
    const args={revision:state.revision}
    if(g.o)Object.assign(args,{id:g.o.id,port:g.o.port,output:g.o.direction==='output'})
    if(g.edge)args.edge=g.edge
    const response=await requestAuthoring(g.edge?'insert-choices':g.o?'choices':'palette',state.workspace,args)
    if(token!==t||!valid(state))return
    if(response.revision!==state.revision)throw Error('候选已过期，请重新打开节点搜索')
    panel.value={...state,loading:false,message:response.message||'',choices:response.choices.map(c=>({...c,label:c.label||props.describe(c.ref)?.label||c.ref}))}
  }catch(e){if(token===t){clear();emit('notice',e.message)}}
}
const options=computed(()=>{
  const q=query.value.trim().toLowerCase()
  // Intersect pins with the authoritative candidate list; never add or re-rank rows.
  return (panel.value?.choices||[]).filter(c=>(!onlyFavorites.value||props.isFavorite(c,c.source))&&
    [c.label,c.port,c.input,c.output,c.artifact,c.ref,c.category].some(s=>String(s??'').toLowerCase().includes(q)))
})
function togglePickerFavorites(){
  onlyFavorites.value=!onlyFavorites.value;highlight.value=0
  nextTick(()=>searchEl.value?.focus({preventScroll:true}))
}
function choose(c){
  const s=panel.value
  if(!valid(s)||!c||!s.choices.includes(c))return
  const id='n_'+crypto.randomUUID().replaceAll('-','')
  const add={kind:'add',id,ref:c.ref,params:{},x:s.x,y:s.y}
  if(c.source==='installed'){add.kind='add-installed';add.sha256=c.sha256}
  if(s.type==='insert'){
    const ops=makeSpliceOps(s.edge,c,id,{x:s.x,y:s.y})
    if(!ops){clear();emit('notice','插入节点候选已失效，请重新选择');return}
    commit({...s,newId:id,insertChoice:{source:c.source,ref:c.ref,sha256:c.sha256},ops})
    return
  }
  if(s.type==='palette'){
    // Do not fit() here: preserve the user's camera and the point they picked.
    commit({...s,ops:[add],newId:id});return
  }
  const other=origin(id,c.port,c.output?'output':'input',c.artifact)
  link(s.o,other,s,s.pt,s.button,add)
}
function link(a,b,state,pt,button,add=null){
  if(!valid(state)){clear();return}
  if(a.id===b.id||a.direction===b.direction||a.artifact!==b.artifact){
    clear();emit('notice','未连接：请选择方向相反、类型相同的端口');return
  }
  const [src,dst]=a.direction==='output'?[a,b]:[b,a]
  const edge={kind:'connect',source:src.id,output:src.port,target:dst.id,input:dst.port,replace:false}
  const old=props.graph.edges.find(e=>e.target===dst.id&&e.input===dst.port)
  if(old?.source===src.id&&old.output===src.port){clear();emit('notice','这两个端口已连接');return}
  const ops=add?[add]:[]
  if(old)ops.push({kind:'disconnect',...old})
  ops.push(edge)
  const action={...snapshot(),ops,newId:add?.id,button}
  if(old){
    const label=id=>props.describe(props.graph.nodes.find(n=>n.id===id)?.ref||(id===add?.id?add.ref:null))?.label||id
    panel.value={...action,type:'replace',...locate(pt),
      previous:label(old.source)+' · '+old.output,next:label(src.id)+' · '+src.port,target:label(dst.id)+' · '+dst.port}
    setPending(null)
    nextTick(()=>panelEl.value?.querySelector('[data-cancel]')?.focus({preventScroll:true}))
  }else commit(action)
}
async function commit(s){
  if(!valid(s)){clear();return}
  clear()
  if(await props.commit(s.ops,s.insertChoice?{insertScope:{workspace:s.workspace,revision:s.revision,graph:s.graph},insertChoice:s.insertChoice}:undefined)&&s.newId)emit('created',s.newId)
}
function onKeys(e){
  // Let a Chinese/Japanese IME finish or cancel its own composition first.
  if(e.isComposing||e.keyCode===229)return
  if(e.key==='Escape'&&(gesture||panel.value||pending)){e.preventDefault();cancel(true);return}
  if(!['pick','palette','insert'].includes(panel.value?.type)||!panelEl.value?.contains(e.target))return
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){
    e.preventDefault();highlight.value=Math.max(0,Math.min(options.value.length-1,highlight.value+(e.key==='ArrowDown'?1:-1)))
    const option=panelEl.value.querySelectorAll('[data-choice-ref],[data-node-choice],[data-insert-ref]')[highlight.value]
    if(e.target!==searchEl.value)option?.focus({preventScroll:true})
    option?.scrollIntoView({block:'nearest'})
  }else if(e.key==='Enter'&&e.target===searchEl.value){e.preventDefault();choose(options.value[highlight.value])}
}
function outside(e){if(panel.value&&!panelEl.value?.contains(e.target))cancel()}
function pointerCancel(e){if(gesture?.pointer===e.pointerId)clear()}
function visibility(){if(document.hidden)clear()}
function setup(on){
  const fn=on?'addEventListener':'removeEventListener'
  for(const [event,cb] of [['pointermove',motion],['pointerup',release],['pointercancel',pointerCancel],
    ['lostpointercapture',pointerCancel],['pointerdown',outside],['focusin',outside],['keydown',onKeys],['blur',clear],['resize',clear]])
    window[fn](event,cb,event!=='blur'&&event!=='resize')
  document[fn]('visibilitychange',visibility)
}
onMounted(()=>setup(true))
onBeforeUnmount(()=>{setup(false);clear()})
defineExpose({interactionActive,visibilityScope,begin,keyClick,cancel,openPalette,openInsert,cameraChanged:clear})
</script>
<template>
  <svg v-if="preview" data-wire-preview class="wire-preview" aria-hidden="true"><path :d="preview"/></svg>
  <section v-if="panel" ref="panelEl" class="wire-panel" :style="panel.style"
    :data-insert-picker="panel.type==='insert'?'':null" :data-node-picker="panel.type==='palette'?'':null" :data-wire-picker="panel.type==='pick'?'':null" :data-wire-replace="panel.type==='replace'?'':null"
    role="dialog" :aria-label="panel.type==='insert'?'在连线上插入节点':panel.type==='palette'?'添加节点':panel.type==='pick'?'添加兼容节点':'替换连线'"
    @pointerdown.stop @click.stop @wheel.stop @dblclick.stop>
    <template v-if="panel.type!=='replace'">
      <strong>{{panel.type==='insert'?'在连线上插入节点':panel.type==='palette'?'添加节点':panel.o.direction==='output'?'连接到新节点':'从新节点接入'}}</strong>
      <small v-if="panel.type==='palette'">在此处添加 · ↑↓ 选择 · Enter 添加 · Esc 取消</small>
      <small v-else-if="panel.type==='insert'">{{panel.edge.output}} → {{panel.edge.input}} · 仅显示两端都兼容的节点，取消保留原连线。</small>
      <small v-else>{{panel.o.port}} · {{panel.o.artifact}} · 仅列出兼容端口</small>
      <div class="wire-search-row"><input ref="searchEl" v-model="query" :aria-label="panel.type==='palette'?'搜索节点':'搜索兼容节点'" placeholder="搜索名称、分类或编号" @input="highlight=0">
        <button type="button" data-testid="picker-favorites-only" :aria-pressed="onlyFavorites" @click="togglePickerFavorites">只看收藏</button></div>
      <small v-if="panel.message" role="status">{{panel.message}}</small>
      <div class="wire-options">
        <span v-if="panel.loading" role="status">正在查找节点…</span>
        <span v-else-if="!options.length" role="status">{{onlyFavorites?'当前没有匹配的收藏；关闭「只看收藏」可查看其他候选。':panel.type==='insert'?'没有同时匹配两端的节点，原连线未改变':panel.type==='palette'?'没有匹配的节点':'没有匹配的兼容端口'}}</span>
        <button v-for="(c,i) in options" :key="[c.ref,c.port,c.input,c.output].join('|')" type="button" :data-insert-ref="panel.type==='insert'?c.ref:null" :data-insert-input="c.input" :data-insert-output="panel.type==='insert'?c.output:null" :data-choice-ref="panel.type==='pick'?c.ref:null" :data-node-choice="panel.type==='palette'?c.ref:null" :data-source="c.source" :data-favorite="props.isFavorite(c,c.source)" :data-choice-port="c.port"
          :class="{highlight:i===highlight}" @pointerenter="highlight=i" @focus="highlight=i" @click="choose(c)">
          <span>{{c.label}}<span v-if="props.isFavorite(c,c.source)" class="wire-favorite-mark" aria-label="已收藏" title="已收藏">★</span></span><small>{{panel.type==='insert'?c.input+' → '+c.output+' · '+c.artifact:panel.type==='pick'?c.port+' · '+c.artifact:c.category}} · {{c.source==='installed'?'已安装':c.source==='embedded'?'草稿':'内置'}} {{c.ref.split('@').at(-1)}}</small>
        </button>
      </div>
    </template>
    <template v-else>
      <strong>替换已有连线？</strong><small>{{panel.target}} 已有输入。取消会保留原线。</small>
      <p>原来源：{{panel.previous}}<br>新来源：{{panel.next}}</p>
      <div class="wire-actions"><button data-cancel type="button" @click="cancel(true)">取消</button>
        <button type="button" aria-label="确认替换连线" @click="commit(panel)">确认替换</button></div>
    </template>
  </section>
</template>
