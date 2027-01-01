// Note cancellation is scoped to the same physical pointer and native button.
export function currentNotePointer(m,event){
 return Boolean(m&&event?.isTrusted===true&&event.pointerId===m.p&&event.currentTarget===m.el)
}
export function noteClickScope(m){
 return m?Object.freeze({id:m.id,pointer:m.p,element:m.el}):null
}
export function suppressNoteClick(scope,note,event){
 if(!scope||event?.isTrusted!==true||event.detail===0||note.id!==scope.id||event.currentTarget!==scope.element)return false
 // Older click MouseEvents omit pointerId. Native keyboard activation is
 // always excluded above; a fresh valid pointerdown retires the old scope.
 return !Number.isInteger(event.pointerId)||event.pointerId<=0||event.pointerId===scope.pointer
}
export function noteWindowScope(view){
 const {innerWidth:width,innerHeight:height,devicePixelRatio:dpr}=view
 return [width,height,dpr].every(Number.isFinite)&&width>0&&height>0&&dpr>0?Object.freeze({width,height,dpr}):null
}
export function sameNoteWindow(scope,view){
 return Boolean(scope&&scope.width===view.innerWidth&&scope.height===view.innerHeight&&scope.dpr===view.devicePixelRatio)
}
