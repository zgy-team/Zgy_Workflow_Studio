import {sameJson} from './edgeSelection.js'
import {fixedParameterBatch} from './fixedParameterBatch.js'
export const OUTPUT_REF='builtin.context.output@1.0.0'
const outputPin='d43a10a8e6d035bfb27d6e83cb4d939c84d87bde2177e67a9384c145692b1607'
// Same single-line string contract as ModuleInstance; this is a draft, not
// path resolution, normalisation, an existence check or execution approval.
export const isOutputDirectoryText=v=>typeof v==='string'&&!/[\0\r\n]/.test(v)
export const {selection:outputBatchSelection,isOperations:isOutputBatchOperations,createReceiptVerifier:createOutputBatchReceiptVerifier}=fixedParameterBatch({
 key:'directory',refFor:()=>OUTPUT_REF,pin:outputPin,stored:isOutputDirectoryText,valid:isOutputDirectoryText,
 schema:p=>Array.isArray(p)&&p.length===2&&p[0].kind==='directory'&&p[0].key==='directory'&&p[1].kind==='string'&&p[1].key==='name'
})
export function outputBatchDraft(selection){
 return {text:selection.mixed?'':selection.values[0],clear:false}
}
export function parseOutputBatchDraft(draft){
 if(!draft||!isOutputDirectoryText(draft.text)||typeof draft.clear!=='boolean')return {valid:false,error:'目录必须是单行文本'}
 if(!draft.text&&!draft.clear)return {valid:false,error:'请输入目录；需要清除时，请选择「清空目录」。'}
 return draft.clear&&draft.text!==''?{valid:false,error:'清空提案不能包含目录'}:{valid:true,value:draft.text}
}
// An explicit read may legitimately contain removed/retyped nodes. Validate
// every surviving fixed output against its official definition without
// requiring it to still equal the last submitted intent.
export function validOutputBatchReadback(state,host,builtins){
 const nodes=state.graph.nodes.filter(n=>n.ref===OUTPUT_REF)
 if(!nodes.length)return true
 const pins=builtins.filter(m=>m.ref===OUTPUT_REF),specs=state.modules.filter(m=>m.ref===OUTPUT_REF)
 if(pins.length!==1||pins[0].pinSha256!==outputPin||!pins[0].hosts.includes(host)||specs.length!==1||
   specs[0].composite||state.graph.composites.some(m=>(m.module_id+'@'+m.version)===OUTPUT_REF))return false
 const pin=pins[0],spec=specs[0]
 return ['inputs','outputs','parameters','label','category','description'].every(k=>sameJson(spec[k],pin[k]))&&nodes.every(n=>isOutputDirectoryText(n.params.directory)&&isOutputDirectoryText(n.params.name))
}
