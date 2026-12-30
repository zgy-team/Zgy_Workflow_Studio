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
