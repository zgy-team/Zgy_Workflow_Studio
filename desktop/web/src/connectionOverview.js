// Pure structural projection; never reads a node's x/y, parameters or DOM.
const keys=['source','output','target','input']
const text=v=>typeof v==='string'&&v.length>0
export function buildConnectionOverview(graph,id,describe){
 if(!graph||!text(id)||!Array.isArray(graph.nodes)||!Array.isArray(graph.edges)||typeof describe!=='function')return null
 const nodes=new Map()
 for(const node of graph.nodes){if(!text(node?.id)||!text(node.ref)||nodes.has(node.id))return null;nodes.set(node.id,node)}
 const source=nodes.get(id);if(!source)return null
 const incoming=[],outgoing=[],seen=new Set(),labels=new Map()
 for(const edge of graph.edges){
   if(edge?.source!==id&&edge?.target!==id)continue
   if(!keys.every(k=>text(edge[k]))||edge.source===edge.target)return null
   const direction=edge.target===id?'incoming':'outgoing',peerId=direction==='incoming'?edge.source:edge.target
   const peer=nodes.get(peerId),tuple=Object.freeze(Object.fromEntries(keys.map(k=>[k,edge[k]]))),key=JSON.stringify(keys.map(k=>tuple[k]))
   if(!peer||seen.has(key))return null
   seen.add(key)
   if(!labels.has(peer.ref)){
     const label=describe(peer.ref)?.label
     labels.set(peer.ref,text(label)?label:peer.ref)
   }
   const row=Object.freeze({direction,key,tuple,edge,peer,peerId,peerRef:peer.ref,peerLabel:labels.get(peer.ref),
     ownPort:direction==='incoming'?tuple.input:tuple.output,peerPort:direction==='incoming'?tuple.output:tuple.input})
   ;(direction==='incoming'?incoming:outgoing).push(row)
 }
 return Object.freeze({graph,source,sourceId:id,sourceRef:source.ref,incoming:Object.freeze(incoming),outgoing:Object.freeze(outgoing)})
}
export function sameConnectionRow(projection,row,graph,sourceId){
 if(!projection||!row||projection.graph!==graph||projection.sourceId!==sourceId||!text(sourceId)||
    !['incoming','outgoing'].includes(row.direction)||!projection[row.direction].includes(row)||
    projection.source.id!==sourceId||projection.source.ref!==projection.sourceRef||!graph.nodes.includes(projection.source)||
    row.peer.id!==row.peerId||row.peer.ref!==row.peerRef||!graph.nodes.includes(row.peer)||row.peerId===sourceId||
    !graph.edges.includes(row.edge)||!keys.every(k=>row.edge[k]===row.tuple[k]))return false
 return row.direction==='incoming'?row.tuple.target===sourceId&&row.tuple.source===row.peerId:row.tuple.source===sourceId&&row.tuple.target===row.peerId
}
