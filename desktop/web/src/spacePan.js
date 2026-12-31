// Mouse-only temporary camera shortcut. No graph, DOM, requests, or capture
// ownership here; App owns the existing camera gesture and admission.
export const isSpace=e=>e?.code==='Space'||e?.key===' '||e?.key==='Spacebar'
export const plainSpace=e=>!!(e?.isTrusted&&!e.defaultPrevented&&isSpace(e)&&!e.isComposing&&e.keyCode!==229&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.shiftKey)
export const primaryLeft=e=>!!(e?.isTrusted&&!e.defaultPrevented&&e.isPrimary&&e.pointerType==='mouse'&&e.button===0&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.shiftKey)
export function createSpaceClickGuard(){
 let pointer=null,previousSpace=false,doubleBlock=false
 function fresh(e){
  if(!e?.isTrusted||!e.isPrimary||e.button!==0)return
  pointer=null;doubleBlock=previousSpace;previousSpace=false
 }
 function capture(pointerId){pointer=pointerId;previousSpace=true;doubleBlock=true}
 const mouseClick=e=>!!(e?.isTrusted&&e.button===0&&e.detail>0)
 function click(e){
  if(!mouseClick(e))return false
  // PointerEvent click can carry the actual pointer id. Legacy MouseEvent has
  // none; the fresh-down boundary prevents consuming a later ordinary click.
  if(pointer!==null&&(!(e.pointerId>0)||pointer===e.pointerId)){previousSpace=true;doubleBlock=true;return true}
  if(e.detail===1){doubleBlock=false;previousSpace=false}
  return false
 }
 function double(e){if(!mouseClick(e)||!doubleBlock)return false;doubleBlock=false;return true}
 return {fresh,capture,click,double}
}
