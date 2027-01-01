// Read-only structural projection for the explicitly opened inspector view.
// Never derive occupancy from the rendered (possibly filtered) SVG paths.
const text=v=>typeof v==='string'&&v.length>0
const directions=['input','output']
const fields={input:'inputs',output:'outputs'}
const artifacts=new Map(Object.entries({
 Scene:'场景',OutputLocation:'输出位置',FrameRange:'帧范围',Selection:'选择集',FileSet:'文件集合',
 Video:'视频',Report:'报告',FBX:'FBX 文件',GeometryCache:'几何缓存',CSV:'CSV 表格'
}))
const names=new Map([
 ['scene|Scene','场景'],['destination|OutputLocation','输出位置'],['timeline|FrameRange','时间范围'],
 ['selection|Selection','选择集'],['artifacts|FileSet','文件集合'],['video|Video','视频'],
 ['attached|FileSet','附加文件'],['report|Report','报告'],['file|Report','报告文件'],
 ['file|FBX','FBX 文件'],['file|GeometryCache','几何缓存文件'],['file|CSV','CSV 文件'],['file|FileSet','文件集合'],
 ['sequence|FileSet','序列文件'],['fbx_file|FBX','FBX 文件'],['fbx_files|FileSet','FBX 文件集合'],
 ['abc_file|GeometryCache','ABC 缓存'],['abc_files|FileSet','ABC 缓存文件集合'],
 ['archive|FileSet','归档文件'],['timing_report|Report','时间报告'],['scene_report|Report','场景报告'],
 ['hair_file|FBX','毛发 FBX'],['hair_files|FileSet','毛发 FBX 文件集合'],
 ['csv_file|CSV','CSV 文件'],['csv_files|FileSet','CSV 文件集合']
])
function verifiedBuiltin(spec,official){
 return Boolean(official&&official.ref===spec.ref&&spec.composite!==true&&/^[a-f0-9]{64}$/.test(official.pinSha256||'')&&
 directions.every(d=>Array.isArray(official[fields[d]])&&spec[fields[d]].length===official[fields[d]].length&&
 spec[fields[d]].every((p,i)=>['name','artifact','required'].every(k=>p?.[k]===official[fields[d]][i]?.[k]))))
}
export function buildPortOverview(graph,id,spec,official){
 if(!text(id)||!Array.isArray(graph?.nodes)||!Array.isArray(graph?.edges)||!text(spec?.ref)||
 !directions.every(d=>Array.isArray(spec[fields[d]])))return null
 const nodes=new Map()
 for(const n of graph.nodes){if(!text(n?.id)||!text(n.ref)||nodes.has(n.id))return null;nodes.set(n.id,n)}
 if(nodes.get(id)?.ref!==spec.ref)return null
 const builtin=verifiedBuiltin(spec,official),indexed={input:new Map(),output:new Map()}
 for(const direction of directions){
   for(const p of spec[fields[direction]]){
     if(!text(p?.name)||!text(p.artifact)||indexed[direction].has(p.name))return null
     const key=p.name+'|'+p.artifact
     indexed[direction].set(p.name,{
       direction,name:p.name,artifact:p.artifact,label:builtin?(names.get(key)||p.name):p.name,
       artifactLabel:artifacts.get(p.artifact)||p.artifact,
       required:direction==='input'&&typeof p.required==='boolean'?p.required:null,count:0
     })
   }
 }
 const seen=new Set()
 for(const edge of graph.edges){
   if(edge?.source!==id&&edge?.target!==id)continue
   if(!['source','output','target','input'].every(k=>text(edge[k]))||edge.source===edge.target||
     !nodes.has(edge.source)||!nodes.has(edge.target))return null
   const key=JSON.stringify([edge.source,edge.output,edge.target,edge.input])
   if(seen.has(key))return null
   seen.add(key)
   const row=edge.target===id?indexed.input.get(edge.input):indexed.output.get(edge.output)
   if(!row||row.direction==='input'&&row.count!==0)return null
   row.count++
 }
 return Object.freeze({nodeId:id,nodeRef:spec.ref,
    input:Object.freeze([...indexed.input.values()].map(Object.freeze)),
    output:Object.freeze([...indexed.output.values()].map(Object.freeze))})
}
