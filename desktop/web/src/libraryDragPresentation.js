import {markRaw,ref,shallowRef} from 'vue'

// Keep pointer-frequency ghost updates local to the preview component.
// Its stable raw state box prevents parent prop evaluation from unwrapping
// the shallow ref; only a highlight change or gesture edge can affect the
// parent canvas controls. These refs are presentation, never edit authority.
export function createLibraryDragPresentation(){
 const previewState=markRaw({preview:shallowRef(null)})
 const highlightKey=ref(''),active=ref(false)
 function publish(value){
   previewState.preview.value=value
   highlightKey.value=value?.highlight||''
 }
 function setActive(value){active.value=Boolean(value)}
 return {previewState,highlightKey,active,publish,setActive}
}
