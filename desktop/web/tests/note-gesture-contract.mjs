import assert from 'node:assert/strict'
import {currentNotePointer,noteClickScope,suppressNoteClick,noteWindowScope,sameNoteWindow} from '../src/canvasNoteGesture.js'

const nativeButton={},otherButton={},note={id:'a'},otherNote={id:'b'}
const motion={id:'a',p:17,el:nativeButton}
const event={isTrusted:true,pointerId:17,currentTarget:nativeButton,type:'pointercancel'}
assert.equal(currentNotePointer(motion,event),true)
for(const bad of [null,{...event,isTrusted:false},{...event,pointerId:18},{...event,currentTarget:otherButton},{...event,currentTarget:null}]){
 assert.equal(currentNotePointer(motion,bad),false)
}
assert.equal(currentNotePointer(null,event),false)
assert.equal(currentNotePointer(motion,{...event,type:'lostpointercapture'}),true)
assert.equal(currentNotePointer(motion,{...event,type:'pointerup',button:0}),true)

const scope=noteClickScope(motion)
assert(Object.isFrozen(scope));assert.deepEqual(scope,{id:'a',pointer:17,element:nativeButton})
const click={...event,type:'click',detail:1}
assert(suppressNoteClick(scope,note,click),'only matching physical trailing click')
assert(!suppressNoteClick(scope,note,{...click,detail:0}),'native keyboard must not be suppressed')
assert(!suppressNoteClick(scope,note,{...click,pointerId:18}))
assert(!suppressNoteClick(scope,note,{...click,currentTarget:otherButton}))
assert(!suppressNoteClick(scope,otherNote,click))
assert(!suppressNoteClick(scope,note,{...click,isTrusted:false}))
assert(!suppressNoteClick(null,note,click),'fresh press cleared cancelled click scope')
const {pointerId,...legacyMouseClick}=click
assert(suppressNoteClick(scope,note,legacyMouseClick),'trusted legacy MouseEvent carries exact element and id')
assert(!suppressNoteClick(scope,note,{...legacyMouseClick,detail:0}),'legacy keyboard remains accessible')
assert.equal(noteClickScope(null),null)

const view={innerWidth:1600,innerHeight:1000,devicePixelRatio:1}
const win=noteWindowScope(view)
assert(Object.isFrozen(win));assert(sameNoteWindow(win,view))
assert(!sameNoteWindow(win,{...view,innerWidth:1599}))
assert(!sameNoteWindow(win,{...view,innerHeight:999}))
assert(!sameNoteWindow(win,{...view,devicePixelRatio:2}))
assert(!sameNoteWindow(null,view))
assert.equal(noteWindowScope({...view,innerWidth:0}),null)
assert.equal(noteWindowScope({...view,innerHeight:NaN}),null)
assert.equal(noteWindowScope({...view,devicePixelRatio:0}),null)
console.log('PASS: exact trusted note pointer/capture/click scope, keyboard and fresh press, window resize/DPR terminal fallback.')
