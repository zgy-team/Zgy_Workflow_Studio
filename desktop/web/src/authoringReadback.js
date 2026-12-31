// Explicit readback shape/consistency check before clearing a blocked write.
// The Python registry and graph parser remain the semantic authority.
import {sameJson} from './edgeSelection.js'
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const exact=(v,keys)=>object(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k))
const id=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(v)
const layoutId=v=>typeof v==='string'&&/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(v)
const ref=v=>typeof v==='string'&&/^[a-z][a-z0-9.-]{0,90}@(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/.test(v)
const param=v=>typeof v==='string'&&/^[a-z][a-z0-9_]{0,63}$/.test(v)
const hash=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v)
const revision=v=>typeof v==='string'&&/^(?:stored|new):[a-f0-9]{64}$/.test(v)
const text=v=>typeof v==='string'
const bool=v=>typeof v==='boolean'
const coordinate=v=>Number.isFinite(v)&&Math.abs(v)<=100000
const integer=v=>Number.isInteger(v)&&Math.abs(v)<=1000000
const artifacts=new Set(['Scene','Selection','FrameRange','OutputLocation','GeometryCache','FBX','CSV','Video','Report','FileSet'])
const kinds=new Set(['host','source','directory','string','strings','frames','boolean','options','integer','number'])
const array=(v,max=1024)=>Array.isArray(v)&&v.length<=max
function every(v,fn,max=1024){if(!array(v,max))return false;for(const item of v)if(!fn(item))return false;return true}
function unique(v,fn){return new Set(v.map(fn)).size===v.length}
function jsonTree(v,depth=0,budget={count:0}){
 if(depth>64||++budget.count>200000)return false
 if(v===null||text(v)||bool(v)||Number.isFinite(v))return true
 if(Array.isArray(v)){for(const x of v)if(!jsonTree(x,depth+1,budget))return false;return true}
 return object(v)&&Object.values(v).every(x=>jsonTree(x,depth+1,budget))
}
function paramValue(kind,v){
 if(kind==='host')return ['maya','blender'].includes(v)
 if(['source','directory','string'].includes(kind))return text(v)
 if(kind==='strings')return every(v,text,200000)
 if(kind==='frames')return v===null||Array.isArray(v)&&v.length===2&&integer(v[0])&&integer(v[1])
 if(kind==='boolean')return bool(v)
 if(kind==='integer')return integer(v)
 if(kind==='number')return Number.isFinite(v)&&Math.abs(v)<=1000000
 return kind==='options'&&object(v)&&jsonTree(v)
}
const port=v=>exact(v,['name','artifact','required'])&&param(v.name)&&artifacts.has(v.artifact)&&bool(v.required)
const ports=v=>every(v,port)&&unique(v,p=>p.name)
const parameter=v=>exact(v,['key','kind','label','default','description','parameterize'])&&param(v.key)&&kinds.has(v.kind)&&
 text(v.label)&&text(v.description)&&bool(v.parameterize)&&paramValue(v.kind,v.default)
