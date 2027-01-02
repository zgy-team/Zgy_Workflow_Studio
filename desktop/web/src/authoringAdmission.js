import {isMoveTargetOperations} from './moveTarget.js'
import {isSpliceOperations} from './insertReceipt.js'
import {frameParameterOperation} from './frameRange.js'
import {ordinaryReceiptContext} from './ordinaryField.js'
import {isFrameBatchOperations} from './frameBatch.js'
import {isOutputBatchOperations} from './outputBatch.js'
import {isMoveBatchOperations} from './topologyReceipt.js'
import {isAppearanceChange,isAppearanceReceipt} from './appearancePreferences.js'
import {createTemplateDraftController} from './templateDraft.js'
import {createTemplateWorkController} from './templateWork.js'
import {createTemplatePromotionController} from './templatePromotion.js'
import {createTemplateReplacementController} from './templateReplace.js'
import {validClipboardCopy,validClipboardPaste,validClipboardCopyReceipt,validClipboardPasteReceipt} from './nodeClipboard.js'
// Trusted in-page admission accounting. No native IPC, endpoint, browser
// event or close action is exposed by this module. An ordinary failed write
// has no exact idempotent receipt: retain uncertainty, never infer success
// from a later unrelated load.
const READS=new Set(['load','inspect','palette','catalog','preflight','insert-choices','choices',
 'insert-preview','favorites-list','appearance-get','clipboard-copy','journal-list','journal-load','gesture-receipt'])
const WRITES=new Set(['edit','layout','expand','compose','undo','redo','save-embedded','favorite-set','appearance-set','clipboard-paste'])
const GESTURE_DRAIN=new Set(['load','gesture-commit','gesture-receipt','journal-append','journal-append-batch',
 'journal-dispatch','journal-commit','journal-commit-with-marker','journal-proof-state','journal-load','journal-confirm','journal-close'])
