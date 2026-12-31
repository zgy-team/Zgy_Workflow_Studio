// Explicit selection only. This planner never mutates the graph, enters a
// composite, changes a camera, or guesses coordinates from a wire screen hit.
import {sameJson} from './edgeSelection.js'
export const TOPOLOGY_ARRANGEMENT='topology'
export const sameTopologyGeometry=(first,next)=>sameJson(first,next)
const MAX_SELECTED=64,MAX_NODES=128,MAX_EDGES=1024,MAX_LAYOUT=64,BOUND=100000
const H_GAP=96,V_GAP=56,COMPONENT_GAP=96,COLLISION_GAP=8
const byId=(a,b)=>a<b?-1:a>b?1:0
const validId=id=>typeof id==='string'&&id.length>0
const finite=Number.isFinite
const pointValid=p=>finite(p?.x)&&finite(p?.y)&&Math.abs(p.x)<=BOUND&&Math.abs(p.y)<=BOUND
const boxValid=b=>finite(b?.x)&&finite(b?.y)&&finite(b?.width)&&finite(b?.height)&&b.width>0&&b.height>0
function selectionTopology(graph,ids){
 if(!Array.isArray(ids)||ids.length<2||ids.length>MAX_SELECTED||new Set(ids).size!==ids.length)
   throw Error('按流程排列需要明确选中 2 至 64 个节点。')
 if(!Array.isArray(graph?.nodes)||graph.nodes.length>MAX_NODES||!Array.isArray(graph.edges)||graph.edges.length>MAX_EDGES)
   throw Error('当前工作流结构无效。')
 const known=new Set()
 for(const node of graph.nodes){if(!validId(node?.id)||known.has(node.id))throw Error('当前工作流节点无效。');known.add(node.id)}
 for(const id of ids)if(!known.has(id))throw Error('当前选区已改变。')
 const incoming=new Map(ids.map(id=>[id,new Set()])),outgoing=new Map(ids.map(id=>[id,new Set()]))
 let internal=0
 for(const edge of graph.edges){
   if(!known.has(edge?.source)||!known.has(edge?.target))throw Error('当前工作流连线无效。')
   if(!outgoing.has(edge.source)||!incoming.has(edge.target))continue
   if(!outgoing.get(edge.source).has(edge.target)){
     outgoing.get(edge.source).add(edge.target);incoming.get(edge.target).add(edge.source);internal++
   }
 }
 if(!internal)throw Error('选区内至少需要一条有向连线。')
 // Longest-path rank in a Kahn walk. Parallel typed wires do not increase
 // indegree or distort ranks. An invalid cycle is never laid out.
 const degree=new Map(ids.map(id=>[id,incoming.get(id).size])),rank=new Map(ids.map(id=>[id,0]))
 const ready=ids.filter(id=>degree.get(id)===0).sort(byId)
 let count=0
 while(ready.length){
   const id=ready.shift();count++
   for(const target of outgoing.get(id)){
     rank.set(target,Math.max(rank.get(target),rank.get(id)+1))
     degree.set(target,degree.get(target)-1)
     if(degree.get(target)===0){ready.push(target);ready.sort(byId)}
   }
 }
 if(count!==ids.length)throw Error('选区存在循环连线，无法按有向流程排列。')
 // Weak components remain separate vertical lanes; paths through nodes
 // outside the selection do not merge these components or set depth.
 const components=[],seen=new Set()
 for(const id of [...ids].sort(byId)){
   if(seen.has(id))continue
   const members=[id];seen.add(id)
   for(let i=0;i<members.length;i++)for(const next of [...incoming.get(members[i]),...outgoing.get(members[i])])
     if(!seen.has(next)){seen.add(next);members.push(next)}
   components.push(members)
 }
 return {known,rank,components}
}
export function topologySelectionAvailable(graph,ids){
 try{selectionTopology(graph,ids);return true}catch{return false}
}
const orderRows=(a,b)=>a.y-b.y||a.x-b.x||byId(a.id,b.id)
const overlap=(a,b,gap=0)=>a.x<b.x+b.width+gap&&a.x+a.width+gap>b.x&&a.y<b.y+b.height+gap&&a.y+a.height+gap>b.y
function checkGeometry(graph,rows,obstacles){
 if(!Array.isArray(rows)||rows.length!==graph.nodes.length||!Array.isArray(obstacles)||obstacles.length>MAX_LAYOUT*2)
   throw Error('画布外框尚未就绪，请稍后重试。')
 const measured=new Map()
 for(const row of rows){
   if(!validId(row?.id)||measured.has(row.id)||!boxValid(row)||!pointValid(row))throw Error('画布节点外框无效。')
   measured.set(row.id,row)
 }
 for(const node of graph.nodes){
   const r=measured.get(node.id)
   if(!r||r.x!==node.x||r.y!==node.y)throw Error('画布节点位置已改变，请重新排列。')
 }
 for(const row of obstacles)if(!boxValid(row))throw Error('画布标注外框尚未就绪。')
 return measured
}
// Deterministic left-to-right rank columns, true width/height, fixed
// top-left anchor. No global auto-move or distant fallback on collision.
export function arrangeTopology(graph,ids,rows,obstacles=[]){
 const {rank,components}=selectionTopology(graph,ids),measured=checkGeometry(graph,rows,obstacles)
 const selected=new Set(ids),chosen=ids.map(id=>measured.get(id)),maxRank=Math.max(...rank.values())
 const widths=Array(maxRank+1).fill(0),minX=Math.min(...chosen.map(r=>r.x)),minY=Math.min(...chosen.map(r=>r.y))
 for(const row of chosen)widths[rank.get(row.id)]=Math.max(widths[rank.get(row.id)],row.width)
 const columns=[minX]
 for(let i=1;i<widths.length;i++)columns[i]=columns[i-1]+widths[i-1]+H_GAP
 const lanes=components.map(members=>{
   const items=members.map(id=>measured.get(id)).sort(orderRows)
   return {items,minY:Math.min(...items.map(r=>r.y)),minX:Math.min(...items.map(r=>r.x)),key:[...members].sort(byId)[0]}
 }).sort((a,b)=>a.minY-b.minY||a.minX-b.minX||byId(a.key,b.key))
 const targets=[];let laneY=minY
 for(const lane of lanes){
   const layerItems=new Map()
   for(const row of lane.items){
     const depth=rank.get(row.id)
     if(!layerItems.has(depth))layerItems.set(depth,[])
     layerItems.get(depth).push(row)
   }
   let bottom=laneY
   for(const [depth,items] of [...layerItems].sort((a,b)=>a[0]-b[0])){
     let y=laneY
     for(const row of items){
       const target={id:row.id,x:columns[depth],y,width:row.width,height:row.height}
       targets.push(target)
       bottom=Math.max(bottom,y+row.height);y+=row.height+V_GAP
     }
   }
   laneY=bottom+COMPONENT_GAP
 }
 const fixed=[...rows.filter(row=>!selected.has(row.id)),...obstacles]
 for(let i=0;i<targets.length;i++){
   const target=targets[i]
   if(!boxValid(target)||!pointValid(target)||target.x+target.width>BOUND||target.y+target.height>BOUND)
     throw Error('排列结果超出画布坐标范围，未移动节点。')
   if(targets.slice(0,i).some(other=>overlap(target,other))||fixed.some(other=>overlap(target,other,COLLISION_GAP)))
     throw Error('排列区域与其他节点或固定标注重叠，请先移至空白区域，未移动节点。')
 }
 // Stable operation order independent of selection click order. No empty
 // edit and no needless writes for an already arranged selection.
 return targets.sort((a,b)=>byId(a.id,b.id)).flatMap(target=>{
   const old=measured.get(target.id)
   return Math.abs(old.x-target.x)<0.0001&&Math.abs(old.y-target.y)<0.0001?[]:
     [{kind:'move',id:target.id,x:target.x,y:target.y}]
 })
}
// Read each actual article/annotation box once per explicit snapshot, outside
// any per-frame path. The caller rechecks a second snapshot before admission.
// Group labels without selected members are fixed obstacles. Affected group
// decoration follows its members normally; layout records and note positions
// are never rewritten by this operation.
export function measureTopologyGeometry(workspace,graph,layout,ids,zoom){
 const {known}=selectionTopology(graph,ids)
 if(!workspace||!finite(zoom)||zoom<=0||!Array.isArray(layout?.notes)||layout.notes.length>MAX_LAYOUT||
    !Array.isArray(layout.groups)||layout.groups.length>MAX_LAYOUT)throw Error('画布布局尚未就绪。')
 const origin=workspace.getBoundingClientRect()
 if(!finite(origin.left)||!finite(origin.top))throw Error('画布坐标尚未就绪。')
 const logical=v=>Math.round(v/zoom*64)/64
 const worldBox=el=>{
   const r=el.getBoundingClientRect(),box={x:logical(r.left-origin.left),y:logical(r.top-origin.top),width:logical(r.width),height:logical(r.height)}
   if(!boxValid(box))throw Error('画布外框尚未就绪，请稍后重试。')
   return box
 }
 const nodes=new Map(graph.nodes.map(n=>[n.id,n])),rows=[],seen=new Set()
 for(const el of workspace.querySelectorAll('article[data-node-id]')){
   const id=el.dataset.nodeId,node=nodes.get(id)
   if(!node||seen.has(id)||!pointValid(node))throw Error('画布节点投影无效，请重新排列。')
   const box=worldBox(el)
   if(Math.abs(box.x-node.x)>0.5||Math.abs(box.y-node.y)>0.5)throw Error('画布节点位置尚未就绪，请稍后重试。')
   rows.push({id,x:node.x,y:node.y,width:box.width,height:box.height});seen.add(id)
 }
 if(seen.size!==known.size)throw Error('画布节点外框缺失，请稍后重试。')
 const obstacles=[],noteIds=new Map(layout.notes.map(n=>[n.id,n])),seenNotes=new Set()
 if(noteIds.size!==layout.notes.length)throw Error('画布注释标识无效。')
 for(const el of workspace.querySelectorAll('.canvas-note[data-annotation-id]')){
   const id=el.dataset.annotationId,note=noteIds.get(id)
   if(!note||seenNotes.has(id)||!pointValid(note))throw Error('画布注释投影无效。')
   const box=worldBox(el)
   if(Math.abs(box.x-note.x)>0.5||Math.abs(box.y-note.y)>0.5)throw Error('画布注释位置尚未就绪。')
   obstacles.push(box);seenNotes.add(id)
 }
 if(seenNotes.size!==noteIds.size)throw Error('画布注释外框缺失。')
 const selected=new Set(ids),groups=new Map(),seenGroups=new Set()
 for(const group of layout.groups){
   if(!validId(group?.id)||groups.has(group.id)||!Array.isArray(group.nodeIds)||!group.nodeIds.length||
      new Set(group.nodeIds).size!==group.nodeIds.length||[...group.nodeIds].some(id=>!known.has(id)))throw Error('画布分组无效。')
   groups.set(group.id,group)
 }
 for(const el of workspace.querySelectorAll('[data-testid="group-label"]')){
   const id=el.closest('.visual-group[data-annotation-id]')?.dataset.annotationId,group=groups.get(id)
   if(!group||seenGroups.has(id))throw Error('画布分组标题投影无效。')
   if(!group.nodeIds.some(id=>selected.has(id)))obstacles.push(worldBox(el))
   seenGroups.add(id)
 }
 if(seenGroups.size!==groups.size)throw Error('画布分组标题外框缺失。')
 return {rows,obstacles}
}
