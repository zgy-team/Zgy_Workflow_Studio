// A selection is local UI state. Commit only the final relative gesture, never pointer moves.
import {ref,shallowRef,markRaw,getCurrentInstance,onMounted,onUnmounted} from 'vue'
import {snapshot,position} from './canvasMotion.js'

export function useCanvasSelection({graph,selected,viewport,workspace,zoom,edges,editable,preview,commit,measure,notice}) {
  const ids=ref([]),nodeDown=ref(false),boxActive=ref(false)
  // Rectangle updates belong only to the stable presentation boundary.
  // The shell and edit guards still observe start/end of the actual box.
  const marqueeState=markRaw({rectangle:shallowRef(null)})
  let motion=null, box=null, skipClick=null, pending=null
  const multi=e=>e.ctrlKey||e.metaKey||e.shiftKey
  function set(list,focus=null){
    ids.value=[...new Set(list)]
    selected.value=ids.value.includes(focus)?focus:(ids.value.at(-1)||'')
  }
  function only(id){set(id?[id]:[],id)}
  function toggle(id){set(ids.value.includes(id)?ids.value.filter(x=>x!==id):[...ids.value,id],id)}
  function reconcile(reset=false){
    const valid=new Set((graph.value?.nodes||[]).map(n=>n.id))
    if(reset)only(graph.value?.nodes[0]?.id)
    else set(ids.value.filter(i=>valid.has(i)),selected.value)
  }
  function select(id,e){
    if(e.type==='pointerup'||e.type==='pointercancel'||e.target?.closest?.('button,input,label'))return
    if(e.type==='click'&&skipClick===id){skipClick=null;return}
    if(editable()&&multi(e))toggle(id);else only(id)
  }
  // Kit starts drag after its movement threshold; retain the actual press and
  // let the existing gesture lifecycle invalidate it even before drag-start.
  function press(id,e,eligible){
    if(!e.isPrimary||e.button!==0||motion||box)return
    pending=null;nodeDown.value=false;skipClick=null
    if(eligible&&(editable()||preview())){
      pending={id,pointer:e.pointerId,x:e.clientX,y:e.clientY,scale:zoom.value,multi:multi(e),capture:e.target?.closest('.zgy-gnode__header'),base:[...ids.value],focus:selected.value}
      nodeDown.value=true
    }
  }
  function releasePending(id,e){
    if(pending?.id!==id||pending.pointer!==e.pointerId)return
    if(e.type!=='pointerup')skipClick=id
    pending=null;nodeDown.value=false
  }
  function start(id,e){
    if(pending?.id!==id||pending.pointer!==e.pointerId)return
    const initial=pending
    pending=null;nodeDown.value=false
    if(motion||box||(!editable()&&!preview())||(editable()&&initial.multi))return
    skipClick=null
    if(!ids.value.includes(id))only(id)
    else selected.value=id
    nodeDown.value=true;motion={id,pointer:e.pointerId,...snapshot(graph.value.nodes,edges.value,ids.value),
      x:initial.x,y:initial.y,scale:initial.scale,capture:initial.capture,base:initial.base,focus:initial.focus,dx:0,dy:0,drawX:0,drawY:0,frame:null,moved:false}
  }
  // 预览只绘制本次手势的最新位置；结束/取消时不得留下延迟回调。
  function paint(m){
    if(m.dx===m.drawX&&m.dy===m.drawY)return
    position(m,m.dx,m.dy);m.drawX=m.dx;m.drawY=m.dy
  }
  function stopFrame(m){
    if(m.frame!==null){cancelAnimationFrame(m.frame);m.frame=null}
  }
  function move(id,_delta,e){
    const m=motion
    if(!m||m.id!==id||m.pointer!==e.pointerId)return
    const px=e.clientX-m.x,py=e.clientY-m.y
    if(!m.moved&&Math.hypot(px,py)<3)return
    m.moved=true;m.dx=px/m.scale;m.dy=py/m.scale
    if(m.frame!==null)return
    m.frame=requestAnimationFrame(()=>{m.frame=null;if(motion===m)paint(m)})
  }
  function finish(id,e){
    if(!motion||motion.id!==id||motion.pointer!==e.pointerId)return
    // Kit may also emit drag-end on lostpointercapture. Only the real release
    // can commit; cancellation restores position, edges and original selection.
    if(e.type!=='pointerup'){captureLost(e);return}
    move(id,null,e)
    const m=motion;stopFrame(m);motion=null;nodeDown.value=false
    if(!m.moved)return
    paint(m)
    skipClick=id
    if(!editable()&&!preview()){position(m,0,0);measure();return}
    if((m.dx||m.dy)&&editable()){position(m,0,0);commit([{kind:'translate',ids:m.ids,dx:m.dx,dy:m.dy}])}
    else measure()
  }
  function cancel(){
    if(pending){skipClick=pending.id;pending=null;nodeDown.value=false}
    if(motion){skipClick=motion.id;stopFrame(motion);position(motion,0,0);motion=null;nodeDown.value=false;measure()}
    cancelBox()
  }
  // Freezing trusted admission retires only the local marquee, not a node
  // motion or a previously admitted persistence transaction.
  function cancelBox(){
    if(box){const p=box.pointer;box=null;marqueeState.rectangle.value=null;boxActive.value=false;if(viewport.value?.hasPointerCapture(p))viewport.value.releasePointerCapture(p)}
  }
  function captureLost(e){
    if((pending&&pending.pointer===e.pointerId)||(motion&&motion.pointer===e.pointerId)||(box&&box.pointer===e.pointerId)){
      const before=motion
      cancel()
      if(before)set(before.base,before.focus)
    }
  }
  // Pointer capture is pending until the next pointer event; releasing it before
  // gotpointercapture need not dispatch lostpointercapture at all. Check each
  // real move/up before Kit can select or commit; capture is still held on a
  // normal pointerup until the bubble handler or the implicit release.
  function checkCapture(e){
    const gesture=motion||pending
    if(gesture?.pointer===e.pointerId&&gesture.capture&&!gesture.capture.hasPointerCapture(e.pointerId))captureLost(e)
  }
  if(getCurrentInstance()){
  onMounted(()=>{
    window.addEventListener('pointermove',checkCapture,true)
    window.addEventListener('pointerup',checkCapture,true)
    window.addEventListener('pointercancel',captureLost,true)
  })
  onUnmounted(()=>{
    window.removeEventListener('pointermove',checkCapture,true)
    window.removeEventListener('pointerup',checkCapture,true)
    window.removeEventListener('pointercancel',captureLost,true)
  })
  }
  function beginBox(e){
    if(!editable()||!e.isPrimary||motion||pending||e.button!==0||!e.shiftKey||e.target!==viewport.value)return false
    e.preventDefault()
    const r=viewport.value.getBoundingClientRect()
    box={pointer:e.pointerId,x:e.clientX,y:e.clientY,left:r.left,top:r.top,base:[...ids.value]}
    viewport.value.setPointerCapture(e.pointerId);updateBox(e);return true
  }
  function updateBox(e){
    if(!box||e.pointerId!==box.pointer)return false
    marqueeState.rectangle.value={left:Math.min(e.clientX,box.x)-box.left,top:Math.min(e.clientY,box.y)-box.top,
      width:Math.abs(e.clientX-box.x),height:Math.abs(e.clientY-box.y)}
    boxActive.value=true
    return true
  }
  function finishBox(e){
    if(!box||e.pointerId!==box.pointer)return false
    if(e.type!=='pointercancel'&&Math.hypot(e.clientX-box.x,e.clientY-box.y)>=3){
      const l=Math.min(e.clientX,box.x),r=Math.max(e.clientX,box.x),t=Math.min(e.clientY,box.y),b=Math.max(e.clientY,box.y)
      const hits=[...workspace.value.querySelectorAll('article[data-node-id]')].filter(n=>{
        const rect=n.getBoundingClientRect();return rect.right>=l&&rect.left<=r&&rect.bottom>=t&&rect.top<=b
      }).map(n=>n.dataset.nodeId)
      set([...box.base,...hits],hits.at(-1)||selected.value)
    }
    cancel();return true
  }
  async function duplicate(){
    if(!editable()||motion||pending||box||!ids.value.length)return
    const newIds=ids.value.map(()=> 'n_'+crypto.randomUUID().replaceAll('-',''))
    if(await commit([{kind:'duplicate',ids:[...ids.value],newIds,dx:48,dy:48}])){
      set(newIds);notice.value='已复制 '+newIds.length+' 个节点，仅保留选区内部连线'
    }
  }
  return {ids,marqueeState,set,only,toggle,reconcile,select,press,releasePending,start,move,finish,cancel,cancelBox,captureLost,checkCapture,beginBox,updateBox,finishBox,duplicate,
    active:()=>nodeDown.value||boxActive.value,selectAll:()=>{if(editable()&&!motion&&!pending&&!box)set(graph.value.nodes.map(n=>n.id),selected.value)}}
}
