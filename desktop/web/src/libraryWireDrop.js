// Library drag-to-wire is advisory until the existing exact insert-preview
// and edit CAS run. One indexed native path hit, never nearest-curve guesses.
const edgeKeys=['source','output','target','input']
const text=x=>typeof x==='string'&&x.length>0
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x)
const sourceKinds=['builtin','embedded','installed']
const keyFor=e=>JSON.stringify(edgeKeys.map(k=>e[k]))
const tupleFor=e=>Object.freeze(Object.fromEntries(edgeKeys.map(k=>[k,e[k]])))
const wrapperKey=el=>JSON.stringify(edgeKeys.map(k=>el.getAttribute('data-edge-'+k)))
const nativeHit=el=>el?.matches?.('.zgy-gedge__hit')
// One DOM scan at drag start only. The live graph, projection array and camera
// identities are checked by the owner before any index lookup or request.
export function indexLibraryWireHits({root,viewport,edges,authority,describe}){
 const indexed=new Map()
 if(!root||!viewport||!authority?.graph||!Array.isArray(edges))return indexed
 const lines=new Map(),duplicates=new Set(),known=new Set(authority.graph.edges),nodes=new Map(authority.graph.nodes.map(n=>[n.id,n.ref])),specs=new Map()
 const spec=id=>{
   const ref=nodes.get(id)
   if(!specs.has(ref))specs.set(ref,describe(ref))
   return specs.get(ref)
 }
 for(const line of edges){
   const link=line?.link
   if(!known.has(link)||line.revision!==authority.rev||!edgeKeys.every(k=>text(link[k]))||line.key!==keyFor(link))continue
   if(lines.has(line.key)){duplicates.add(line.key);continue}
   const output=spec(link.source)?.outputs?.find(p=>p.name===link.output),input=spec(link.target)?.inputs?.find(p=>p.name===link.input)
   if(!text(output?.artifact)||output.artifact!==input?.artifact)continue
   lines.set(line.key,Object.freeze({line,key:line.key,tuple:tupleFor(link),artifact:output.artifact}))
 }
 const seen=new Map()
 for(const path of root.querySelectorAll('[data-insert-edge] .zgy-gedge__hit')){
   const wrapper=path.closest('[data-insert-edge]'),key=wrapper&&wrapperKey(wrapper),entry=lines.get(key)
   if(!wrapper||!viewport.contains(path)||!entry||duplicates.has(key)||wrapper.getAttribute('data-insert-edge')!==entry.line.id)continue
   if(seen.has(key)){indexed.delete(seen.get(key));continue}
   seen.set(key,path)
   indexed.set(path,Object.freeze({...entry,path,wrapper}))
 }
 return indexed
}
// Cards with no shared input/output artifact cannot possibly splice a typed
// edge (the old endpoints necessarily have the same artifact). Preserve the
// original single topmost-hit path for their ordinary blank drops.
export function classifyPlainLibraryHit(top,viewport){
 if(!top||!viewport?.contains(top))return {mode:'outside'}
 // The viewport is the behind-all-content parent. Do not reinterpret an
 // unknown descendant or a foreground occluder as blank canvas.
 return {mode:top===viewport?'blank':'blocked'}
}
export function classifyLibraryHit(hits,viewport,index){
 const top=hits?.[0]
 if(!top||!viewport?.contains(top))return {mode:'outside'}
 const native=hits.filter(el=>nativeHit(el)&&viewport.contains(el))
 if(native.length){
   // Occlusion, crossed/overlaid strokes and unindexed stale hit targets can
   // never turn into a blank drop. Topmost must be the actual native path.
   if(native.length!==1||native[0]!==top)return {mode:'blocked'}
   const entry=index.get(top)
   if(!entry||!entry.path.isConnected||entry.path.closest('[data-insert-edge]')!==entry.wrapper||
      wrapperKey(entry.wrapper)!==entry.key||entry.wrapper.getAttribute('data-insert-edge')!==entry.line.id)return {mode:'blocked'}
   return {mode:'wire',entry}
 }
 if(top.closest?.('article[data-node-id],.canvas-note,[data-port-id],[data-insert-edge],.wire-panel,.canvas-minimap,button,input,textarea,select,a,[role=dialog]'))return {mode:'blocked'}
 return {mode:'blank'}
}
const port=(ports,artifact,name=null)=>Array.isArray(ports)&&ports.some(p=>p?.artifact===artifact&&text(p.name)&&(name===null||p.name===name))
export function canSpliceLibraryModule(identity){
 return Boolean(identity&&sourceKinds.includes(identity.source)&&text(identity.ref)&&digest(identity.choiceSha)&&
   Array.isArray(identity.inputs)&&identity.inputs.some(p=>text(p?.artifact)&&text(p.name)&&port(identity.outputs,p.artifact)))
}
export function canTryWire(identity,entry){
 return Boolean(identity&&entry&&sourceKinds.includes(identity.source)&&text(identity.ref)&&digest(identity.choiceSha)&&
   port(identity.inputs,entry.artifact)&&port(identity.outputs,entry.artifact))
}
export function uniqueWireChoice(response,identity,entry){
 if(!canTryWire(identity,entry)||response?.api!==1||response.revision!==identity.revision||
    response.message!==''||!Array.isArray(response.choices)||response.choices.length>1024)return null
 // An incomplete or malformed list cannot establish uniqueness.
 if(!response.choices.every(c=>c&&sourceKinds.includes(c.source)&&text(c.ref)&&digest(c.sha256)&&text(c.input)&&text(c.output)&&text(c.artifact)))return null
 const matches=response.choices.filter(c=>c.source===identity.source&&c.ref===identity.ref&&c.sha256===identity.choiceSha)
 if(matches.length!==1)return null
 const c=matches[0]
 if(c.artifact!==entry.artifact||!port(identity.inputs,entry.artifact,c.input)||!port(identity.outputs,entry.artifact,c.output))return null
 return Object.freeze({source:c.source,ref:c.ref,sha256:c.sha256,input:c.input,output:c.output})
}
const ghost=(placement,phase='idle',highlight='')=>{
 const {entry,eligible,permit,...rest}=placement
 return {...rest,valid:rest.mode==='blank'?Boolean(rest.valid):phase==='ready',phase,highlight}
}
export function createLibraryWireDrop({probe,scopeCurrent,request,publish,dwell=120,maxReads=8,
 schedule=(fn,ms)=>setTimeout(fn,ms),cancel=id=>clearTimeout(id),
 maxWindowReads=16,windowMs=12000,clock=()=>performance.now()}){
 const issuedAt=[]
 // Keep a rate limit across drag epochs; an abandoned client read may
 // still consume a backend worker. This bounds issuance, not backend work.
 function hasBudget(g){
   const now=clock()
   while(issuedAt.length&&issuedAt[0]<=now-windowMs)issuedAt.shift()
   return g.issued<maxReads&&issuedAt.length<maxWindowReads
 }
 let drag=null,inFlight=null
 function stopTimer(g){if(g.timer!==null){cancel(g.timer);g.timer=null}}
 // Retire the exact pending read before dispatching any replacement;
 // client abort does not prove the old HTTP server handler has stopped.
 function abandon(g){
   const call=inFlight
   if(!call||call.g!==g||call.row.status!=='checking')return
   inFlight=null
   if(g.cache.get(call.entry.key)===call.row)g.cache.delete(call.entry.key)
   call.controller.abort()
 }
 function retire(identity){
   const g=drag
   if(!g||identity&&g.identity!==identity)return
   drag=null;stopTimer(g);g.target=null;g.point=null;abandon(g);g.cache.clear()
 }
 function start(identity){retire();drag={identity,target:null,point:null,timer:null,dwelled:false,cache:new Map(),issued:0}}
 function dropTarget(g){stopTimer(g);g.target=null;g.dwelled=false;abandon(g)}
 function refresh(g){
   if(drag!==g||!g.point)return
   publish(observe(g.point,g.identity,'move'),g.identity)
 }
 function requestChoice(g,entry){
   if(inFlight||!hasBudget(g))return
   const row={status:'checking',choice:null};g.cache.set(entry.key,row)
   const call={g,row,entry,controller:new AbortController()};inFlight=call;g.issued++;issuedAt.push(clock())
   const current=()=>inFlight===call&&drag===g&&g.cache.get(entry.key)===row
   let promise
   try{promise=request(g.identity.workspace,{revision:g.identity.revision,edge:{...entry.tuple}},call.controller.signal)}
   catch(error){promise=Promise.reject(error)}
   Promise.resolve(promise).then(response=>{
     if(current()){
       row.choice=uniqueWireChoice(response,g.identity,entry)
       row.status=row.choice?'ready':'invalid'
     }
   }).catch(()=>{if(current())row.status='invalid'}).finally(()=>{
     // An abandoned request must not clear a replacement or re-hit its
     // pointer, even if the transport ignored abort and resolves late.
     if(!current()){
       if(inFlight===call)inFlight=null
       return
     }
     inFlight=null;refresh(g)
   })
 }
 function track(point,identity){if(drag?.identity===identity)drag.point={x:point.x,y:point.y}}
 function observe(point,identity,phase='move'){
   const g=drag
   if(!g||g.identity!==identity)return null
   if(!scopeCurrent(identity)){retire(identity);return null}
   const placement=probe(point,identity,phase)
   if(phase==='release'){
     if(!placement)return null
     if(placement.mode==='blank')return ghost(placement)
     const entry=placement.entry,row=entry&&g.cache.get(entry.key)
     // A genuine pointerup has to be on exactly the same ready target and
     // still fit the node rectangle. Never start or wait for a read here.
     if(placement.mode!=='wire'||!placement.valid||!placement.eligible||!entry||!g.dwelled||g.target!==entry||row?.status!=='ready'||!row.choice)return ghost(placement,'invalid')
     return {...ghost(placement,'ready',entry.key),permit:Object.freeze({entry,choice:row.choice,position:Object.freeze({...placement.position})})}
   }
   g.point={x:point.x,y:point.y}
   if(!placement||placement.mode!=='wire'||!placement.valid||!placement.eligible||!canTryWire(identity,placement.entry)){
     dropTarget(g)
     return placement?ghost(placement,placement.mode==='wire'||placement.mode==='blocked'?'invalid':'idle'):null
   }
   const entry=placement.entry
   if(g.target!==entry){
     dropTarget(g);g.target=entry
     g.timer=schedule(()=>{
       if(drag!==g||g.target!==entry)return
       g.timer=null;g.dwelled=true;refresh(g)
     },dwell)
   }
   if(!g.dwelled)return ghost(placement,'dwell')
   let row=g.cache.get(entry.key)
   if(!row){
     if(!hasBudget(g))return ghost(placement,'invalid')
     requestChoice(g,entry);row=g.cache.get(entry.key)
   }
   return row?.status==='ready'?ghost(placement,'ready',entry.key):ghost(placement,row?.status==='invalid'?'invalid':'checking')
 }
 return {start,retire,track,observe}
}
