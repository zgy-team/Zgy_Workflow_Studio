// Exact current graph connection authority; never identify an edge by its SVG
// array index, screen coordinates, or a stale DOM data attribute.
const fields=['source','output','target','input']
const revision=v=>typeof v==='string'&&/^(?:stored|new):[a-f0-9]{64}$/.test(v)
const keyFor=link=>JSON.stringify(fields.map(k=>link[k]))
export function captureEdgeSelection(line,{graph,workspace,host,rev},priorIds=[],priorFocus=''){
 const link=line?.link
 if(!graph||!Array.isArray(graph.edges)||!workspace||!['maya','blender'].includes(host)||!revision(rev)||line?.revision!==rev||!link||!graph.edges.includes(link)||!fields.every(k=>typeof link[k]==='string'&&link[k])||line.key!==keyFor(link))return null
 return Object.freeze({graph,workspace,host,rev,key:line.key,link,tuple:Object.freeze(Object.fromEntries(fields.map(k=>[k,link[k]]))),priorIds:Object.freeze([...priorIds]),priorFocus})
}
// Inspector actions bind the same underlying graph object, independently of SVG geometry.
export function captureGraphEdge(link,authority){
 return link?captureEdgeSelection({link,key:keyFor(link),revision:authority.rev},authority):null
}
export function sameEdgeSelection(scope,{graph,workspace,host,rev}){
 return Boolean(scope&&scope.graph===graph&&scope.workspace===workspace&&scope.host===host&&scope.rev===rev&&graph?.edges.includes(scope.link)&&scope.key===keyFor(scope.link)&&fields.every(k=>scope.link[k]===scope.tuple[k]))
}
export function disconnectEdgeOperation(scope,authority){return sameEdgeSelection(scope,authority)?{kind:'disconnect',...scope.tuple}:null}
export function isEdgeCommand(e,viewport,focused,key){
 return Boolean(e?.isTrusted&&!e.defaultPrevented&&!e.isComposing&&e.keyCode!==229&&!e.altKey&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&e.key===key&&viewport&&e.target===viewport&&focused===viewport)
}
export function isEdgeSelectEvent(e,viewport){
 const hit=e?.target
 return Boolean(e?.isTrusted&&!e.defaultPrevented&&e.type==='click'&&e.button===0&&e.detail===1&&!e.altKey&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&hit?.matches?.('.zgy-gedge__hit')&&viewport?.contains(hit))
}

// Compare exact JSON structure without depending on object key order. Arrays
// remain ordered; extra/missing graph metadata is not a successful receipt.
export const sameJson=(a,b)=>{
 if(a===b)return true
 if(a===null||b===null||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false
 if(Array.isArray(a))return a.length===b.length&&a.every((v,i)=>sameJson(v,b[i]))
 const keys=Object.keys(a);return keys.length===Object.keys(b).length&&keys.every(k=>Object.hasOwn(b,k)&&sameJson(a[k],b[k]))
}
const clone=v=>JSON.parse(JSON.stringify(v))
// The receipt expectation is built once, at admission after the existing
// gesture barrier. Nothing in it refers to mutable reactive graph/layout.
export function createDisconnectReceiptVerifier(scope,authority,layout,metadata,checkpoint){
 if(!sameEdgeSelection(scope,authority)||!Array.isArray(layout?.groups)||!Array.isArray(layout?.notes)||!Array.isArray(metadata?.modules)||!Array.isArray(metadata?.embedded)||typeof metadata?.moduleLibraryConfigured!=='boolean'||!checkpoint||!sameJson(authority.graph,checkpoint.graph)||!sameJson(layout,checkpoint.layout))return null
 const matching=authority.graph.edges.filter(link=>fields.every(k=>link[k]===scope.tuple[k]))
 if(matching.length!==1||matching[0]!==scope.link)return null
 const expected=clone(authority.graph);expected.edges=expected.edges.filter(link=>!fields.every(k=>link[k]===scope.tuple[k]))
 const expectedLayout=clone(layout),expectedMetadata=clone(metadata),rev=scope.rev,host=scope.host
 return value=>Boolean(value?.api===1&&revision(value.revision)&&value.revision.startsWith('stored:')&&value.revision!==rev&&value.host===host&&value.canUndo===true&&value.canRedo===false&&sameJson(value.graph,expected)&&sameJson(value.layout,expectedLayout)&&sameJson(value.modules,expectedMetadata.modules)&&sameJson(value.embedded,expectedMetadata.embedded)&&value.moduleLibraryConfigured===expectedMetadata.moduleLibraryConfigured)
}
