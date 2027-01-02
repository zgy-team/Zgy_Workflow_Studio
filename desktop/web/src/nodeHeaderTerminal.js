// Only the still-pending ordinary node header gesture may adopt an actual
// terminal point. Started Kit drags and non-mouse paths keep their actor.
const plain=e=>!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey
const primaryMouse=e=>e?.isTrusted===true&&e.isPrimary===true&&e.pointerType==='mouse'&&e.button===0&&plain(e)
export const isPlainHeaderPress=e=>primaryMouse(e)&&e.type==='pointerdown'&&e.buttons===1&&!e.defaultPrevented

export function validHeaderBinding(scope){
 const {header,article,anchor,root,view,id}=scope||{}
 return Boolean(header?.isConnected&&header.matches('header.zgy-gnode__header')&&header.parentElement===article&&
   article?.matches('article[data-node-id]')&&article.dataset.nodeId===id&&article.parentElement===anchor&&
   anchor?.matches('.node-anchor[data-node-id]')&&anchor.dataset.nodeId===id&&anchor.parentElement===root&&
   root?.parentElement===view&&view?.contains(header))
}

export function headerBinding(id,e,root,view){
 if(!isPlainHeaderPress(e)||e.target?.closest?.('button,input,label,textarea,select,a,[contenteditable=true]'))return null
 const header=e.target?.closest?.('.zgy-gnode__header')
 const scope={id,header,article:header?.parentElement,anchor:e.currentTarget,root,view}
 return validHeaderBinding(scope)?scope:null
}

// Sample only at a pending header's press and terminal release. A resize or
// pane movement may preserve graph/zoom/pan identity yet change screen space.
export function headerViewportGeometry(view){
 const rect=view?.getBoundingClientRect?.(),win=view?.ownerDocument?.defaultView
 const values=[rect?.left,rect?.top,rect?.width,rect?.height,win?.innerWidth,win?.innerHeight,win?.devicePixelRatio]
 return values.every(Number.isFinite)&&values.slice(2).every(n=>n>0)?Object.freeze(values):null
}
export function sameHeaderViewportGeometry(original,view){
 const current=headerViewportGeometry(view)
 return Boolean(original&&current&&original.length===current.length&&original.every((n,i)=>n===current[i]))
}

function sameHeader(scope,e){return e.target?.closest?.('.zgy-gnode__header')===scope.header}
export function pendingHeaderRelease(p,e){
 const scope=p?.terminal
 return Boolean(scope&&primaryMouse(e)&&e.type==='pointerup'&&e.buttons===0&&!e.defaultPrevented&&
   e.pointerId===p.pointer&&e.currentTarget===scope.anchor&&sameHeader(scope,e)&&validHeaderBinding(scope)&&
   scope.header===p.capture&&scope.header.hasPointerCapture(p.pointer)&&Math.hypot(e.clientX-p.x,e.clientY-p.y)>=3)
}

// Native mouse click is a PointerEvent on modern Chromium, but may report
// isPrimary=false; dblclick can be a legacy MouseEvent with no pointerId.
// Require exact header, terminal coordinates, button and positive detail.
function nativeClick(token,e){
 return e?.isTrusted===true&&e.button===0&&e.detail>0&&
   (e.pointerType===undefined||e.pointerType===''||e.pointerType==='mouse')&&
   (!(e.pointerId>0)||e.pointerId===token.pointer)&&sameHeader(token.scope,e)
}
const samePoint=(token,e)=>e.clientX===token.x&&e.clientY===token.y

export function createHeaderTailGuard(current){
 let token=null
 function mark(scope,e){token={scope,pointer:e.pointerId,x:e.clientX,y:e.clientY,phase:'tail'}}
 function fresh(e){
   if(!token||e?.isTrusted!==true)return
   // The next genuine press must get its normal click. If it is the second
   // click of the browser's earlier drag-click sequence, only the mixed
   // double-click is suppressed, never two new genuine clicks.
   if(token.phase==='afterTail'&&current(token.scope)&&isPlainHeaderPress(e)&&sameHeader(token.scope,e)&&e.pointerId===token.pointer){
     token.phase='fresh'
   }else token=null
 }
 function click(e){
   if(!token||!current(token.scope)||!nativeClick(token,e))return false
   if(token.phase==='tail'&&samePoint(token,e)){
     token.phase=e.detail>=2?'double':'afterTail'
     return true
   }
   if(token.phase==='fresh'){
     if(e.detail>=2){token.phase='double';token.x=e.clientX;token.y=e.clientY}
     else token=null
   }
   return false
 }
 function double(e){
   if(!token||token.phase!=='double'||!current(token.scope)||!nativeClick(token,e)||e.detail<2||!samePoint(token,e))return false
   token=null;return true
 }
 return {mark,fresh,click,double}
}
