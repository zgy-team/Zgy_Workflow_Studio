// 仅在释放最后一个方向键时提交；按键重复期间不修改草稿。
const vectors = {ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}
export function createCanvasKeyboard({allowed,ids,commit,focus,remove=()=>{},canRemove=()=>true,changed=()=>{}}) {
  let gesture=null
  const cancel=()=>{if(gesture){gesture=null;changed(null)}}
  function down(e){
    if(e.key==='Escape'&&gesture){cancel();e.preventDefault();return}
    if(!allowed(e)||e.isComposing||e.defaultPrevented||e.altKey||e.ctrlKey||e.metaKey){cancel();return}
    if(!ids().length)return
    if(e.key==='Delete'&&!e.shiftKey){
      e.preventDefault()
      // While a nudge is held, Delete must not remove its targets. A real
      // unmodified first keydown on the canvas is the sole keyboard trigger.
      if(!gesture&&!e.repeat&&e.isTrusted===true&&canRemove())remove()
      return
    }
    if(e.key.toLowerCase()==='f'&&!e.shiftKey){cancel();e.preventDefault();if(!e.repeat)focus();return}
    const v=Object.hasOwn(vectors,e.key)?vectors[e.key]:null
    if(!v)return
    e.preventDefault()
    if(!gesture&&e.repeat)return
    gesture??={held:new Set(),ids:[...ids()],dx:0,dy:0}
    gesture.held.add(e.key)
    gesture.dx+=v[0]*(e.shiftKey?10:1);gesture.dy+=v[1]*(e.shiftKey?10:1)
    changed({dx:gesture.dx,dy:gesture.dy})
  }
  function up(e){
    if(!gesture?.held.has(e.key))return
    if(!allowed(e)||e.ctrlKey||e.metaKey||e.altKey){cancel();return}
    e.preventDefault();gesture.held.delete(e.key)
    if(gesture.held.size)return
    const {ids,dx,dy}=gesture;cancel()
    if(dx||dy)commit([{kind:'translate',ids,dx,dy}])
  }
  return {down,up,cancel}
}
export function selectionCamera(rows,width,height,fixedZoom=null){
  if(!rows.length||width<=0||height<=0||rows.some(r=>![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.width<=0||r.height<=0))return null
  const x=Math.min(...rows.map(r=>r.x)), y=Math.min(...rows.map(r=>r.y))
  const w=Math.max(...rows.map(r=>r.x+r.width))-x,h=Math.max(...rows.map(r=>r.y+r.height))-y
  if(fixedZoom!==null&&(!Number.isFinite(fixedZoom)||fixedZoom<.25||fixedZoom>2.5))return null
  const zoom=fixedZoom===null?Math.max(.25,Math.min(2.5,(width-64)/w,(height-64)/h)):fixedZoom
  return {zoom,pan:{x:(width-w*zoom)/2-x*zoom,y:(height-h*zoom)/2-y*zoom}}
}
