// Search the current graph's display metadata only. Never index params,
// scene paths or hidden child graphs, and never measure/render a node here.
const fold=value=>String(value??'').normalize('NFKC').trim().toLowerCase()
export function indexCanvasNodes(nodes,specFor,groups=[]){
 const membership=new Map()
 for(const group of groups)for(const id of group.nodeIds||[]){
   if(!membership.has(id))membership.set(id,[])
   membership.get(id).push(String(group.title||''))
 }
 return Object.freeze(nodes.map((n,order)=>{
   const spec=specFor(n.ref),label=String(spec?.label||n.ref),category=String(spec?.category||''),groupNames=Object.freeze(membership.get(n.id)||[])
   return Object.freeze({id:n.id,label,category,groupNames,ref:n.ref,order,
     keyId:fold(n.id),keyLabel:fold(label),keyRef:fold(n.ref),keyText:fold([n.id,label,category,n.ref,...groupNames].join(' '))})
 }))
}
export function findCanvasNodes(rows,query){
 const q=fold(query),terms=q.split(/\s+/u).filter(Boolean)
 if(!terms.length)return rows
 const matches=[]
 for(const row of rows){
   if(!terms.every(term=>row.keyText.includes(term)))continue
   const rank=row.keyId===q?0:row.keyLabel===q?1:row.keyId.startsWith(q)||row.keyLabel.startsWith(q)?2:row.keyRef.startsWith(q)?3:4
   matches.push({row,rank})
 }
 return matches.sort((a,b)=>a.rank-b.rank||a.row.order-b.row.order).map(x=>x.row)
}
// The event and focus identity are both checked; a port button or native
// property input must retain its own shortcuts. Synthetic keys are ignored.
export function isCanvasFindKey(e,viewport,focused){
 return Boolean(e?.isTrusted&&!e.defaultPrevented&&!e.isComposing&&e.keyCode!==229&&(e.ctrlKey||e.metaKey)&&!e.altKey&&!e.shiftKey&&e.key?.toLowerCase()==='f'&&e.target===focused&&viewport&&
   (focused===viewport||focused?.matches?.('article[data-node-id]')&&viewport.contains(focused)))
}
