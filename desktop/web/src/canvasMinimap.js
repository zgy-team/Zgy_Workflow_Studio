// A fixed node-space overview. Camera motion does not participate in this model.
const finite=Number.isFinite
export function minimapGeometry(nodes,width,heights){
 if(!Array.isArray(nodes)||!nodes.length||!finite(width)||width<=0)return null
 let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;const parts=[]
 for(const n of nodes){
   const h=heights.get(n.id)
   if(!finite(n.x)||!finite(n.y)||!finite(h)||h<=0)return null
   minX=Math.min(minX,n.x);minY=Math.min(minY,n.y);maxX=Math.max(maxX,n.x+width);maxY=Math.max(maxY,n.y+h)
   parts.push(`M${n.x} ${n.y}h${width}v${h}h${-width}Z`)
 }
 const x=minX-48,y=minY-48,w=maxX-minX+96,h=maxY-minY+96
 if(![x,y,w,h].every(finite)||w<=0||h<=0)return null
 return Object.freeze({x,y,w,h,path:parts.join('')})
}
export function minimapViewport(pan,zoom,size){
 if(!pan||!finite(pan.x)||!finite(pan.y)||!finite(zoom)||zoom<=0||!size||!finite(size.width)||!finite(size.height)||size.width<=0||size.height<=0)return null
 return {x:-pan.x/zoom,y:-pan.y/zoom,w:size.width/zoom,h:size.height/zoom}
}
export function minimapPoint(model,rect,clientX,clientY){
 if(!model||!rect||![rect.left,rect.top,rect.width,rect.height,clientX,clientY].every(finite)||rect.width<=0||rect.height<=0)return null
 const scale=Math.min(rect.width/model.w,rect.height/model.h),w=model.w*scale,h=model.h*scale
 const x=clientX-rect.left-(rect.width-w)/2,y=clientY-rect.top-(rect.height-h)/2
 // Letterboxing and outside release are not valid map clicks.
 if(x<0||y<0||x>w||y>h)return null
 return {x:model.x+x/scale,y:model.y+y/scale}
}
export function minimapPan(point,zoom,size){
 if(!point||!finite(point.x)||!finite(point.y)||!finite(zoom)||zoom<=0||!size||!finite(size.width)||!finite(size.height)||size.width<=0||size.height<=0)return null
 return {x:size.width/2-point.x*zoom,y:size.height/2-point.y*zoom}
}
export function minimapOutside(model,view){return Boolean(model&&view&&(view.x+view.w<=model.x||view.x>=model.x+model.w||view.y+view.h<=model.y||view.y>=model.y+model.h))}
