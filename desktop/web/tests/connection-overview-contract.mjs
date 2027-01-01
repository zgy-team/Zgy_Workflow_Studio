import assert from 'node:assert/strict'
import {buildConnectionOverview,sameConnectionRow} from '../src/connectionOverview.js'
import {selectionCamera} from '../src/canvasKeyboard.js'
const node=(id,ref)=>({id,ref,get x(){throw Error('unexpected x read')},get y(){throw Error('unexpected y read')},get params(){throw Error('unexpected param read')}})
const central=node('central','ref.central'),up=node('up-long-long-id','ref.same'),down=node('down-long-long-id','ref.same'),other=node('other','ref.other')
const edge1={source:up.id,output:'file',target:central.id,input:'source'},edge2={source:central.id,output:'result',target:down.id,input:'source'}
const graph={nodes:[central,up,down,other],edges:[edge1,edge2,{source:up.id,output:'other',target:other.id,input:'file'}]}
const rows=buildConnectionOverview(graph,central.id,ref=>({label:ref==='ref.same'?'同名节点':'不同节点'}))
assert.equal(rows.incoming.length,1);assert.equal(rows.outgoing.length,1)
const a=rows.incoming[0],b=rows.outgoing[0]
assert.deepEqual([a.ownPort,a.peerPort,a.peerLabel,a.peerId],['source','file','同名节点',up.id])
assert.deepEqual([b.ownPort,b.peerPort,b.peerLabel,b.peerId],['result','source','同名节点',down.id])
assert(Object.isFrozen(a)&&Object.isFrozen(a.tuple)&&Object.isFrozen(rows.incoming)&&Object.isFrozen(rows))
assert(sameConnectionRow(rows,a,graph,central.id));assert(sameConnectionRow(rows,b,graph,central.id))
assert(!sameConnectionRow(rows,{...a},graph,central.id));assert(!sameConnectionRow(rows,a,{...graph},central.id));assert(!sameConnectionRow(rows,a,graph,other.id))
edge1.input='different';assert(!sameConnectionRow(rows,a,graph,central.id));edge1.input='source'
graph.nodes[1]=node(up.id,up.ref);assert(!sameConnectionRow(rows,a,graph,central.id));graph.nodes[1]=up
assert(sameConnectionRow(rows,a,graph,central.id));up.ref='ref.changed';assert(!sameConnectionRow(rows,a,graph,central.id));up.ref='ref.same';graph.edges[0]={...edge1};assert(!sameConnectionRow(rows,a,graph,central.id));graph.edges[0]=edge1
assert.equal(buildConnectionOverview({nodes:[],edges:[]},central.id,()=>null),null)
assert.equal(buildConnectionOverview({nodes:graph.nodes,edges:[edge1,{...edge1}]},central.id,()=>null),null)
assert.equal(buildConnectionOverview(graph,central.id,()=>null).incoming[0].peerLabel,up.ref)
const g={nodes:[central,...Array.from({length:100},(_,i)=>node('peer-'+i,'ref.same'))],edges:[]}
for(const peer of g.nodes.slice(1))g.edges.push({source:central.id,output:'result',target:peer.id,input:'source'})
const large=buildConnectionOverview(g,central.id,()=>({label:'同名'}));assert.equal(large.outgoing.length,100);assert.equal(large.outgoing[99].peerId,'peer-99')
for(const zoom of [.25,1,2.5]){
 const card={x:-320,y:170,width:248,height:156},camera=selectionCamera([card],920,620,zoom)
 assert.equal(camera.zoom,zoom);assert.equal((card.x+card.width/2)*zoom+camera.pan.x,460);assert.equal((card.y+card.height/2)*zoom+camera.pan.y,310)
}
assert.equal(selectionCamera([{x:0,y:0,width:248,height:100}],920,620,99),null)
assert.equal(selectionCamera([{x:0,y:0,width:248,height:100}],920,620).zoom,2.5)
console.log('connection overview contract OK')
