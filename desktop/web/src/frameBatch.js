import {storedFrameRange,validFrameRange} from './frameRange.js'
import {fixedParameterBatch} from './fixedParameterBatch.js'
export const {selection:frameBatchSelection,isOperations:isFrameBatchOperations,createReceiptVerifier:createFrameBatchReceiptVerifier}=fixedParameterBatch({
 key:'frames',refFor:host=>`builtin.${host}.context.frames@1.0.0`,stored:storedFrameRange,valid:validFrameRange,
 schema:params=>Array.isArray(params)&&params.filter(p=>p.kind==='frames').length===1&&params.some(p=>p.kind==='frames'&&p.key==='frames')
})