const parameters=v=>every(v,parameter,128)&&unique(v,p=>p.key)
const edge=v=>exact(v,['source','output','target','input'])&&id(v.source)&&id(v.target)&&param(v.output)&&param(v.input)
function moduleSpec(v){
 return exact(v,['ref','label','description','category','inputs','outputs','parameters','composite'])&&ref(v.ref)&&
   text(v.label)&&text(v.description)&&text(v.category)&&ports(v.inputs)&&ports(v.outputs)&&parameters(v.parameters)&&bool(v.composite)
}
function acyclic(ids,edges){
 const incoming=new Map([...ids].map(id=>[id,0])),outgoing=new Map([...ids].map(id=>[id,[]])),targets=new Set()
 for(const e of edges){
   if(!ids.has(e.source)||!ids.has(e.target)||e.source===e.target)return false
   const key=JSON.stringify([e.target,e.input]);if(targets.has(key))return false;targets.add(key)
   outgoing.get(e.source).push(e.target);incoming.set(e.target,incoming.get(e.target)+1)
 }
 const ready=[...incoming].filter(([,n])=>n===0).map(([id])=>id)
 for(let i=0;i<ready.length;i++)for(const target of outgoing.get(ready[i])){
   incoming.set(target,incoming.get(target)-1);if(incoming.get(target)===0)ready.push(target)
 }
 return ready.length===ids.size
}
const manifestKeys=['schema','module_id','version','name','description','author','visibility','capabilities','dependencies','parameters','bindings','steps','sha256']
function manifest(v){
 if(!object(v)||![1,2].includes(v.schema)||!exact(v,[...manifestKeys,...(v.schema===2?['edges','inputs','outputs','license']:[])])||
   !text(v.module_id)||!text(v.version)||!ref(v.module_id+'@'+v.version)||!hash(v.sha256)||!text(v.name)||!text(v.description)||!text(v.author)||
   !['private','unlisted','public'].includes(v.visibility)||!every(v.capabilities,text)||!parameters(v.parameters)||
   !every(v.dependencies,d=>exact(d,['ref','sha256'])&&ref(d.ref)&&hash(d.sha256))||
   !every(v.bindings,b=>exact(b,['parameter','step_id','field'])&&param(b.parameter)&&id(b.step_id)&&param(b.field))||
   !every(v.steps,s=>exact(s,['id','ref','params'])&&id(s.id)&&ref(s.ref)&&object(s.params)&&jsonTree(s.params),128)||
   !v.steps.length||!unique(v.steps,s=>s.id))return false
 if(v.schema===1)return true
 const ids=new Set(v.steps.map(s=>s.id)),mapping=m=>Array.isArray(m)&&m.length===2&&ids.has(m[0])&&param(m[1])
 return text(v.license)&&every(v.edges,edge)&&acyclic(ids,v.edges)&&
  every(v.inputs,p=>exact(p,['name','artifact','required','targets'])&&param(p.name)&&artifacts.has(p.artifact)&&bool(p.required)&&
    every(p.targets,mapping,128)&&p.targets.length>0)&&
  every(v.outputs,p=>exact(p,['name','artifact','required','source'])&&param(p.name)&&artifacts.has(p.artifact)&&bool(p.required)&&mapping(p.source))
}
const projectedPorts=values=>(values||[]).map(({name,artifact,required})=>({name,artifact,required}))
function embedded(v,manifests){
 if(!exact(v,['ref','sha256','label','category','dcc','inputs','outputs','canSave'])||!ref(v.ref)||!hash(v.sha256)||
   !text(v.label)||!text(v.category)||!text(v.dcc)||!ports(v.inputs)||!ports(v.outputs)||!bool(v.canSave))return false
 const source=manifests.get(v.ref)
 return Boolean(source&&source.schema===2&&source.sha256===v.sha256&&v.label===source.name&&v.category==='组合'&&v.canSave===(source.visibility==='private')&&
   sameJson(v.inputs,projectedPorts(source.inputs))&&sameJson(v.outputs,projectedPorts(source.outputs)))
}
function validGraph(graph,modules){
 if(!exact(graph,['schema','name','nodes','edges','composites'])||graph.schema!==2||!text(graph.name)||graph.name.length>100||graph.name.includes('\0')||
   !every(graph.nodes,n=>exact(n,['id','ref','params','x','y'])&&id(n.id)&&ref(n.ref)&&object(n.params)&&coordinate(n.x)&&coordinate(n.y),128)||
   !unique(graph.nodes,n=>n.id)||!every(graph.edges,edge)||!every(graph.composites,manifest,64)||
   !unique(graph.composites,m=>m.module_id+'@'+m.version))return false
 const used=new Set(graph.nodes.map(n=>n.ref)),byRef=new Map(modules.map(m=>[m.ref,m]))
 if(byRef.size!==used.size||[...used].some(r=>!byRef.has(r)))return false
 const manifests=new Map(graph.composites.map(m=>[m.module_id+'@'+m.version,m])),nodes=new Map(graph.nodes.map(n=>[n.id,n]))
 for(const n of graph.nodes){
   const spec=byRef.get(n.ref),source=manifests.get(n.ref)
   if(!n.ref.startsWith('builtin.')&&!source||spec.composite!==Boolean(source?.schema===2)||
      Object.keys(n.params).length!==spec.parameters.length||
      spec.parameters.some(p=>!Object.hasOwn(n.params,p.key)||!paramValue(p.kind,n.params[p.key])))return false
   if(source&&(spec.label!==source.name||spec.description!==source.description||spec.category!=='组合'||
      !sameJson(spec.parameters,source.parameters)||!sameJson(spec.inputs,projectedPorts(source.inputs))||!sameJson(spec.outputs,projectedPorts(source.outputs))))return false
 }
 if(!acyclic(new Set(nodes.keys()),graph.edges))return false
 for(const e of graph.edges){
   const out=byRef.get(nodes.get(e.source).ref).outputs.find(p=>p.name===e.output),input=byRef.get(nodes.get(e.target).ref).inputs.find(p=>p.name===e.input)
   if(!out||!input||out.artifact!==input.artifact)return false
 }
 return true
}
function validLayout(layout,nodes){
 if(!exact(layout,['groups','notes'])||!array(layout.groups,64)||!array(layout.notes,64))return false
 const known=new Set(nodes.map(n=>n.id)),ids=new Set()
 for(const group of layout.groups){
   if(!exact(group,['id','title','nodeIds'])||!layoutId(group.id)||ids.has(group.id)||!text(group.title)||!group.title.trim()||group.title.length>80||
     !every(group.nodeIds,i=>known.has(i),128)||!group.nodeIds.length||!unique(group.nodeIds,i=>i))return false
   ids.add(group.id)
 }
 for(const note of layout.notes){
   if(!exact(note,['id','text','x','y'])||!layoutId(note.id)||ids.has(note.id)||!text(note.text)||!note.text.trim()||note.text.length>1000||
      !coordinate(note.x)||!coordinate(note.y))return false
   ids.add(note.id)
 }
 return true
}
// load does not echo its workspace; its exact requested ID and current scope
// are separately guarded by the caller before adopting any response.
export function validAuthoringReadback(state,host){
 if(!['maya','blender'].includes(host)||!exact(state,['api','host','revision','graph','layout','canUndo','canRedo','modules','embedded','moduleLibraryConfigured'])||
   state.api!==1||state.host!==host||!revision(state.revision)||!bool(state.canUndo)||!bool(state.canRedo)||!bool(state.moduleLibraryConfigured)||
   state.revision.startsWith('new:')&&(state.canUndo||state.canRedo)||
   !every(state.modules,moduleSpec,128)||!unique(state.modules,m=>m.ref)||!validGraph(state.graph,state.modules)||!validLayout(state.layout,state.graph.nodes))return false
 const manifests=new Map(state.graph.composites.map(m=>[m.module_id+'@'+m.version,m]))
 return every(state.embedded,v=>embedded(v,manifests),64)&&unique(state.embedded,m=>m.ref)
}
