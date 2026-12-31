import assert from 'node:assert/strict'
import {topologySelectionAvailable,arrangeTopology,measureTopologyGeometry,sameTopologyGeometry} from '../src/topologyArrangement.js'
import {isMoveBatchOperations,createTopologyReceiptVerifier} from '../src/topologyReceipt.js'
import {createAuthoringAdmission} from '../src/authoringAdmission.js'
const node=(id,x,y)=>({id,ref:'fixture@1.0.0',params:{},x,y})
const edge=(source,target,port='scene')=>({source,output:port,target,input:port})
const graph=(nodes,edges)=>({schema:2,name:'fixture',nodes,edges,composites:[]})
const size=(g,overrides={})=>g.nodes.map(({id,x,y})=>({id,x,y,width:248,height:130,...overrides[id]}))
const apply=(g,ops)=>({...g,nodes:g.nodes.map(n=>{const op=ops.find(o=>o.id===n.id);return op?{...n,x:op.x,y:op.y}:n})})
const xy=(g,id)=>{const n=g.nodes.find(n=>n.id===id);return [n.x,n.y]}
const fixture=graph([node('a',400,80),node('b',130,130),node('c',-10,5),node('d',-90,50),node('e',600,650),node('f',50,600),node('g',200,1100),node('fixed',4000,5000)],
 [edge('a','b'),edge('a','c'),edge('b','d'),edge('c','d'),edge('b','d','other'),edge('e','f')])
const ids=['f','d','b','g','a','e','c'],overrides={a:{width:200,height:100},b:{width:160,height:180},c:{width:310,height:90},d:{width:300,height:200}}
const rows=size(fixture,overrides),original=JSON.stringify(fixture)
assert.equal(topologySelectionAvailable(fixture,ids),true)
const ops=arrangeTopology(fixture,ids,rows),planned=apply(fixture,ops)
assert.deepEqual(arrangeTopology(fixture,[...ids].reverse(),rows),ops,'selection click order must not alter plan')
assert.deepEqual(arrangeTopology({...fixture,edges:[...fixture.edges].reverse()},ids,rows),ops,'wire order must not alter plan')
assert.equal(JSON.stringify(fixture),original)
assert.deepEqual(xy(planned,'fixed'),xy(fixture,'fixed'))
assert.equal(xy(planned,'a')[0],-90)
assert.equal(xy(planned,'b')[0],xy(planned,'c')[0])
assert.ok(xy(planned,'b')[0]>=xy(planned,'a')[0]+overrides.a.width+96)
assert.ok(xy(planned,'d')[0]>=xy(planned,'c')[0]+overrides.c.width+96)
assert.ok(xy(planned,'b')[1]>=xy(planned,'c')[1]+overrides.c.height+56)
assert.ok(xy(planned,'e')[1]>xy(planned,'d')[1]+overrides.d.height)
assert.ok(xy(planned,'g')[1]>xy(planned,'f')[1]+130)
assert.deepEqual(arrangeTopology(planned,ids,size(planned,overrides)),[],'stable repeat sends no moves')
assert.ok(isMoveBatchOperations(ops))
const two=graph([node('a',300,80),node('b',0,0)],[edge('a','b')])
assert.deepEqual(apply(two,arrangeTopology(two,['a','b'],size(two))).nodes,[node('a',0,0),node('b',344,0)])
const outsidePath=graph([node('a',0,0),node('b',300,700),node('x',3000,3000),node('c',400,1000),node('d',600,1000)],
 [edge('a','x'),edge('x','b'),edge('c','d')])
