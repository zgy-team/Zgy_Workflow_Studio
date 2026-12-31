// Local pointer gesture only. Never inspect DataTransfer or accept a foreign
// drop payload; the identity is captured from the mounted library card.
export function createLibraryDrag({allowed,locate,commit,publish,start=()=>{},retire=()=>{},track=()=>{},elementWindow=window,
  requestFrame=fn=>requestAnimationFrame(fn),cancelFrame=id=>cancelAnimationFrame(id)}){
  let gesture=null,frame=null,suppress=null
  const root=elementWindow
  function active(){return Boolean(gesture)}
  function remove(){
    root.removeEventListener('pointermove',move,true)
    root.removeEventListener('pointerup',finish,true)
    root.removeEventListener('pointercancel',cancel,true)
    root.removeEventListener('pointerdown',otherPointer,true)
    root.removeEventListener('keydown',key,true)
    root.removeEventListener('blur',cancel)
    root.document.removeEventListener('visibilitychange',visibility)
  }
  function clear(mark=true){
    const g=gesture
    gesture=null
    if(frame!==null){cancelFrame(frame);frame=null}
    remove()
    if(g){
      g.el.removeEventListener('lostpointercapture',lost)
      if(mark&&g.dragged)suppress=g.el
      retire(g.identity)
      try{if(g.el.hasPointerCapture?.(g.pointer))g.el.releasePointerCapture(g.pointer)}catch{}
    }
    publish(null)
    return g
  }
  function cancel(){clear()}
  function visibility(){if(root.document.visibilityState==='hidden')cancel()}
  function lost(event){if(gesture?.pointer===event.pointerId)cancel()}
  function key(event){if(event.key==='Escape'&&gesture){event.preventDefault();event.stopPropagation();cancel()}}
  function otherPointer(event){if(gesture&&(gesture.pointer!==event.pointerId||event.button!==0))cancel()}
  function move(event){
    const g=gesture
    if(!g||g.pointer!==event.pointerId||event.isTrusted!==true)return
    if(!(event.buttons&1)||!allowed(g.identity,g.el)){cancel();return}
    if(!g.dragged){
      if(Math.hypot(event.clientX-g.x,event.clientY-g.y)<5)return
      g.dragged=true
      try{g.el.setPointerCapture(g.pointer)}catch{cancel();return}
    }
    event.preventDefault();event.stopPropagation()
    g.last={x:event.clientX,y:event.clientY}
    track(g.last,g.identity)
    if(frame===null)frame=requestFrame(()=>{
      frame=null
      if(gesture!==g)return
      const point=g.last
      const placement=locate(point,g.identity,'move')
      publish(placement?{...placement,label:g.label}:null)
    })
  }
  function finish(event){
    const g=gesture
    if(!g||g.pointer!==event.pointerId||event.isTrusted!==true)return
    // Drop needs actual left pointerup on a legal current viewport, not merely
    // a prior hover. Retiring the gesture before commit prevents reentrancy.
    if(!g.dragged){clear(false);return}
    event.preventDefault();event.stopPropagation()
    const point={x:event.clientX,y:event.clientY}
    const placement=event.button===0&&allowed(g.identity,g.el)&&locate(point,g.identity,'release')
    clear()
    if(placement?.valid)commit(g.identity,point,placement)
  }
  function begin(event,identity,label){
    suppress=null
    if(gesture||event.isTrusted!==true||event.pointerType!=='mouse'||event.button!==0||
        event.isPrimary===false||event.target?.closest('button,input,textarea,select,a,label,[role=button],[contenteditable=true]')||
        !allowed(identity,event.currentTarget))return false
    gesture={identity,label,el:event.currentTarget,pointer:event.pointerId,x:event.clientX,y:event.clientY,dragged:false}
    start(identity)
    gesture.el.addEventListener('lostpointercapture',lost)
    root.addEventListener('pointermove',move,true)
    root.addEventListener('pointerup',finish,true)
    root.addEventListener('pointercancel',cancel,true)
    root.addEventListener('pointerdown',otherPointer,true)
    root.addEventListener('keydown',key,true)
    root.addEventListener('blur',cancel)
    root.document.addEventListener('visibilitychange',visibility)
    return true
  }
  function suppressClick(event){
    if(suppress===event.currentTarget&&event.detail!==0){
      event.preventDefault();event.stopImmediatePropagation();return true
    }
    return false
  }
  function resetSuppression(){suppress=null}
  return {active,begin,cancel,suppressClick,resetSuppression}
}
