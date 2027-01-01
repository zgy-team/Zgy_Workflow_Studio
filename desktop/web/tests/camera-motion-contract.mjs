import assert from 'node:assert/strict'
import {createPanCoalescer,normalPanEndpoint,trustedPrimaryMouse} from '../src/cameraMotion.js'
const callbacks=new Map(),cancelled=[],published=[]
let serial=0
const camera=createPanCoalescer(p=>published.push(p),{
 requestFrame:fn=>{callbacks.set(++serial,fn);return serial},
 cancelFrame:id=>{cancelled.push(callbacks.get(id));callbacks.delete(id)}
})
const draw=()=>{const current=[...callbacks.values()];callbacks.clear();current.forEach(fn=>fn())}
for(let i=0;i<64;i++)camera.push({x:i,y:i*2})
assert.equal(callbacks.size,1);assert.deepEqual(published,[]);draw()
assert.deepEqual(published,[{x:63,y:126}])
camera.push({x:7,y:8});camera.push({x:9,y:10});camera.flush()
assert.deepEqual(published.at(-1),{x:9,y:10});assert.equal(callbacks.size,0)
// A stale scheduled callback must not publish a newer gesture's position.
camera.push({x:100,y:101});cancelled.at(-1)();assert.equal(published.length,2)
draw();assert.deepEqual(published.at(-1),{x:100,y:101})
camera.push({x:200,y:201});camera.cancel();cancelled.at(-1)();draw()
assert.equal(published.length,3);assert.equal(callbacks.size,0)
console.log('PASS: 64 camera moves per frame -> one latest position, sync flush, canceled stale frame cannot overwrite next view')

const start={terminalMouse:true,pointer:1,button:0,downX:10,downY:20,x:10,y:20,lastX:10,lastY:20,seenMove:false}
const up=(x,y,extra={})=>({type:'pointerup',isTrusted:true,isPrimary:true,pointerType:'mouse',pointerId:1,button:0,clientX:x,clientY:y,...extra})
// A tap has no move, no extra camera frame, and preserves the old click path.
assert.equal(normalPanEndpoint(start,up(14,20)),null)
assert.equal(normalPanEndpoint(start,up(10,20)),null)
// Inclusive Euclidean threshold, even if no move was delivered before up.
assert.deepEqual(normalPanEndpoint(start,up(13,24)),{moved:true,update:true})
assert.deepEqual(normalPanEndpoint(start,up(7,16)),{moved:true,update:true})
// A genuine sub-threshold move already affected the camera, so its actual
// release is authoritative even when the entire motion stays below 5px.
const moved={...start,seenMove:true,lastX:11,lastY:21}
assert.deepEqual(normalPanEndpoint(moved,up(12,21)),{moved:false,update:true})
assert.deepEqual(normalPanEndpoint(moved,up(11,21)),{moved:false,update:false})
assert.deepEqual(normalPanEndpoint(moved,up(10,20)),{moved:false,update:true})
// Wheel rebasing changes the movement anchor, not the original press used
// to classify empty-canvas clicks. Middle releases also require their button.
const rebased={...moved,x:13,y:23,lastX:13,lastY:23}
assert.deepEqual(normalPanEndpoint(rebased,up(13,24)),{moved:true,update:true})
assert.deepEqual(normalPanEndpoint({...start,button:1},up(30,40,{button:1})),{moved:true,update:true})
for(const extra of [{isTrusted:false},{pointerId:2},{isPrimary:false},{pointerType:'pen'},{pointerType:'touch'},{type:'pointercancel'},{type:'lostpointercapture'},{type:'pointermove'},{button:1}]){
  assert.equal(normalPanEndpoint(moved,up(40,60,extra)),null,JSON.stringify(extra))
}
assert.equal(normalPanEndpoint({...moved,terminalMouse:false},up(40,60)),null)
assert.equal(normalPanEndpoint(null,up(40,60)),null)
assert.equal(trustedPrimaryMouse(up(0,0)),true)
assert.equal(trustedPrimaryMouse(up(0,0,{isTrusted:false})),false)
// The final release can carry a coordinate not seen in the prior frame;
// pushing its absolute point and flushing retires the pending old callback.
const count=published.length
camera.push({x:101,y:111})
const terminal=up(13,24),point=normalPanEndpoint(start,terminal)
assert.deepEqual(point,{moved:true,update:true})
camera.push({x:103,y:114});camera.flush()
assert.equal(published.length,count+1)
assert.deepEqual(published.at(-1),{x:103,y:114})
cancelled.at(-1)();draw()
assert.equal(published.length,count+1)
console.log('PASS: matching trusted ordinary mouse terminal release, original threshold, no-op tap, subthreshold move, rebase, retirement and stale frame')
