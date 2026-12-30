// A selection is local UI state. Commit only the final relative gesture, never pointer moves.
import {ref} from 'vue'

export function useCanvasSelection({graph,selected,viewport,workspace,zoom,edges,editable,preview,commit,measure,notice}) {
  const ids=ref([]), marquee=ref(null),nodeDown=ref(false)
  let motion=null, box=null, skipClick=null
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
  function start(id,e){
    if(motion||box||!e.isPrimary||(!editable()&&!preview()))return
    skipClick=null
    // The UI Kit synthesizes select on pointerup and click. Modifier clicks toggle only on click.
    if(editable()&&multi(e))return
    if(!ids.value.includes(id))only(id)
    else selected.value=id
    const members=new Set(ids.value), nodes=graph.value.nodes.filter(n=>members.has(n.id))
    const affected=[]
    for(const edge of edges.value){
      const e=edge.link
      if(e&&(members.has(e.source)||members.has(e.target)))
        affected.push({edge,from:members.has(e.source),to:members.has(e.target),x1:edge.x1,y1:edge.y1,x2:edge.x2,y2:edge.y2})
    }
    nodeDown.value=true;motion={id,pointer:e.pointerId,ids:[...members],nodes:nodes.map(n=>({n,x:n.x,y:n.y})),affected,
      x:e.clientX,y:e.clientY,scale:zoom.value,dx:0,dy:0,drawX:0,drawY:0,frame:null,moved:false}
  }
  function position(m,dx,dy){
    for(const {n,x,y} of m.nodes){n.x=x+dx;n.y=y+dy}
    for(const {edge,from,to,x1,y1,x2,y2} of m.affected){
      if(from){edge.x1=x1+dx;edge.y1=y1+dy}
      if(to){edge.x2=x2+dx;edge.y2=y2+dy}
    }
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
    if(e.type==='pointercancel'){cancel();return}
    move(id,null,e)
    const m=motion;stopFrame(m);motion=null;nodeDown.value=false
    if(!m.moved)return
    paint(m)
    skipClick=id
    if(!editable()&&!preview()){position(m,0,0);measure();return}
    if((m.dx||m.dy)&&editable())commit([{kind:'translate',ids:m.ids,dx:m.dx,dy:m.dy}])
    else measure()
  }
  function cancel(){
    if(motion){skipClick=motion.id;stopFrame(motion);position(motion,0,0);motion=null;nodeDown.value=false;measure()}
    if(box){const p=box.pointer;box=null;marquee.value=null;if(viewport.value?.hasPointerCapture(p))viewport.value.releasePointerCapture(p)}
  }
  function captureLost(e){
    if((motion&&motion.pointer===e.pointerId)||(box&&box.pointer===e.pointerId))cancel()
  }
  function beginBox(e){
    if(!editable()||!e.isPrimary||motion||e.button!==0||!e.shiftKey||e.target!==viewport.value)return false
    e.preventDefault()
    const r=viewport.value.getBoundingClientRect()
    box={pointer:e.pointerId,x:e.clientX,y:e.clientY,left:r.left,top:r.top,base:[...ids.value]}
    viewport.value.setPointerCapture(e.pointerId);updateBox(e);return true
  }
  function updateBox(e){
    if(!box||e.pointerId!==box.pointer)return false
    marquee.value={left:Math.min(e.clientX,box.x)-box.left,top:Math.min(e.clientY,box.y)-box.top,
      width:Math.abs(e.clientX-box.x),height:Math.abs(e.clientY-box.y)}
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
    if(!editable()||motion||box||!ids.value.length)return
    const newIds=ids.value.map(()=> 'n_'+crypto.randomUUID().replaceAll('-',''))
    if(await commit([{kind:'duplicate',ids:[...ids.value],newIds,dx:48,dy:48}])){
      set(newIds);notice.value='已复制 '+newIds.length+' 个节点，仅保留选区内部连线'
    }
  }
  return {ids,marquee,set,only,toggle,reconcile,select,start,move,finish,cancel,captureLost,beginBox,updateBox,finishBox,duplicate,
    active:()=>nodeDown.value||Boolean(marquee.value),selectAll:()=>{if(editable()&&!motion&&!box)set(graph.value.nodes.map(n=>n.id),selected.value)}}
}
