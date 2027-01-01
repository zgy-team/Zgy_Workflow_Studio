import {sameJson} from './edgeSelection.js'
const id=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(v)
const revision=v=>typeof v==='string'&&/^(?:new|stored):[a-f0-9]{64}$/.test(v)
const clone=v=>JSON.parse(JSON.stringify(v))
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k))
// Only fixed module descriptors in source code create batch contracts.
export function fixedParameterBatch({key,refFor,stored,valid,pin,schema}){
function selection(graph,ids,host,modules,builtins){
 if(!Array.isArray(graph?.nodes)||!Array.isArray(graph?.composites)||!Array.isArray(modules)||!Array.isArray(builtins)||!Array.isArray(ids)||ids.length<2||ids.length>64||!ids.every(id)||new Set(ids).size!==ids.length||!['maya','blender'].includes(host))return null
 const ref=refFor(host),byId=new Map(graph.nodes.map(n=>[n.id,n])),nodes=ids.map(i=>byId.get(i))
 if(byId.size!==graph.nodes.length||nodes.some(n=>!n||n.ref!==ref)||graph.composites.some(m=>m.module_id+'@'+m.version===ref))return null
 const matches=modules.filter(m=>m.ref===ref),pins=builtins.filter(m=>m.ref===ref)
 if(matches.length!==1||pins.length!==1||(pin&&pins[0].pinSha256!==pin)||pins[0].enabled!==true||!pins[0].hosts?.includes(host)||! /^[a-f0-9]{64}$/.test(pins[0].pinSha256))return null
 const spec=matches[0];if(spec.composite!==false||!['parameters','inputs','outputs'].every(k=>sameJson(spec[k],pins[0][k])))return null
 if(!schema(spec.parameters))return null
 if(nodes.some(n=>!n.params||!Object.hasOwn(n.params,key)||!stored(n.params[key])))return null
 const values=nodes.map(n=>clone(n.params[key]))
 return {ref,pin:pins[0].pinSha256,key,ids:[...ids],values,mixed:values.some(v=>!sameJson(v,values[0]))}
}
function isOperations(operations){
 if(!Array.isArray(operations)||operations.length<2||operations.length>64)return false
 const seen=new Set(),first=operations[0]?.values?.[key]
 return valid(first)&&operations.every(op=>{
   if(!exact(op,['kind','id','values'])||op.kind!=='params'||!id(op.id)||seen.has(op.id)||!exact(op.values,[key])||!valid(op.values[key])||!sameJson(op.values[key],first))return false
   seen.add(op.id);return true
 })
}
function createReceiptVerifier(scope,authority,checkpoint,metadata,operations,builtins){
 if(!scope||!authority||!checkpoint||!metadata||!isOperations(operations)||scope.graph!==authority.graph||scope.layout!==authority.layout||scope.workspace!==authority.workspace||scope.host!==authority.host||scope.revision!==authority.revision||!revision(scope.revision)||!sameJson(checkpoint.graph,authority.graph)||!sameJson(checkpoint.layout,authority.layout)||!Array.isArray(metadata.modules)||!Array.isArray(metadata.embedded)||typeof metadata.moduleLibraryConfigured!=='boolean')return null
 const selected=selection(authority.graph,scope.selection.ids,scope.host,metadata.modules,builtins)
 if(!selected||!sameJson(selected,scope.selection)||!sameJson(operations.map(op=>op.id),selected.ids)||selected.values.every(v=>sameJson(v,operations[0].values[key])))return null
 const expected=clone(authority.graph),layout=clone(authority.layout),meta=clone(metadata),rev=scope.revision,host=scope.host
 for(const op of operations)expected.nodes.find(n=>n.id===op.id).params[key]=clone(op.values[key])
 return value=>Boolean(value?.api===1&&value.host===host&&revision(value.revision)&&value.revision.startsWith('stored:')&&value.revision!==rev&&value.canUndo===true&&value.canRedo===false&&sameJson(value.graph,expected)&&sameJson(value.layout,layout)&&sameJson(value.modules,meta.modules)&&sameJson(value.embedded,meta.embedded)&&value.moduleLibraryConfigured===meta.moduleLibraryConfigured)
}
 return {selection,isOperations,createReceiptVerifier}
}
