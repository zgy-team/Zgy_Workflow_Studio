import {sameJson} from './edgeSelection.js'
import {storedFrameRange,validFrameRange} from './frameRange.js'
const id=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(v)
const revision=v=>typeof v==='string'&&/^(?:new|stored):[a-f0-9]{64}$/.test(v)
const clone=v=>JSON.parse(JSON.stringify(v))
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k))
export function frameBatchSelection(graph,ids,host,modules,builtins){
 if(!Array.isArray(graph?.nodes)||!Array.isArray(graph?.composites)||!Array.isArray(modules)||!Array.isArray(builtins)||!Array.isArray(ids)||ids.length<2||ids.length>64||!ids.every(id)||new Set(ids).size!==ids.length||!['maya','blender'].includes(host))return null
 const nodes=ids.map(i=>graph.nodes.find(n=>n.id===i)),ref=`builtin.${host}.context.frames@1.0.0`
 if(nodes.some(n=>!n||n.ref!==ref)||graph.composites.some(m=>m.module_id+'@'+m.version===ref))return null
 const matches=modules.filter(m=>m.ref===ref),pins=builtins.filter(m=>m.ref===ref)
 if(matches.length!==1||pins.length!==1||pins[0].enabled!==true||!pins[0].hosts?.includes(host)||! /^[a-f0-9]{64}$/.test(pins[0].pinSha256))return null
 const spec=matches[0];if(spec.composite!==false||!['parameters','inputs','outputs'].every(k=>sameJson(spec[k],pins[0][k])))return null
 const fields=spec.parameters?.filter(p=>p.kind==='frames'),fixed=pins[0].parameters?.filter(p=>p.kind==='frames')
 if(fields?.length!==1||fixed?.length!==1||fields[0].key!==fixed[0].key||fields[0].key!=='frames')return null
 if(nodes.some(n=>!Object.hasOwn(n.params,'frames')||!storedFrameRange(n.params.frames)))return null
 const values=nodes.map(n=>clone(n.params.frames))
 return {ref,pin:pins[0].pinSha256,key:'frames',ids:[...ids],values,mixed:values.some(v=>!sameJson(v,values[0]))}
}
export function isFrameBatchOperations(operations){
 if(!Array.isArray(operations)||operations.length<2||operations.length>64)return false
 const seen=new Set(),first=operations[0]?.values?.frames
 return validFrameRange(first)&&operations.every(op=>{
   if(!exact(op,['kind','id','values'])||op.kind!=='params'||!id(op.id)||seen.has(op.id)||!exact(op.values,['frames'])||!validFrameRange(op.values.frames)||!sameJson(op.values.frames,first))return false
   seen.add(op.id);return true
 })
}
export function createFrameBatchReceiptVerifier(scope,authority,checkpoint,metadata,operations,builtins){
 if(!scope||!authority||!checkpoint||!metadata||!isFrameBatchOperations(operations)||scope.graph!==authority.graph||scope.layout!==authority.layout||scope.workspace!==authority.workspace||scope.host!==authority.host||scope.revision!==authority.revision||!revision(scope.revision)||!sameJson(checkpoint.graph,authority.graph)||!sameJson(checkpoint.layout,authority.layout)||!Array.isArray(metadata.modules)||!Array.isArray(metadata.embedded)||typeof metadata.moduleLibraryConfigured!=='boolean')return null
 const selected=frameBatchSelection(authority.graph,scope.selection.ids,scope.host,metadata.modules,builtins)
 if(!selected||!sameJson(selected,scope.selection)||!sameJson(operations.map(op=>op.id),selected.ids)||selected.values.every(v=>sameJson(v,operations[0].values.frames)))return null
 const expected=clone(authority.graph),layout=clone(authority.layout),meta=clone(metadata),rev=scope.revision,host=scope.host
 for(const op of operations)expected.nodes.find(n=>n.id===op.id).params.frames=clone(op.values.frames)
 return value=>Boolean(value?.api===1&&value.host===host&&revision(value.revision)&&value.revision.startsWith('stored:')&&value.revision!==rev&&value.canUndo===true&&value.canRedo===false&&sameJson(value.graph,expected)&&sameJson(value.layout,layout)&&sameJson(value.modules,meta.modules)&&sameJson(value.embedded,meta.embedded)&&value.moduleLibraryConfigured===meta.moduleLibraryConfigured)
}
