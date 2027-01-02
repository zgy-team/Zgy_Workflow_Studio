// Fit the existing conservative node/annotation bounds, not the empty world
// origin. This is a one-shot camera calculation shared by manual and load fit.
export function fitCanvasCamera(nodes,notes,heights,nodeWidth,margin,viewWidth,viewHeight){
  if(![viewWidth,viewHeight].every(v=>Number.isFinite(v)&&v>0))return null
  if(!nodes.length&&!notes.length)return {zoom:1,pan:{x:36,y:40}}
  let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity
  function include(left,top,right,bottom){
    if(![left,top,right,bottom].every(Number.isFinite)||right<=left||bottom<=top)return false
    minX=Math.min(minX,left);minY=Math.min(minY,top);maxX=Math.max(maxX,right);maxY=Math.max(maxY,bottom)
    return true
  }
  // Preserve the existing intentionally conservative dimensions, group
  // clearance, and note bounds, including unavailable measured node heights.
  for(const n of nodes){
    if(!include(n.x-margin,n.y-margin,n.x+nodeWidth+margin,n.y+Math.max(210,heights[n.id]||0)+margin))return null
  }
  for(const n of notes)if(!include(n.x,n.y,n.x+212,n.y+125))return null
  const width=maxX-minX,height=maxY-minY
  if(![width,height].every(v=>Number.isFinite(v)&&v>0))return null
  const zoom=Math.max(.25,Math.min(1,(viewWidth-65)/width,(viewHeight-65)/height))
  // At minimum zoom the graph may genuinely exceed the viewport. Keep its
  // centre visible, rather than clamping one corner and clipping only one side.
  const pan={x:(viewWidth-width*zoom)/2-minX*zoom,y:(viewHeight-height*zoom)/2-minY*zoom}
  return [pan.x,pan.y].every(Number.isFinite)?{zoom,pan}:null
}
