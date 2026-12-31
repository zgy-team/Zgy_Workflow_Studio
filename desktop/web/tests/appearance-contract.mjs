import assert from 'node:assert/strict'
import {createAuthoringAdmission} from '../src/authoringAdmission.js'
import {defaultAppearance,appearanceStorageKey,readPreviewAppearance,writePreviewAppearance,isAppearanceReceipt} from '../src/appearancePreferences.js'
let raw=null,writes=0
const storage={getItem:k=>{assert.equal(k,appearanceStorageKey);return raw},setItem:(k,v)=>{assert.equal(k,appearanceStorageKey);writes++;raw=v}}
assert.deepEqual(readPreviewAppearance(storage),defaultAppearance);assert.equal(writes,0)
assert.deepEqual(writePreviewAppearance(storage,{quality:'minimal'}),{api:1,appearance:{theme:'liquid-dark',quality:'minimal'}})
assert.deepEqual(writePreviewAppearance(storage,{theme:'heritage'}),{api:1,appearance:{theme:'heritage',quality:'minimal'}})
raw='bad';assert.throws(()=>writePreviewAppearance(storage,{quality:'full'}));assert.equal(raw,'bad');assert.equal(writes,2)
raw=' '.repeat(4097);assert.throws(()=>readPreviewAppearance(storage),/大小限制/);assert.equal(raw.length,4097);assert.equal(writes,2)
assert(!isAppearanceReceipt({api:1,appearance:{theme:'liquid-dark',quality:'full',other:true}}))
let calls=[],value={api:1,appearance:{...defaultAppearance}},release
const admission=createAuthoringAdmission(async(action,workspace,extra)=>{
 calls.push([action,workspace,extra]);if(action==='appearance-get')return value
 await new Promise(r=>{release=r});return value
})
await admission.ordinary('appearance-get');assert.equal(admission.snapshot().ordinaryWrites,0)
for(const args of [['appearance-get','maya-fbx'],['appearance-get',undefined,{foo:1}],['appearance-set',undefined,{theme:'heritage',quality:'full'}],['appearance-set',undefined,{quality:'auto'}]])await assert.rejects(admission.ordinary(...args))
assert.equal(calls.length,1)
let pending=admission.ordinary('appearance-set',undefined,{quality:'minimal'});assert.equal(admission.snapshot().ordinaryWrites,1)
value={api:1,appearance:{theme:'heritage',quality:'minimal'}};release();await pending;assert(!admission.snapshot().ordinaryUnknown)
pending=admission.ordinary('appearance-set',undefined,{quality:'full'});release();await assert.rejects(pending,/未确认/)
assert(admission.snapshot().ordinaryUnknown)
await admission.ordinary('appearance-get');assert(admission.snapshot().ordinaryUnknown)
admission.freeze(true);await assert.rejects(admission.ordinary('appearance-get'),/关闭检查/);await assert.rejects(admission.ordinary('appearance-set',undefined,{quality:'full'}),/关闭检查/)
assert.equal(admission.snapshot().ordinaryWrites,0)
console.log('appearance exact per-field receipt, preview persistence/no overwrite, close-freeze/uncertainty contract pass')
