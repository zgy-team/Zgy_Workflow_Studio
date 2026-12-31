import assert from 'node:assert/strict'
import {effect,isReactive,stop} from 'vue'
import {createLibraryDragPresentation} from '../src/libraryDragPresentation.js'
import {createLibraryDrag} from '../src/libraryDrag.js'

// Vue dependencies, as used by the App shell and the local preview renderer.
// This is not a substitute for the Chromium DOM/CAS regression suite.
const view=createLibraryDragPresentation(),box=view.previewState
let parentReads=0,ghostReads=0,shown=null
const parent=effect(()=>{
 // Reading the stable box is equivalent to creating the child prop. The
 // shell observes only its edit-control active state and edge highlight.
 assert.equal(view.previewState,box)
 void view.highlightKey.value;void view.active.value;parentReads++
})
const ghost=effect(()=>{shown=view.previewState.preview.value;ghostReads++})
assert.equal(isReactive(box),false)

class Target{
 constructor(){this.events=new Map();this.capture=new Set();this.isConnected=true}
 addEventListener(type,fn){if(!this.events.has(type))this.events.set(type,new Set());this.events.get(type).add(fn)}
 removeEventListener(type,fn){this.events.get(type)?.delete(fn)}
 emit(type,event={}){for(const fn of [...(this.events.get(type)||[])])fn(event)}
 setPointerCapture(id){this.capture.add(id)}
 hasPointerCapture(id){return this.capture.has(id)}
 releasePointerCapture(id){this.capture.delete(id);this.emit('lostpointercapture',{pointerId:id})}
}
const root=new Target();root.document=new Target();root.document.visibilityState='visible'
const row=new Target(),identity={source:'builtin',ref:'fixture',wireCapable:true}
const frames=new Map(),commits=[];let serial=0,highlight='',allowed=true
const drag=createLibraryDrag({elementWindow:root,
 allowed:(id,el)=>allowed&&id===identity&&el.isConnected,
 locate:point=>({mode:highlight?'wire':'blank',phase:highlight?'ready':'idle',valid:true,highlight,position:point,style:{transform:'translate3d('+point.x+'px,'+point.y+'px,0)'}}),
 commit:(id,point,placement)=>{assert.equal(view.active.value,false);assert.equal(shown,null);commits.push({id,point,placement})},
 start:()=>view.setActive(true),retire:()=>view.setActive(false),publish:view.publish,
 requestFrame:fn=>{frames.set(++serial,fn);return serial},cancelFrame:id=>frames.delete(id)})
const event=(x=0,y=0,overrides={})=>({isTrusted:true,pointerType:'mouse',button:0,isPrimary:true,pointerId:7,buttons:1,
 clientX:x,clientY:y,currentTarget:row,target:{closest:()=>null},preventDefault(){},stopPropagation(){},...overrides})
function move(x,y){root.emit('pointermove',event(x,y));for(const [id,fn] of [...frames]){frames.delete(id);fn()}}
function begin(){assert.equal(drag.begin(event(),identity,'Fixture'),true);assert.equal(view.active.value,true)}

begin()
assert.equal(parentReads,2)
const parentSteady=parentReads,ghostBefore=ghostReads
for(let i=0;i<30;i++)move(20+i,70+i)
assert.equal(parentReads,parentSteady,'steady ghost frames must not subscribe the shell')
assert.equal(ghostReads,ghostBefore+30)
assert.equal(shown.label,'Fixture')
assert.equal(shown.style.transform,'translate3d(49px,99px,0)')
assert.equal(isReactive(shown),false,'preview payload must remain shallow')
highlight='exact-edge-key'
move(60,100)
assert.equal(parentReads,parentSteady+1)
for(let i=0;i<20;i++)move(65+i,105+i)
assert.equal(parentReads,parentSteady+1,'same highlighted edge cannot render the shell on every frame')
root.emit('pointerup',event(88,130,{buttons:0}))
assert.equal(commits.length,1)
assert.deepEqual(commits[0].point,{x:88,y:130})
assert.equal(drag.active(),false)
assert.equal(view.highlightKey.value,'')
assert.equal(shown,null)
assert.equal(parentReads,parentSteady+3,'retire clears active and edge independently')

for(const cancel of [()=>root.emit('keydown',{key:'Escape',preventDefault(){},stopPropagation(){}}),()=>root.emit('blur'),
 ()=>row.emit('lostpointercapture',{pointerId:7}),()=>root.emit('pointercancel',event()),()=>{root.document.visibilityState='hidden';root.document.emit('visibilitychange');root.document.visibilityState='visible'},
 ()=>{allowed=false;move(90,140);allowed=true},()=>drag.cancel()]){
 begin();move(70,90);cancel()
 assert.equal(drag.active(),false);assert.equal(view.active.value,false);assert.equal(view.highlightKey.value,'');assert.equal(shown,null)
 assert.equal(commits.length,1);assert.equal(frames.size,0)
}
stop(parent);stop(ghost)
console.log('PASS: local shallow ghost dependency, shell highlight/active edges only, cancel and exact release lifecycle')
