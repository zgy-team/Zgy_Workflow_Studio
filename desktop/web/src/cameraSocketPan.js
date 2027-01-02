// Kit stops propagation at graph socket buttons before the ordinary viewport
// bubble pan. Only an actual enabled socket of the current graph may admit
// the mouse-middle exception during the existing viewport capture handler.
export function socketMiddlePanTarget(e,view,root,graph,describe){
 if(e?.isTrusted!==true||e.isPrimary!==true||e.pointerType!=='mouse'||e.button!==1||!view||root?.parentElement!==view||!Array.isArray(graph?.nodes))return null
 const socket=e.target?.closest?.('button.zgy-gport__socket'),row=socket?.closest?.('[data-port-id][data-port-direction]')
 const article=row?.closest?.('article[data-node-id]'),anchor=article?.parentElement
 if(!socket||socket.disabled||socket.matches(':disabled')||!row||row.querySelector('button.zgy-gport__socket')!==socket||
    !article||!anchor?.matches('.node-anchor[data-node-id]')||anchor.parentElement!==root||!view.contains(socket)||
    anchor.dataset.nodeId!==article.dataset.nodeId)return null
 const direction=row.dataset.portDirection
 if(direction!=='input'&&direction!=='output')return null
 const nodes=graph.nodes.filter(n=>n.id===article.dataset.nodeId)
 if(nodes.length!==1)return null
 const spec=describe(nodes[0].ref),ports=spec?.[direction==='input'?'inputs':'outputs']
 return spec?.ref===nodes[0].ref&&Array.isArray(ports)&&ports.filter(p=>p.name===row.dataset.portId).length===1?socket:null
}

// Claim the one native pointer before creating the camera actor or consuming
// the event. Never retire a previous owner if capture failed.
export function releaseSocketPanCapture(view,pointer){
 try{if(view.hasPointerCapture(pointer))view.releasePointerCapture(pointer)}catch{}
}
export function trySocketPanCapture(view,pointer){
 let attempted=false
 try{
   if(view.hasPointerCapture(pointer))return false
   attempted=true
   view.setPointerCapture(pointer)
   return view.hasPointerCapture(pointer)
 }catch{
   if(attempted)releaseSocketPanCapture(view,pointer)
   return false
 }
}
