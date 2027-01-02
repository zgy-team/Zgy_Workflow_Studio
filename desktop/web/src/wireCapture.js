// Exact source ownership for transient ordinary and Alt wire gestures.
// A pending capture can disappear without any lostpointercapture event.
export function ownsWireCapture(button,pointer,viewport){
  if(!button?.isConnected||!viewport?.contains(button))return false
  try{return button.hasPointerCapture(pointer)}catch{return false}
}
export function releaseWireCapture(button,pointer){
  // Native capture may have ended, or its element may have been retired.
  // Cleanup of the overlay and pending origin must still complete.
  try{if(button?.hasPointerCapture(pointer))button.releasePointerCapture(pointer)}catch{/* already retired */}
}
export function claimWireCapture(button,pointer,viewport){
  if(!button?.isConnected||!viewport?.contains(button))return false
  try{button.setPointerCapture(pointer)}catch{return false}
  if(ownsWireCapture(button,pointer,viewport))return true
  releaseWireCapture(button,pointer)
  return false
}
