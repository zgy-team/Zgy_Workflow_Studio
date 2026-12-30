import assert from 'node:assert/strict'
import {createPanCoalescer} from '../src/cameraMotion.js'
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
