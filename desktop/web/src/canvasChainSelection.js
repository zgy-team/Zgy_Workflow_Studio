// A local, bounded projection of the current graph layer. Do not inspect
// composite contents, coordinates, execution state or mutate the document.
const MAX_NODES=128,MAX_EDGES=1024
const validId=id=>typeof id==='string'&&id.length>0
export function canvasChainSelections(graph,selection){
 if(!Array.isArray(graph?.nodes)||graph.nodes.length>MAX_NODES||
    !Array.isArray(graph.edges)||graph.edges.length>MAX_EDGES||
    !Array.isArray(selection)||!selection.length||selection.length>MAX_NODES)return null
 const incoming=new Map(),outgoing=new Map()
 for(const node of graph.nodes){
   const id=node?.id
   if(!validId(id)||incoming.has(id))return null
   incoming.set(id,[]);outgoing.set(id,[])
 }
 for(const id of selection)if(!incoming.has(id))return null
 const seeds=[...new Set(selection)]
 for(const edge of graph.edges){
   const source=edge?.source,target=edge?.target
   if(!outgoing.has(source)||!incoming.has(target))return null
   outgoing.get(source).push(target);incoming.get(target).push(source)
 }
 // Seed order is stable, then discover related nodes in edge order.
 // An already visited node is never enqueued twice, including cycles.
 function traverse(adjacency){
   const rows=[...seeds],seen=new Set(rows)
   for(let i=0;i<rows.length;i++){
     for(const id of adjacency.get(rows[i])){
       if(!seen.has(id)){seen.add(id);rows.push(id)}
     }
   }
   return rows
 }
 return {upstream:traverse(incoming),downstream:traverse(outgoing)}
}
export function canvasChainMenuItems(graph,selection){
 const chains=canvasChainSelections(graph,selection),count=chains?new Set(selection).size:0
 return [
   {id:'select-upstream',label:'选择上游链',title:chains?.upstream.length>count?'选中当前选区及所有直接和间接上游节点':chains?'当前选区没有更多上游节点':'当前链路无法选择',
    disabled:!chains||chains.upstream.length<=count},
   {id:'select-downstream',label:'选择下游链',title:chains?.downstream.length>count?'选中当前选区及所有直接和间接下游节点':chains?'当前选区没有更多下游节点':'当前链路无法选择',
    disabled:!chains||chains.downstream.length<=count}
 ]
}
// Re-evaluate at activation against the current layer; a formerly enabled
// menu item must not apply an obsolete/unchanged chain.
export function resolveCanvasChainSelection(graph,selection,action){
 if(action!=='select-upstream'&&action!=='select-downstream')return null
 const chains=canvasChainSelections(graph,selection)
 const rows=action==='select-upstream'?chains?.upstream:chains?.downstream
 return rows&&rows.length>new Set(selection).size?rows:null
}
