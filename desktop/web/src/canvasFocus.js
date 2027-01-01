// Pure center-preserving camera math for an explicit local view resize.
const finite=Number.isFinite
const validSize=s=>Boolean(s&&finite(s.width)&&finite(s.height)&&s.width>0&&s.height>0)
export function focusCameraAnchor(size,pan,zoom){
 if(!validSize(size)||!pan||![pan.x,pan.y,zoom].every(finite)||zoom<=0)return null
 const x=(size.width/2-pan.x)/zoom,y=(size.height/2-pan.y)/zoom
 return finite(x)&&finite(y)?Object.freeze({x,y,zoom}):null
}
export function focusCameraPan(anchor,size){
 if(!anchor||!validSize(size)||![anchor.x,anchor.y,anchor.zoom].every(finite)||anchor.zoom<=0)return null
 const x=size.width/2-anchor.x*anchor.zoom,y=size.height/2-anchor.y*anchor.zoom
 return finite(x)&&finite(y)?{x,y}:null
}
export function sameFocusCameraScope(a,b){
 return Boolean(a&&b&&a.page==='graph'&&Object.keys(a).every(k=>a[k]===b[k]))
}