const RESOURCE=new Set(['status','check','prepare','select','check-local','select-local'])
const revision=x=>typeof x==='string'&&/^(?:stored|new):[a-f0-9]{64}$/.test(x)
function fields(extra){
 if(!extra||typeof extra!=='object'||Array.isArray(extra)||
    ['api','action','workspace'].some(key=>Object.hasOwn(extra,key)))
   throw Error('工作流请求字段无效')
}
function validPin(pin){
 if(!Array.isArray(pin)||pin.length!==4)return false
 const [host,source,ref,sha]=pin
 return ['maya','blender'].includes(host)&&typeof ref==='string'&&/^[^@\s]{1,160}@[^@\s]{1,48}$/.test(ref)&&
  (source==='builtin'?sha==='':['installed','embedded'].includes(source)&&typeof sha==='string'&&/^[a-f0-9]{64}$/.test(sha))
}
function validMutationReceipt(action,value,extra,workspace){
 if(value?.api!==1)return false
 if(action==='appearance-set')return isAppearanceChange(extra)&&isAppearanceReceipt(value)&&Object.keys(extra).every(k=>value.appearance[k]===extra[k])
 if(action==='favorite-set')return validPin(extra.pin)&&typeof extra.selected==='boolean'&&Array.isArray(value.pins)&&value.pins.length<=1000&&value.pins.every(validPin)&&
   value.pins.some(pin=>pin.every((field,index)=>field===extra.pin[index]))===extra.selected
 if(action==='save-embedded')return value.revision===extra.revision&&value.ref===extra.ref&&value.sha256===extra.sha256&&
   Number.isInteger(value.added)&&value.added>=0&&value.status===(value.added?'saved':'already-saved')
 return (action!=='clipboard-paste'||validClipboardPasteReceipt(value,extra,workspace))&&revision(value.revision)&&['maya','blender'].includes(value.host)&&value.graph?.schema===2&&
   Array.isArray(value.graph.nodes)&&Array.isArray(value.graph.edges)&&Array.isArray(value.graph.composites)&&
   Array.isArray(value.layout?.groups)&&Array.isArray(value.layout?.notes)&&
   typeof value.canUndo==='boolean'&&typeof value.canRedo==='boolean'&&
   Array.isArray(value.modules)&&Array.isArray(value.embedded)&&typeof value.moduleLibraryConfigured==='boolean'
}
export function createAuthoringAdmission(transport,insertChoicesTransport,templateAuthority={catalog:new Map(),workspaces:new Map()}){
 let frozen=false,ordinaryInFlight=0,ordinaryWrites=0,ordinaryUnknown=false,templateDraftInFlight=0
 let resourceInFlight=0,resourceRunning=false,resourceUnknown=false,runningEpoch=0
 const listeners=new Set()
 function ensureOpen(){if(frozen)throw Error('正在进行关闭检查，未接受新的操作')}
 async function accountTemplate(write,invoke){
   ensureOpen()
   ordinaryInFlight++;templateDraftInFlight++;if(write)ordinaryWrites++
   try{return await invoke()}
   finally{ordinaryInFlight--;templateDraftInFlight--;if(write)ordinaryWrites--}
 }
 const templateDrafts=createTemplateDraftController({transport,ensureOpen,account:accountTemplate,
   snapshot:()=>({frozen,ordinaryWrites}),catalog:templateAuthority.catalog,workspaces:templateAuthority.workspaces})
 const templateWork=createTemplateWorkController({transport,ensureOpen,account:accountTemplate,snapshot:()=>({frozen,ordinaryWrites}),catalog:templateAuthority.catalog,isVerified:templateDrafts.isVerified})
 // Promotion has no default-page state or listener: instantiate only when
 // the draft UI explicitly requests its private controller.
 let templatePromotion=null
 function promotion(){return templatePromotion??=createTemplatePromotionController({transport,ensureOpen,account:accountTemplate,
   snapshot:()=>({frozen,ordinaryWrites}),catalog:templateAuthority.catalog,isVerified:templateDrafts.isVerified,isWorkCurrent:templateWork.isCurrent})}
 let templateReplacement=null
 function replacement(){return templateReplacement??=createTemplateReplacementController({transport,ensureOpen,account:accountTemplate,
   snapshot:()=>({frozen,ordinaryWrites}),catalog:templateAuthority.catalog,isVerified:templateDrafts.isVerified,isWorkCurrent:templateWork.isCurrent,
   witness:(viewer,work)=>promotion().witness(viewer,work)})}

 async function runOrdinary(action,workspace,extra,verifyEditReceipt,invoke){
   ensureOpen();fields(extra)
   if(!READS.has(action)&&!WRITES.has(action))throw Error('不支持的普通工作流请求')
   if(action==='appearance-get'&&(workspace!==undefined||Object.keys(extra).length)||action==='appearance-set'&&(workspace!==undefined||!isAppearanceChange(extra)))throw Error('外观设置请求字段无效')
   if(action==='clipboard-copy'&&(!workspace||!validClipboardCopy(extra))||action==='clipboard-paste'&&(!workspace||!validClipboardPaste(extra)))throw Error('工作流剪贴板请求字段无效')
   // The new typed ordinary receipt is bound to its exact request by a
   // private verifier identity. Existing predicates retain their original
   // scope, including rejection of malformed frame operations before send.
   if(verifyEditReceipt!==undefined){
     if(typeof verifyEditReceipt!=='function'||action!=='edit'||!Array.isArray(extra.operations))throw Error('连线验证上下文无效')
     const typed=ordinaryReceiptContext(verifyEditReceipt,workspace,extra)
     if(typed===false||typed===null&&!(extra.operations.length===1&&extra.operations[0]?.kind==='disconnect'||isSpliceOperations(extra.operations)||isMoveTargetOperations(extra.operations)||frameParameterOperation(extra.operations)||isMoveBatchOperations(extra.operations)||isFrameBatchOperations(extra.operations)||isOutputBatchOperations(extra.operations)))throw Error('连线验证上下文无效')
   }
   const writes=WRITES.has(action)
   if(action==='load'&&(templateReplacement?.blocked(workspace)||templateReplacement?.inFlight(workspace)))throw Error('同源实例替换待核对，请使用明确的核对操作')
   if((writes||action==='preflight')&&(templateReplacement?.blocked(workspace)||templateReplacement?.inFlight(workspace)))throw Error('同源实例替换待核对，未接受当前工作区的新写入或运行')
   if(writes&&(templateDrafts.isWriting()||templateWork.isWriting()||templatePromotion?.isWriting()||templateReplacement?.isWriting()))throw Error('模板草稿正在确认，未接受新的工作流写入')
   ordinaryInFlight++;if(writes)ordinaryWrites++
   try{
     const result=await invoke()
     if(action==='clipboard-copy'&&!validClipboardCopyReceipt(result,workspace,extra))throw Error('工作流复制结果未确认')
     if(writes&&(!validMutationReceipt(action,result,extra,workspace)||verifyEditReceipt!==undefined&&verifyEditReceipt(result)!==true))throw Error('工作流写入结果未确认')
     return result
   }catch(e){
     // Includes malformed success/HTTP rejection: old ordinary actions have
     // no exact per-operation receipt, so we cannot prove they never wrote.
     if(writes)ordinaryUnknown=true
     throw e
   }finally{ordinaryInFlight--;if(writes)ordinaryWrites--}
 }
 function ordinary(action,workspace,extra={},verifyEditReceipt){
   return runOrdinary(action,workspace,extra,verifyEditReceipt,()=>transport(action,workspace,extra))
 }
 async function insertChoices(workspace,extra={},signal){
   ensureOpen()
   if(!(signal instanceof AbortSignal)||typeof insertChoicesTransport!=='function')throw Error('兼容连线读取的取消信号无效')
   if(signal.aborted)throw signal.reason
   // The only externally cancellable request is this fixed read action.
   // Accounting is shared, but no ordinary write/preview/drain call receives
   // a signal; even on abort the accounting waits for transport settlement.
   return runOrdinary('insert-choices',workspace,extra,undefined,()=>insertChoicesTransport(workspace,extra,signal))
 }
 async function drainGesture(action,workspace,extra={}){
   fields(extra)
   if(!GESTURE_DRAIN.has(action))throw Error('不支持的手势队列请求')
   if((templateReplacement?.blocked(workspace)||templateReplacement?.inFlight(workspace))&&!['gesture-receipt','journal-load','journal-proof-state'].includes(action))throw Error('同源实例替换待核对，未接受当前工作区的手势写入')
   // Only injected into the pre-accepted actor; UI entry is synchronously
   // frozen before close. Existing actor must still resolve exact receipts.
   return transport(action,workspace,extra)
 }
 async function resource(action,invoke){
   ensureOpen()
   if(!RESOURCE.has(action))throw Error('不支持的资源操作')
   const observedEpoch=runningEpoch,mutating=action!=='status'
   resourceInFlight++
   try{
     const value=await invoke()
     if(!['idle','running','complete','failed'].includes(value?.state))throw Error('资源操作状态未确认')
     if(value.selectionState==='unverified'||(value.state==='failed'&&(mutating||resourceRunning)))resourceUnknown=true
     // HTTP request order is not the server's admission/observation order.
     // Never discard a running response just because an idle request was
     // started later. Only an uncontested status initiated AFTER the latest
     // observed running evidence can conclusively clear it.
     if(value.state==='running'){resourceRunning=true;runningEpoch++}
     else if(action==='status'&&resourceInFlight===1&&observedEpoch===runningEpoch)resourceRunning=false
     return value
   }catch(e){
     if(mutating||resourceRunning)resourceUnknown=true
     throw e
   }finally{resourceInFlight--}
 }
 return {
   ordinary,insertChoices,drainGesture,resource,templateDrafts,templateWork,get templatePromotion(){return promotion()},get templateReplacement(){return replacement()},
   freeze(value){
     if(typeof value!=='boolean')throw Error('无效的编辑冻结状态')
     if(frozen!==value){frozen=value;for(const listener of listeners)listener(value)}
   },
   subscribeFrozen(listener){listeners.add(listener);return ()=>listeners.delete(listener)},
   snapshot:()=>({frozen,ordinaryInFlight,ordinaryWrites,ordinaryUnknown,templateDraftInFlight:templateDraftInFlight||(templateReplacement?.isWriting()?1:0),templateDraftUnknown:templateDrafts.unknownCount()>0||templateWork.unknownCount()>0||Boolean(templatePromotion?.unknownCount())||Boolean(templateReplacement?.unknownCount()),resourceInFlight,resourceRunning,resourceUnknown})
 }
}

// The App supplies its actual refs and actor recovery snapshot, not DOM text.
// A close context is intentionally not exposed via window or Tauri IPC here.
export function classifyTrustedCloseState({workspace,revision:baseRevision,durable,pending,admission,active,busy,drafts,fault,executionEnabled}){
 const count=pending.length
 return {
   workspace,revision:baseRevision,mode:durable?'durable':'memory',pending:count,
   undurable:durable?pending.filter(item=>item.durable!==true).length:count,
   active:Boolean(active),busy:Boolean(busy||executionEnabled||admission.ordinaryInFlight||admission.templateDraftInFlight||admission.resourceInFlight||admission.resourceRunning),
   drafts:Boolean(drafts),unknown:Boolean(admission.ordinaryUnknown||admission.templateDraftUnknown||admission.resourceUnknown),fault:Boolean(fault)
 }
}
