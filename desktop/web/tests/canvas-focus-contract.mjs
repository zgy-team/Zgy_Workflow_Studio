import assert from 'node:assert/strict'
import {focusCameraAnchor,focusCameraPan,sameFocusCameraScope} from '../src/canvasFocus.js'
for(const zoom of [.25,1,2.5])for(const pan of [{x:-1333.25,y:820},{x:840,y:-315},{x:0,y:0}]){
 for(const original of [{width:1215,height:783},{width:157,height:210},{width:800,height:320}]){
  for(const expanded of [{width:1760,height:836},{width:320,height:190},{width:1550,height:700}]){
   const anchor=focusCameraAnchor(original,pan,zoom)
   assert(anchor&&Object.isFrozen(anchor))
   const next=focusCameraPan(anchor,expanded)
   assert(Math.abs((expanded.width/2-next.x)/zoom-anchor.x)<1e-9)
   assert(Math.abs((expanded.height/2-next.y)/zoom-anchor.y)<1e-9)
   const back=focusCameraPan(focusCameraAnchor(expanded,next,zoom),original)
   assert(Math.abs(back.x-pan.x)<1e-9&&Math.abs(back.y-pan.y)<1e-9)
  }
 }
}
assert.equal(focusCameraAnchor({width:0,height:90},{x:0,y:0},1),null)
assert.equal(focusCameraAnchor({width:20,height:90},{x:Infinity,y:0},1),null)
assert.equal(focusCameraAnchor({width:20,height:90},{x:0,y:0},0),null)
assert.equal(focusCameraPan({x:0,y:0,zoom:1},{width:8,height:NaN}),null)
const scope={graph:{},active:'a',host:'maya',detail:null,revision:'r',page:'graph',root:{},viewport:{},epoch:3,zoom:1,pan:{x:2,y:4},mode:true}
assert(sameFocusCameraScope(scope,{...scope}))
for(const key of Object.keys(scope))assert(!sameFocusCameraScope(scope,{...scope,[key]:Symbol(key)}),key)
assert(!sameFocusCameraScope({...scope,page:'run'},{...scope,page:'run'}))
console.log('canvas focus contract PASS (81 round trips; invalid sizes, pan and scope identities)')
