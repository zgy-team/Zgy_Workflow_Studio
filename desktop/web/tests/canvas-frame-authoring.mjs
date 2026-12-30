// Deterministic high-frequency gesture test; actual Vue state and canvas selection.
// Fake frames let us test multiple pointer inputs per frame without timing assumptions.
import assert from 'node:assert/strict'
import {ref} from 'vue'
import {useCanvasSelection} from '../src/useCanvasSelection.js'
import {snapshot,position} from '../src/canvasMotion.js'
import {applyPosition} from '../src/gestureQueue.js'

const callbacks=new Map()
let serial=0
globalThis.requestAnimationFrame=fn=>{callbacks.set(++serial,fn);return serial}
globalThis.cancelAnimationFrame=id=>callbacks.delete(id)
function draw(){
  const frame=[...callbacks.values()]
  callbacks.clear()
  frame.forEach(fn=>fn())
}
const link={source:'A',output:'out',target:'B',input:'in'}
const graph=ref({nodes:[{id:'A',x:0,y:0},{id:'B',x:80,y:12},{id:'C',x:180,y:40}],edges:[link]})
const edges=ref([{id:'edge-0',link,x1:20,y1:10,x2:80,y2:24}])
const commits=[]
let measurements=0
const selected=ref('')
// The FIFO's projector owns the committed optimistic position. Selection
// rolls its preview back synchronously before handing off the operation;
// assert that contract so a double-applied drag cannot pass this test.
function commit(ops){
  commits.push(ops)
  assert.deepEqual(ops,[{kind:'translate',ids:['A'],dx:36,dy:20}])
  assert.deepEqual(graph.value.nodes.find(n=>n.id==='A'),{id:'A',x:0,y:0})
  assert.equal(edges.value[0].x1,20);assert.equal(edges.value[0].y1,10)
  const op=ops[0],capture=snapshot(graph.value.nodes,edges.value,op.ids)
  applyPosition(graph.value,{groups:[],notes:[]},op)
  position(capture,op.dx,op.dy)
  return true
}
const sel=useCanvasSelection({graph,selected,viewport:ref(null),workspace:ref(null),zoom:ref(2),edges,
  editable:()=>true,preview:()=>false,commit:commit,measure:()=>++measurements,notice:ref('')})
const input=(x,y=0,type='pointermove',pointerId=2)=>({clientX:x,clientY:y,isPrimary:true,button:0,pointerId,type})
const xy=id=>{const n=graph.value.nodes.find(n=>n.id===id);return [n.x,n.y]}
const endpoints=()=>{const e=edges.value[0];return [e.x1,e.y1,e.x2,e.y2]}

sel.press('A',input(0,0,'pointerdown'),true)
sel.start('A',input(3,2))
for(let x=1;x<=64;x++)sel.move('A',null,input(x,x/2))
assert.equal(callbacks.size,1)
assert.deepEqual(xy('A'),[0,0],'no synchronous redraw during a burst')
draw()
assert.deepEqual(xy('A'),[32,16])
assert.deepEqual(endpoints(),[52,26,80,24])
assert.deepEqual(xy('B'),[80,12])
sel.move('A',null,input(70,34))
sel.finish('A',input(72,40,'pointerup'))
assert.equal(callbacks.size,0)
assert.deepEqual(xy('A'),[36,20])
assert.deepEqual(endpoints(),[56,30,80,24])
assert.deepEqual(commits,[[{kind:'translate',ids:['A'],dx:36,dy:20}]])
draw()
assert.deepEqual(xy('A'),[36,20])

sel.set(['A','B'],'A')
sel.press('A',input(0,0,'pointerdown'),true)
sel.start('A',input(3,2))
sel.move('A',null,input(10,20))
draw()
assert.deepEqual(xy('A'),[41,30])
assert.deepEqual(xy('B'),[85,22])
assert.deepEqual(xy('C'),[180,40])
assert.deepEqual(endpoints(),[61,40,85,34])
sel.move('A',null,input(22,30))
sel.captureLost(input(22,30,'lostpointercapture',3))
assert.equal(callbacks.size,1,'unrelated pointer must not cancel')
sel.captureLost(input(22,30,'lostpointercapture'))
assert.equal(callbacks.size,0)
draw()
assert.deepEqual(xy('A'),[36,20])
assert.deepEqual(xy('B'),[80,12])
assert.deepEqual(endpoints(),[56,30,80,24])
assert.equal(commits.length,1)
assert.equal(measurements,1)