const outsidePlan=apply(outsidePath,arrangeTopology(outsidePath,['a','b','c','d'],size(outsidePath)))
assert.equal(xy(outsidePlan,'a')[0],xy(outsidePlan,'b')[0]);assert.deepEqual(xy(outsidePlan,'x'),xy(outsidePath,'x'))
for(const [g,selection] of [[two,['a']],[two,['a','a']],[two,['a','missing']],[two,Array(2)],
 [graph(two.nodes,[]),['a','b']],[graph(two.nodes,[edge('a','b'),edge('b','a')]),['a','b']],
 [graph(two.nodes,[edge('a','missing')]),['a','b']]]){
 assert.equal(topologySelectionAvailable(g,selection),false)
 assert.throws(()=>arrangeTopology(g,selection,size(g)))
}
const max=graph(Array.from({length:64},(_,i)=>node('n'+i,0,i*200)),Array.from({length:63},(_,i)=>edge('n'+i,'n'+(i+1))))
const maxIds=max.nodes.map(n=>n.id),maxOps=arrangeTopology(max,maxIds,size(max))
assert.ok(maxOps.length<=64&&isMoveBatchOperations(maxOps))
assert.equal(topologySelectionAvailable({...max,nodes:[...max.nodes,node('extra',0,0)]},[...maxIds,'extra']),false)
assert.throws(()=>arrangeTopology(two,['a','b'],size(two).slice(0,1)),/外框/)
assert.throws(()=>arrangeTopology(two,['a','b'],size(two,{a:{width:0}})),/外框/)
assert.throws(()=>arrangeTopology(two,['a','b'],size(two,{a:{x:999}})),/位置/)
const bound=graph([node('a',99900,0),node('b',99910,10)],[edge('a','b')])
assert.throws(()=>arrangeTopology(bound,['a','b'],size(bound)),/坐标范围/)
const collide=graph([...two.nodes,node('fixed',344,0)],two.edges)
assert.throws(()=>arrangeTopology(collide,['a','b'],size(collide)),/重叠/)
const beforeCollision=JSON.stringify(two)
assert.throws(()=>arrangeTopology(two,['a','b'],size(two),[{x:345,y:20,width:60,height:100}]),/重叠/)
assert.equal(JSON.stringify(two),beforeCollision)
// Actual geometry adapter: one logical rect per node, fixed note, static
// group label; no rect read for a derived group with selected members.
const root={left:137,top:73},scale=.5,counts=new Map(),geometryGraph=graph([...two.nodes,node('fixed',2500,2500)],two.edges)
function element(key,rect,dataset,extra={}){
 return {dataset,getBoundingClientRect(){counts.set(key,(counts.get(key)||0)+1);return {
  left:root.left+rect.x*scale,top:root.top+rect.y*scale,width:rect.width*scale,height:rect.height*scale}},...extra}
}
const nodeEls=size(geometryGraph).map(r=>element(r.id,r,{nodeId:r.id}))
const note=element('note',{x:1000,y:1000,width:212,height:150},{annotationId:'note'})
const label=(id,x,y)=>element(id,{x,y,width:80,height:20},{},{closest:()=>({dataset:{annotationId:id}})})
const fixedLabel=label('fixed_group',2500,2460),affectedLabel=label('affected_group',0,-38),
 canvasLayout={notes:[{id:'note',text:'fixed',x:1000,y:1000}],groups:[{id:'fixed_group',title:'fixed',nodeIds:['fixed']},{id:'affected_group',title:'affected',nodeIds:['a','fixed']}]}
const workspace={getBoundingClientRect(){counts.set('root',(counts.get('root')||0)+1);return root},
 querySelectorAll(s){return {'article[data-node-id]':nodeEls,'.canvas-note[data-annotation-id]':[note],'[data-testid="group-label"]':[fixedLabel,affectedLabel]}[s]}}
