// Visual-only wire selection. Complete graph, occupancy and geometry remain
// the owner's original arrays; never derive an edit from this projection.
const text=v=>typeof v==='string'&&v.length>0
const edgeKey=edge=>edge&&['source','output','target','input'].every(k=>text(edge[k]))?JSON.stringify([edge.source,edge.output,edge.target,edge.input]):''
export function wireActivityVisibility(down,gesture,panel){
 const origin=down?gesture?.o?.id:panel?.o?.id
 const old=down&&gesture?.move?gesture.move.scope.edge.tuple:panel?.type==='insert'?panel.edge:panel?.type==='replace'?panel.ops?.find(op=>op.kind==='disconnect'):null
 const key=edgeKey(old)
 // An incomplete active identity must not hide the actual previous edge.
 const showAll=Boolean((down||panel?.type==='pick')&&!text(origin)||down&&gesture?.move&&!key||['insert','replace'].includes(panel?.type)&&!key)
 return Object.freeze({origin:text(origin)?origin:'',edgeKey:key,showAll})
}
export function relatedCanvasEdges(edges,selected,pendingId='',selectedKey='',active=null){
 // Default/no-selection caller keeps the exact original array and all hits.
 if(!selected?.size||active?.showAll||text(active?.edgeKey)&&!edges.some(e=>e.key===active.edgeKey))return edges
 const ids=new Set(selected)
 if(text(pendingId))ids.add(pendingId)
 if(text(active?.origin))ids.add(active.origin)
 return edges.filter(e=>e.key===selectedKey||e.key===active?.edgeKey||ids.has(e.link.source)||ids.has(e.link.target))
}

// Library hit indexing is allowed only when the actual keyed SVG membership
// corresponds to the captured view. This is checked at press only in the
// opted-in mode; no extra DOM enumeration on default or pointermove.
export function exactRenderedWireKeys(expected,paths){
 const keys=new Set(expected.map(e=>e.key)),seen=new Set()
 if(keys.size!==expected.length)return false
 for(const path of paths){
   const wrapper=path.closest?.('[data-insert-edge]')
   if(!wrapper)return false
   const key=JSON.stringify(['source','output','target','input'].map(k=>wrapper.getAttribute('data-edge-'+k)))
   if(!keys.has(key)||seen.has(key))return false
   seen.add(key)
 }
 return seen.size===keys.size
}
