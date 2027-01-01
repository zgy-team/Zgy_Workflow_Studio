// Coalesce only painting the viewport position, never graph edits or pointer
// ownership. Keep the last event's absolute position and flush at boundaries.
export function createPanCoalescer(publish,{
  requestFrame=fn=>requestAnimationFrame(fn),cancelFrame=id=>cancelAnimationFrame(id)
}={}){
  let latest=null,frame=null,generation=0
  function take(){
    const point=latest;latest=null
    if(point)publish(point)
  }
  function cancelPending(){
    generation++
    if(frame!==null){cancelFrame(frame);frame=null}
  }
  return {
    push(point){
      latest={x:point.x,y:point.y}
      if(frame!==null)return
      const current=++generation
      frame=requestFrame(()=>{
        if(current!==generation)return
        frame=null;take()
      })
    },
    flush(){cancelPending();take()},
    cancel(){cancelPending();latest=null}
  }
}

// Ordinary mouse pan: a trusted matching release may carry a newer position
// than the last pointermove. Keep the original press independent of the
// wheel-rebased origin; do not turn a click into a camera movement.
export const trustedPrimaryMouse=e=>e?.isTrusted===true&&e.isPrimary===true&&e.pointerType==='mouse'
export function normalPanEndpoint(drag,e){
  if(!drag?.terminalMouse||e?.type!=='pointerup'||!trustedPrimaryMouse(e)||
     e.pointerId!==drag.pointer||e.button!==drag.button)return null
  const moved=Math.hypot(e.clientX-drag.downX,e.clientY-drag.downY)>=5
  if(!drag.seenMove&&!moved)return null
  return {moved,update:e.clientX!==drag.lastX||e.clientY!==drag.lastY}
}
