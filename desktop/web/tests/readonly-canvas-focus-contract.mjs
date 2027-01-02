import assert from 'node:assert/strict'
import {isReadonlyFocusKey,isReadonlyFocusClick} from '../src/readonlyCanvasFocus.js'

// Pure DOM identity/event doubles. The native nested-layer regression is separate.
const viewport={isConnected:true},root={isConnected:true,parentElement:viewport}
const anchor={parentElement:root,dataset:{nodeId:'child'},matches:s=>s==='.node-anchor[data-node-id]'}
const article={isConnected:true,parentElement:anchor,dataset:{nodeId:'child'},closest:s=>s==='article[data-node-id]'?article:null}
const body={closest:s=>s==='article[data-node-id]'?article:null}
const control={closest:s=>s==='article[data-node-id]'?article:s.includes('button')?control:null}
const scope={root,viewport,nodes:[{id:'child'}],selected:'child'}
const key=(target=viewport,changes={})=>({type:'keydown',key:'f',target,isTrusted:true,...changes})
const click=(target=body,changes={})=>({type:'click',target,isTrusted:true,button:0,detail:1,...changes})
assert.equal(isReadonlyFocusKey(key(),scope,viewport),true)
assert.equal(isReadonlyFocusKey(key(article),scope,article),true)
assert.equal(isReadonlyFocusKey(key(article),{...scope,selected:'different'},article),false)
assert.equal(isReadonlyFocusKey(key(),scope,article),false)
assert.equal(isReadonlyFocusKey(key(body),scope,body),false)
assert.equal(isReadonlyFocusKey(key(control),scope,control),false)
assert.equal(isReadonlyFocusClick(click(),scope),true)
assert.equal(isReadonlyFocusClick(click(article),scope),true)
assert.equal(isReadonlyFocusClick(click(control),scope),false)
for(const extra of [{isTrusted:false},{defaultPrevented:true},{isComposing:true},{keyCode:229},{ctrlKey:true},{metaKey:true},{altKey:true},{shiftKey:true}]){
  assert.equal(isReadonlyFocusKey(key(viewport,extra),scope,viewport),false)
  assert.equal(isReadonlyFocusClick(click(body,extra),scope),false)
}
for(const k of ['Delete','ArrowRight','Escape','c','z','d'])assert.equal(isReadonlyFocusKey(key(viewport,{key:k}),scope,viewport),false)
assert.equal(isReadonlyFocusClick(click(body,{detail:0}),scope),false)
assert.equal(isReadonlyFocusClick(click(body,{button:1}),scope),false)
assert.equal(isReadonlyFocusClick(click(body),{...scope,nodes:[{id:'other'}]}),false)
assert.equal(isReadonlyFocusClick(click(body),{...scope,root:{...root}}),false)
assert.equal(isReadonlyFocusKey(key(),{...scope,viewport:{...viewport}},viewport),false)
article.isConnected=false
assert.equal(isReadonlyFocusClick(click(),scope),false)
assert.equal(isReadonlyFocusKey(key(article),scope,article),false)
console.log('PASS: read-only focus native plain key/current node identity and control/IME/modified/foreign/retired rejection')
