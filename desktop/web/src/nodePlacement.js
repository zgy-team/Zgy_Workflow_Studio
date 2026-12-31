// Canvas-first insertion: find the nearest free integer position in the visible
// view. If it is full, use the nearest legal position without resetting zoom.
const LIMIT=100000 // GraphWorkflow.parse coordinate contract.
const clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v))
export function chooseNodePlacement({nodes,notes=[],heights={},viewport,pan,zoom,width=248,height=210,gap=24}){
  if(!viewport||![viewport.width,viewport.height,pan?.x,pan?.y,zoom,width,height,gap].every(Number.isFinite)||zoom<=0||width<=0||height<=0||gap<0)return null
  const occupied=[
    ...nodes.map(n=>({x:n.x,y:n.y,w:width,h:Math.max(210,heights[n.id]||0)})),
    ...notes.map(n=>({x:n.x,y:n.y,w:212,h:125}))
  ].filter(r=>[r.x,r.y,r.w,r.h].every(Number.isFinite))
  const center={x:(viewport.width/2-pan.x)/zoom-width/2,y:(viewport.height/2-pan.y)/zoom-height/2}
  // Each obstacle forbids an integer rectangle of possible new-node top-left
  // positions. For each feasible x boundary, merge the blocked y intervals;
  // the closest permitted y is at the center or an interval boundary.
  // O(N² log N), only on insertion; no per-frame layout work.
  const blocked=occupied.map(r=>({
    l:Math.floor(r.x-width-gap)+1,r:Math.ceil(r.x+r.w+gap)-1,
    t:Math.floor(r.y-height-gap)+1,b:Math.ceil(r.y+r.h+gap)-1
  }))
  function find(l,t,r,b){
    l=Math.max(-LIMIT,Math.ceil(l));t=Math.max(-LIMIT,Math.ceil(t))
    r=Math.min(LIMIT,Math.floor(r));b=Math.min(LIMIT,Math.floor(b))
    if(l>r||t>b)return null
    const cx=clamp(Math.round(center.x),l,r),cy=clamp(Math.round(center.y),t,b)
    const obstacles=blocked.filter(o=>o.l<=r&&o.r>=l&&o.t<=b&&o.b>=t)
    const xs=new Set([l,r,cx])
    for(const o of obstacles)for(const x of [o.l-1,o.r+1])if(x>=l&&x<=r)xs.add(x)
    let best=null,score=Infinity
    function consider(x,y){
      const d=(x-center.x)**2+(y-center.y)**2
      if(!best||d<score||d===score&&(x<best.x||x===best.x&&y<best.y)){best={x,y};score=d}
    }
    for(const x of xs){
      const intervals=obstacles.filter(o=>o.l<=x&&o.r>=x).sort((a,b)=>a.t-b.t||a.b-b.b)
      let cursor=t
      for(const o of intervals){
        if(o.t>cursor)consider(x,clamp(cy,cursor,Math.min(b,o.t-1)))
        cursor=Math.max(cursor,o.b+1)
        if(cursor>b)break
      }
      if(cursor<=b)consider(x,clamp(cy,cursor,b))
    }
    return best
  }
  return find((16-pan.x)/zoom,(16-pan.y)/zoom,(viewport.width-16-pan.x)/zoom-width,(viewport.height-16-pan.y)/zoom-height)
    ||find(-LIMIT,-LIMIT,LIMIT,LIMIT)
}
export function revealNodeAtZoom({position,viewport,pan,zoom,width=248,height=210}){
  const margin=16
  const x=position.x*zoom+pan.x,y=position.y*zoom+pan.y,w=width*zoom,h=height*zoom
  const dx=w>viewport.width-2*margin?viewport.width/2-(x+w/2):x<margin?margin-x:x+w>viewport.width-margin?viewport.width-margin-(x+w):0
  const dy=h>viewport.height-2*margin?viewport.height/2-(y+h/2):y<margin?margin-y:y+h>viewport.height-margin?viewport.height-margin-(y+h):0
  return {x:pan.x+dx,y:pan.y+dy}
}

// A deliberate library drop is not the automatic shelf-add search. It keeps
// the integer top-left under the cursor and declines occupied rectangles.
export function dropNodePlacement({point,viewport,pan,zoom,width=248,height=210,obstacles=[]}){
  if(!point||!viewport||![point.x,point.y,viewport.left,viewport.top,viewport.width,viewport.height,
    pan?.x,pan?.y,zoom,width,height].every(Number.isFinite)||zoom<=0||width<=0||height<=0)return null
  const px=point.x-viewport.left,py=point.y-viewport.top
  if(px<0||py<0||px>=viewport.width||py>=viewport.height)return null
  const position={x:Math.round((px-pan.x)/zoom),y:Math.round((py-pan.y)/zoom)}
  const valid=Math.abs(position.x)<=LIMIT&&Math.abs(position.y)<=LIMIT&&!obstacles.some(r=>
    position.x<r.x+r.w&&position.x+width>r.x&&position.y<r.y+r.h&&position.y+height>r.y)
  return {position,valid,style:{transform:'translate3d('+(position.x*zoom+pan.x)+'px,'+(position.y*zoom+pan.y)+'px,0)',
    width:width*zoom+'px',height:height*zoom+'px'}}
}
