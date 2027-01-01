// World-space snapping. All geometry is captured once from the known graph;
// pointer move uses only constant-size arithmetic, never a DOM measurement.
export const SNAP_STEP=20
const LIMIT=100000
const canonicalZero=v=>v===0?0:v
export function captureSnapAnchor(rows,pressedId,group=false){
 if(!Array.isArray(rows)||!rows.length)return null
 let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity,anchor=null
 for(const row of rows){
   if(![row.x,row.y].every(v=>Number.isFinite(v)&&Math.abs(v)<=LIMIT))return null
   minX=Math.min(minX,row.x);minY=Math.min(minY,row.y);maxX=Math.max(maxX,row.x);maxY=Math.max(maxY,row.y)
   if(row.n.id===pressedId)anchor=row
 }
 if(!group&&!anchor)return null
 return {x:group?minX:anchor.x,y:group?minY:anchor.y,minX,minY,maxX,maxY}
}
// Nearest world multiple, exact ties toward +infinity (Math.round).
// Keep an axis still inside the original 3-pixel physical threshold, and
// do not jump backwards from an off-grid starting anchor.
function axis(anchor,pixels,scale){
 if(Math.abs(pixels)<3)return 0
 const raw=pixels/scale
 const delta=Math.round((anchor+raw)/SNAP_STEP)*SNAP_STEP-anchor
 return canonicalZero(Math.sign(delta)===Math.sign(raw)?delta:0)
}
export function snappedTranslation(anchor,px,py,scale){
 if(!anchor||![px,py,scale].every(Number.isFinite)||scale<=0)return null
 const dx=axis(anchor.x,px,scale),dy=axis(anchor.y,py,scale)
 if(![dx,dy].every(v=>Number.isFinite(v)&&Math.abs(v)<=2*LIMIT)||
    anchor.minX+dx < -LIMIT||anchor.maxX+dx > LIMIT||anchor.minY+dy < -LIMIT||anchor.maxY+dy > LIMIT)return null
 return {dx,dy}
}
