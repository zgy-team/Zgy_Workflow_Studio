import assert from 'node:assert/strict'
import {reactive,computed,effect,stop} from 'vue'
import {visualGroupRows,visualGroupStyle} from '../src/visualGroupGeometry.js'
import {snapshot,position} from '../src/canvasMotion.js'
// Production geometry/rows with the same reactive proxy structure as App.
// Compare every resulting style to the former exact formula.
const state=reactive({
 layout:{groups:[{id:'g1',title:'first',nodeIds:['a','b','missing']},{id:'g2',title:'second',nodeIds:['c']},
   {id:'g3',title:'overlap',nodeIds:['b','d']},{id:'empty',title:'empty',nodeIds:['missing']}],notes:[{id:'note',x:12,y:3}]},
 nodes:[{id:'a',x:-20,y:5},{id:'b',x:30,y:40},{id:'c',x:500,y:200},{id:'d',x:120,y:-30},{id:'free',x:0,y:0}],
 heights:{a:120,b:210,c:144,d:0}
})
const oldStyle=(members,heights)=>{
 const x=Math.min(...members.map(n=>n.x))-14,y=Math.min(...members.map(n=>n.y))-38
 const right=Math.max(...members.map(n=>n.x))+248+14,bottom=Math.max(...members.map(n=>n.y+(heights[n.id]||130)))+14
 return {transform:'translate3d('+x+'px,'+y+'px,0)',width:(right-x)+'px',height:(bottom-y)+'px'}
}
let mapBuilds=0,rowBuilds=0,shellRuns=0,noteRuns=0
const positions=computed(()=>{mapBuilds++;return new Map(state.nodes.map(n=>[n.id,n]))})
const groups=computed(previous=>{rowBuilds++;return visualGroupRows(state.layout.groups,positions.value,previous)})
const shellEffect=effect(()=>{shellRuns++;groups.value.map(row=>row.group.id);state.layout.notes.map(note=>note.id);noteRuns++})
const initial=groups.value,originalMap=positions.value
assert.deepEqual(initial.map(row=>row.group.id),['g1','g2','g3'])
assert.deepEqual(initial[0].members.map(n=>n.id),['a','b'])
const styleComputes=[0,0,0],renders=[0,0,0],latest=[]
// Child receives row data, with heightFor stable and only accessed inside
// the group computation. Indexing the projected rows here emulates its props
// being replaced after structural updates.
const heightFor=id=>state.heights[id]
const styles=[0,1,2].map(i=>computed(previous=>{
 styleComputes[i]++
 const row=groups.value[i];return row?visualGroupStyle(row.members,heightFor,previous):null
}))
const children=styles.map((style,i)=>effect(()=>{renders[i]++;latest[i]=style.value}))
function sameGeometry(){
 for(let i=0;i<groups.value.length;i++)assert.deepEqual(latest[i],oldStyle(groups.value[i].members,state.heights))
}
sameGeometry();assert.deepEqual([mapBuilds,rowBuilds,shellRuns,noteRuns],[1,1,1,1])
const drag=snapshot(state.nodes,[],['b'])
for(let i=1;i<=64;i++){
 const before=[styleComputes[1],renders[1]]
 position(drag,i,-i)
 assert.deepEqual([styleComputes[1],renders[1]],before,'unrelated group must not read or render moved members')
 assert.equal(groups.value,initial);assert.equal(positions.value,originalMap)
 sameGeometry()
}
assert.deepEqual([mapBuilds,rowBuilds,shellRuns,noteRuns],[1,1,1,1],'coordinates must not rebuild row/map or render furniture parent')
assert.ok(renders[0]>1&&renders[2]>1,'both overlapping affected groups must update')
position(drag,0,0);sameGeometry()
const beforeFree=[...styleComputes],rendersFree=[...renders]
state.nodes.find(n=>n.id==='free').x+=100
assert.deepEqual(styleComputes,beforeFree);assert.deepEqual(renders,rendersFree)
const beforeHeight=[...renders]
state.heights={...state.heights,c:180}
assert.equal(renders[0],beforeHeight[0]);assert.equal(renders[2],beforeHeight[2]);assert.ok(renders[1]>beforeHeight[1])
sameGeometry()
const equalHeight=[...renders]
state.heights={...state.heights}
assert.deepEqual(renders,equalHeight,'equivalent measured height snapshot must not render any group')
state.heights.a=240;sameGeometry()
assert.deepEqual([mapBuilds,rowBuilds,shellRuns,noteRuns],[1,1,1,1])
// Note-only layout change preserves exact group rows and member arrays.
state.layout={groups:state.layout.groups,notes:[{id:'note',x:22,y:3}]}
assert.equal(groups.value,initial);assert.equal(positions.value,originalMap)
const prevA=groups.value[0].members[0],beforeStructure=groups.value
// Replacement graph uses new node objects for the same IDs, not stale
// proxies. Undo/redo snapshots and changes to membership must reroute.
state.nodes=state.nodes.map(n=>({...n,x:n.x+100}))
assert.notEqual(groups.value,beforeStructure)
assert.notEqual(groups.value[0].members[0],prevA)
sameGeometry();const oldPos=latest[0];prevA.x+=200
assert.equal(latest[0],oldPos,'old graph identity cannot drive replacement group')
const beforeMembership=groups.value
state.layout.groups[0].nodeIds=['a','c']
assert.notEqual(groups.value[0],beforeMembership[0]);assert.equal(groups.value[1],beforeMembership[1])
assert.deepEqual(groups.value[0].members.map(n=>n.id),['a','c']);sameGeometry()
state.nodes=state.nodes.filter(n=>n.id!=='a')
assert.deepEqual(groups.value[0].members.map(n=>n.id),['c']);sameGeometry()
state.layout.groups=state.layout.groups.filter(g=>g.id!=='g3')
assert.deepEqual(groups.value.map(row=>row.group.id),['g1','g2'])
assert.equal(latest[2],null);sameGeometry()
for(const child of children)stop(child);stop(shellEffect)
console.log('PASS: stable group rows/maps, per-member Vue geometry, exact legacy style, unrelated height/coordinate isolation, graph and membership replacement.')