const measured=measureTopologyGeometry(workspace,geometryGraph,canvasLayout,['a','b'],scale)
assert.deepEqual(measured.rows,size(geometryGraph))
assert.deepEqual(measured.obstacles,[{x:1000,y:1000,width:212,height:150},{x:2500,y:2460,width:80,height:20}])
assert.deepEqual(Object.fromEntries(counts),{root:1,a:1,b:1,fixed:1,note:1,fixed_group:1})
assert.ok(arrangeTopology(geometryGraph,['a','b'],measured.rows,measured.obstacles).length)
const repeated=measureTopologyGeometry(workspace,geometryGraph,canvasLayout,['a','b'],scale)
assert.equal(sameTopologyGeometry(measured,repeated),true)
const savedRect=nodeEls[0].getBoundingClientRect
nodeEls[0].getBoundingClientRect=()=>{const r=savedRect();return {...r,width:r.width+2}}
assert.equal(sameTopologyGeometry(measured,measureTopologyGeometry(workspace,geometryGraph,canvasLayout,['a','b'],scale)),false,'resized actual node forbids stale plan')
nodeEls[0].getBoundingClientRect=savedRect
const savedNote=note.getBoundingClientRect
note.getBoundingClientRect=()=>{const r=savedNote();return {...r,height:r.height+2}}
assert.equal(sameTopologyGeometry(measured,measureTopologyGeometry(workspace,geometryGraph,canvasLayout,['a','b'],scale)),false,'changed fixed obstacle forbids stale plan')
note.getBoundingClientRect=savedNote
nodeEls.push(nodeEls[0]);assert.throws(()=>measureTopologyGeometry(workspace,geometryGraph,canvasLayout,['a','b'],scale),/投影无效/);nodeEls.pop()
// Exact immutable ordinary receipt and local allowlist. No shape-valid wrong
// reply is adopted as success; ordinary unknown survives later operations.
const rev='stored:'+'1'.repeat(64),next='stored:'+'2'.repeat(64),layout={groups:[],notes:[]},meta={modules:[],embedded:[],moduleLibraryConfigured:false}
const scope={graph:fixture,layout,ids,workspace:'maya-blank',host:'maya',revision:rev}
const authority={graph:fixture,layout,workspace:scope.workspace,host:scope.host,revision:rev}
const expected=createTopologyReceiptVerifier(scope,authority,{graph:JSON.parse(original),layout},meta,ops)
assert.equal(typeof expected,'function')
const receipt={api:1,host:'maya',revision:next,canUndo:true,canRedo:false,graph:planned,layout,...meta}
assert.equal(expected(receipt),true)
for(const bad of [{...receipt,revision:rev},{...receipt,canUndo:false},{...receipt,canRedo:true},{...receipt,host:'blender'},
 {...receipt,graph:fixture},{...receipt,graph:{...planned,nodes:planned.nodes.map(n=>n.id==='fixed'?{...n,x:0}:n)}},
 {...receipt,layout:{groups:[],notes:[{}]}},{...receipt,modules:[{}]}])assert.equal(expected(bad),false)
assert.equal(createTopologyReceiptVerifier(scope,authority,{graph:fixture,layout},meta,[{kind:'move',id:'fixed',x:0,y:0}]),null)
for(const bad of [[],[ops[0],ops[0]],Array(1),[{...ops[0],extra:true}],[{...ops[0],x:Infinity}],[{...ops[0],id:'bad/id'}],
 Array.from({length:65},(_,i)=>({kind:'move',id:'n'+i,x:0,y:0}))])assert.equal(isMoveBatchOperations(bad),false)
let value=receipt,calls=0
const admission=createAuthoringAdmission(async(...args)=>{calls++;assert.equal(args.length,3);return value})
assert.equal(await admission.ordinary('edit','maya-blank',{revision:rev,operations:ops},expected),receipt)
value={...receipt,graph:fixture}
await assert.rejects(admission.ordinary('edit','maya-blank',{revision:rev,operations:ops},expected),/未确认/)
assert.equal(admission.snapshot().ordinaryUnknown,true);assert.equal(calls,2)
await assert.rejects(admission.ordinary('edit','maya-blank',{revision:rev,operations:[ops[0],ops[0]]},expected))
assert.equal(calls,2)
let settle
const delayed=createAuthoringAdmission(()=>new Promise(resolve=>{settle=resolve}))
const pending=delayed.ordinary('edit','maya-blank',{revision:rev,operations:ops},expected)
delayed.freeze(true);settle(receipt);assert.equal(await pending,receipt);assert.equal(delayed.snapshot().ordinaryUnknown,false)
console.log('PASS: explicit stable DAG layout, fork/join/components/geometry/bounds/collision, exact immutable move receipt and freeze.')
