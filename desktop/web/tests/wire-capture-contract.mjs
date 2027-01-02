import assert from 'node:assert/strict'
import {claimWireCapture,ownsWireCapture,releaseWireCapture} from '../src/wireCapture.js'

// Model doubles only; separate native capture regression proves browser behavior.
function fixture(){
  const held=new Set(),calls=[]
  const button={isConnected:true,
    setPointerCapture(pointer){calls.push(['capture',pointer]);held.add(pointer)},
    hasPointerCapture(pointer){calls.push(['has',pointer]);return held.has(pointer)},
    releasePointerCapture(pointer){calls.push(['release',pointer]);held.delete(pointer)}}
  const other={isConnected:true,hasPointerCapture:()=>true}
  const viewport={contains:node=>node===button}
  return {button,other,viewport,held,calls}
}
{
  const {button,other,viewport,held,calls}=fixture()
  assert.equal(claimWireCapture(button,1,viewport),true)
  assert.equal(ownsWireCapture(button,1,viewport),true)
  assert.equal(ownsWireCapture(button,2,viewport),false)
  assert.equal(ownsWireCapture(other,1,viewport),false)
  assert.equal(ownsWireCapture(button,1,{contains:()=>false}),false)
  held.delete(1) // pending capture revoked before browser establishes it
  assert.equal(ownsWireCapture(button,1,viewport),false)
  releaseWireCapture(button,1)
  assert.equal(calls.filter(([kind])=>kind==='release').length,0)
}
{
  const {button,viewport,calls}=fixture()
  button.isConnected=false
  assert.equal(claimWireCapture(button,1,viewport),false)
  assert.equal(ownsWireCapture(button,1,viewport),false)
  assert.deepEqual(calls,[])
}
{
  const {button,viewport,calls}=fixture()
  assert.equal(claimWireCapture(button,1,{contains:()=>false}),false)
  assert.deepEqual(calls,[])
  button.setPointerCapture=()=>{throw Error('capture denied')}
  assert.equal(claimWireCapture(button,1,viewport),false)
  assert.equal(ownsWireCapture(button,1,viewport),false)
}
{
  const {button,viewport}=fixture()
  button.setPointerCapture=()=>{} // did not become actual owner
  assert.equal(claimWireCapture(button,1,viewport),false)
  button.hasPointerCapture=()=>{throw Error('capture query denied')}
  assert.equal(claimWireCapture(button,1,viewport),false)
  assert.equal(ownsWireCapture(button,1,viewport),false)
  assert.doesNotThrow(()=>releaseWireCapture(button,1))
}
{
  const {button,viewport,held}=fixture()
  assert.equal(claimWireCapture(button,1,viewport),true)
  held.add(2)
  releaseWireCapture(button,1);releaseWireCapture(button,1)
  assert.deepEqual([...held],[2])
  button.releasePointerCapture=()=>{throw Error('already retired')}
  assert.doesNotThrow(()=>releaseWireCapture(button,2))
}
console.log('PASS: exact wire source capture claim, release, lost/foreign/retired owner, and defensive cleanup')