sel.only('A')
sel.press('A',input(0,0,'pointerdown'),true)
sel.start('A',input(3,2))
sel.move('A',null,input(14,12))
sel.finish('A',input(14,12,'pointercancel'))
draw()
assert.equal(callbacks.size,0)
assert.deepEqual(xy('A'),[36,20])
assert.deepEqual(endpoints(),[56,30,80,24])
assert.equal(commits.length,1)

sel.press('A',input(0,0,'pointerdown'),true)
sel.start('A',input(3,2))
sel.move('A',null,input(16,10))
sel.cancel()
draw()
assert.equal(callbacks.size,0)
assert.deepEqual(xy('A'),[36,20])
assert.equal(commits.length,1)
assert.equal(measurements,3)
assert.equal(sel.active(),false)
sel.set(['B'],'B')
for (const kind of ['escape','pointercancel','lostpointercapture']) {
  sel.press('A',input(0,0,'pointerdown'),true)
  assert.equal(sel.active(),true)
  if(kind==='escape')sel.cancel()
  else sel.releasePending('A',input(0,0,kind))
  assert.equal(sel.active(),false)
  sel.start('A',input(4,3))
  sel.move('A',null,input(25,15))
  sel.finish('A',input(25,15,'pointerup'))
  sel.select('A',input(25,15,'click'))
  assert.deepEqual(sel.ids.value,['B'])
  assert.deepEqual(xy('A'),[36,20])
  assert.equal(commits.length,1)
  assert.equal(callbacks.size,0)
}
// A later genuine short click remains a valid gesture.
sel.press('A',input(0,0,'pointerdown'),true)
sel.releasePending('A',input(0,0,'pointerup'))
sel.select('A',input(0,0,'click'))
assert.deepEqual(sel.ids.value,['A'])
assert.equal(commits.length,1)
console.log('PASS: 64 inputs per frame, scaled live endpoints, final release, group movement, canceled/lost capture and one commit')

// A pending capture may disappear before the browser emits got/lost.
let ownsCapture=true
const capture={hasPointerCapture:()=>ownsCapture}
const down={...input(0,0,'pointerdown'),target:{closest:()=>capture}}
sel.set(['B'],'B')
const count=commits.length
sel.press('A',down,true)
ownsCapture=false
sel.checkCapture(input(4,3,'pointermove',3))
assert.equal(sel.active(),true)
sel.checkCapture(input(4,3))
sel.start('A',input(4,3));sel.finish('A',input(25,15,'pointerup'))
sel.select('A',input(25,15,'click'))
assert.deepEqual(sel.ids.value,['B'])
assert.equal(commits.length,count)
ownsCapture=true
sel.press('A',down,true)
sel.checkCapture(input(0,0,'pointerup'));sel.releasePending('A',input(0,0,'pointerup'))
sel.select('A',input(0,0,'click'))
assert.deepEqual(sel.ids.value,['A'])

// Kit 1.19.1 also emits drag-end on loss of capture. No later input may be
// required to roll back the active preview, restore selection and avoid a write.
sel.set(['B'],'B');sel.press('A',input(0,0,'pointerdown'),true)
sel.start('A',input(4,3));sel.move('A',null,input(14,12));draw()
assert.deepEqual(xy('A'),[43,26]);sel.move('A',null,input(25,15))
sel.finish('A',input(25,15,'lostpointercapture',3));assert.equal(sel.active(),true)
sel.finish('A',input(25,15,'lostpointercapture'));assert.equal(sel.active(),false)
assert.equal(callbacks.size,0);assert.deepEqual(sel.ids.value,['B']);assert.equal(selected.value,'B')
assert.deepEqual(xy('A'),[36,20]);assert.deepEqual(endpoints(),[56,30,80,24])
assert.equal(commits.length,1);draw();assert.deepEqual(xy('A'),[36,20])
