import assert from 'node:assert/strict'
import {createCanvasKeyboard} from '../src/canvasKeyboard.js'
let selected=['a','b'],allowed=true,canRemove=true
const calls=[]
const keyboard=createCanvasKeyboard({allowed:()=>allowed,ids:()=>selected,
 commit:op=>calls.push(op),focus:()=>calls.push('focus'),remove:()=>calls.push({kind:'remove-many',ids:[...selected]}),
 canRemove:()=>canRemove,changed:offset=>calls.push(offset)})
const key=(name='Delete',extra={})=>({key:name,isTrusted:true,preventDefault(){this.defaultPrevented=true},...extra})
keyboard.down(key())
assert.deepEqual(calls,[{kind:'remove-many',ids:['a','b']}])
for(const extra of [{repeat:true},{shiftKey:true},{ctrlKey:true},{metaKey:true},{altKey:true},{isComposing:true},{defaultPrevented:true},{isTrusted:false}]){
 keyboard.down(key('Delete',extra));assert.equal(calls.length,1)
}
allowed=false;keyboard.down(key());allowed=true
canRemove=false;keyboard.down(key());canRemove=true
selected=[];keyboard.down(key());selected=['a']
assert.equal(calls.length,1)
keyboard.down(key('ArrowRight'))
assert.deepEqual(calls.at(-1),{dx:1,dy:0})
keyboard.down(key())
assert.equal(calls.filter(c=>c?.kind==='remove-many').length,1,'held nudge cannot become a delete')
keyboard.down(key('Escape'))
assert.equal(calls.at(-1),null)
keyboard.up(key('ArrowRight'))
assert.equal(calls.filter(Array.isArray).length,0,'Esc cancelled nudge')
keyboard.down(key())
assert.deepEqual(calls.at(-1),{kind:'remove-many',ids:['a']})
keyboard.up(key())
assert.equal(calls.filter(c=>c?.kind==='remove-many').length,2,'keyup never deletes')
console.log('PASS: one trusted unmodified Delete, no repeat, no edit/nudge/blocked delete, Esc priority')
