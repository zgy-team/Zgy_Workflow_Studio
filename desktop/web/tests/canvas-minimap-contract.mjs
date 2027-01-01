import assert from 'node:assert/strict'
import {minimapGeometry,minimapViewport,minimapPoint,minimapPan,minimapOutside} from '../src/canvasMinimap.js'
const nodes=[{id:'a',x:-523,y:-120},{id:'b',x:620,y:300}],heights=new Map([['a',158],['b',272]])
const model=minimapGeometry(nodes,248,heights)
assert.deepEqual({...model,path:undefined},{x:-571,y:-168,w:1487,h:788,path:undefined})
assert.equal(model.path,'M-523 -120h248v158h-248ZM620 300h248v272h-248Z')
assert(Object.isFrozen(model));assert.equal(minimapGeometry([],248,heights),null);assert.equal(minimapGeometry(nodes,248,new Map()),null)
const rect={left:31,top:37,width:174,height:88},s=Math.min(rect.width/model.w,rect.height/model.h)
const point={x:-250,y:400}, x=rect.left+(rect.width-model.w*s)/2+(point.x-model.x)*s,y=rect.top+(rect.height-model.h*s)/2+(point.y-model.y)*s
const p=minimapPoint(model,rect,x,y);assert(Math.abs(p.x-point.x)<1e-9&&Math.abs(p.y-point.y)<1e-9)
assert.equal(minimapPoint(model,rect,rect.left,rect.top),null);assert.equal(minimapPoint(model,rect,-1,-1),null)
for(const z of [.25,1,2.5]){const size={width:980,height:650},pan=minimapPan(point,z,size),view=minimapViewport(pan,z,size);assert.equal(view.x+view.w/2,point.x);assert.equal(view.y+view.h/2,point.y);assert(!minimapOutside(model,view))}
assert(minimapOutside(model,{x:10000,y:10000,w:20,h:20}));assert(!minimapOutside(model,{x:-600,y:-200,w:1000,h:1000}))
console.log('canvas minimap contract OK')
