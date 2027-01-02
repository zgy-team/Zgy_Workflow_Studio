import assert from 'node:assert/strict'
import {fitCanvasCamera} from '../src/canvasFit.js'

const w=1336,h=826,nodeWidth=248
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-8,`${a} != ${b}`)
const translate=(rows,dx,dy)=>rows.map(n=>({...n,x:n.x+dx,y:n.y+dy}))
const nodes=[{id:'source',x:0,y:0},{id:'output',x:310,y:0},{id:'frames',x:310,y:160},{id:'result',x:630,y:80}]
const fit=(n=nodes,notes=[],heights={},margin=0,width=w,height=h)=>fitCanvasCamera(n,notes,heights,nodeWidth,margin,width,height)
const origin=fit()
assert.deepEqual(origin,{zoom:1,pan:{x:229,y:228}})
for(const [dx,dy] of [[19950,12079],[-19950,-12079],[19950,-12079],[-19950,12079],[.75,-.375],[630,0],[0,400]]){
  const moved=fit(translate(nodes,dx,dy))
  assert.equal(moved.zoom,origin.zoom);near(moved.pan.x,origin.pan.x-dx*origin.zoom);near(moved.pan.y,origin.pan.y-dy*origin.zoom)
}
function old(n,notes,heights,margin,width=w,height=h){
  const x=Math.max(...n.map(n=>n.x+nodeWidth+margin),...notes.map(n=>n.x+212))
  const y=Math.max(...n.map(n=>n.y+Math.max(210,heights[n.id]||0)+margin),...notes.map(n=>n.y+125))
  const minX=Math.min(0,...n.map(n=>n.x-margin),...notes.map(n=>n.x))
  const minY=Math.min(0,...n.map(n=>n.y-margin),...notes.map(n=>n.y))
  const zoom=Math.max(.25,Math.min(1,(width-65)/(x-minX),(height-65)/(y-minY)))
  return {zoom,pan:{x:Math.max(32,(width-(x-minX)*zoom)/2)-minX*zoom,y:Math.max(32,(height-(y-minY)*zoom)/2)-minY*zoom}}
}
const terminal=[{id:'source',x:0,y:0},{id:'output',x:560,y:0},{id:'frames',x:560,y:320},{id:'result',x:1500,y:170}]
assert.deepEqual(fit(terminal),old(terminal,[],{},0))
assert.deepEqual(fit(translate(terminal,-40,-20)),old(translate(terminal,-40,-20),[],{},0))
const notes=[{id:'note',x:-240,y:610}]
const grouped=fit(nodes,notes,{result:333},40)
assert.deepEqual(grouped,old(nodes,notes,{result:333},40))
for(const [dx,dy] of [[15000,7000],[-15000,7000]]){
  const moved=fit(translate(nodes,dx,dy),translate(notes,dx,dy),{result:333},40)
  assert.equal(moved.zoom,grouped.zoom);near(moved.pan.x,grouped.pan.x-dx*grouped.zoom);near(moved.pan.y,grouped.pan.y-dy*grouped.zoom)
}
const noteOnly=fit([],[{id:'note',x:20000,y:-12000}])
assert.deepEqual(noteOnly,{zoom:1,pan:{x:(w-212)/2-20000,y:(h-125)/2+12000}})
const single=fit([{id:'source',x:8000,y:3000}],[],{source:450})
assert.deepEqual(single,{zoom:1,pan:{x:(w-248)/2-8000,y:(h-450)/2-3000}})
const huge=fit([{id:'a',x:10000,y:10000},{id:'b',x:40000,y:30000}])
assert.equal(huge.zoom,.25)
near(huge.pan.x+(10000+40248)/2*huge.zoom,w/2);near(huge.pan.y+(10000+30210)/2*huge.zoom,h/2)
assert.deepEqual(fit([],[]),{zoom:1,pan:{x:36,y:40}})
for(const [width,height] of [[0,h],[w,0],[Infinity,h],[w,NaN],[-1,h],[w,-1]]){
  assert.equal(fit(nodes,[],{},0,width,height),null)
  assert.equal(fit([],[],{},0,width,height),null)
}
assert.equal(fit([{id:'x',x:NaN,y:0}]),null)
assert.equal(fit([{id:'x',x:0,y:Infinity}]),null)
assert.equal(fit([{id:'x',x:0,y:0}],[],{x:Infinity}),null)
console.log('canvas fit: origin parity, exact translation invariance, annotation/group bounds, minimum zoom centre, empty and invalid view pass')
