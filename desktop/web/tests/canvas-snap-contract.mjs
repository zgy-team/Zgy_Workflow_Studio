import assert from 'node:assert/strict'
import {captureSnapAnchor,snappedTranslation} from '../src/canvasSnap.js'
const rows=[{n:{id:'a'},x:5,y:7},{n:{id:'b'},x:37,y:-14},{n:{id:'c'},x:-100,y:80}]
const a=captureSnapAnchor(rows,'a'),g=captureSnapAnchor(rows,'group',true)
assert.deepEqual(a,{x:5,y:7,minX:-100,minY:-14,maxX:37,maxY:80})
assert.deepEqual(g,{x:-100,y:-14,minX:-100,minY:-14,maxX:37,maxY:80})
assert.deepEqual(snappedTranslation(a,8,0,1),{dx:15,dy:0})
assert.deepEqual(snappedTranslation(a,-4,1.5,1),{dx:-5,dy:0})
assert.deepEqual(snappedTranslation(a,0,0,.25),{dx:0,dy:0})
assert.deepEqual(snappedTranslation(a,2.9,2.9,.25),{dx:0,dy:0})
assert.deepEqual(snappedTranslation(a,3,0,1),{dx:0,dy:0}) // off-grid cannot move opposite pointer direction
assert.deepEqual(snappedTranslation(a,25,20,1),{dx:35,dy:13}) // ties toward positive infinity
assert.deepEqual(snappedTranslation(a,-15,0,1),{dx:-5,dy:0})
assert.deepEqual(snappedTranslation(a,5,0,2.5),{dx:0,dy:0})
assert.deepEqual(snappedTranslation(g,20,32,1),{dx:20,dy:34})
const edge=captureSnapAnchor([{n:{id:'x'},x:99999,y:0},{n:{id:'y'},x:100000,y:0}],'x')
assert.equal(snappedTranslation(edge,8,0,1),null) // entire multi-selection would exceed bounds by 1
assert.deepEqual(snappedTranslation(edge,-24,0,1),{dx:-19,dy:0})
const edgeNegative=captureSnapAnchor([{n:{id:'x'},x:-99999,y:0},{n:{id:'y'},x:-100000,y:0}],'x')
assert.equal(snappedTranslation(edgeNegative,-8,0,1),null)
assert.equal(snappedTranslation(a,Infinity,0,1),null)
assert.equal(snappedTranslation(a,0,0,0),null)
assert.equal(captureSnapAnchor(rows,'missing'),null)
assert.equal(captureSnapAnchor([{n:{id:'x'},x:100001,y:0}],'x'),null)
console.log('PASS coordinate snap anchor, direction/deadzone/negative ties, common delta and whole-selection limits.')
