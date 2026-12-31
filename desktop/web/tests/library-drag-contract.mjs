import assert from 'node:assert/strict'
import {createLibraryDrag} from '../src/libraryDrag.js'
import {dropNodePlacement} from '../src/nodePlacement.js'

const viewport={left:120,top:40,width:900,height:600},pan={x:110,y:-20},zoom=1.25
const base={viewport,pan,zoom,width:248,height:210,obstacles:[]}
const position=dropNodePlacement({...base,point:{x:355,y:270}})
assert.deepEqual(position.position,{x:100,y:200})
assert.ok(position.valid)
assert.equal(position.style.width,'310px')
assert.equal(position.style.transform,'translate3d(235px,230px,0)')
assert.equal(dropNodePlacement({...base,point:{x:119,y:270}}),null)
assert.equal(dropNodePlacement({...base,point:{x:1020,y:270}}),null)
assert.equal(dropNodePlacement({...base,point:{x:355,y:270},obstacles:[{x:347,y:409,w:100,h:100}]}).valid,false)
assert.equal(dropNodePlacement({...base,point:{x:355,y:270},obstacles:[{x:348,y:410,w:100,h:100}]}).valid,true)
assert.equal(dropNodePlacement({...base,point:{x:355,y:270},pan:{x:-200000,y:0}}).valid,false)
assert.equal(dropNodePlacement({...base,point:{x:355,y:270},zoom:0}),null)

class Target{
 constructor(){this.events=new Map();this.captured=new Set();this.isConnected=true}
 addEventListener(type,fn){if(!this.events.has(type))this.events.set(type,new Set());this.events.get(type).add(fn)}
 removeEventListener(type,fn){this.events.get(type)?.delete(fn)}
 emit(type,e={}){for(const fn of [...(this.events.get(type)||[])])fn(e)}
 setPointerCapture(id){this.captured.add(id)}
 hasPointerCapture(id){return this.captured.has(id)}
 releasePointerCapture(id){this.captured.delete(id);this.emit('lostpointercapture',{pointerId:id})}
}
const root=new Target();root.document=new Target();root.document.visibilityState='visible'
const row=new Target(),identity={source:'installed',ref:'fixture@1.0',sha256:'a'.repeat(64)}
let valid=true,allowed=true,next=0
const frames=new Map(),previews=[],commits=[]
const drag=createLibraryDrag({elementWindow:root,allowed:(id,el)=>allowed&&id===identity&&el.isConnected,
 locate:p=>p.x<100?null:{valid,position:{x:p.x,y:p.y}},commit:(id,point,p)=>commits.push({id,point,p}),
 publish:v=>previews.push(v),requestFrame:fn=>{frames.set(++next,fn);return next},cancelFrame:id=>frames.delete(id)})
const event=(x=0,y=0,overrides={})=>({isTrusted:true,pointerType:'mouse',button:0,isPrimary:true,pointerId:7,buttons:1,
 clientX:x,clientY:y,currentTarget:row,target:{closest:()=>null},preventDefault(){this.prevented=true},stopPropagation(){},stopImmediatePropagation(){},...overrides})
const frame=()=>{for(const [id,fn] of [...frames]){frames.delete(id);fn()}}
const begin=()=>assert.equal(drag.begin(event(),identity,'Fixture'),true)
const move=(x,y)=>{root.emit('pointermove',event(x,y));frame()}
const end=(x,y)=>root.emit('pointerup',event(x,y,{buttons:0}))

// Ordinary click, buttons, foreign/programmatic pointer and wrong button.
begin();move(2,2);assert.equal(previews.length,0);end(2,2);assert.equal(commits.length,0)
assert.equal(drag.begin(event(0,0,{isTrusted:false}),identity,'Fixture'),false)
assert.equal(drag.begin(event(0,0,{button:2}),identity,'Fixture'),false)
assert.equal(drag.begin(event(0,0,{target:{closest:()=>({})}}),identity,'Fixture'),false)

// Preview at most once per frame; release at the actual current position.
begin();root.emit('pointermove',event(120,130));root.emit('pointermove',event(140,150))
assert.equal(frames.size,1);assert.ok(row.hasPointerCapture(7));frame()
assert.deepEqual(previews.at(-1),{valid:true,position:{x:140,y:150},label:'Fixture'})
assert.equal(commits.length,0)
root.emit('pointerup',event(160,170,{buttons:0,isTrusted:false}));assert.equal(commits.length,0)
root.emit('pointermove',event(155,165,{isTrusted:false}));assert.equal(frames.size,0)
end(160,170)
assert.equal(commits.length,1)
assert.deepEqual(commits[0].point,{x:160,y:170})
assert.equal(row.hasPointerCapture(7),false)
assert.equal(drag.active(),false)
const click=event(0,0,{detail:1});assert.ok(drag.suppressClick(click)&&click.prevented)
assert.equal(drag.suppressClick(event(0,0,{detail:0})),false)
drag.resetSuppression();assert.equal(drag.suppressClick(event(0,0,{detail:1})),false)

// Each terminal path discards without adding: outside/occupied/Esc/blur,
// lost capture/pointercancel/visibility and context invalidation.
for(const stop of [
 ()=>end(20,20),
 ()=>{valid=false;end(120,140);valid=true},
 ()=>root.emit('keydown',{key:'Escape',preventDefault(){},stopPropagation(){}}),
 ()=>root.emit('blur'),
 ()=>row.emit('lostpointercapture',{pointerId:7}),
 ()=>root.emit('pointercancel',event()),
 ()=>{root.document.visibilityState='hidden';root.document.emit('visibilitychange');root.document.visibilityState='visible'},
 ()=>{allowed=false;end(140,140);allowed=true},
 ()=>{drag.cancel();end(140,140)}
]){
 begin();move(120,140);assert.equal(commits.length,1);stop()
 assert.equal(drag.active(),false)
 assert.equal(previews.at(-1),null)
 assert.equal(commits.length,1)
}
assert.equal(frames.size,0)
console.log('PASS: exact world drop, collision/boundary, local pointer lifecycle, terminal cancellation, no preview commits')
