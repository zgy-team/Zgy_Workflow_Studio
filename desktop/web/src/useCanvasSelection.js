// A selection is local UI state. Commit only the final relative gesture, never pointer moves.
import {ref,shallowRef,markRaw,getCurrentInstance,onMounted,onUnmounted} from 'vue'
import {snapshot,position} from './canvasMotion.js'
import {captureSnapAnchor,snappedTranslation} from './canvasSnap.js'
import {isPlainHeaderPress,pendingHeaderRelease,cancelledHeaderRelease,createHeaderTailGuard} from './nodeHeaderTerminal.js'

export function useCanvasSelection({graph,selected,viewport,workspace,zoom,edges,editable,preview,commit,measure,notice,snapEnabled=()=>false,groupScope=()=>null,currentGroupScope=()=>false,sameGroupGraphScope=scope=>scope.graph===graph.value,headerScope=()=>null,currentHeaderScope=()=>false,sameHeaderGraphScope=()=>false,nodeSelectionScope=()=>({graph:graph.value,root:workspace.value,view:viewport.value}),sameNodeSelectionScope=scope=>scope.graph===graph.value&&scope.root===workspace.value&&scope.view===viewport.value}) {
  const ids=ref([]),nodeDown=ref(false),boxActive=ref(false)
  // Rectangle updates belong only to the stable presentation boundary.
  // The shell and edit guards still observe start/end of the actual box.
  const marqueeState=markRaw({rectangle:shallowRef(null)})
  let motion=null, box=null, skipClick=null, pending=null,groupSkip=null,cancelledHeader=null,selectionEpoch=0
  const multi=e=>e.ctrlKey||e.metaKey||e.shiftKey
  const headerTail=createHeaderTailGuard(scope=>sameHeaderGraphScope(scope)&&(!scope.cancelSelectionBasis||sameNodeSelectionScope(scope.cancelSelectionBasis)))
  function set(list,focus=null){
    selectionEpoch++;ids.value=[...new Set(list)]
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
    if((motion||pending)?.kind==='group')return
    if(e.type==='pointerup'||e.type==='pointercancel'||e.target?.closest?.('button,input,label'))return
    if(e.type==='click'&&skipClick===id){skipClick=null;return}
    if(editable()&&multi(e))toggle(id);else only(id)
  }
  // Kit starts drag after its movement threshold; retain the actual press and
  // let the existing gesture lifecycle invalidate it even before drag-start.
  function press(id,e,eligible){
    if(!e.isPrimary||e.button!==0||motion||box||pending?.kind==='group')return
    pending=null;nodeDown.value=false;skipClick=null
    if(eligible&&(editable()||preview())){
      pending={id,pointer:e.pointerId,x:e.clientX,y:e.clientY,scale:zoom.value,snap:snapEnabled()&&editable(),multi:multi(e),capture:e.target?.closest('.zgy-gnode__header'),base:[...ids.value],focus:selected.value,
        terminal:editable()&&isPlainHeaderPress(e)?headerScope(id,e):null,selectionBasis:nodeSelectionScope(),selectionEpoch}
      nodeDown.value=true
    }
  }
  // A viewport resize can return to its previous geometry before pointerup.
  // Only retire this new pending-terminal capability; the normal Kit drag
  // remains under its original capture/preview lifecycle.
  function retireHeaderTerminal(){if(pending?.terminal)pending.terminal=null}
  function releasePending(id,e){
    // A real release can follow a cancelled actor. Use the established
    // header-tail guard with its actual coordinates, not an unscoped node ID.
    if(cancelledHeader&&e?.isTrusted===true&&e.type==='pointerup'&&e.pointerId===cancelledHeader.pointer){
      const retired=cancelledHeader;cancelledHeader=null
      if(id===retired.id&&sameHeaderGraphScope(retired.terminal)&&sameNodeSelectionScope(retired.selectionBasis)){
        const target=cancelledHeaderRelease(retired,e)
        if(target)headerTail.mark({...retired.terminal,cancelSelectionBasis:retired.selectionBasis},e,target)
      }
    }
    if(pending?.kind==='group'||pending?.id!==id||pending.pointer!==e.pointerId)return
    const initial=pending
    // A native release may be the first event crossing the movement threshold.
    // Reuse the ordinary actor only for this exact, still-captured pending
    // header. The Kit's already-started drag has no pending record.
    if(!motion&&!box&&editable()&&pendingHeaderRelease(initial,e)&&currentHeaderScope(initial.terminal)&&
       selected.value===initial.focus&&ids.value.length===initial.base.length&&ids.value.every((member,i)=>member===initial.base[i])){
      start(id,e)
      if(motion?.terminal===initial.terminal){
        motion.terminalOnly=true;headerTail.mark(initial.terminal,e)
        finish(id,e);return
      }
    }
    if(e.type!=='pointerup')skipClick=id
    pending=null;nodeDown.value=false
  }
  function start(id,e){
    if(pending?.kind==='group'||pending?.id!==id||pending.pointer!==e.pointerId)return
    const initial=pending
    pending=null;nodeDown.value=false
    if(motion||box||(!editable()&&!preview())||(editable()&&initial.multi))return
    skipClick=null
    // Only the selection still owned by this press can be restored on cancel.
    // A legitimate intervening selection must never be replaced by old state.
    const own=initial.selectionEpoch===selectionEpoch&&initial.selectionBasis&&sameNodeSelectionScope(initial.selectionBasis)&&
      selected.value===initial.focus&&ids.value.length===initial.base.length&&ids.value.every((member,i)=>member===initial.base[i])
    if(!ids.value.includes(id))only(id)
    else {selectionEpoch++;selected.value=id}
    nodeDown.value=true
    motion=makeMotion({id,pointer:e.pointerId,...initial,restoreSelection:own?{
      basis:initial.selectionBasis,epoch:selectionEpoch,ids:[...ids.value],focus:selected.value
    }:null},ids.value)
  }
  function makeMotion(initial,members){
    const m={...initial,...snapshot(graph.value.nodes,edges.value,members),dx:0,dy:0,drawX:0,drawY:0,frame:null,moved:false}
    if(m.snap)m.snapAnchor=captureSnapAnchor(m.nodes,m.id,m.kind==='group')
    return m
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
    if(!m||m.kind==='group'||m.id!==id||m.pointer!==e.pointerId)return
    moveMotion(m,e)
  }
  function moveMotion(m,e){
    const px=e.clientX-m.x,py=e.clientY-m.y
    if(!m.moved&&Math.hypot(px,py)<3)return
    m.moved=true
    if(m.snap){const delta=snappedTranslation(m.snapAnchor,px,py,m.scale);m.snapInvalid=!delta;m.dx=delta?.dx??0;m.dy=delta?.dy??0}
    else {m.dx=px/m.scale;m.dy=py/m.scale}
    if(m.frame!==null)return
    m.frame=requestAnimationFrame(()=>{m.frame=null;if(motion===m)paint(m)})
  }
  function finish(id,e){
    if(!motion||motion.kind==='group'||motion.id!==id||motion.pointer!==e.pointerId)return
    // Kit may also emit drag-end on lostpointercapture. Only the real release
    // can commit; cancellation restores position, edges and original selection.
    if(e.type!=='pointerup'){captureLost(e);return}
    move(id,null,e)
    const m=motion;finishMotion(m)
  }
  function finishMotion(m){
    stopFrame(m);motion=null;nodeDown.value=false
    if(!m.moved)return
    paint(m)
    if(m.kind!=='group'&&!m.terminalOnly)skipClick=m.id
    if(m.snapInvalid){position(m,0,0);measure();notice.value='坐标吸附超出画布坐标范围，未保存移动。';return}
    if(!editable()&&!preview()){position(m,0,0);measure();return}
    if((m.dx||m.dy)&&editable()){position(m,0,0);commit([{kind:'translate',ids:m.ids,dx:m.dx,dy:m.dy}])}
    else measure()
  }
  function restoreNodeSelection(m){
    const claim=m.restoreSelection
    if(!claim||!sameNodeSelectionScope(claim.basis)||selectionEpoch!==claim.epoch||selected.value!==claim.focus||
       ids.value.length!==claim.ids.length||!ids.value.every((id,i)=>id===claim.ids[i]))return
    const known=new Set((graph.value?.nodes||[]).map(n=>n.id))
    if(!m.base.every(id=>known.has(id))||(m.base.length?!m.base.includes(m.focus):m.focus!==''))return
    set(m.base,m.focus)
  }
  function cancel(){
    cancelGroup();if(pending){skipClick=pending.id;pending=null;nodeDown.value=false}
    if(motion){
      const retired=motion;motion=null
      if(retired.terminal&&sameHeaderGraphScope(retired.terminal)&&retired.selectionBasis&&sameNodeSelectionScope(retired.selectionBasis)){
        cancelledHeader={id:retired.id,pointer:retired.pointer,capture:retired.capture,terminal:retired.terminal,selectionBasis:retired.selectionBasis};skipClick=null
      }else{
        // A retired graph must not leave even the legacy fallback click skip
        // attached to a reused node ID in the next selection or workspace.
        cancelledHeader=null
        skipClick=retired.selectionBasis&&sameNodeSelectionScope(retired.selectionBasis)?retired.id:null
      }
      stopFrame(retired);position(retired,0,0);restoreNodeSelection(retired)
      nodeDown.value=false;measure()
    }
    cancelBox()
  }
  // Freezing trusted admission retires only the local marquee, not a node
  // motion or a previously admitted persistence transaction.
  function cancelBox(){
    if(box){const p=box.pointer;box=null;marqueeState.rectangle.value=null;boxActive.value=false;if(viewport.value?.hasPointerCapture(p))viewport.value.releasePointerCapture(p)}
  }
  function captureLost(e){
    if((pending&&pending.pointer===e.pointerId)||(motion&&motion.pointer===e.pointerId)||(box&&box.pointer===e.pointerId)){
      // Ordinary and capture-loss cancellations share the same guarded
      // restoration. Group and pending/box cancellation keep their own paths.
      cancel()
    }
  }
  // Group title input uses this same pending/motion/paint/translate actor.
  // It is a native button until threshold; no edit dialog is suppressed for
  // a normal click or keyboard activation. Never derive membership from DOM.
  function groupPress(group,e){
    if(e.isTrusted!==true)return false
    groupSkip=null
    if(e.button!==0||!e.isPrimary||e.pointerType!=='mouse'||multi(e)||e.altKey||!editable()||motion||pending||box)return false
    const basis=groupScope(group,e.currentTarget)
    const members=basis?.ids,known=new Set(graph.value.nodes.map(n=>n.id))
    if(!basis||!Array.isArray(members)||!members.length||new Set(members).size!==members.length||
       members.some(id=>!known.has(id)))return false
    const g={kind:'group',id:group.id,group,basis,pointer:e.pointerId,x:e.clientX,y:e.clientY,scale:zoom.value,snap:snapEnabled(),
      capture:e.currentTarget,base:[...ids.value],focus:selected.value}
    try{g.capture.setPointerCapture(g.pointer)}catch{return false}
    pending=g;nodeDown.value=true;e.stopPropagation();return true
  }
  function groupSession(group,e){
    const g=motion||pending
    return g?.kind==='group'&&g.group===group&&g.pointer===e.pointerId&&g.capture===e.currentTarget?g:null
  }
  function holdGroupClick(g){groupSkip={id:g.id,element:g.capture,pointer:g.pointer}}
  function releaseGroupCapture(g){
    try{if(g.capture.hasPointerCapture(g.pointer))g.capture.releasePointerCapture(g.pointer)}catch{/* element retired */}
  }
  function cancelGroup(){
    const g=motion||pending
    if(g?.kind!=='group')return false
    holdGroupClick(g)
    if(motion===g){
      stopFrame(g);position(g,0,0);motion=null
      if(sameGroupGraphScope(g.basis)){
        const known=new Set((graph.value?.nodes||[]).map(n=>n.id))
        set(g.base.filter(id=>known.has(id)),g.focus)
      }
      measure()
    }
    else pending=null
    nodeDown.value=false
    releaseGroupCapture(g)
    return true
  }
  function advanceGroup(g,e){
    if(!editable()||!currentGroupScope(g.basis)){cancelGroup();return null}
    if(pending===g){
      if(Math.hypot(e.clientX-g.x,e.clientY-g.y)<3)return g
      pending=null
      // Snapshot precisely the current members and keep the original
      // pointer origin and prior selection for cancel/rollback.
      set(g.basis.ids)
      motion=makeMotion(g,g.basis.ids);g=motion
      viewport.value?.focus?.({preventScroll:true})
    }
    moveMotion(g,e);e.preventDefault();return g
  }
  function groupMove(group,e){
    const g=groupSession(group,e)
    if(!g||e.isTrusted!==true)return false
    if(!(e.buttons&1)){cancelGroup();return false}
    e.stopPropagation();advanceGroup(g,e);return true
  }
  function groupRelease(group,e){
    const g=groupSession(group,e)
    if(!g||e.isTrusted!==true)return false
    e.stopPropagation()
    if(e.type!=='pointerup'||e.button!==0){cancelGroup();return false}
    const next=advanceGroup(g,e)
    if(!next)return false
    if(pending===next){pending=null;nodeDown.value=false;releaseGroupCapture(next);return true}
    holdGroupClick(next)
    // Retire before commit; clear/release the capture only after the shared
    // actor has restored the preview and synchronously admitted the operation.
    try{finishMotion(next)}finally{releaseGroupCapture(next)}
    return true
  }
  function groupCaptureLost(group,e){
    if(groupSession(group,e))cancelGroup()
  }
  function suppressGroupClick(group,e){
    if(!groupSkip||e.isTrusted!==true||e.detail===0||groupSkip.id!==group.id||groupSkip.element!==e.currentTarget||
       (typeof e.pointerId==='number'&&e.pointerId>=0&&groupSkip.pointer!==e.pointerId))return false
    groupSkip=null;e.preventDefault();return true
  }
  // A title gesture may retain capture while keyboard focus moves to an
  // editor. Escape must still retire only this group before input shortcuts;
  // an unrelated real pointer press cancels capture without swallowing it.
  function groupEscape(e){
    if(e.isTrusted===true&&e.key==='Escape'&&cancelGroup()){e.preventDefault();e.stopPropagation()}
  }
  function groupOtherPointer(e){
    const g=motion||pending
    if(e.isTrusted===true&&g?.kind==='group'&&(e.pointerId!==g.pointer||e.button!==0))cancelGroup()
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
    window.addEventListener('keydown',groupEscape,true)
    window.addEventListener('pointerdown',groupOtherPointer,true)
  })
  onUnmounted(()=>{
    window.removeEventListener('pointermove',checkCapture,true)
    window.removeEventListener('pointerup',checkCapture,true)
    window.removeEventListener('pointercancel',captureLost,true)
    window.removeEventListener('keydown',groupEscape,true)
    window.removeEventListener('pointerdown',groupOtherPointer,true)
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
  function freshHeaderTail(e){
    headerTail.fresh(e)
    if(cancelledHeader&&e?.isTrusted===true&&(!sameHeaderGraphScope(cancelledHeader.terminal)||!sameNodeSelectionScope(cancelledHeader.selectionBasis)||
       e.pointerType==='mouse'&&e.isPrimary===true&&e.button===0&&e.buttons===1&&e.pointerId===cancelledHeader.pointer))cancelledHeader=null
  }
  return {ids,marqueeState,set,only,toggle,reconcile,select,press,releasePending,start,move,finish,cancel,cancelBox,captureLost,checkCapture,beginBox,updateBox,finishBox,duplicate,
    groupPress,groupMove,groupRelease,groupCaptureLost,suppressGroupClick,cancelGroup,groupEscape,groupOtherPointer,
    retireHeaderTerminal,freshHeaderTail,suppressHeaderClick:headerTail.click,suppressHeaderDouble:headerTail.double,
    active:()=>nodeDown.value||boxActive.value,selectAll:()=>{if(editable()&&!motion&&!pending&&!box)set(graph.value.nodes.map(n=>n.id),selected.value)}}
}
