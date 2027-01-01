// A move is one explicit typed edge transaction, never a replace or a delete
// followed by a second request. All authority comes from the confirmed graph.
import {captureGraphEdge,sameEdgeSelection,sameJson} from './edgeSelection.js'
const keys=['source','output','target','input']
const text=x=>typeof x==='string'&&x.length>0
const tuple=e=>Object.fromEntries(keys.map(k=>[k,e[k]]))
const shape=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===k.length&&k.every(key=>Object.hasOwn(v,key))
const clone=v=>JSON.parse(JSON.stringify(v))
export function isMoveTargetOperations(ops){
 if(!Array.isArray(ops)||ops.length!==2)return false
 const [old,next]=ops
 return Boolean(shape(old,['kind',...keys])&&shape(next,['kind','replace',...keys])&&keys.every(k=>text(old[k])&&text(next[k]))&&
   old.kind==='disconnect'&&next.kind==='connect'&&next.replace===false&&old.source===next.source&&old.output===next.output&&
   (old.target!==next.target||old.input!==next.input)&&old.source!==old.target&&next.source!==next.target)
}
function portFor(graph,modules,id,direction,name){
 const node=graph?.nodes?.filter(n=>n.id===id)
 if(node?.length!==1||!Array.isArray(modules))return null
 const spec=modules.filter(m=>m.ref===node[0].ref)
 if(spec.length!==1)return null
 const rows=spec[0][direction==='input'?'inputs':'outputs']?.filter(p=>p.name===name)
 return rows?.length===1&&text(rows[0].artifact)?{node:node[0],spec:spec[0],port:rows[0],artifact:rows[0].artifact}:null
}
const matches=(a,b)=>a&&b&&a.node===b.node&&a.spec===b.spec&&a.port===b.port&&a.artifact===b.artifact
export function captureMoveTarget(origin,authority,modules){
 const g=authority.graph
 if(origin?.direction!=='input'||!g)return null
 const incoming=g.edges.filter(e=>e.target===origin.id&&e.input===origin.port)
 if(incoming.length!==1)return null
 const edge=captureGraphEdge(incoming[0],authority)
 if(!edge)return null
 const old=portFor(g,modules,edge.tuple.target,'input',edge.tuple.input),source=portFor(g,modules,edge.tuple.source,'output',edge.tuple.output)
 if(!old||!source||old.artifact!==source.artifact||old.artifact!==origin.artifact)return null
 return Object.freeze({edge,modules,old:Object.freeze(old),source:Object.freeze(source)})
}
function cycle(graph,old,target,source){
 const adjacency=new Map()
 for(const e of graph.edges){if(e===old)continue;const out=adjacency.get(e.source)||[];out.push(e.target);adjacency.set(e.source,out)}
 const seen=new Set(),stack=[target]
 while(stack.length){const id=stack.pop();if(id===source)return true;if(seen.has(id))continue;seen.add(id);stack.push(...(adjacency.get(id)||[]))}
 return false
}
export function planMoveTarget(scope,dest,authority,modules){
 if(!scope||modules!==scope.modules||!sameEdgeSelection(scope.edge,authority)||dest?.direction!=='input')return null
 const g=authority.graph,old=scope.edge.tuple
 if(!matches(scope.old,portFor(g,modules,old.target,'input',old.input))||
    !matches(scope.source,portFor(g,modules,old.source,'output',old.output)))return null
 const target=portFor(g,modules,dest.id,'input',dest.port)
 if(!target||target.artifact!==scope.source.artifact||dest.artifact!==target.artifact||
    g.edges.some(e=>e.target===dest.id&&e.input===dest.port)||cycle(g,scope.edge.link,dest.id,old.source))return null
 const ops=[{kind:'disconnect',...old},{kind:'connect',source:old.source,output:old.output,target:dest.id,input:dest.port,replace:false}]
 return isMoveTargetOperations(ops)?Object.freeze({target:Object.freeze(target),ops:Object.freeze(ops.map(Object.freeze))}):null
}
export function createMoveTargetReceiptVerifier(scope,dest,authority,layout,metadata,checkpoint,operations){
 const move=planMoveTarget(scope,dest,authority,metadata?.modules)
 if(!move||!sameJson(move.ops,operations)||!checkpoint||!sameJson(authority.graph,checkpoint.graph)||!sameJson(layout,checkpoint.layout)||
    !Array.isArray(layout?.groups)||!Array.isArray(layout?.notes)||!Array.isArray(metadata?.embedded)||typeof metadata?.moduleLibraryConfigured!=='boolean')return null
 const g=authority.graph,old=scope.edge.tuple,matchesOld=e=>keys.every(k=>e[k]===old[k])
 if(g.edges.filter(matchesOld).length!==1)return null
 const expected=clone(g);expected.edges=expected.edges.filter(e=>!matchesOld(e));expected.edges.push(tuple(operations[1]))
 const expectedLayout=clone(layout),expectedMetadata=clone(metadata),rev=scope.edge.rev,host=scope.edge.host
 return value=>Boolean(value?.api===1&&typeof value.revision==='string'&&/^stored:[a-f0-9]{64}$/.test(value.revision)&&value.revision!==rev&&
   value.host===host&&value.canUndo===true&&value.canRedo===false&&sameJson(value.graph,expected)&&sameJson(value.layout,expectedLayout)&&
   sameJson(value.modules,expectedMetadata.modules)&&sameJson(value.embedded,expectedMetadata.embedded)&&value.moduleLibraryConfigured===expectedMetadata.moduleLibraryConfigured)
}
export function isMoveTargetPress(e){
 return Boolean(e?.isTrusted&&e.type==='pointerdown'&&e.pointerType==='mouse'&&e.isPrimary===true&&e.button===0&&e.buttons===1&&e.altKey&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey)
}
export function isMoveTargetRelease(e,g){
 return Boolean(e?.isTrusted&&e.type==='pointerup'&&e.pointerType==='mouse'&&e.isPrimary===true&&e.button===0&&e.buttons===0&&
   !e.ctrlKey&&!e.metaKey&&!e.shiftKey&&e.pointerId===g.pointer&&g.button.isConnected&&g.button.hasPointerCapture(e.pointerId)&&
   g.button.contains(e.target)&&Math.hypot(e.clientX-g.down.x,e.clientY-g.down.y)>=5)
}
