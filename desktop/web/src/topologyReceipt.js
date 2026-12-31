import {sameJson} from './edgeSelection.js'
const id=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(v)
const revision=v=>typeof v==='string'&&/^(?:stored|new):[a-f0-9]{64}$/.test(v)
const clone=v=>JSON.parse(JSON.stringify(v))
export function isMoveBatchOperations(operations){
 if(!Array.isArray(operations)||operations.length<1||operations.length>64)return false
 const seen=new Set()
 for(const op of operations){
   if(!op||typeof op!=='object'||Array.isArray(op)||Object.keys(op).length!==4||
     !['kind','id','x','y'].every(k=>Object.hasOwn(op,k))||op.kind!=='move'||!id(op.id)||seen.has(op.id)||
     ![op.x,op.y].every(v=>Number.isFinite(v)&&Math.abs(v)<=100000))return false
   seen.add(op.id)
 }
 return true
}
// Build the immutable expectation once, after the gesture barrier and before
// issuing the existing edit CAS. An ACK is proof of that exact admitted
// operation independently of later UI focus, page or close-freeze.
export function createTopologyReceiptVerifier(scope,authority,checkpoint,metadata,operations){
 if(!scope||!authority||!checkpoint||!metadata||!isMoveBatchOperations(operations)||
   scope.graph!==authority.graph||scope.layout!==authority.layout||scope.workspace!==authority.workspace||
   scope.host!==authority.host||scope.revision!==authority.revision||!revision(scope.revision)||
   !Array.isArray(scope.ids)||scope.ids.length<2||scope.ids.length>64||new Set(scope.ids).size!==scope.ids.length||
   !Array.isArray(metadata.modules)||!Array.isArray(metadata.embedded)||typeof metadata.moduleLibraryConfigured!=='boolean'||
   !sameJson(authority.graph,checkpoint.graph)||!sameJson(authority.layout,checkpoint.layout))return null
 const expected=clone(authority.graph),selected=new Set(scope.ids)
 const nodes=new Map(expected.nodes.map(node=>[node.id,node]))
 if(nodes.size!==expected.nodes.length||[...selected].some(nodeId=>!nodes.has(nodeId)))return null
 for(const op of operations){
   const node=nodes.get(op.id)
   if(!selected.has(op.id)||!node||node.x===op.x&&node.y===op.y)return null
   node.x=op.x;node.y=op.y
 }
 const layout=clone(authority.layout),meta=clone(metadata),rev=scope.revision,host=scope.host
 return value=>Boolean(value?.api===1&&revision(value.revision)&&value.revision.startsWith('stored:')&&value.revision!==rev&&
   value.host===host&&value.canUndo===true&&value.canRedo===false&&sameJson(value.graph,expected)&&sameJson(value.layout,layout)&&
   sameJson(value.modules,meta.modules)&&sameJson(value.embedded,meta.embedded)&&value.moduleLibraryConfigured===meta.moduleLibraryConfigured)
}
