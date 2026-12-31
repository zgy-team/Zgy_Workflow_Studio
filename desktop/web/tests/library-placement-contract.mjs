import assert from 'node:assert/strict'
import {chooseNodePlacement,revealNodeAtZoom} from '../src/nodePlacement.js'
const base={nodes:[],viewport:{width:900,height:650},pan:{x:25,y:40},zoom:1}
const first=chooseNodePlacement(base)
assert.deepEqual(revealNodeAtZoom({...base,position:first}),base.pan)
const second=chooseNodePlacement({...base,nodes:[{id:'a',...first}]})
assert.ok(second.x>=first.x+248||second.x+248<=first.x||second.y>=first.y+210||second.y+210<=first.y)
assert.deepEqual(revealNodeAtZoom({...base,position:second}),base.pan)
const crowded={...base,viewport:{width:320,height:260},nodes:[{id:'a',x:0,y:0}],zoom:1.2}
const third=chooseNodePlacement(crowded)
const camera=revealNodeAtZoom({...crowded,position:third})
assert.ok(Number.isFinite(camera.x)&&Number.isFinite(camera.y))
assert.ok(third.x>=248||third.x+248<=0||third.y>=210||third.y+210<=0)
console.log('PASS: free visible insertion, collision avoidance, crowded reveal without zoom')

// Dense viewport, varied heights, note collision and an existing node whose
// rendered height substantially exceeds the fallback. All coordinates world-space.
const occupied=[]
for(let i=0;i<24;i++)occupied.push({id:'d'+i,x:(i%6)*272-500,y:Math.floor(i/6)*330-400})
const heights=Object.fromEntries(occupied.map((n,i)=>[n.id,i%3===0?305:140]))
const dense={nodes:occupied,heights,notes:[{x:1400,y:30}],viewport:{width:500,height:420},pan:{x:31,y:28},zoom:1.45,width:248,height:260}
const point=chooseNodePlacement(dense)
for(const n of occupied)assert.ok(point.x+248<=n.x||point.x>=n.x+248||point.y+260<=n.y||point.y>=n.y+Math.max(210,heights[n.id]),'overlap '+n.id)
assert.ok(point.x+248<=1400||point.x>=1612||point.y+260<=30||point.y>=155,'note overlap')
const revealed=revealNodeAtZoom({...dense,position:point})
assert.ok(Number.isFinite(revealed.x)&&Number.isFinite(revealed.y))
assert.ok(point.x*dense.zoom+revealed.x>=15)
assert.ok((point.x+248)*dense.zoom+revealed.x<=dense.viewport.width-15)
assert.ok(point.y*dense.zoom+revealed.y>=15)
assert.ok((point.y+260)*dense.zoom+revealed.y<=dense.viewport.height-15)
// A lone tall old node, a tall new node, and an annotation occupy the obvious
// center. Geometry must respect actual old heights rather than overlap.
const tall={nodes:[{id:'tall',x:120,y:-100}],heights:{tall:480},notes:[{x:410,y:60}],viewport:{width:1000,height:700},pan:{x:0,y:0},zoom:1,width:248,height:245}
const p=chooseNodePlacement(tall)
assert.ok(p.x+248<=120||p.x>=368||p.y+245<=-100||p.y>=380)
assert.ok(p.x+248<=410||p.x>=622||p.y+245<=60||p.y>=185)
assert.deepEqual(revealNodeAtZoom({...tall,position:p}),tall.pan)
console.log('PASS: dense fallback with unequal measured heights, note exclusion, tall existing node')

// The viewport may be panned far beyond the admissible graph coordinates;
// the closest writable location is still deterministic and legal.
for(const axis of [-1,1]){
 const extreme={...base,pan:{x:axis*500000,y:-axis*500000}}
 const p=chooseNodePlacement(extreme)
 assert.ok(Number.isInteger(p.x)&&Number.isInteger(p.y))
 assert.ok(Math.abs(p.x)<=100000&&Math.abs(p.y)<=100000)
}
const multi={...base,nodes:Array.from({length:240},(_,i)=>({id:'n'+i,x:(i%20)*272-2500,y:Math.floor(i/20)*235-1000})),heights:{},viewport:{width:380,height:260},zoom:1.8}
for(let i=0;i<multi.nodes.length;i++)multi.heights['n'+i]=i%4===0?280:210
const start=performance.now(),q=chooseNodePlacement(multi)
assert.ok(q&&Number.isInteger(q.x)&&Number.isInteger(q.y))
for(const n of multi.nodes)assert.ok(q.x+248<=n.x||q.x>=n.x+248||q.y+210<=n.y||q.y>=n.y+multi.heights[n.id])
assert.deepEqual(chooseNodePlacement(multi),q)
console.log('PASS: legal coordinates after extreme pans, deterministic 240-node dense placement; diagnostic ms',Math.round(performance.now()-start))
