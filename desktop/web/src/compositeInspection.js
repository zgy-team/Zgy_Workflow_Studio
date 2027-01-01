// Exact, read-only composite scope. The server is authoritative for pinned
// definitions; the returned projection must still describe this instance,
// not another instance of the same module or a now-detached view.
import {sameJson} from './edgeSelection.js'
const clone=v=>JSON.parse(JSON.stringify(v))
const revision=v=>typeof v==='string'&&/^(?:stored|new):[a-f0-9]{64}$/.test(v)
const refOf=m=>m.module_id+'@'+m.version
const sha=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v)
const ports=rows=>(rows||[]).map(({name,artifact,required})=>({name,artifact,required}))
function descriptions(root,catalog){
 const modules=new Map()
 for(const [ref,spec] of catalog){
   if(!ref.startsWith('builtin.'))continue
   const {label,category,description,inputs,outputs,parameters}=spec
   modules.set(ref,{ref,label,category,description,inputs,outputs,parameters,composite:false})
 }
 for(const raw of root.composites){
   const ref=refOf(raw)
   if(modules.has(ref))return null
   modules.set(ref,{ref,label:raw.name,category:'组合',description:raw.description,
     inputs:ports(raw.inputs),outputs:ports(raw.outputs),parameters:raw.parameters,composite:raw.schema===2})
 }
 return modules
}
function expectedProjection(root,node,path,revisionValue,catalog){
 const matches=root.composites.filter(m=>refOf(m)===node.ref)
 if(matches.length!==1||matches[0].schema!==2||!sha(matches[0].sha256))return null
 const raw=matches[0],described=descriptions(root,catalog)
 if(!described||!Array.isArray(raw.steps)||!raw.steps.length||raw.steps.length>128)return null
 const formal=Object.fromEntries(raw.parameters.map(p=>[p.key,p.default]))
 Object.assign(formal,node.params)
 const levels=new Map(raw.steps.map(step=>[step.id,0])),rowCounts=new Map(),modules=new Map(),children=new Map()
 if(levels.size!==raw.steps.length)return null
 for(const step of raw.steps){
   const spec=described.get(step.ref)
   if(!spec||!Array.isArray(spec.parameters))return null
   const params={...Object.fromEntries(spec.parameters.map(p=>[p.key,p.default])),...step.params}
   modules.set(step.ref,spec);children.set(step.id,{id:step.id,ref:step.ref,params})
 }
 for(const {parameter,step_id,field} of raw.bindings){
   const child=children.get(step_id)
   if(!child||!Object.hasOwn(formal,parameter)||!Object.hasOwn(child.params,field))return null
   child.params[field]=formal[parameter]
 }
 // Match the backend's stable presentation layout. This is done once at
 // explicit entry (max 128 nodes), never in a render/pointer watcher.
 for(let i=0;i<raw.steps.length;i++)for(const edge of raw.edges){
   if(!levels.has(edge.source)||!levels.has(edge.target))return null
   levels.set(edge.target,Math.max(levels.get(edge.target),levels.get(edge.source)+1))
 }
 const nodes=[]
 for(const child of children.values()){
   const column=levels.get(child.id),row=rowCounts.get(column)||0
   rowCounts.set(column,row+1);nodes.push({...child,x:column*320,y:row*250})
 }
 return clone({api:1,revision:revisionValue,path,ref:node.ref,sha256:raw.sha256,
   graph:{name:raw.name,nodes,edges:raw.edges},inputs:raw.inputs,outputs:raw.outputs,bindings:raw.bindings,modules:[...modules.values()]})
}
export function captureCompositeInspection(node,state,catalog){
 if(!node||!state||state.page!=='graph'||!state.workspace||!['maya','blender'].includes(state.host)||!revision(state.revision)||
   !state.graph?.nodes?.includes(node)||!state.rootGraph||!Array.isArray(state.rootGraph.composites)||!state.root||!state.viewport||!state.pan||!Number.isFinite(state.pan.x)||!Number.isFinite(state.pan.y)||!Number.isFinite(state.zoom)||
   !Array.isArray(state.ids)||!state.drafts||!Number.isInteger(state.depth)||state.depth<0||state.depth>=8)return null
 const parentPath=state.detail?.path||[]
 if(!Array.isArray(parentPath)||parentPath.length!==state.depth||(!state.detail&&state.rootGraph!==state.graph))return null
 const path=Object.freeze([...parentPath,node.id]),expected=expectedProjection(state.rootGraph,node,path,state.revision,catalog)
 if(!expected)return null
 const draftSnapshot=clone(state.drafts)
 return Object.freeze({...state,ids:Object.freeze([...state.ids]),parentPath:Object.freeze([...parentPath]),node,id:node.id,ref:node.ref,path,
   nodeParams:clone(node.params),panSnapshot:{x:state.pan.x,y:state.pan.y},draftSnapshot,expected})
}
export function sameCompositeInspection(scope,state){
 return Boolean(scope&&state&&state.page==='graph'&&
   ['workspace','host','revision','graph','rootGraph','rootSpecs','detail','depth','root','viewport','layout','pageEpoch','cameraEpoch','zoom','pan','selected','drafts'].every(key=>scope[key]===state[key])&&
   state.pan.x===scope.panSnapshot.x&&state.pan.y===scope.panSnapshot.y&&sameJson(scope.ids,state.ids)&&sameJson(scope.parentPath,state.detail?.path||[])&&state.graph?.nodes?.includes(scope.node)&&scope.node.id===scope.id&&scope.node.ref===scope.ref&&
   sameJson(scope.node.params,scope.nodeParams)&&sameJson(scope.draftSnapshot,state.drafts))
}
export function validCompositeInspection(scope,result){
 return Boolean(scope&&sameJson(scope.expected,result))
}
