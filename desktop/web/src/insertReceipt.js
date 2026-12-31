// A splice expectation is built only from the confirmed graph and the actual
// server's read-only, normalized candidate. No client-side module compiler.
import {sameJson} from './edgeSelection.js'
const edgeKeys=['source','output','target','input']
const revision=x=>typeof x==='string'&&/^(?:stored|new):[a-f0-9]{64}$/.test(x)
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x)
const string=x=>typeof x==='string'&&x.length>0
const object=x=>Boolean(x&&typeof x==='object'&&!Array.isArray(x))
const shape=(value,keys)=>object(value)&&Object.keys(value).length===keys.length&&keys.every(k=>Object.hasOwn(value,k))
const clone=x=>JSON.parse(JSON.stringify(x))
const edge=op=>Object.fromEntries(edgeKeys.map(k=>[k,op[k]]))
const ref=m=>m?.module_id+'@'+m?.version
const ports=rows=>Array.isArray(rows)?rows.map(({name,artifact,required})=>({name,artifact,required})):null
export function isSpliceOperations(ops){
 if(!Array.isArray(ops)||ops.length!==4)return false
 const [old,add,incoming,outgoing]=ops
 if(!shape(old,['kind',...edgeKeys])||old.kind!=='disconnect'||!edgeKeys.every(k=>string(old[k]))||!add||!['add','add-installed'].includes(add.kind)||
    !shape(add,['kind','id','ref','params','x','y',...(add.kind==='add-installed'?['sha256']:[])])||!string(add.id)||!string(add.ref)||
    !shape(add.params,[])||![add.x,add.y].every(v=>Number.isFinite(v)&&Math.abs(v)<=100000)||(add.kind==='add-installed'&&!digest(add.sha256)))return false
 if(![incoming,outgoing].every(op=>shape(op,['kind','replace',...edgeKeys])&&op.kind==='connect'&&op.replace===false&&edgeKeys.every(k=>string(op[k]))))return false
 return incoming.source===old.source&&incoming.output===old.output&&incoming.target===add.id&&outgoing.source===add.id&&outgoing.target===old.target&&outgoing.input===old.input
}
// Both picker and library-drop use the very same ordered splice operations.
export function makeSpliceOps(tuple,choice,id,position){
 if(!shape(tuple,edgeKeys)||!object(choice)||!string(choice.input)||!string(choice.output)||!object(position))return null
 const add={kind:choice.source==='installed'?'add-installed':'add',id,ref:choice.ref,params:{},x:position.x,y:position.y}
 if(add.kind==='add-installed')add.sha256=choice.sha256
 const ops=[{kind:'disconnect',...tuple},add,
   {kind:'connect',source:tuple.source,output:tuple.output,target:id,input:choice.input,replace:false},
   {kind:'connect',source:id,output:choice.output,target:tuple.target,input:tuple.input,replace:false}]
 return isInsertChoice({source:choice.source,ref:choice.ref,sha256:choice.sha256},ops)?ops:null
}
export function isInsertChoice(choice,ops){
 return isSpliceOperations(ops)&&shape(choice,['source','ref','sha256'])&&['builtin','embedded','installed'].includes(choice.source)&&
   choice.ref===ops[1].ref&&digest(choice.sha256)&&(choice.source==='installed'?ops[1].kind==='add-installed'&&ops[1].sha256===choice.sha256:ops[1].kind==='add')
}
export function currentInsertScope(scope,authority){
 return Boolean(scope&&authority&&scope.graph===authority.graph&&scope.workspace===authority.workspace&&scope.revision===authority.rev&&revision(authority.rev)&&['maya','blender'].includes(authority.host))
}
function checkMetadata(preview,metadata,graph,oldGraph,add,choice,knownSpec){
 if(!Array.isArray(preview.modules)||!Array.isArray(preview.embedded)||!Array.isArray(metadata.modules)||!Array.isArray(metadata.embedded)||
    typeof metadata.moduleLibraryConfigured!=='boolean'||preview.moduleLibraryConfigured!==metadata.moduleLibraryConfigured)return false
 const exists=metadata.modules.some(m=>m.ref===add.ref)
 if(preview.modules.length!==metadata.modules.length+(exists?0:1)||!sameJson(preview.modules.slice(0,metadata.modules.length),metadata.modules))return false
 const spec=preview.modules.find(m=>m.ref===add.ref)
 if(!spec||!Array.isArray(spec.parameters)||spec.parameters.some(p=>!object(p)||!string(p.key)||!Object.hasOwn(p,'default')))return false
 if(knownSpec&&['ref','label','description','category','inputs','outputs','parameters'].some(k=>!sameJson(spec[k],knownSpec[k])))return false
 const defaults=Object.fromEntries(spec.parameters.map(p=>[p.key,p.default]))
 if(Object.keys(defaults).length!==spec.parameters.length||!sameJson(graph.nodes.at(-1).params,defaults))return false
 // Composite closure is read by the server's pinned registry. Check all old
 // manifests remain unchanged, the root digest is the picker digest, and
 // every appended manifest belongs to its exact declared dependency closure.
 if(!Array.isArray(oldGraph.composites)||!Array.isArray(graph.composites)||!sameJson(graph.composites.slice(0,oldGraph.composites.length),oldGraph.composites))return false
 const manifests=new Map(graph.composites.map(m=>[ref(m),m]))
 if(manifests.size!==graph.composites.length)return false
 const root=manifests.get(add.ref),extra=graph.composites.slice(oldGraph.composites.length)
 if(root&&root.sha256!==choice.sha256||!root&&(choice.source!=='builtin'||extra.length||add.ref.startsWith('zgy.sample.')))return false
 if(root&&(root.schema!==2||spec.composite!==true||spec.label!==root.name||spec.description!==root.description||
    !sameJson(spec.parameters,root.parameters)||!sameJson(spec.inputs,ports(root.inputs))||!sameJson(spec.outputs,ports(root.outputs))))return false
 const visited=new Set()
 function visit(m){
   if(!m||visited.has(ref(m)))return true
   if(!digest(m.sha256)||!Array.isArray(m.dependencies))return false
   visited.add(ref(m))
   return m.dependencies.every(d=>{
     if(!object(d)||!string(d.ref)||!digest(d.sha256))return false
     const dependency=manifests.get(d.ref)
     return dependency?dependency.sha256===d.sha256&&visit(dependency):d.ref.startsWith('builtin.')
   })
 }
 if(!visit(root)||extra.some(m=>!visited.has(ref(m))))return false
 const oldEmbedded=new Map(metadata.embedded.map(m=>[m.ref,m]))
 const embedded=new Map(preview.embedded.map(m=>[m.ref,m]))
 if(embedded.size!==preview.embedded.length||[...oldEmbedded].some(([id,m])=>!sameJson(embedded.get(id),m)))return false
 // A new embedded catalog entry can only describe a newly pinned manifest.
 if([...embedded].some(([id,m])=>!oldEmbedded.has(id)&&!extra.some(raw=>ref(raw)===id&&raw.sha256===m.sha256)))return false
 if(choice.source!=='builtin'&&embedded.get(add.ref)?.sha256!==choice.sha256)return false
 for(const raw of extra){
   // Official samples are deliberately excluded from the embedded library.
   // All other graph dependencies of an enabled, DCC-compatible root are
   // themselves enabled/compatible and must have an exact catalog entry.
   const m=embedded.get(ref(raw))
   if(raw.schema!==2)continue
   if(!m&&ref(raw).startsWith('zgy.sample.')&&ref(raw)!==add.ref)continue
   if(!m&&choice.source==='builtin'&&ref(raw)===add.ref&&ref(raw).startsWith('zgy.sample.'))continue
   if(!m||m.sha256!==raw.sha256||m.label!==raw.name||m.category!=='组合'||m.canSave!==(raw.visibility==='private')||
      !sameJson(m.inputs,ports(raw.inputs))||!sameJson(m.outputs,ports(raw.outputs)))return false
 }
 return true
}
export function createInsertReceiptVerifier(scope,authority,layout,metadata,checkpoint,ops,choice,preview,knownSpec){
 if(!currentInsertScope(scope,authority)||!isInsertChoice(choice,ops)||!checkpoint||!sameJson(authority.graph,checkpoint.graph)||!sameJson(layout,checkpoint.layout)||
    preview?.api!==1||preview.workspace!==authority.workspace||preview.baseRevision!==authority.rev||preview.revision!==authority.rev||
    preview.host!==authority.host||preview.canUndo!==true||preview.canRedo!==false||
    !sameJson(preview.operations,ops)||!sameJson(preview.choice,choice)||!sameJson(preview.layout,layout))return null
 const oldGraph=authority.graph,graph=preview.graph,[old,add,incoming,outgoing]=ops
 if(!shape(graph,['schema','name','nodes','edges','composites'])||graph.schema!==2||graph.name!==oldGraph.name||
    !Array.isArray(graph.nodes)||graph.nodes.length!==oldGraph.nodes.length+1||!sameJson(graph.nodes.slice(0,-1),oldGraph.nodes)||
    oldGraph.nodes.some(n=>n.id===add.id))return null
 const inserted=graph.nodes.at(-1)
 if(!shape(inserted,['id','ref','params','x','y'])||inserted.id!==add.id||inserted.ref!==add.ref||inserted.x!==add.x||inserted.y!==add.y||!object(inserted.params))return null
 if(oldGraph.edges.filter(e=>sameJson(e,edge(old))).length!==1||!sameJson(graph.edges,[...oldGraph.edges.filter(e=>!sameJson(e,edge(old))),edge(incoming),edge(outgoing)]))return null
 if(!checkMetadata(preview,metadata,graph,oldGraph,add,choice,knownSpec))return null
 // Freeze a private copy; reactive updates or accidental response object
 // mutation cannot alter the comparison after the actual CAS is sent.
 const expected=clone({graph,layout,modules:preview.modules,embedded:preview.embedded,moduleLibraryConfigured:preview.moduleLibraryConfigured,operations:ops})
 const {workspace,rev,host}=authority
 return value=>Boolean(value?.api===1&&value.workspace===workspace&&value.baseRevision===rev&&sameJson(value.operations,expected.operations)&&
    revision(value.revision)&&value.revision.startsWith('stored:')&&value.revision!==rev&&value.host===host&&value.canUndo===true&&value.canRedo===false&&
    sameJson(value.graph,expected.graph)&&sameJson(value.layout,expected.layout)&&sameJson(value.modules,expected.modules)&&
    sameJson(value.embedded,expected.embedded)&&value.moduleLibraryConfigured===expected.moduleLibraryConfigured)
}
