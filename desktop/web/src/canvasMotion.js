// 只记录选中节点及相邻端点；其余图形不参与手势更新。
export function snapshot(allNodes,edges,ids){
  const members=new Set(ids), nodes=allNodes.filter(n=>members.has(n.id))
  const affected=[]
  for(const edge of edges){
    const e=edge.link
    if(e&&(members.has(e.source)||members.has(e.target)))
      affected.push({edge,from:members.has(e.source),to:members.has(e.target),x1:edge.x1,y1:edge.y1,x2:edge.x2,y2:edge.y2})
  }
  return {ids:[...members],nodes:nodes.map(n=>({n,x:n.x,y:n.y})),affected}
}
export function position(m,dx,dy){
  for(const {n,x,y} of m.nodes){n.x=x+dx;n.y=y+dy}
  for(const {edge,from,to,x1,y1,x2,y2} of m.affected){
    if(from){edge.x1=x1+dx;edge.y1=y1+dy}
    if(to){edge.x2=x2+dx;edge.y2=y2+dy}
  }
}

export function createNudgePreview(capture){
  let motion=null, frame=null, offset=null
  const reset=()=>{
    if(frame!==null)cancelAnimationFrame(frame)
    frame=null
    if(motion)position(motion,0,0)
    motion=null
  }
  function update(delta){
    if(!delta){reset();return}
    motion??=capture()
    offset=delta
    const current=motion
    if(frame===null)frame=requestAnimationFrame(()=>{
      if(current!==motion)return
      frame=null
      position(current,offset.dx,offset.dy)
    })
  }
  return {update,active:()=>motion!==null}
}
