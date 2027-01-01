// No DOM or graph coordinate/parameter subscription in the structural rows.
import assert from 'node:assert/strict'
import {buildConnectionOverview,sameConnectionRow} from '../src/connectionOverview.js'
import {selectionCamera} from '../src/canvasKeyboard.js'
const node=(id,ref)=>({id,ref,get x(){throw Error('unexpected coordinate read')},get y(){throw Error('unexpected coordinate read')},get params(){throw Error('unexpected parameter read')}})
const edge=(source,output,target,input)=>({source,output,target,input})
const src=node('selected','builtin.a@1'),nodes=[src,node('up1','builtin.same@1'),node('up2','builtin.same@1')]
const edges=[edge('up1','scene','selected','scene'),edge('up2','result','selected','timeline')]
for(let i=0;i<97;i++){const n=node('peer'+i,'builtin.same@1');nodes.push(n);edges.push(edge('selected','result',n.id,'scene'))}
edges.push(edge('up2','other','peer0','other'))
const graph={nodes,edges}
let describes=0
const projection=buildConnectionOverview(graph,'selected',ref=>{assert.equal(ref,'builtin.same@1');describes++;return {label:'同名节点'}})
assert.equal(describes,1,'reuse metadata per peer ref, not per edge')
assert.equal(projection.incoming.length,2);assert.equal(projection.outgoing.length,97)
const incoming=projection.incoming[0],outgoing=projection.outgoing[0]
assert.deepEqual(incoming.tuple,edges[0]);assert.equal(incoming.peerId,'up1');assert.equal(incoming.peerPort,'scene');assert.equal(incoming.ownPort,'scene')
assert.deepEqual(outgoing.tuple,edges[2]);assert.equal(outgoing.peerPort,'scene');assert.equal(outgoing.ownPort,'result');assert.equal(outgoing.peerLabel,'同名节点')
assert.deepEqual(JSON.parse(outgoing.key),['selected','result','peer0','scene'])
assert.equal(new Set(projection.outgoing.map(r=>r.key)).size,97)
for(const r of [...projection.incoming,...projection.outgoing])assert(sameConnectionRow(projection,r,graph,'selected'))
assert(Object.isFrozen(projection));assert(Object.isFrozen(projection.incoming));assert(Object.isFrozen(outgoing));assert(Object.isFrozen(outgoing.tuple))
assert(!sameConnectionRow(projection,{...outgoing},graph,'selected'),'copied row cannot authorize')
assert(!sameConnectionRow(projection,outgoing,{...graph},'selected'),'new graph object cannot authorize old row')
assert(!sameConnectionRow(projection,outgoing,graph,'up1'),'new selection cannot authorize')
edges[2].input='other';assert(!sameConnectionRow(projection,outgoing,graph,'selected'));edges[2].input='scene'
const originalRef=nodes[3].ref;nodes[3].ref='wrong@1';assert(!sameConnectionRow(projection,outgoing,graph,'selected'));nodes[3].ref=originalRef
const removed=edges.splice(2,1)[0];assert(!sameConnectionRow(projection,outgoing,graph,'selected'));edges.splice(2,0,removed)
assert(sameConnectionRow(projection,outgoing,graph,'selected'))
const fallback=buildConnectionOverview(graph,'selected',()=>null)
assert.equal(fallback.incoming[0].peerLabel,'builtin.same@1')
assert.equal(buildConnectionOverview({nodes:[...nodes,src],edges},'selected',()=>null),null)
assert.equal(buildConnectionOverview({nodes,edges:[...edges,edges[0]]},'selected',()=>null),null)
assert.equal(buildConnectionOverview({nodes,edges:[edge('selected','a','missing','b')]},'selected',()=>null),null)
assert.equal(buildConnectionOverview({nodes,edges:[edge('selected','a','selected','b')]},'selected',()=>null),null)
assert.equal(buildConnectionOverview(graph,'missing',()=>null),null)
const rect=[{x:-1300.5,y:87.25,width:248,height:165}]
for(const z of [.25,1,2.5]){
 const c=selectionCamera(rect,955,692,z);assert.equal(c.zoom,z)
 assert.equal(c.pan.x+z*(rect[0].x+rect[0].width/2),955/2)
 assert.equal(c.pan.y+z*(rect[0].y+rect[0].height/2),692/2)
}
for(const z of [0,.249,2.51,NaN,Infinity])assert.equal(selectionCamera(rect,955,692,z),null)
assert.equal(selectionCamera(rect,955,692).zoom,2.5,'old focus-to-fit default unchanged')
assert.equal(selectionCamera([{...rect[0],height:NaN}],955,692,1),null)
console.log('PASS immutable exact connection tuple projection; no x/y/params access; label fallback; keep zoom/stale guard')
