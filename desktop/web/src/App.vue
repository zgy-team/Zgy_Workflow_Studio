<script setup>
import {computed, nextTick, onMounted, onBeforeUnmount, reactive, ref, shallowRef, watch} from 'vue'
import {ZThemeProvider,ZButton,ZBadge,ZSearchField,ZSelect,ZCard} from '@zgy-ui/vue'
import data from './snapshot.json'
import kit from '../kit-lock.json'
import UpdateManager from './UpdateManager.vue'
import StudioAction from './StudioAction.vue'
import WireInteraction from './WireInteraction.vue'
import RunPanel from './RunPanel.vue'
import CanvasGraphItems from './CanvasGraphItems.vue'
import {relatedCanvasEdges,exactRenderedWireKeys} from './wireVisibility.js'
import CanvasAnnotations from './CanvasAnnotations.vue'
import NodeContextMenu from './NodeContextMenu.vue'
import {canvasChainMenuItems,resolveCanvasChainSelection} from './canvasChainSelection.js'
import CanvasFind from './CanvasFind.vue'
import {socketMiddlePanTarget,trySocketPanCapture,releaseSocketPanCapture} from './cameraSocketPan.js'
import ConnectionOverview from './ConnectionOverview.vue'
import PortOverview from './PortOverview.vue'
import {buildPortOverview} from './portOverview.js'
import {buildConnectionOverview,sameConnectionRow} from './connectionOverview.js'
import CanvasMinimap from './CanvasMinimap.vue'
import {minimapGeometry,minimapPan} from './canvasMinimap.js'
import {focusCameraAnchor,focusCameraPan,sameFocusCameraScope} from './canvasFocus.js'
import {indexCanvasNodes,isCanvasFindKey} from './canvasFind.js'
import {captureCompositeInspection,sameCompositeInspection,validCompositeInspection} from './compositeInspection.js'
import CompositeDefinitionInspector from './CompositeDefinitionInspector.vue'
import TemplateDraftPanel from './TemplateDraftPanel.vue'
import {captureTemplateDraft,templateOriginKey} from './templateDraft.js'
import {workKey,effectiveValue} from './templateWork.js'
import {captureReplacementBasis} from './templateReplace.js'
import {captureMoveTarget,planMoveTarget,createMoveTargetReceiptVerifier,isMoveTargetPress} from './moveTarget.js'
import {captureEdgeSelection,captureGraphEdge,sameEdgeSelection,disconnectEdgeOperation,createDisconnectReceiptVerifier,isEdgeCommand,isEdgeSelectEvent} from './edgeSelection.js'
import {currentInsertScope,isInsertChoice,makeSpliceOps,createInsertReceiptVerifier} from './insertReceipt.js'
import LibraryFavorite from './LibraryFavorite.vue'
import {useAppearance} from './useAppearance.js'
import {appearanceThemes,appearanceQualities} from './appearancePreferences.js'
import {useNodeLibrary} from './useNodeLibrary.js'
import {chooseNodePlacement,revealNodeAtZoom,dropNodePlacement} from './nodePlacement.js'
import {createLibraryDrag} from './libraryDrag.js'
import {createLibraryDragPresentation} from './libraryDragPresentation.js'
import LibraryDragPreview from './LibraryDragPreview.vue'
import SelectionMarquee from './SelectionMarquee.vue'
import {createLibraryWireDrop,indexLibraryWireHits,classifyLibraryHit,classifyPlainLibraryHit,canSpliceLibraryModule,canTryWire} from './libraryWireDrop.js'
import {arrangements,arrangeNodes,measureSelection} from './selectionArrangement.js'
import {TOPOLOGY_ARRANGEMENT,topologySelectionAvailable,measureTopologyGeometry,arrangeTopology,sameTopologyGeometry} from './topologyArrangement.js'
import {createTopologyReceiptVerifier} from './topologyReceipt.js'
import {validAuthoringReadback} from './authoringReadback.js'
import AnnotationEditor from './AnnotationEditor.vue'
import FrameRangeEditor from './FrameRangeEditor.vue'
import ParameterBatchEditor from './ParameterBatchEditor.vue'
import {OUTPUT_REF,outputBatchSelection,outputBatchDraft,parseOutputBatchDraft,createOutputBatchReceiptVerifier,validOutputBatchReadback} from './outputBatch.js'
import {frameBatchSelection,createFrameBatchReceiptVerifier} from './frameBatch.js'
import {storedFrameRange,isFrameRangeDraft,parseFrameRangeDraft,frameFieldKey,makeFrameDraftRecord,sameFrameDraftField,displayFrameDraft,
 restoreFrameReadbackDrafts,createFrameRangeReceiptVerifier,unresolvedFrameDraft,validFrameReadback} from './frameRange.js'
import {sameJson} from './edgeSelection.js'
import {ordinaryKind,parseOrdinaryField,ordinaryFieldKey,ordinaryRecord,sameOrdinaryField,makeOrdinaryRecord,ordinaryText,firstOrdinaryDraft,ordinaryDirty,createOrdinaryReceiptVerifier} from './ordinaryField.js'
import {clipboardTTL,validClipboardCopyReceipt,clipboardWorldAnchor,clipboardNewIds} from './nodeClipboard.js'
import {useCanvasSelection} from './useCanvasSelection.js'
import {headerBinding,validHeaderBinding,headerViewportGeometry,sameHeaderViewportGeometry} from './nodeHeaderTerminal.js'
import {createGestureQueue,applyPosition} from './gestureQueue.js'
import {createDurableGestureQueue,capturePosition} from './durableGestureQueue.js'
import GestureRecoveryPanel from './GestureRecoveryPanel.vue'
const wire=ref(null),layout=ref({groups:[],notes:[]}),annotationDraft=ref(null),nodeHeights=ref({})
async function openAnnotation(type,row=null){
 if(frameDraftWouldBeLost()||!await gestureBarrier()||frameDraftWouldBeLost())return
 if(!editable()||selection.active()||drag)return
 clearGesture();wire.value?.cancel();pendingPort.value=null
 if(type==='group'&&!row&&!composeIds.value.length)return
 if(type==='group'&&row)selection.set(row.nodeIds)
 const bounds=viewport.value.getBoundingClientRect()
 annotationDraft.value={type,id:row?.id||'a_'+crypto.randomUUID().replaceAll('-',''),existing:Boolean(row),
   value:(type==='group'?row?.title:row?.text)||'',nodeIds:[...composeIds.value],
   x:Math.round((bounds.width/2-pan.value.x)/zoom.value),y:Math.round((bounds.height/2-pan.value.y)/zoom.value)}
}
async function saveAnnotation(operation){
 if(closeFrozen.value||currentMoveBlocked.value||replacementOutputInFlight()||ordinaryBlocked.has(active.value))return false
 if(operation.kind==='move-note'){if(batchBlocksParameters.value){notice.value='请先应用、取消或核对批量'+activeBatchLabel()+'。';return false}return gestures.enqueue(active.value,operation)}
 if(frameDraftWouldBeLost()||!await gestureBarrier()||frameDraftWouldBeLost()||!editable())return
 const id=active.value,basis=revision.value,draft=annotationDraft.value
 const stillCurrent=()=>id===active.value&&basis===revision.value
 busy.value=true;notice.value=''
 try{
   const state=await requestAuthoring('layout',id,{revision:basis,operation})
   if(!stillCurrent())throw Error('工作区已切换，请重新读取以确认保存结果')
   applyLayoutReceipt(state,id);plan.value=null;notice.value='画布标注已保存'
 }catch(e){
   let message=e.message
   if(e.status===409&&stillCurrent()){
     try{
       const state=await requestAuthoring('load',id)
       if(!stillCurrent())throw Error('工作区已切换')
       stateToGraph(state,id)
       message='画布已被另一个窗口更改，已重新读取，未重复提交。'
       if(draft){
         const exists=(draft.type==='group'?layout.value.groups:layout.value.notes).some(row=>row.id===draft.id)
         if(draft.existing&&!exists)message+='当前标注已被删除，请复制输入后取消。'
         else message+='请核对当前画布后决定是否再次保存。'
         // The modal remains mounted during this synchronous replacement;
         // its locally edited text is not reset to the original value.
         annotationDraft.value=draft
       }
     }catch(loadError){message+='；重新读取失败：'+loadError.message}
   }
   notice.value=message;if(annotationDraft.value===draft&&draft)draft.error=message
 }finally{busy.value=false}
}
function submitAnnotation(value){
 const d=annotationDraft.value;if(!d)return
 if(d.type==='group')saveAnnotation(d.existing?{kind:'rename-group',id:d.id,title:value}:{kind:'add-group',id:d.id,title:value,nodeIds:d.nodeIds})
 else saveAnnotation(d.existing?{kind:'edit-note',id:d.id,text:value}:{kind:'add-note',id:d.id,text:value,x:d.x,y:d.y})
}
function removeAnnotation(){const d=annotationDraft.value;if(d?.existing)saveAnnotation({kind:'remove-'+d.type,id:d.id})}
const host=ref('maya'), search=ref(''), active=ref(''), graph=ref(null), selected=ref(''), page=ref('graph'), zoom=ref(1), pan=ref({x:36,y:40}), viewport=ref(null), workspace=ref(null)
// Trust the served project identity for presentation, not an injected IPC object.
const durableGestures=canAuthor&&document.querySelector('meta[name=studio-durable-gestures]')?.content==='enabled'
const localProject=canAuthor&&document.querySelector('meta[name=studio-host]')?.content==='local-project'
const shellOrigin=location.origin==='http://tauri.localhost'||location.origin==='https://tauri.localhost'||(location.protocol==='tauri:'&&location.hostname==='localhost')
const embeddedPreview=!canAuthor&&shellOrigin&&Boolean(window.__TAURI__?.core?.invoke)
const modeLabel=localProject?'本机项目工作台':canAuthor?'Web 工作流编辑':embeddedPreview?'内置离线预览':'Web 预览'
const executionEnabled=document.querySelector('meta[name=studio-execution]')?.content==='enabled'
const catalog=new Map(data.modules.map(m=>[m.ref,m]))
const installedModules=ref([]), installedNotice=ref(''), embeddedModules=ref([]), libraryConfigured=ref(false)
const {favoriteBusy,categoryValue,category,onlyFavorites,categories,storageNotice,isFavorite,toggleFavorite,filtered,filteredInstalled,filteredEmbedded}=useNodeLibrary({
 host,search,builtins:data.modules,installed:installedModules,embedded:embeddedModules,requestPreferences:canAuthor?requestAuthoring:null
})
const choices=computed(()=>[...data.templates.filter(t=>t.host===host.value),...(canAuthor?[{id:host.value+'-blank',name:'空白工作流',nodes:0}]:[])])
const current=computed(()=>graph.value?.nodes.find(n=>n.id===selected.value))
const detail=ref(null), detailStack=[], rootSpecs=ref([])
const browsing=computed(()=>Boolean(detail.value))
const compositeDefinitionKey=computed(()=>detail.value&&JSON.stringify([detail.value.path,detail.value.sha256,detail.value.revision]))
const specFor=refId=>(detail.value?.modules||rootSpecs.value).find(m=>m.ref===refId)||catalog.get(refId)
const selectedSpec=computed(()=>current.value?specFor(current.value.ref):null)
function isComposite(n){return Boolean(n&&(detail.value?specFor(n.ref)?.composite:graph.value?.composites?.some(m=>m.schema===2&&m.module_id+'@'+m.version===n.ref)))}
import {canAuthor,requestAuthoring,requestGestureAuthoring,authoringAdmission} from './authoringClient.js'
import {classifyTrustedCloseState} from './authoringAdmission.js'
const busy=ref(false), gestureCount=ref(0),gestureFault=ref(false),gestureSessionId=ref(null), gestureSaving=computed(()=>gestureCount.value>0), revision=ref(''), notice=ref(''), pendingPort=ref(null), plan=ref(null), canUndo=ref(false), canRedo=ref(false)
const composing=ref(false), composeName=ref(''), edges=ref([])
const closeFrozen=ref(authoringAdmission.snapshot().frozen)
const templateDrafts=authoringAdmission.templateDrafts,templateWorkspaces=new Map(data.templates.map(t=>[t.id,t.host]))
const templatePanelOpen=ref(false),templatePanelBusy=ref(false),templateIndex=shallowRef(null),templateViewer=shallowRef(null)
const templatePanelNotice=ref(''),templatePanelError=ref(''),templateCreateBusy=ref(false),templateCreateOnlyWriting=ref(false),templateWorkWriting=ref(false),templatePulse=ref(0)
const templateCreateWriting=computed(()=>templateCreateOnlyWriting.value||templateWorkWriting.value)
const templateReceipts=new Map()
let templateViewEpoch=0,templateReturnFocus=null
const templateTarget=el=>Boolean(el?.closest?.('[data-testid=template-draft-list],[data-testid=template-draft-panel],[data-testid=template-draft-create]'))
function templateState(key){templatePulse.value;return templateDrafts.state(key)}
const templateUnknownRows=computed(()=>templatePanelOpen.value?(templatePulse.value,templateDrafts.unknownRows()):[])
function templateStatus(key){
 const state=templateState(key)
 return {blocked:state!=='ready',unknown:state==='unknown',message:state==='reconciled'?'已核对原创建结果；不再重复提交。':templateReceipts.get(key)||''}
}
function templateCreateAllowed(){
 const admission=authoringAdmission.snapshot()
 return Boolean(!templatePanelOpen.value&&detail.value&&compositeInspectionIdle(false)&&
   !Object.keys(fieldDrafts.value).length&&!admission.ordinaryUnknown&&!admission.ordinaryWrites&&!admission.frozen&&
   templateDrafts.capacity())
}
async function createLocalTemplate(e,offered,stillOpen){
 if(e.isTrusted!==true||templateCreateBusy.value||typeof stillOpen!=='function'||!stillOpen()||!templateCreateAllowed())return
 const scope=compositeScopeState(),scopeIds=[...scope.ids],scopePan={...scope.pan}
 const expected=captureTemplateDraft(scope.rootGraph,detailStack,scope.detail,scope.revision,scope.workspace,scope.host,catalog,templateWorkspaces)
 if(!expected||!sameJson(expected,offered))return
 const key=templateOriginKey(expected.origin)
 if(templateDrafts.state(key)!=='ready')return
 const sameScope=()=>{const now=compositeScopeState();return ['workspace','host','revision','graph','rootGraph','rootSpecs','detail','depth','root','viewport','layout','page','pageEpoch','cameraEpoch','zoom','pan','selected','drafts'].every(k=>scope[k]===now[k])&&sameJson(scopeIds,now.ids)&&scopePan.x===now.pan.x&&scopePan.y===now.pan.y}
 let retired=false
 const retire=()=>{retired=true}
 const stop=watch([graph,active,host,revision,detail,layout,rootSpecs,page,workspace,viewport,closeFrozen,composing,annotationDraft,batchProposal,
   gestureSaving,gestureFault,templatePanelOpen,selected,()=>[...composeIds.value],zoom,()=>[pan.value.x,pan.value.y],()=>Object.entries(fieldDrafts.value)],retire,{flush:'sync'})
 const hidden=()=>{if(document.hidden)retire()}
 document.addEventListener('visibilitychange',hidden)
 const current=()=>!retired&&stillOpen()&&sameScope()&&templateCreateAllowed()
 templateCreateBusy.value=true
 try{
   const index=await templateDrafts.list()
   if(!current())return
   templateCreateOnlyWriting.value=true
   const result=await templateDrafts.create(expected,index,current)
   // Retired views never switch pages or receive a foreign notice. The
   // receipt belongs only to the immutable origin, so record it there.
   if(templateReceipts.size<64||templateReceipts.has(key))templateReceipts.set(key,result.status==='already-saved'?'本地草稿已存在，已核对完整定义。':'本地草稿已创建，可在模板草稿中查看。')
 }catch(error){
   if(templateDrafts.state(key)!=='unknown'&&current()&&(templateReceipts.size<64||templateReceipts.has(key)))templateReceipts.set(key,'未能创建本地草稿，请明确重新读取。')
 }finally{
   stop();document.removeEventListener('visibilitychange',hidden);templateCreateOnlyWriting.value=false;templateCreateBusy.value=false;templatePulse.value++
 }
}
function templatePanelCurrent(epoch){return !projectionDisposed&&templatePanelOpen.value&&templateViewEpoch===epoch&&!closeFrozen.value&&!document.hidden}
function templatePanelScope(epoch){
 let retired=false
 const retire=()=>{retired=true}
 const stop=watch([page,closeFrozen,templatePanelOpen],retire,{flush:'sync'})
 const hidden=()=>{if(document.hidden)retire()}
 document.addEventListener('visibilitychange',hidden)
 return {current:()=>!retired&&templatePanelCurrent(epoch),stop(){stop();document.removeEventListener('visibilitychange',hidden)}}
}

async function refreshTemplatePanel(e){
 if(e.isTrusted!==true||!templatePanelOpen.value||closeFrozen.value||templatePanelBusy.value)return
 const epoch=++templateViewEpoch,scope=templatePanelScope(epoch)
 retireTemplateWork();templateIndex.value=null;templateViewer.value=null;templatePanelNotice.value='';templatePanelError.value='';templatePanelBusy.value=true
 try{const index=await templateDrafts.list();if(scope.current())templateIndex.value=index}
 catch{if(scope.current())templatePanelError.value='模板草稿列表未确认，请重新读取。'}
 finally{scope.stop();if(templateViewEpoch===epoch)templatePanelBusy.value=false;templatePulse.value++}
}
function openTemplatePanel(e){
 if(e.isTrusted!==true||!canAuthor||closeFrozen.value||templatePanelOpen.value||projectionDisposed||document.hidden||findGestureActive())return
 templateReturnFocus=e.currentTarget
 templatePanelOpen.value=true;refreshTemplatePanel(e)
}
function closeTemplatePanel(e){
 if(e.isTrusted!==true||closeFrozen.value||!templatePanelOpen.value)return
 retireTemplateWork();templateViewEpoch++;templatePanelOpen.value=false;templatePanelBusy.value=false;templateIndex.value=null;templateViewer.value=null
 templatePanelNotice.value='';templatePanelError.value=''
 const old=templateReturnFocus;templateReturnFocus=null
 nextTick(()=>{if(!templatePanelOpen.value&&old?.isConnected)old.focus({preventScroll:true})})
}
async function loadLocalTemplate(e,row){
 if(e.isTrusted!==true||!templatePanelOpen.value||closeFrozen.value||templatePanelBusy.value||!templateIndex.value?.entries.includes(row))return
 const epoch=++templateViewEpoch,index=templateIndex.value,key=templateOriginKey(row.origin),scope=templatePanelScope(epoch)
 const wasUnknown=templateDrafts.state(key)==='unknown'
 retireTemplateWork();templatePanelBusy.value=true;templateViewer.value=null;templatePanelNotice.value='';templatePanelError.value=''
 const current=()=>scope.current()&&templateIndex.value===index
 try{
   const result=await templateDrafts.load(index,row,current)
   if(!current())return
   templateViewer.value=result
   if(wasUnknown&&templateDrafts.state(key)==='reconciled')templatePanelNotice.value='已核对原创建结果；不会重复创建。'
   else templatePanelNotice.value='已核对快照摘要与固定定义，只读查看。'
 }catch{if(current())templatePanelError.value='模板草稿读取结果未确认，请重新读取列表后核对。'}
 finally{scope.stop();if(templateViewEpoch===epoch)templatePanelBusy.value=false;templatePulse.value++}
}
function closeTemplateViewer(e){if(e.isTrusted===true&&!closeFrozen.value&&!templatePanelBusy.value){retireTemplateWork();templateViewer.value=null;templatePanelNotice.value='';templatePanelError.value=''}}

// Only explicit editor opening subscribes to working-state requests. All
// proposals stay keyed by immutable draft identity when its viewer retires.
const workController=authoringAdmission.templateWork
const workOpen=ref(false),workBusy=ref(false),workReadBlocked=ref(false),workValue=shallowRef(null),workNotice=ref(''),workError=ref(''),workPulse=ref(0)
const workBuffers=reactive(new Map())
const promotionNotice=ref(''),promotionError=ref(''),promotionPulse=ref(0)
const promotionController=()=>authoringAdmission.templatePromotion
const replacementController=()=>authoringAdmission.templateReplacement
const replaceNotice=ref(''),replaceError=ref(''),replacePulse=ref(0),replaceReceipts=new Map()
let workEpoch=0
const workState=computed(()=>templateViewer.value&&workOpen.value?(workPulse.value,workController.status(templateViewer.value)):'ready')
const workStatusFor=entry=>(workPulse.value,workController.status({entry}))
const workBufferKey=(viewer,stepId,field)=>JSON.stringify([workKey(viewer),stepId,field])
const workBufferFor=row=>templateViewer.value?workBuffers.get(workBufferKey(templateViewer.value,row.stepId,row.field)):undefined
function retireTemplateWork(){
 workEpoch++;workOpen.value=false;workBusy.value=false;workReadBlocked.value=false;workValue.value=null;workNotice.value='';workError.value='';promotionNotice.value='';promotionError.value='';replaceNotice.value='';replaceError.value=''
}
function workingScope(viewer,epoch){
 const parentEpoch=templateViewEpoch
 const scope=templatePanelScope(parentEpoch)
 let retired=false
 const stop=watch([templateViewer,workOpen],()=>{retired=true},{flush:'sync'})
 return {current:()=>!retired&&scope.current()&&workOpen.value&&workEpoch===epoch&&templateViewer.value===viewer,
   stop(){stop();scope.stop()}}
}
function reconcileBuffers(viewer,result){
 for(const row of result.eligible){
   const key=workBufferKey(viewer,row.stepId,row.field),proposal=workBuffers.get(key)
   if(!proposal)continue
   if(proposal.value===effectiveValue(result,row)||row.kind==='integer'&&/^\d+$/.test(proposal.value)&&Number(proposal.value)===effectiveValue(result,row))workBuffers.delete(key)
 }
}
async function openTemplateWork(e){
 if(e.isTrusted!==true||!templateViewer.value||!templatePanelOpen.value||closeFrozen.value||workBusy.value||templatePanelBusy.value||templateCreateWriting.value)return
 workOpen.value=true
 await refreshTemplateWork(e)
}
async function refreshTemplateWork(e){
 if(e.isTrusted!==true||!templateViewer.value||!workOpen.value||!templatePanelOpen.value||closeFrozen.value||workBusy.value||templateCreateWriting.value)return
 const viewer=templateViewer.value,epoch=++workEpoch,scope=workingScope(viewer,epoch)
 workBusy.value=true;workNotice.value='';workError.value=''
 try{
   const result=await workController.load(viewer,scope.current)
   if(!scope.current())return
   workValue.value=result;workReadBlocked.value=false;promotionNotice.value='';promotionError.value=''
   const state=workController.status(viewer)
   if(state!=='unknown')reconcileBuffers(viewer,result)
   workNotice.value=state==='unknown'?'仍未确认编辑结果；保留提案，不会重发。':state==='matched'?'已核对，实际工作副本与上次提案一致。':state==='unmatched'?'已核对，实际工作副本与上次提案不同；未重发，保留尚未生效的提案。':'已读取本机工作副本。'
 }catch{if(scope.current()){workReadBlocked.value=true;workError.value='读取工作副本未确认，请明确重新读取。'}}
 finally{const current=scope.current();scope.stop();if(workEpoch===epoch){workBusy.value=false;if(!current){workReadBlocked.value=true;workNotice.value='';workError.value='查看范围已失效，请重新读取工作副本。'}}workPulse.value++}
}
function closeTemplateWork(e){if(e.isTrusted===true&&!closeFrozen.value)retireTemplateWork()}
function bufferTemplateWork(e,row,value){
 if(e.isTrusted!==true||closeFrozen.value||!workValue.value?.eligible.includes(row)||!workOpen.value||workBusy.value||workReadBlocked.value||templateCreateWriting.value||workState.value==='unknown')return
 const viewer=templateViewer.value,key=workBufferKey(viewer,row.stepId,row.field)
 workBuffers.set(key,{value,revision:workValue.value.revision})
 workError.value=''
}
async function submitTemplateWork(e,row,kind='set-step-default'){
 if(e.isTrusted!==true||!templateViewer.value||!workValue.value||!workOpen.value||!templatePanelOpen.value||closeFrozen.value||workBusy.value||workReadBlocked.value||templateCreateWriting.value||workState.value==='unknown'||authoringAdmission.snapshot().ordinaryWrites)return
 const viewer=templateViewer.value,prior=workValue.value,key=row?workBufferKey(viewer,row.stepId,row.field):null,proposal=key?workBuffers.get(key):null
 let operation={kind}
 if(kind==='set-step-default'){
   if(!prior.eligible.includes(row)||!proposal||proposal.revision!==prior.revision)return
   let value=proposal.value
   if(row.kind==='integer'){
     if(typeof value!=='string'||!/^\d+$/.test(value)||!Number.isSafeInteger(Number(value))||Number(value)<row.min||Number(value)>row.max||row.even&&Number(value)%2){workError.value='请输入范围内的整数'+(row.even?'（MP4 要求偶数）':'')+'；输入已保留。';return}
     value=Number(value)
   }
   if(typeof value!==(row.kind==='integer'?'number':'boolean'))return
   if(value===effectiveValue(prior,row)){workBuffers.delete(key);return}
   operation={kind,stepId:row.stepId,field:row.field,value}
 }
 const epoch=++workEpoch,scope=workingScope(viewer,epoch)
 workBusy.value=true;templateWorkWriting.value=true;workNotice.value='';workError.value=''
 try{
   const result=await workController.edit(viewer,prior,operation,scope.current)
   if(key&&workBuffers.get(key)===proposal)workBuffers.delete(key)
   if(scope.current()){workValue.value=result;workNotice.value='工作副本已保存；原始快照未改动。';promotionNotice.value='';promotionError.value=''}
 }catch{
   if(scope.current())workError.value=workController.status(viewer)==='unknown'?'编辑结果未知，请明确重新读取工作副本；不会自动重发。':'未接受编辑，请检查当前工作副本。'
 }finally{const current=scope.current();scope.stop();templateWorkWriting.value=false;if(workEpoch===epoch){workBusy.value=false;if(!current){workReadBlocked.value=true;workNotice.value='';workError.value='查看范围已失效，请重新读取工作副本。'}}workPulse.value++}
}
function discardTemplateWork(e,row){
 if(e.isTrusted!==true||closeFrozen.value||!workValue.value?.eligible.includes(row)||!workOpen.value||workBusy.value||workReadBlocked.value||templateCreateWriting.value||workState.value==='unknown')return
 workBuffers.delete(workBufferKey(templateViewer.value,row.stepId,row.field));workError.value=''
}
function adoptTemplateWork(e,row){
 if(e.isTrusted!==true||closeFrozen.value||!workValue.value?.eligible.includes(row)||!workOpen.value||workBusy.value||workReadBlocked.value||templateCreateWriting.value||workState.value==='unknown')return
 const proposal=workBufferFor(row)
 if(!proposal||proposal.revision===workValue.value.revision)return
 bufferTemplateWork(e,row,proposal.value);submitTemplateWork(e,row)
}
function changeTemplateWork(e,row){
 if(e.isTrusted!==true)return
 bufferTemplateWork(e,row,e.target.checked)
 submitTemplateWork(e,row)
}

// This is an explicit save into the configured private module library,
// never a graph operation, publication, installation on the canvas or run.
const promotionStatus=computed(()=>templateViewer.value&&workOpen.value?(promotionPulse.value,promotionController().status(templateViewer.value,workValue.value)):{state:'ready'})
function promotionRowStatus(entry){return promotionPulse.value?promotionController().status({entry}).state:'ready'}
function promotionSourceIdle(){
 return Boolean(!busy.value&&!gestureSaving.value&&!gestureFault.value&&!gestures.pending()&&!findGestureActive()&&!frameSaving&&!composing.value&&!annotationDraft.value)
}
function promotionAllowed(){
 if(!canAuthor||!templatePanelOpen.value||!workOpen.value||!templateViewer.value||!workValue.value||!libraryConfigured.value||
    closeFrozen.value||workBusy.value||workReadBlocked.value||templateCreateWriting.value||workState.value==='unknown'||
    workValue.value.eligible.some(row=>workBufferFor(row))||!promotionSourceIdle()||authoringAdmission.snapshot().ordinaryWrites)return false
 promotionPulse.value
 return promotionController().canSave(templateViewer.value,workValue.value)
}
const promotionAvailable=computed(()=>promotionAllowed())
async function saveTemplatePromotion(e){
 if(e.isTrusted!==true||!promotionAllowed())return
 const viewer=templateViewer.value,work=workValue.value,epoch=++workEpoch,scope=workingScope(viewer,epoch)
 const current=()=>scope.current()&&workValue.value===work
 const admit=()=>current()&&promotionSourceIdle()&&libraryConfigured.value&&!workReadBlocked.value&&workState.value!=='unknown'&&!work.eligible.some(row=>workBufferFor(row))
 // Existing shared admitted-write gate also covers the cold digest
 // preparation. A retired scope is rechecked before any HTTP request.
 workBusy.value=true;templateWorkWriting.value=true;promotionNotice.value='';promotionError.value=''
 try{
   await promotionController().save(viewer,work,admit)
   if(current())promotionNotice.value='已另存为本地私有模块。返回画布后手动刷新模块库，再按需添加。'
 }catch{
   if(current())promotionError.value=promotionController().status(viewer,work).state==='unknown'?'另存结果未知，请明确核对原提案；不会重发。':'未接受另存，请核对已保存的工作副本及模块库。'
 }finally{
   scope.stop();templateWorkWriting.value=false
   if(workEpoch===epoch)workBusy.value=false
   promotionPulse.value++
 }
}
async function proveTemplatePromotion(e){
 if(e.isTrusted!==true||!templatePanelOpen.value||!workOpen.value||!templateViewer.value||closeFrozen.value||workBusy.value||templateCreateWriting.value||
    promotionController().status(templateViewer.value,workValue.value).state!=='unknown')return
 const viewer=templateViewer.value,epoch=++workEpoch,scope=workingScope(viewer,epoch)
 workBusy.value=true;promotionNotice.value='';promotionError.value=''
 try{
   const result=await promotionController().proof(viewer,scope.current)
   if(scope.current()){
     if(result)promotionNotice.value='已核对原另存结果。返回画布后手动刷新模块库，再按需添加。'
     else promotionError.value='未找到原提案的已提交模块；未知状态保留，不会重发。'
   }
 }catch{if(scope.current())promotionError.value='另存核对结果未确认，保留未知状态。'}
 finally{scope.stop();if(workEpoch===epoch)workBusy.value=false;promotionPulse.value++}
}

// Explicit top-level same-origin replacement. Reuse the existing mutation
// gate and workspace recovery map; no new ordinary canvas or RAF watcher.
const replaceReadbackNotice='同源实例替换结果待核对。请明确重新读取；不会重发。'
function replacementIntent(){const r=moveTargetBlocked.get(active.value);return r?.kind==='template-replace'?r:null}
function replaceIdle(allowBlocked=false,ownBusy=false){
 const a=authoringAdmission.snapshot()
 return Boolean(canAuthor&&libraryConfigured.value&&graph.value&&active.value&&!closeFrozen.value&&!projectionDisposed&&!document.hidden&&
    page.value==='graph'&&!browsing.value&&!composing.value&&(!busy.value||ownBusy)&&!gestureSaving.value&&!gestureFault.value&&!gestures.pending()&&!gestures.blocked()&&
    !findGestureActive()&&!annotationDraft.value&&!batchProposal.value&&!frameSaving&&!Object.keys(fieldDrafts.value).length&&
    !frameBlocked.has(active.value)&&!batchUnknown.has(active.value)&&!topologyBlocked.value.has(active.value)&&!edgeDisconnectBlocked.has(active.value)&&
    !clipboardBlocked.has(active.value)&&!clipboardCopyPending.value&&!nodeMenu.value&&!canvasFind.value&&!focusResizing.value&&
    (!currentMoveBlocked.value||allowBlocked&&replacementIntent())&&!a.ordinaryWrites&&(allowBlocked||!a.ordinaryUnknown))
}
function rootSourceMatches(viewer){
 const o=viewer?.entry.origin
 if(!o||o.path.length!==1||active.value!==o.workspace||host.value!==o.host||selected.value!==o.path[0]||
    !sameJson(composeIds.value,o.path)||!graph.value?.nodes.some(n=>n.id===o.path[0]&&n.ref===o.ref))return false
 return graph.value.composites.some(m=>m.module_id+'@'+m.version===o.ref&&m.sha256===o.sha256)
}
function replaceBasis(){
 return {workspace:active.value,selected:selected.value,ids:[...composeIds.value],checkpoint:{graph:lastSaved,layout:lastLayout},
   state:{api:1,host:host.value,revision:revision.value,graph:graph.value,layout:layout.value,canUndo:canUndo.value,canRedo:canRedo.value,
     modules:rootSpecs.value,embedded:embeddedModules.value,moduleLibraryConfigured:libraryConfigured.value}}
}
function replacementChosen(){
 const v=templateViewer.value,w=workValue.value
 return Boolean(templatePanelOpen.value&&workOpen.value&&v&&w&&!workBusy.value&&!workReadBlocked.value&&!templateCreateWriting.value&&replaceIdle()&&
    rootSourceMatches(v)&&workState.value!=='unknown'&&templateDrafts.state(templateOriginKey(v.entry.origin))!=='unknown'&&
    !w.eligible.some(row=>workBufferFor(row))&&promotionController().witness(v,w))
}
const replaceAvailable=computed(()=>{
 replacePulse.value;promotionPulse.value
 return replacementChosen()&&replacementController().available(templateViewer.value,workValue.value,{workspace:active.value})
})
const replaceReverify=computed(()=>{
 replacePulse.value;promotionPulse.value
 return replacementChosen()&&promotionController().witness(templateViewer.value,workValue.value)?.revision!==workValue.value.revision
})
const replaceStatus=computed(()=>{
 if(!templatePanelOpen.value||!workOpen.value||!templateViewer.value)return {state:'ready'}
 replacePulse.value
 const entry=templateViewer.value.entry,pending=moveTargetBlocked.get(entry.origin.workspace)
 if(pending?.kind==='template-replace'&&pending.id===entry.id&&pending.snapshotSha256===entry.snapshot_sha256)return {state:'unknown',ref:pending.ref}
 const result=replaceReceipts.get(workKey(templateViewer.value))
 return result?{state:'saved',ref:result.ref}:{state:'ready'}
})
const replaceProofAvailable=computed(()=>{
 const v=templateViewer.value,r=replacementIntent()
 return Boolean(templatePanelOpen.value&&workOpen.value&&v&&r&&r.id===v.entry.id&&r.snapshotSha256===v.entry.snapshot_sha256&&
    !workBusy.value&&!templateCreateWriting.value&&replaceIdle(true))
})
// Lifetime is only the explicit preview/commit/readback. Changes, even
// away-and-back, permanently retire this exact view.
function captureReplaceScope(viewer=null,epoch=null,allowBlocked=false,ownBusy=false){
 const state=compositeScopeState(),ids=[...state.ids],point={...state.pan},specs=embeddedModules.value,
   work=workValue.value,editor=viewer?workingScope(viewer,epoch):null
 let retired=false,stopped=false
 const retire=()=>{retired=true}
 const stopWatch=watch([graph,active,host,revision,detail,layout,rootSpecs,embeddedModules,page,workspace,viewport,closeFrozen,composing,
   annotationDraft,batchProposal,gestureSaving,gestureFault,templatePanelOpen,templateViewer,workOpen,workValue,selected,
   ()=>[...composeIds.value],zoom,()=>[pan.value.x,pan.value.y],()=>Object.entries(fieldDrafts.value)],retire,{flush:'sync'})
 const hidden=()=>{if(document.hidden)retire()}
 document.addEventListener('visibilitychange',hidden)
 const current=()=>{
   const now=compositeScopeState()
   return !retired&&!stopped&&(!editor||editor.current()&&workValue.value===work)&&replaceIdle(allowBlocked,ownBusy)&&
     embeddedModules.value===specs&&['workspace','host','revision','graph','rootGraph','rootSpecs','detail','depth','root','viewport','layout','page','pageEpoch','cameraEpoch','zoom','pan','selected','drafts'].every(k=>state[k]===now[k])&&
     sameJson(ids,now.ids)&&point.x===now.pan.x&&point.y===now.pan.y
 }
 return {current,stop(){if(stopped)return;stopped=true;stopWatch();editor?.stop();document.removeEventListener('visibilitychange',hidden)}}
}
function syncReplacementBlock(id){
 const record=replacementController().intent(id)
 if(record)moveTargetBlocked.set(id,record)
 else if(moveTargetBlocked.get(id)?.kind==='template-replace')moveTargetBlocked.delete(id)
 replacePulse.value++
}
function recordReplacement(key,ref){
 if(replaceReceipts.has(key)||replaceReceipts.size<64)replaceReceipts.set(key,{ref})
}
async function reverifyTemplateReplace(e){
 if(e.isTrusted!==true||!replaceReverify.value||!replacementChosen())return
 const viewer=templateViewer.value,work=workValue.value,epoch=++workEpoch,scope=captureReplaceScope(viewer,epoch)
 workBusy.value=true;replaceNotice.value='';replaceError.value=''
 try{
   await promotionController().confirmCurrent(viewer,work,scope.current)
   if(scope.current())replaceNotice.value='已重新核对当前工作副本对应的本地模块，可以替换原实例。'
 }catch{if(scope.current())replaceError.value='本地模块重新核对未通过，未提交替换。'}
 finally{scope.stop();if(workEpoch===epoch)workBusy.value=false;promotionPulse.value++;replacePulse.value++}
}
async function replaceTemplateInstance(e){
 if(e.isTrusted!==true||!replaceAvailable.value||!replacementChosen())return
 cameraMotion.flush()
 const viewer=templateViewer.value,work=workValue.value,basis=replaceBasis()
 if(!captureReplacementBasis(viewer,basis))return
 const id=basis.workspace,epoch=++workEpoch,scope=captureReplaceScope(viewer,epoch)
 workBusy.value=true;templateWorkWriting.value=true;replaceNotice.value='';replaceError.value=''
 try{
   const record=await replacementController().replace(viewer,work,basis,scope.current)
   if(replacementController().adopt(record,scope.current,state=>{
     scope.stop();stateToGraph(state,id,false,true);plan.value=null
     recordReplacement(workKey(viewer),record.expected.request.ref)
     replaceNotice.value='原实例已替换，节点 ID、参数、连线与布局保留；返回画布可撤销。'
     notice.value='同源实例已替换，可撤销。'
   }))return
 }catch{
   if(scope.current())replaceError.value=replacementController().blocked(id)?replaceReadbackNotice:'替换预览未确认，未提交替换。'
 }finally{
   syncReplacementBlock(id);scope.stop();templateWorkWriting.value=false
   if(workEpoch===epoch)workBusy.value=false
 }
}
async function proveTemplateReplace(e,overlay=false){
 if(e?.isTrusted!==true||!replacementIntent()||templateCreateWriting.value||!replaceIdle(true)||
    overlay&&!replaceProofAvailable.value||!overlay&&templatePanelOpen.value)return
 const intent=replacementIntent(),id=intent.workspace,viewer=overlay?templateViewer.value:null,epoch=overlay?++workEpoch:null,
   scope=captureReplaceScope(viewer,epoch,true,!overlay)
 if(overlay){workBusy.value=true;replaceNotice.value='';replaceError.value=''}else busy.value=true
 function say(message,failed=false){
   if(overlay){if(failed)replaceError.value=message;else replaceNotice.value=message}
   else notice.value=message
 }
 try{
   const result=await replacementController().readback(id,scope.current,state=>{
     scope.stop();stateToGraph(state,id,false,true);plan.value=null
     recordReplacement(JSON.stringify([intent.id,intent.snapshotSha256]),intent.ref)
     say('已核对替换结果；不会重发。可返回画布撤销。')
   })
   if(scope.current()&&result!=='matched')say(result==='unchanged'?'当前尚未观察到提交，仍保留未知状态；不会重发。':'读取结果与原替换不匹配，仍保留阻断；不会重发。',true)
 }catch{if(scope.current())say('尚未确认原提交，保留原画布及阻断状态；不会重发。',true)}
 finally{syncReplacementBlock(id);scope.stop();if(overlay){if(workEpoch===epoch)workBusy.value=false}else busy.value=false}
}

const appearance=useAppearance({request:canAuthor?requestAuthoring:null,isFrozen:()=>closeFrozen.value})
const {theme,quality,disabled:appearanceDisabled,notice:appearanceNotice,loading:appearanceLoading}=appearance
const unsubscribeCloseAdmission=authoringAdmission.subscribeFrozen(value=>{closeFrozen.value=value})
const hardBusy=computed(()=>busy.value||gestureFault.value||closeFrozen.value)
// Only an actual admitted template CREATE blocks competing ordinary edits.
// Keep read-only navigation, selection display and camera movement independent.
const mutationBusy=computed(()=>hardBusy.value||templateCreateWriting.value)
const wireWaitNotice='正在保存刚才的画布位置，完成后可继续连线或添加节点。'
function waitForWire(event){
 // Only a deliberate attempt to begin a structural operation receives feedback.
 // Do not keep a pointer event to replay after an asynchronous checkpoint.
 if(!gestureSaving.value||gestureFault.value)return false
 event?.preventDefault()
 notice.value=wireWaitNotice
 return true
}
function canvasKeyClick(e){
 if(e.detail===0&&e.target?.closest?.('[data-port-id]')&&waitForWire(e))return
 wire.value?.keyClick(e)
}
// A move with an unknown/exact-but-detached ACK leaves the old graph inert
// until an explicit authoritative read; no optimistic edit or automatic retry.
const moveTargetBlocked=reactive(new Map())
const currentMoveBlocked=computed(()=>moveTargetBlocked.has(active.value))
let movePageEpoch=0
const moveReadbackNotice='请先重新读取并核对上次连线目标移动结果。'
const blockedReadbackNotice=computed(()=>replacementIntent()?replaceReadbackNotice:moveReadbackNotice)
const viewEditable=()=>Boolean(canAuthor&&graph.value&&!hardBusy.value&&!currentMoveBlocked.value&&!browsing.value&&!composing.value&&page.value==='graph')
const editable=(visual=false)=>viewEditable()&&!templateCreateWriting.value
const gridSnap=ref(false)
const selection=useCanvasSelection({graph,selected,viewport,workspace,zoom,edges,editable,snapEnabled:()=>gridSnap.value,
 preview:()=>!canAuthor&&page.value==='graph',commit:saveOps,measure:scheduleEdges,notice,groupScope:captureGroupScope,currentGroupScope,sameGroupGraphScope,
 headerScope:captureNodeHeaderScope,currentHeaderScope:currentNodeHeaderScope,sameHeaderGraphScope:sameNodeHeaderGraphScope,
 nodeSelectionScope:captureNodeSelectionScope,sameNodeSelectionScope})
// A native group-title drag snapshots exact structural and camera identity,
// not the revision: a prior position-only queue ACK may advance the revision
// while this next gesture continues on the same graph/projection.
function groupDragAllowed(){
 return editable()&&!drag&&!panning.value&&!annotationMoving.value&&!nudgePreview.active()&&!libraryDrag.active()&&
   !annotationDraft.value&&!nodeMenu.value&&!canvasFind.value&&!spaceArmed.value&&!spaceDragging.value&&!pendingPort.value&&!wire.value?.interactionActive
}
function captureGroupScope(group,element){
 if(!groupDragAllowed()||!viewport.value?.contains(element)||!element?.isConnected||
    !layout.value.groups.includes(group)||!projectionCurrent()&&!refreshGraphProjection())return null
 return {group,element,ids:Object.freeze([...group.nodeIds]),layout:layout.value,graph:graph.value,nodes:graph.value.nodes,
   edges:edges.value,workspace:active.value,host:host.value,root:workspace.value,viewport:viewport.value,
   cameraEpoch,zoom:zoom.value,pan:pan.value}
}
function sameGroupGraphScope(scope){
 return scope.graph===graph.value&&scope.workspace===active.value&&scope.host===host.value&&scope.root===workspace.value
}
function currentGroupScope(scope){
 return groupDragAllowed()&&sameGroupGraphScope(scope)&&scope.layout===layout.value&&layout.value.groups.includes(scope.group)&&
   scope.nodes===graph.value.nodes&&scope.edges===edges.value&&scope.viewport===viewport.value&&
   scope.element.isConnected&&scope.viewport.contains(scope.element)&&scope.cameraEpoch===cameraEpoch&&scope.zoom===zoom.value&&
   scope.pan===pan.value&&projectionCurrent()&&scope.group.nodeIds.length===scope.ids.length&&
   scope.group.nodeIds.every((id,i)=>id===scope.ids[i])
}
// Selection rollback authority is independent of camera/position and an
// already-admitted previous position ACK. No geometry read or frame dependency.
function captureNodeSelectionScope(){
 return {graph:graph.value,root:workspace.value,view:viewport.value,workspace:active.value,host:host.value,
   page:page.value,layer:detail.value,pageEpoch:movePageEpoch}
}
function sameNodeSelectionScope(scope){
 return Boolean(scope&&scope.graph===graph.value&&scope.root===workspace.value&&scope.view===viewport.value&&
   scope.workspace===active.value&&scope.host===host.value&&scope.page===page.value&&scope.layer===detail.value&&scope.pageEpoch===movePageEpoch)
}
// A pending-only release borrows the existing node actor; like group moves it
// must survive a prior position-only ACK without accepting a changed canvas.
function captureNodeHeaderScope(id,e){
 if(!groupDragAllowed()||clipboardSpaceHeld||!projectionCurrent())return null
 const binding=headerBinding(id,e,workspace.value,viewport.value),node=graph.value?.nodes.find(n=>n.id===id)
 if(!binding||!node)return null
 const geometry=headerViewportGeometry(binding.view)
 if(!geometry)return null
 return {...binding,node,ref:node.ref,graph:graph.value,workspace:active.value,host:host.value,
   cameraEpoch,zoom:zoom.value,pan:pan.value,geometry}
}
function sameNodeHeaderGraphScope(scope){
 return Boolean(scope&&page.value==='graph'&&!browsing.value&&!composing.value&&scope.graph===graph.value&&
   scope.workspace===active.value&&scope.host===host.value&&scope.root===workspace.value&&scope.view===viewport.value&&
   graph.value.nodes.includes(scope.node)&&scope.node.ref===scope.ref&&validHeaderBinding(scope))
}
function currentNodeHeaderScope(scope){
 return groupDragAllowed()&&!clipboardSpaceHeld&&sameNodeHeaderGraphScope(scope)&&projectionCurrent()&&
   scope.cameraEpoch===cameraEpoch&&scope.zoom===zoom.value&&scope.pan===pan.value&&sameHeaderViewportGeometry(scope.geometry,scope.view)
}
const {ids:composeIds,marqueeState}=selection
// Session-only display option. With the default off, neither the filter nor
// the active wire projection/selection token subscribes to structural state.
const onlySelectedWires=ref(false)
const focusWires=computed(()=>onlySelectedWires.value&&composeIds.value.length>0&&!composing.value)
const activeWireVisibility=computed(()=>focusWires.value?wire.value?.visibilityScope:null)
const wireVisibilityToken=computed(()=>{
 if(!onlySelectedWires.value)return null
 return Object.freeze({selection:composeIds.value,effective:focusWires.value,selectedKey:selectedEdge.value?.key||'',
   pendingId:pendingPort.value?.id||'',active:activeWireVisibility.value})
})
// Accept a native edge event only while its exact visual row remains
// admitted. The default all mode bypasses the extra membership check.
function currentVisibleWire(line){
 if(!focusWires.value)return true
 const scope=wireVisibilityToken.value
 return Boolean(line&&scope&&relatedCanvasEdges(edges.value,new Set(scope.selection),scope.pendingId,scope.selectedKey,scope.active).includes(line))
}
const wireVisibilityTarget=el=>Boolean(el?.matches?.('[data-testid="wire-visibility-toggle"]'))
const wireVisibilityBlocked=computed(()=>Boolean(!graph.value||page.value!=='graph'||hardBusy.value||gestureSaving.value||gestures.pending()||frameSaving||composing.value||
 selection.active()||panning.value||annotationMoving.value||keyboardOffset.value||libraryDragActive.value||spaceArmed.value||spaceDragging.value||
 pendingPort.value||wire.value?.interactionActive||annotationDraft.value||nodeMenu.value||canvasFind.value||clipboardCopyPending.value||
 batchProposal.value||Object.keys(fieldDrafts.value).length||frameOutputUnavailable.value||topologyBlocked.value.has(active.value)||edgeDisconnectBlocked.has(active.value)||
 clipboardBlocked.has(active.value)||authoringAdmission.snapshot().ordinaryUnknown||authoringAdmission.snapshot().ordinaryWrites))
function toggleWireVisibility(event){
 const admission=authoringAdmission.snapshot()
 if(event.isTrusted!==true||event.ctrlKey||event.metaKey||event.altKey||event.shiftKey||wireVisibilityBlocked.value||document.hidden||findGestureActive()||gestures.pending()||frameSaving||
    edgeDisconnectBlocked.has(active.value)||clipboardBlocked.has(active.value)||admission.ordinaryUnknown||admission.ordinaryWrites||
    document.activeElement?.closest?.('input,textarea,select,[contenteditable=true],[role=combobox]')||viewport.value?.querySelector('[role=dialog],dialog'))return
 onlySelectedWires.value=!onlySelectedWires.value
}

// Focus mode is intentionally only a session presentation preference. Keep
// the panel instances mounted so an explicit restore retains their state.
const canvasFocus=ref(false),focusResizing=ref(false)
const focusToggleTarget=el=>Boolean(el?.closest?.('[data-testid="canvas-focus-toggle"]'))
const focusResizeBlocked=computed(()=>Boolean(!graph.value||!workspace.value||!viewport.value||page.value!=='graph'||focusResizing.value||
 busy.value||closeFrozen.value||gestureSaving.value||frameSaving||selection.active()||panning.value||annotationMoving.value||keyboardOffset.value||
 libraryDragActive.value||spaceArmed.value||spaceDragging.value||pendingPort.value||wire.value?.interactionActive||
 annotationDraft.value||nodeMenu.value||canvasFind.value||clipboardCopyPending.value||authoringAdmission.snapshot().ordinaryWrites))
// Entering hides recovery UI, so it has the full ordinary edit/draft gate.
// Restoring does not discard drafts or resolve unknown outcomes; keep that
// recovery route available after a failed write (including a gesture fault).
const focusToggleBlocked=computed(()=>focusResizeBlocked.value||(!canvasFocus.value&&(wireVisibilityBlocked.value||composing.value)))
function focusToggleAllowed(){
 const admission=authoringAdmission.snapshot()
 return Boolean(!focusToggleBlocked.value&&!document.hidden&&!findGestureActive()&&!clipboardSpaceHeld&&!frameSaving&&
 !admission.frozen&&!admission.ordinaryWrites&&!viewport.value?.querySelector('[role=dialog],dialog')&&
 (canvasFocus.value||(!gestures.pending()&&!edgeDisconnectBlocked.has(active.value)&&!clipboardBlocked.has(active.value)&&!admission.ordinaryUnknown&&
 !document.activeElement?.closest?.('input,textarea,select,[contenteditable=true],[role=combobox]'))))
}
function focusScope(){
 return {graph:graph.value,active:active.value,host:host.value,detail:detail.value,revision:revision.value,page:page.value,
 root:workspace.value,viewport:viewport.value,epoch:cameraEpoch,zoom:zoom.value,pan:pan.value,mode:canvasFocus.value}
}
async function toggleCanvasFocus(event){
 if(event.isTrusted!==true||event.isComposing||event.ctrlKey||event.metaKey||event.altKey||event.shiftKey||!focusToggleAllowed())return
 cameraMotion.flush()
 const view=viewport.value,anchor=focusCameraAnchor({width:view.clientWidth,height:view.clientHeight},pan.value,zoom.value)
 if(!anchor)return
 // This is a camera intent, not a workflow operation. Retire old camera
 // intents immediately, even if the next DOM tick no longer has this scope.
 cameraEpoch++;focusResizing.value=true;canvasFocus.value=!canvasFocus.value
 const scope=focusScope()
 try{
   await nextTick()
   if(closeFrozen.value||document.hidden||findGestureActive()||!view.isConnected||!sameFocusCameraScope(scope,focusScope()))return
   const next=focusCameraPan(anchor,{width:view.clientWidth,height:view.clientHeight})
   if(next)pan.value=next
 }finally{focusResizing.value=false}
}

const canFocusVisual=()=>viewEditable()&&!pendingPort.value&&!wire.value?.interactionActive&&!annotationDraft.value
const canArrangeVisual=()=>canFocusVisual()&&!templateCreateWriting.value
const arrangementLocked=()=>selection.active()||panning.value||annotationMoving.value
const canArrange=()=>canArrangeVisual()&&!arrangementLocked()
const canDeleteSelection=()=>Boolean(canArrange()&&composeIds.value.length&&!gestureSaving.value&&!gestures.pending()&&!nudgePreview.active()&&!libraryDragActive.value&&!libraryDrag.active()&&!viewport.value?.querySelector('[role=dialog],dialog'))
function deleteSelectedNodes(){
 if(!canDeleteSelection())return
 const ids=[...composeIds.value]
 saveOps([{kind:'remove-many',ids}])
}
import {createCanvasKeyboard,selectionCamera} from './canvasKeyboard.js'
import {isReadonlyFocusKey,isReadonlyFocusClick} from './readonlyCanvasFocus.js'
function cameraForNodes(ids,fixedZoom=null){
 if(!workspace.value||!viewport.value||!ids.length)return null
 const rect=viewport.value.getBoundingClientRect()
 return selectionCamera(measureSelection(workspace.value,graph.value.nodes,ids,zoom.value),rect.width,rect.height,fixedZoom)
}
function applyFocusCamera(camera){if(gridSnap.value&&selection.active())return;libraryDrag.cancel();cameraEpoch++;pan.value=camera.pan;zoom.value=camera.zoom;viewport.value.focus({preventScroll:true})}
function focusSelection(){
 if(!canFocusVisual()||arrangementLocked()||!workspace.value||!viewport.value||!composeIds.value.length)return
 try{const camera=cameraForNodes(composeIds.value);if(camera)applyFocusCamera(camera)}catch(e){notice.value=e.message}
}
// Read-only inspection can frame its confirmed current layer without ever
// passing an edit/arrangement gate or invoking the keyboard mutation actor.
function readonlyFocusScope(){
 return {root:workspace.value,viewport:viewport.value,nodes:graph.value?.nodes,selected:selected.value}
}
function readonlyFocusAvailable(){
 const layer=detail.value
 return Boolean(layer&&Array.isArray(layer.path)&&layer.path.length>0&&layer.path.length===detailStack.length&&
   layer.revision===revision.value&&graph.value&&workspace.value?.parentElement===viewport.value&&
   projectionCurrent()&&!templatePanelOpen.value&&!templateCreateWriting.value&&!keyboardOffset.value&&compositeInspectionIdle())
}
function focusReadonlySelection(){
 if(!readonlyFocusAvailable()||!composeIds.value.length)return
 try{
   cameraMotion.flush()
   const scope=focusScope(),ids=composeIds.value,id=selected.value
   const camera=cameraForNodes(ids)
   if(camera&&sameFocusCameraScope(scope,focusScope())&&ids===composeIds.value&&id===selected.value&&readonlyFocusAvailable())applyFocusCamera(camera)
 }catch(e){notice.value=e.message}
}
import {createNudgePreview,snapshot,position} from './canvasMotion.js'
import {isSpace,plainSpace,primaryLeft,createSpaceClickGuard} from './spacePan.js'
import {createPanCoalescer,normalPanEndpoint,trustedPrimaryMouse} from './cameraMotion.js'
const nudgePreview=createNudgePreview(()=>snapshot(graph.value.nodes,edges.value,composeIds.value))
const keyboardOffset=ref('')
const keyboard=createCanvasKeyboard({
 allowed:e=>e.target===viewport.value&&document.activeElement===viewport.value&&(e.key.toLowerCase()==='f'?canFocusVisual()&&!arrangementLocked():canArrange())&&!viewport.value.querySelector('[role=dialog]'),
 ids:()=>composeIds.value,commit:saveOps,focus:focusSelection,remove:deleteSelectedNodes,canRemove:canDeleteSelection,
 changed:offset=>{nudgePreview.update(offset);if(!offset)nextTick(scheduleEdges);keyboardOffset.value=offset?`微移 ΔX ${offset.dx} · ΔY ${offset.dy} · 松开方向键保存 · Esc 取消`:''}
})
watch([graph,composeIds,active,page,browsing,busy,composing,annotationDraft,gestureFault],keyboard.cancel,{flush:'sync'})
// Context menu is view-only state over the existing selection and command
// controllers. Capture exact selection and revision, recheck on activation.
const nodeMenu=ref(null)
let nodeMenuGroupEditor=null
function closeNodeMenu(restore=false){
 const previous=nodeMenu.value;if(!previous)return
 nodeMenu.value=null
 if(restore)nextTick(()=>{
   if(page.value!=='graph'||active.value!==previous.workspace)return
   const article=restore===true&&previous.returnArticle&&workspace.value?
     [...workspace.value.querySelectorAll('article[data-node-id]')].find(e=>e.dataset.nodeId===previous.id):null
   ;(article||viewport.value)?.focus({preventScroll:true})
 })
}
function menuEligible(){return canArrange()&&!gestureSaving.value&&!gestures.pending()&&!nudgePreview.active()&&!libraryDrag.active()&&!viewport.value?.querySelector('[role=dialog],dialog')}
function contextNode(e,keyboard=false){
 if(!e.isTrusted||!viewport.value||!menuEligible())return
 if(!keyboard&&e.target?.closest('input,textarea,button,select,label,a,[contenteditable=true],[data-port-id],[role=dialog],dialog,[role=menu]'))return
 const returnArticle=keyboard&&e.target?.matches?.('article[data-node-id]')
 const id=keyboard?(returnArticle?e.target.dataset.nodeId:selected.value):e.target?.closest('article[data-node-id]')?.dataset.nodeId
 const n=graph.value?.nodes.find(n=>n.id===id);if(!n)return
 e.preventDefault();e.stopPropagation();cameraMotion.flush();keyboardOffset.value='';wire.value?.cancel()
 if(!composeIds.value.includes(id))selection.only(id);else selection.set(composeIds.value,id)
 const r=viewport.value.getBoundingClientRect(),anchor=keyboard?[...workspace.value.querySelectorAll('article[data-node-id]')].find(a=>a.dataset.nodeId===id)?.getBoundingClientRect():null
 const point={x:keyboard?(anchor?anchor.left-r.left+12:r.width/2):e.clientX-r.left,y:keyboard?(anchor?anchor.top-r.top+24:r.height/2):e.clientY-r.top}
 nodeMenu.value={id,ids:[...composeIds.value],graph:graph.value,workspace:active.value,revision:revision.value,point,returnArticle,items:[
 ...(composeIds.value.length===1&&isComposite(n)?[{id:'open',label:'进入复合节点'}]:[]),
 {id:'focus',label:'聚焦选区',shortcut:'F'},
 {id:'copy',label:'复制到工作流剪贴板',shortcut:'Ctrl+C',keyShortcut:'Control+C',title:'保存选区快照，不修改草稿；Ctrl+V 粘贴到同 DCC 工作流',disabled:!clipboardMenuEligible()},
 {id:'duplicate',label:'克隆选区',shortcut:'Ctrl+D',keyShortcut:'Control+D',title:'立即创建副本，仅保留选区内部连线，不替换工作流剪贴板'},
 ...canvasChainMenuItems(graph.value,composeIds.value),
 {id:'group',label:'创建分组'},{id:'delete',label:'删除选区',shortcut:'Del'}]}
}
async function invokeNodeMenu(action,e){
 const menu=nodeMenu.value
 if(!menu||!e.isTrusted||!menu.items.some(item=>item.id===action&&!item.disabled))return
 const chainAction=action==='select-upstream'||action==='select-downstream'
 if(chainAction&&(menu.graph!==graph.value||menu.id!==selected.value||!menu.ids.includes(menu.id))){closeNodeMenu();return}
 closeNodeMenu(['delete','duplicate','copy','select-upstream','select-downstream'].includes(action)?'viewport':false)
 if(!menuEligible()||menu.workspace!==active.value||menu.revision!==revision.value||JSON.stringify(menu.ids)!==JSON.stringify(composeIds.value))return
 const n=graph.value.nodes.find(n=>n.id===menu.id);if(!n)return
 if(action==='open'&&menu.ids.length===1&&isComposite(n))enterComposite(n)
 else if(action==='focus')focusSelection()
 else if(action==='copy'){if(clipboardMenuEligible())copySelectedNodes()}
 else if(action==='duplicate')selection.duplicate()
 else if(action==='select-upstream'||action==='select-downstream'){
   if(menu.graph!==graph.value)return
   const ids=resolveCanvasChainSelection(graph.value,menu.ids,action)
   if(ids)selection.set(ids,menu.id)
 }
 else if(action==='group'){
   await openAnnotation('group')
   if(annotationDraft.value?.type==='group'&&!annotationDraft.value.existing&&active.value===menu.workspace)
     nodeMenuGroupEditor={id:annotationDraft.value.id,workspace:menu.workspace}
 }
 else if(action==='delete')deleteSelectedNodes()
}
// Find is a read-only projection of the current graph layer. Use a shallow
// capture so query typing cannot subscribe to live drag coordinates.
const canvasFind=shallowRef(null)
// Session-only view preference. No map projection or camera subscription off.
const minimapOpen=ref(false),minimapSnapshot=shallowRef(null)
const minimapTarget=el=>Boolean(el?.closest?.('.canvas-minimap,[data-testid="canvas-minimap-toggle"]'))
const minimapModel=computed(()=>{
 const s=minimapSnapshot.value
 return s&&s.graph===graph.value&&s.root===workspace.value&&s.viewport===viewport.value&&s.revision===revision.value&&s.host===host.value&&s.active===active.value?s:null
})
const minimapAllowed=computed(()=>Boolean(minimapOpen.value&&graph.value&&workspace.value&&viewport.value&&page.value==='graph'&&!hardBusy.value&&!composing.value&&!annotationDraft.value&&!gestureSaving.value&&!selection.active()&&!panning.value&&!annotationMoving.value&&!keyboardOffset.value&&!libraryDragActive.value&&!spaceArmed.value&&!spaceDragging.value&&!pendingPort.value&&!wire.value?.interactionActive&&!canvasFind.value&&!nodeMenu.value&&!clipboardCopyPending.value&&!Object.keys(fieldDrafts.value).length&&!frameOutputUnavailable.value&&!topologyBlocked.value.has(active.value)))
// DOM and plain actor checks occur on trusted click only, not camera render.
function minimapAvailable(){
 const admission=authoringAdmission.snapshot()
 return Boolean(graph.value&&workspace.value&&viewport.value&&page.value==='graph'&&!document.hidden&&!hardBusy.value&&!composing.value&&!annotationDraft.value&&!gestureSaving.value&&!gestures.pending()&&!findGestureActive()&&!canvasFind.value&&!nodeMenu.value&&!clipboardCopyPending.value&&!Object.keys(fieldDrafts.value).length&&!frameOutputUnavailable.value&&!topologyBlocked.value.has(active.value)&&!edgeDisconnectBlocked.has(active.value)&&!clipboardBlocked.has(active.value)&&!admission.ordinaryUnknown&&!admission.ordinaryWrites&&!document.activeElement?.closest?.('input,textarea,select,[contenteditable=true],[role=combobox]')&&!viewport.value.querySelector('[role=dialog],dialog'))
}
function closeMinimap(){const restore=document.activeElement?.closest?.('.canvas-minimap');minimapOpen.value=false;minimapSnapshot.value=null;if(restore)nextTick(()=>{if(document.activeElement===document.body&&page.value==='graph')viewport.value?.focus({preventScroll:true})})}
function minimapFits(view=viewport.value){return Boolean(view&&view.clientWidth>=272&&view.clientHeight>=175)}
function toggleMinimap(e){
 if(e.isTrusted!==true)return
 if(minimapOpen.value){closeMinimap();return}
 if(!minimapAvailable()||!minimapFits())return
 minimapOpen.value=true;scheduleEdges()
}
function navigateMinimap(point,model){
 const s=minimapModel.value
 if(!minimapOpen.value||!s||s.model!==model||!minimapAvailable()||!minimapFits()||s.size.width!==viewport.value.clientWidth||s.size.height!==viewport.value.clientHeight)return
 cameraMotion.flush()
 const next=minimapPan(point,zoom.value,s.size)
 if(!next)return
 cameraEpoch++;pan.value=next
}

const gridSnapToggleDisabled=computed(()=>!canAuthor||page.value!=='graph'||browsing.value||composing.value||hardBusy.value||gestureSaving.value||selection.active()||panning.value||annotationMoving.value||Boolean(keyboardOffset.value)||libraryDragActive.value||spaceArmed.value||spaceDragging.value||Boolean(pendingPort.value)||Boolean(wire.value?.interactionActive)||Boolean(annotationDraft.value))
function setGridSnap(e){if(e.isTrusted!==true||gridSnapToggleDisabled.value||findGestureActive()){e.target.checked=gridSnap.value;return}gridSnap.value=e.target.checked===true}
function findGestureActive(){return Boolean(drag||panning.value||selection.active()||annotationMoving.value||nudgePreview.active()||libraryDrag.active()||spaceArmed.value||spaceDragging.value||clipboardSpaceHeld||pendingPort.value||wire.value?.interactionActive)}
function findAvailable(){return Boolean(graph.value&&workspace.value&&viewport.value&&page.value==='graph'&&!hardBusy.value&&!gestureSaving.value&&!gestures.pending()&&!composing.value&&!annotationDraft.value&&!Object.keys(fieldDrafts.value).length&&!findGestureActive()&&!clipboardCopyPending.value&&!nodeMenu.value&&!viewport.value.querySelector('[role=dialog],dialog'))}
function sameFindScope(scope){return scope&&scope.graph===graph.value&&scope.workspace===active.value&&scope.host===host.value&&scope.revision===revision.value&&scope.detail===detail.value&&page.value==='graph'}
// Opt-in session-only. While folded, do not subscribe to graph structure
// or instantiate the inspector rows; no background calculation for this view.
const connectionsOpen=ref(false),connectionsView=ref('links')
const simpleConnectionViewEvent=e=>e.isTrusted===true&&!e.isComposing&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.shiftKey
function toggleConnections(e){if(simpleConnectionViewEvent(e)){connectionsOpen.value=!connectionsOpen.value;if(!connectionsOpen.value)connectionsView.value='links'}}
function chooseConnectionView(view,e){if(connectionsOpen.value&&simpleConnectionViewEvent(e)&&['links','ports'].includes(view))connectionsView.value=view}
const portOverview=computed(()=>{
 if(!connectionsOpen.value||connectionsView.value!=='ports'||!graph.value||page.value!=='graph'||composing.value||!current.value||!selectedSpec.value)return null
 return buildPortOverview(graph.value,current.value.id,selectedSpec.value,catalog.get(current.value.ref))
})
// Keep the structural rows independent of position changes and ACK revision.
// A new scope on an ACK invalidates pending native activation, not pagination.
const connectionOverview=computed(()=>{
 if(!connectionsOpen.value||connectionsView.value!=='links'||!graph.value||page.value!=='graph'||composing.value||!current.value||!selectedSpec.value)return null
 return buildConnectionOverview(graph.value,current.value.id,specFor)
})
const connectionScope=computed(()=>connectionOverview.value?Object.freeze({projection:connectionOverview.value,graph:graph.value,workspace:active.value,
 host:host.value,revision:revision.value,detail:detail.value,root:workspace.value,viewport:viewport.value}):null)
const connectionLocateReady=computed(()=>{
 if(!connectionOverview.value)return false
 const admission=authoringAdmission.snapshot()
 return Boolean(connectionOverview.value&&composeIds.value.length===1&&composeIds.value[0]===connectionOverview.value.sourceId&&
 workspace.value&&viewport.value&&!hardBusy.value&&!gestureSaving.value&&!gestures.pending()&&!frameSaving&&!selection.active()&&!panning.value&&!annotationMoving.value&&!keyboardOffset.value&&
 !libraryDragActive.value&&!spaceArmed.value&&!spaceDragging.value&&!pendingPort.value&&!wire.value?.interactionActive&&!canvasFind.value&&!nodeMenu.value&&!selectedEdge.value&&
 !clipboardCopyPending.value&&!annotationDraft.value&&!batchProposal.value&&!frameOutputUnavailable.value&&!topologyBlocked.value.has(active.value)&&!Object.keys(fieldDrafts.value).length&&
 !edgeDisconnectBlocked.has(active.value)&&!clipboardBlocked.has(active.value)&&!admission.ordinaryWrites&&!admission.ordinaryUnknown)
})
function connectionLocateAvailable(){
 const admission=authoringAdmission.snapshot()
 return Boolean(connectionLocateReady.value&&!document.hidden&&!findGestureActive()&&!gestures.pending()&&!frameSaving&&!edgeDisconnectBlocked.has(active.value)&&!clipboardBlocked.has(active.value)&&
 !admission.ordinaryWrites&&!admission.ordinaryUnknown&&!document.activeElement?.closest?.('input,textarea,select,[contenteditable=true],[role=combobox]')&&!viewport.value.querySelector('[role=dialog],dialog'))
}
function locateConnection(row,scope,event){
 if(event?.isTrusted!==true||event.isComposing||event.keyCode===229||event.ctrlKey||event.metaKey||event.altKey||event.shiftKey||!scope||scope!==connectionScope.value||!sameFindScope(scope)||
 scope.root!==workspace.value||scope.viewport!==viewport.value||!connectionLocateAvailable()||
 !sameConnectionRow(scope.projection,row,graph.value,selected.value))return
 try{
   cameraMotion.flush()
   const camera=cameraForNodes([row.peerId],zoom.value)
   if(!camera){notice.value='对端节点尺寸尚未就绪，请稍后重试。';return}
   // Measurement is synchronous; recheck the authority before explicit selection.
   if(scope!==connectionScope.value||!sameFindScope(scope)||!connectionLocateAvailable()||!sameConnectionRow(scope.projection,row,graph.value,selected.value))return
   selection.only(row.peerId);applyFocusCamera(camera)
 }catch(e){notice.value=e.message}
}

function closeCanvasFind(restore=false){
 const scope=canvasFind.value;if(!scope)return
 canvasFind.value=null
 if(restore)nextTick(()=>{
   if(!sameFindScope(scope)||canvasFind.value||closeFrozen.value||!viewport.value)return
   const focused=document.activeElement
   if(focused&&focused!==document.body&&focused!==viewport.value&&focused!==scope.returnFocus)return
   const source=scope.returnFocus
   ;(source?.isConnected&&viewport.value.contains(source)?source:viewport.value).focus({preventScroll:true})
 })
}
function openCanvasFind(e){
 if(canvasFind.value)return
 if(!findAvailable()){
   if(!hardBusy.value&&!gestureSaving.value&&!gestures.pending()&&!findGestureActive()&&Object.keys(fieldDrafts.value).length)notice.value='请先处理未应用参数，再查找节点。'
   return
 }
 // Flush only an idle camera; no ongoing gesture/barrier is ever cancelled.
 cameraMotion.flush()
 canvasFind.value={graph:graph.value,workspace:active.value,host:host.value,revision:revision.value,detail:detail.value,returnFocus:e.target,
   rows:indexCanvasNodes(graph.value.nodes,specFor,!browsing.value&&canAuthor?layout.value.groups:[])}
}
function chooseCanvasFind(id,e){
 const scope=canvasFind.value
 if(!e.isTrusted||!sameFindScope(scope)||!findAvailable()||!scope.rows.some(row=>row.id===id)||!graph.value.nodes.some(n=>n.id===id))return
 try{
   const camera=cameraForNodes([id]);if(!camera){notice.value='节点尺寸尚未就绪，请稍后重试';return}
   closeCanvasFind();selection.only(id);applyFocusCamera(camera)
 }catch(error){notice.value=error.message}
}
// Selection of a real Kit connection is separate from node selection. Only the
// exact four-tuple and current graph authority can become a disconnect; no
// SVG index, hover state, synthetic event or repeated key can write a draft.
const selectedEdge=shallowRef(null),edgeDisconnectBlocked=new Set()
const edgeAuthority=()=>({graph:graph.value,workspace:active.value,host:host.value,rev:revision.value})
function clearEdgeSelection(){if(selectedEdge.value)selectedEdge.value=null}
function edgeSelectionAvailable(){return Boolean(canArrange()&&!findGestureActive()&&!gestureSaving.value&&!gestures.pending()&&!clipboardCopyPending.value&&!nodeMenu.value&&!canvasFind.value&&!Object.keys(fieldDrafts.value).length&&!viewport.value?.querySelector('[role=dialog],dialog')&&!authoringAdmission.snapshot().ordinaryWrites)}
function selectCanvasEdge(line,event){
 if(!isEdgeSelectEvent(event,viewport.value)||!currentVisibleWire(line))return
 if(!edgeSelectionAvailable()){
   if(!hardBusy.value&&!gestureSaving.value&&!findGestureActive()&&Object.keys(fieldDrafts.value).length)notice.value='请先处理未应用参数，再选择连线。'
   return
 }
 const scope=captureEdgeSelection(line,edgeAuthority(),composeIds.value,selected.value)
 if(!scope)return
 // Clear the previous nodes before publishing the edge. The watcher below
 // invalidates an edge whenever any later node selection becomes active.
 selection.set([]);selectedEdge.value=scope;viewport.value.focus({preventScroll:true})
}
function edgeDraftsReady(){
 if(annotationDraft.value||Object.keys(fieldDrafts.value).length){
   notice.value='请先处理未应用的参数或标注，再修改连线。';return false
 }
 return true
}
async function disconnectScope(scope,keyboardSelection=false){
 const operation=disconnectEdgeOperation(scope,edgeAuthority())
 if(!operation||!edgeDraftsReady()||!edgeSelectionAvailable()||keyboardSelection&&composeIds.value.length)return
 if(edgeDisconnectBlocked.has(scope.workspace)){notice.value='上次断线结果未确认，请重新读取当前草稿并核对。';clearEdgeSelection();return}
 clearEdgeSelection()
 // Del and Inspector bind the exact same underlying edge and checkpoint. The
 // Inspector intentionally retains its selected target node.
 let admitted=false,verifyReceipt=null
 const guard=()=>{
   if(!edgeDraftsReady()||!edgeSelectionAvailable()||keyboardSelection&&composeIds.value.length||!sameEdgeSelection(scope,edgeAuthority()))return false
   verifyReceipt=createDisconnectReceiptVerifier(scope,edgeAuthority(),layout.value,{modules:rootSpecs.value,embedded:embeddedModules.value,moduleLibraryConfigured:libraryConfigured.value},{graph:lastSaved,layout:lastLayout})
   if(!verifyReceipt){notice.value='当前连接基线尚未确认，请重新读取草稿。';return false}
   admitted=true;return true
 }
 const saved=await saveOps([operation],{preserveCamera:true,guard,verifyDisconnectReceipt:state=>sameEdgeSelection(scope,edgeAuthority())&&verifyReceipt?.(state)===true})
 if(admitted&&!saved)edgeDisconnectBlocked.add(scope.workspace)
}
function deleteSelectedEdge(){return disconnectScope(selectedEdge.value,true)}
function canvasKeyDown(e){
 // Before the ordinary keyboard actor: Ctrl+F must not cancel a held
 // nudge/Space gesture. Consume only a genuine focused canvas shortcut.
 // A modifier's own keydown precedes Ctrl+F/Meta+F. Preserve the active
 // nudge or Space hold until the actual chord; other chords keep their
 // existing keyboard semantics (including modifier-held nudge release).
 if(e.isTrusted&&!e.isComposing&&e.keyCode!==229&&(e.key==='Control'||e.key==='Meta')&&e.target===viewport.value&&document.activeElement===viewport.value&&(nudgePreview.active()||spaceArmed.value||spaceDragging.value))return
 if(isCanvasFindKey(e,viewport.value,document.activeElement)){
   e.preventDefault();e.stopPropagation();if(!e.repeat)openCanvasFind(e);return
 }
 if(browsing.value&&isReadonlyFocusKey(e,readonlyFocusScope(),document.activeElement)){
   // Preserve an existing Space/drag/overlay: do not feed the read-only F
   // chord to the ordinary keyboard actor or disarm another gesture.
   if(readonlyFocusAvailable()){e.preventDefault();e.stopPropagation();if(!e.repeat)focusReadonlySelection()}
   return
 }
 if(e.key==='Escape'&&!e.isComposing&&e.keyCode!==229&&(spaceArmed.value||drag?.kind==='space')){
   cancelSpacePan();e.preventDefault();e.stopPropagation();return
 }
 if(selectedEdge.value&&isEdgeCommand(e,viewport.value,document.activeElement,'Escape')){clearEdgeSelection();e.preventDefault();e.stopPropagation();return}
 if(selectedEdge.value&&isEdgeCommand(e,viewport.value,document.activeElement,'Delete')){e.preventDefault();e.stopPropagation();if(!e.repeat)deleteSelectedEdge();return}
 if(plainSpace(e)&&e.target===viewport.value&&document.activeElement===viewport.value){
   if(spaceArmed.value||!e.repeat&&spacePanEligible()){
     spaceArmed.value=true;clipboardSpaceHeld=true;e.preventDefault();e.stopPropagation();return
   }
 }
 if(!isSpace(e)&&spaceArmed.value)spaceArmed.value=false
 if(!e.isComposing&&e.keyCode!==229&&(e.target===viewport.value||e.target?.matches?.('article[data-node-id]'))&&(e.key==='ContextMenu'||e.key==='F10'&&e.shiftKey)){
   contextNode(e,true);return
 }
 if(e.isTrusted&&e.target===viewport.value&&['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)&&!projectionCurrent()&&!refreshGraphProjection()){
   e.preventDefault();return
 }
 keyboard.down(e)
}
watch([graph,active,page,revision,composeIds,browsing,hardBusy,composing,annotationDraft,pendingPort],()=>closeNodeMenu(),{flush:'sync'})
watch(annotationDraft,(value,previous)=>{
 if(!nodeMenuGroupEditor||previous?.id!==nodeMenuGroupEditor.id||value)return
 const scope=nodeMenuGroupEditor;nodeMenuGroupEditor=null
 nextTick(()=>{if(active.value===scope.workspace&&page.value==='graph'&&!browsing.value&&!annotationDraft.value&&(!document.activeElement||document.activeElement===document.body||document.activeElement===viewport.value))viewport.value?.focus({preventScroll:true})})
})

function focusNodeCanvas(e){
 if(e.button===0&&canArrange()&&e.target.closest('article[data-node-id]')&&!e.target.closest('input,textarea,button,select,label,a,[contenteditable=true],[role=button],[data-port-id],[role=dialog],dialog'))viewport.value.focus({preventScroll:true})
 else if(browsing.value&&isReadonlyFocusClick(e,readonlyFocusScope())&&readonlyFocusAvailable())viewport.value.focus({preventScroll:true})
}
// Only an explicitly selected induced subgraph is laid out. A blocked
// prior arrangement has its own readback gate, not an automatic re-send.
const topologyBlocked=ref(new Set())
const topologyEligible=computed(()=>topologySelectionAvailable(graph.value,composeIds.value))
function topologyCanApply(){
 return Boolean(topologyEligible.value&&canArrange()&&!frameOutputUnavailable.value&&!topologyBlocked.value.has(active.value)&&!findGestureActive()&&
   !gestureSaving.value&&!gestures.pending()&&!clipboardCopyPending.value&&!nodeMenu.value&&!canvasFind.value&&
   !Object.keys(fieldDrafts.value).length&&workspace.value&&viewport.value&&projectionCurrent()&&!projectionIncomplete&&!viewport.value.querySelector('[role=dialog],dialog'))
}
function topologyAdoptable(scope){
 return scope.graph===graph.value&&scope.layout===layout.value&&scope.workspace===active.value&&scope.host===host.value&&
   scope.revision===revision.value&&!browsing.value&&!composing.value
}
function topologyScopeCurrent(scope){
 return topologyCanApply()&&topologyAdoptable(scope)&&scope.root===workspace.value&&scope.viewport===viewport.value&&
   scope.cameraEpoch===cameraEpoch&&scope.zoom===zoom.value&&scope.pan===pan.value&&scope.theme===theme.value&&scope.quality===quality.value&&
   projectionCurrent()&&!projectionIncomplete&&scope.edgeProjection===edges.value&&
   scope.size[0]===viewport.value.clientWidth&&scope.size[1]===viewport.value.clientHeight&&
   scope.ids.length===composeIds.value.length&&scope.ids.every((id,i)=>id===composeIds.value[i])
}
async function applyTopologyArrangement(){
 if(!topologyCanApply())return
 const scope={graph:graph.value,layout:layout.value,workspace:active.value,host:host.value,revision:revision.value,
   ids:Object.freeze([...composeIds.value]),root:workspace.value,viewport:viewport.value,cameraEpoch,zoom:zoom.value,pan:pan.value,
   theme:theme.value,quality:quality.value,edgeProjection:edges.value,size:[viewport.value.clientWidth,viewport.value.clientHeight]}
 if(!await gestureBarrier()||!topologyScopeCurrent(scope)){
   if(!closeFrozen.value)notice.value='画布状态尚未就绪或选区已改变，请重新排列。';return
 }
 try{
   const geometry=measureTopologyGeometry(scope.root,scope.graph,scope.layout,scope.ids,scope.zoom),{rows,obstacles}=geometry
   const ops=arrangeTopology(scope.graph,scope.ids,rows,obstacles)
   if(!ops.length)return
   const expected=createTopologyReceiptVerifier(scope,
     {graph:graph.value,layout:layout.value,workspace:active.value,host:host.value,revision:revision.value},
     {graph:lastSaved,layout:lastLayout},
     {modules:rootSpecs.value,embedded:embeddedModules.value,moduleLibraryConfigured:libraryConfigured.value},ops)
   if(!expected){notice.value='当前工作流排列基线尚未确认，未移动节点。';return}
   const guard=()=>{
     if(!topologyScopeCurrent(scope)){
       if(!closeFrozen.value&&active.value===scope.workspace)notice.value='画布状态或选区已改变，未提交排列。'
       return false
     }
     // A resize, font/theme layout, or changed obstacle after the barrier
     // invalidates the original plan. Recheck once, never secretly replan.
     try{
       const latest=measureTopologyGeometry(scope.root,scope.graph,scope.layout,scope.ids,scope.zoom)
       if(!sameTopologyGeometry(geometry,latest)||!topologyScopeCurrent(scope)){
         notice.value='节点或标注外框已改变，未提交排列，请重新选择此操作。';return false
       }
       return true
     }catch(e){notice.value='画布外框尚未就绪，未提交排列。'+e.message;return false}
   }
   await saveOps(ops,{preserveCamera:true,guard,verifyDisconnectReceipt:expected,topologyScope:scope})
 }catch(e){notice.value=e.message}
}
function applyArrangement(event){
 const mode=event.target.value;event.target.value=''
 if(mode===TOPOLOGY_ARRANGEMENT){if(event.isTrusted===true)applyTopologyArrangement();return}
 if(!canArrange()||!workspace.value)return
 try{
   const ops=arrangeNodes(measureSelection(workspace.value,graph.value.nodes,composeIds.value,zoom.value),mode)
   if(ops.length)saveOps(ops)
 }catch(e){notice.value=e.message}
}
function cancelCompose(){composing.value=false;composeName.value=''}
async function startCompose(){if(frameDraftWouldBeLost()||!await gestureBarrier()||frameDraftWouldBeLost())return;if(!canAuthor||busy.value||templateCreateWriting.value||browsing.value||!graph.value?.nodes.length)return;clearGesture();wire.value?.cancel();pendingPort.value=null;notice.value='';if(composeIds.value.length<2)selection.set([]);composeName.value='';composing.value=true}
async function expandCurrent(){
 if(!canAuthor||busy.value||templateCreateWriting.value||browsing.value||composing.value||!isComposite(current.value))return
 if(frameDraftWouldBeLost()||!await gestureBarrier()||frameDraftWouldBeLost())return
 if(!canAuthor||busy.value||templateCreateWriting.value||browsing.value||composing.value||!isComposite(current.value))return
 busy.value=true;notice.value='';plan.value=null
 const oldIds=new Set(graph.value.nodes.map(n=>n.id))
 try{
   const state=await requestAuthoring('expand',active.value,{revision:revision.value,id:current.value.id})
   const children=state.graph.nodes.filter(n=>!oldIds.has(n.id)).map(n=>n.id)
   stateToGraph(state,active.value);selection.set(children)
   notice.value='已展开一层，可独立编辑；原模块未修改，可撤销'
 }catch(e){notice.value=e.message}finally{busy.value=false}
}
async function commitCompose(){
 if(!composing.value||busy.value||templateCreateWriting.value||browsing.value||!composeIds.value.length||!composeName.value.trim())return
 if(frameDraftWouldBeLost()||!await gestureBarrier()||frameDraftWouldBeLost())return
 if(!composing.value||busy.value||templateCreateWriting.value||browsing.value||!composeIds.value.length||!composeName.value.trim())return
 busy.value=true;notice.value='';plan.value=null
 const oldIds=new Set(graph.value.nodes.map(n=>n.id))
 try{
   const state=await requestAuthoring('compose',active.value,{revision:revision.value,ids:composeIds.value,name:composeName.value})
   const created=state.graph.nodes.find(n=>!oldIds.has(n.id))
   stateToGraph(state,active.value);if(created)selection.only(created.id)
   notice.value='复合节点已封装并保存';nextTick(()=>fit(false))
 }catch(e){notice.value=e.message}finally{busy.value=false}
}
let lastSaved=null,lastLayout=null
let barrierActive=false
const gestures=(durableGestures?createDurableGestureQueue:createGestureQueue)({
 request:requestGestureAuthoring,
 capture:op=>capturePosition(graph.value,layout.value,op),
 readCheckpoint:()=>({workspace:active.value,host:host.value,revision:revision.value,graph:lastSaved,layout:lastLayout}),
 project:op=>{
   if(!editable())throw Error('当前画布不可编辑')
   if(op.kind==='translate'){
     const capture=snapshot(graph.value.nodes,edges.value,op.ids)
     applyPosition(graph.value,layout.value,op)
     position(capture,op.dx,op.dy)
   }else applyPosition(graph.value,layout.value,op)
   plan.value=null
 },
 ack:(state,id)=>{
   if(active.value!==id)throw Error('工作区已改变')
   lastSaved=copyGraph(state.graph);lastLayout=copyGraph(state.layout)
   revision.value=state.revision;canUndo.value=Boolean(state.canUndo);canRedo.value=Boolean(state.canRedo)
   for(const edge of edges.value)edge.revision=state.revision
 },
 changed:(count,fault,sessionId)=>{gestureCount.value=count;gestureFault.value=Boolean(fault);gestureSessionId.value=sessionId||null;if(fault)clearGesture();else if(!count&&notice.value===wireWaitNotice)notice.value=''},
 failed:(e,count)=>{notice.value=(count?'待保存手势已暂停（'+count+' 笔），请保留此窗口；':'')+e.message}
})
async function gestureBarrier(){
 if(barrierActive||gestureFault.value||busy.value||closeFrozen.value)return false
 if(libraryDrag.active()||selection.active()||annotationMoving.value||panning.value||nudgePreview.active()){
   notice.value='请先结束当前画布操作。';return false
 }
 if(!gestures.pending())return true
 const target={workspace:active.value,node:selected.value,ids:[...composeIds.value],page:page.value}
 barrierActive=true;busy.value=true
 try{
   if(!await gestures.barrier()||closeFrozen.value)return false
   if(target.workspace!==active.value||target.node!==selected.value||target.page!==page.value||
      JSON.stringify(target.ids)!==JSON.stringify(composeIds.value)){
     notice.value='操作目标已改变，请重新选择。';return false
   }
   return true
 }finally{barrierActive=false;busy.value=false}
}
function saveRecovery(){
 const a=document.createElement('a'),url=URL.createObjectURL(new Blob([JSON.stringify({schema:1,workspace:active.value,checkpointRevision:revision.value,unconfirmed:gestures.recovery()},null,2)],{type:'application/json'}))
 a.href=url;a.download=active.value+'-unconfirmed-gestures.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
// Internal future close context; no window event/IPC or production request
// invokes freeze. Keep the existing beforeunload behavior until the trusted
// Native CloseRequested handshake and explicit ordinary recovery UI exist.
const trustedCloseContext={
 readState:()=>classifyTrustedCloseState({
   workspace:active.value,revision:revision.value,durable:durableGestures,pending:gestures.recovery(),
   admission:authoringAdmission.snapshot(),
   active:libraryDrag.active()||selection.active()||Boolean(drag)||panning.value||annotationMoving.value||nudgePreview.active()||
     Boolean(pendingPort.value)||Boolean(wire.value?.interactionActive),
   busy:busy.value||barrierActive||favoriteBusy.value,
   drafts:workBuffers.size>0||Boolean(annotationDraft.value)||composing.value||Object.keys(fieldDrafts.value).length>0||Boolean(batchProposal.value)||batchUnknown.size>0||moveTargetBlocked.size>0,
   fault:gestures.blocked(),executionEnabled
 }),
 freeze:value=>authoringAdmission.freeze(value),
 drain:()=>gestures.barrier()
}
function warnClose(e){
 const state=trustedCloseContext.readState()
 if(workBuffers.size||authoringAdmission.snapshot().templateDraftInFlight||authoringAdmission.snapshot().templateDraftUnknown||state.pending||state.fault||moveTargetBlocked.size||frameSaving||frameBlocked.size||batchProposal.value||batchUnknown.size||ordinaryOutputUnavailable.value||unresolvedFrameDraft(fieldDrafts.value,graph.value,active.value,host.value)){e.preventDefault();e.returnValue=''}
}
async function switchPage(next){
 libraryDrag.cancel();selection.cancelGroup()
 // Passive panel navigation was always possible while the initial graph or a
 // regular service request loads. Only the new gesture lifecycle adds a gate.
 if(gestureFault.value||barrierActive||closeFrozen.value)return
 if(!gestures.pending()&&!selection.active()&&!annotationMoving.value&&!panning.value&&!nudgePreview.active()){
   page.value=next;return
 }
 if(await gestureBarrier())page.value=next
}

const copyGraph=value=>JSON.parse(JSON.stringify(value))
function stateToGraph(state,id,reset=false,preserveCamera=false,retainedFields=null){
  clearGesture(preserveCamera&&!reset&&id===active.value&&page.value==='graph');cancelCompose();annotationDraft.value=null;layout.value=state.layout||{groups:[],notes:[]};detail.value=null;detailStack.length=0;ordinaryPresentation.value=null;fieldDrafts.value=retainedFields||{};rootSpecs.value=state.modules||[];embeddedModules.value=state.embedded||[];libraryConfigured.value=Boolean(state.moduleLibraryConfigured);graph.value=copyGraph(state.graph);lastSaved=copyGraph(state.graph);lastLayout=copyGraph(layout.value);revision.value=state.revision;canUndo.value=Boolean(state.canUndo);canRedo.value=Boolean(state.canRedo);host.value=state.host;active.value=id
  selection.reconcile(reset)
  if(reset){zoom.value=1;pan.value={x:36,y:40};nextTick(()=>fit(false))}
}
// Layout-only receipts still carry the full authoritative graph. Preserve
// node/edge objects only if the entire executable graph and metadata match.
function applyLayoutReceipt(state,id){
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b)
 if(!same(state.graph,lastSaved)||!same(state.graph,graph.value)||
    !same(state.modules||[],rootSpecs.value)||!same(state.embedded||[],embeddedModules.value)||
    Boolean(state.moduleLibraryConfigured)!==libraryConfigured.value||state.host!==host.value||
    id!==active.value||browsing.value||composing.value){
   stateToGraph(state,id);return
 }
 const hadGroups=Boolean(layout.value.groups.length)
 clearGesture();annotationDraft.value=null;fieldDrafts.value={}
 layout.value=state.layout||{groups:[],notes:[]}
 lastLayout=copyGraph(layout.value)
 revision.value=state.revision;canUndo.value=Boolean(state.canUndo);canRedo.value=Boolean(state.canRedo)
 for(const edge of edges.value)edge.revision=state.revision
 // The first group needs node heights; no other layout-only receipt changes ports.
 if(!hadGroups&&layout.value.groups.length)nextTick(scheduleEdges)
}
function blockedDisconnectOps(operations){
 if(!edgeDisconnectBlocked.has(active.value)||!operations.some(op=>op.kind==='disconnect'||op.kind==='connect'&&op.replace===true))return false
 notice.value='上次断线结果未确认，请重新读取当前草稿并核对。';return true
}
async function saveOps(operations,{preserveCamera=false,guard=null,verifyDisconnectReceipt,insertScope,insertChoice,insertPermitGuard,frameScope,topologyScope,moveTargetScope,ordinaryScope,preserveOrdinary=false}={}){
 const hasDisconnect=operations.some(op=>op.kind==='disconnect'||op.kind==='connect'&&op.replace===true)
 if(batchBlocksParameters.value&&operations.length===1&&operations[0].kind==='translate'){notice.value='请先应用、取消或核对批量'+activeBatchLabel()+'。';return false}
 if(templateCreateWriting.value||closeFrozen.value||currentMoveBlocked.value||blockedDisconnectOps(operations)||hasDisconnect&&!edgeDraftsReady()||ordinaryBlocked.has(active.value))return false
 if(insertScope&&(!currentInsertScope(insertScope,edgeAuthority())||!isInsertChoice(insertChoice,operations)||insertPermitGuard&&!insertPermitGuard()))return false
 if(operations.length===1&&operations[0].kind==='translate')return gestures.enqueue(active.value,operations[0])
 if((!frameScope&&frameDraftWouldBeLost(false,false,Boolean(ordinaryScope||preserveOrdinary)))||!await gestureBarrier()||(!frameScope&&frameDraftWouldBeLost(false,false,Boolean(ordinaryScope||preserveOrdinary))))return
 if(!canAuthor||templateCreateWriting.value||closeFrozen.value||busy.value||currentMoveBlocked.value||!active.value||browsing.value||composing.value||blockedDisconnectOps(operations)||hasDisconnect&&!edgeDraftsReady()||guard&&!guard())return
 const operationWorkspace=active.value,operationRevision=revision.value,operationCameraEpoch=cameraEpoch
 const unsavedFields={...fieldDrafts.value}
 let verifyEditReceipt=verifyDisconnectReceipt
 if(preserveOrdinary&&firstOrdinaryDraft(unsavedFields)){
   // Only this existing immediate boolean handler can accompany buffered
   // text. Its exact receipt keeps all other fields/definitions unchanged.
   const op=operations[0],key=Object.keys(op?.values||{})[0],node=graph.value.nodes.find(n=>n.id===op?.id)
   const scope=node&&specFor(node.ref)?.parameters.some(p=>p.key===key&&p.kind==='boolean')?{
     graph:graph.value,node,id:node.id,ref:node.ref,workspace:operationWorkspace,host:host.value,key,kind:'boolean',base:node.params[key]
   }:null
   const expected=createOrdinaryReceiptVerifier(scope,
     {graph:graph.value,layout:layout.value,workspace:operationWorkspace,host:host.value,revision:operationRevision},
     {graph:lastSaved,layout:lastLayout},
     {modules:rootSpecs.value,embedded:embeddedModules.value,moduleLibraryConfigured:libraryConfigured.value},operations)
   if(!expected){notice.value='参数基线未确认，保留本地输入。';return false}
   verifyEditReceipt=expected
 }
 if(ordinaryScope){
   const expected=createOrdinaryReceiptVerifier(ordinaryScope,
     {graph:graph.value,layout:layout.value,workspace:operationWorkspace,host:host.value,revision:operationRevision},
     {graph:lastSaved,layout:lastLayout},
     {modules:rootSpecs.value,embedded:embeddedModules.value,moduleLibraryConfigured:libraryConfigured.value},operations)
   if(!expected){notice.value='参数基线未确认，保留本地输入。';return false}
   verifyEditReceipt=expected
 }
 if(frameScope){
   const expected=createFrameRangeReceiptVerifier(frameScope,
     {graph:graph.value,layout:layout.value,workspace:operationWorkspace,host:host.value,revision:operationRevision},
     {graph:lastSaved,layout:lastLayout},
     {modules:rootSpecs.value,embedded:embeddedModules.value,moduleLibraryConfigured:libraryConfigured.value},operations)
   if(!expected){notice.value='时间范围基线未确认，保留本地输入。';return false}
   verifyEditReceipt=expected
 }
 if(insertScope&&(!currentInsertScope(insertScope,edgeAuthority())||page.value!=='graph'||insertPermitGuard&&!insertPermitGuard()))return false
 busy.value=true;notice.value='';plan.value=null
 try{
   // The existing picker uses a read-only normalized candidate, then exactly
   // one ordinary edit. A failing preview is never a mutation or unknown
   // write. In particular, old cores cannot silently fall back to blind edit.
   if(insertScope){
     let preview
     try{
       preview=await requestAuthoring('insert-preview',operationWorkspace,{revision:operationRevision,operations,choice:insertChoice})
       if(closeFrozen.value||page.value!=='graph'||browsing.value||composing.value||cameraEpoch!==operationCameraEpoch||
          !edgeDraftsReady()||!currentInsertScope(insertScope,edgeAuthority())||blockedDisconnectOps(operations)||insertPermitGuard&&!insertPermitGuard())return false
       const expected=createInsertReceiptVerifier(insertScope,edgeAuthority(),layout.value,
         {modules:rootSpecs.value,embedded:embeddedModules.value,moduleLibraryConfigured:libraryConfigured.value},
         {graph:lastSaved,layout:lastLayout},operations,insertChoice,preview,insertChoice.source==='builtin'?specFor(insertChoice.ref):null)
       if(!expected)throw Error('预览结果与当前连线或模块不一致')
       verifyEditReceipt=value=>currentInsertScope(insertScope,edgeAuthority())&&expected(value)===true
     }catch(e){
       notice.value=e.message==='Unsupported authoring action'?'当前核心不支持精确插入预览，请更新到同版本核心及界面；未提交插入。':'插入节点预览未确认，未提交插入。'+e.message
       return false
     }
   }
   const state=await requestAuthoring('edit',operationWorkspace,{revision:operationRevision,operations},verifyEditReceipt)
   if(moveTargetScope&&!moveTargetAdoptable(moveTargetScope)){
     moveTargetBlocked.set(operationWorkspace,{host:moveTargetScope.host,old:moveTargetScope.scope.edge.tuple,next:moveTargetScope.next})
     notice.value='连线目标已移动；当前工作区视图已改变，请返回原工作区重新读取核对。'
     return true
   }
   if(frameScope&&!frameScopeAdoptable(frameScope)){
     // A valid exact ACK proves the admitted operation, even if the view
     // changed. Never replace the new view with the old workspace response.
     frameBlocked.add(operationWorkspace)
     notice.value='时间范围已保存；当前工作区状态已改变，请返回原工作区重新读取。'
     return true
   }
   if(topologyScope&&!topologyAdoptable(topologyScope)){
     topologyBlocked.value.add(operationWorkspace)
     notice.value='节点排列已保存；原工作区状态已变化，请返回并重新读取。'
     return true
   }
   if(ordinaryScope&&(!ordinaryScopeCurrent(ordinaryScope)||fieldDrafts.value[ordinaryFieldKey(ordinaryScope)]!==ordinaryScope.record)){
     ordinaryBlocked.set(operationWorkspace,{scope:ordinaryScope,revision:operationRevision,record:ordinaryScope.record})
     notice.value='参数保存结果需重新读取核对。';return false
   }
   if(frameScope)delete unsavedFields[frameFieldKey(frameScope)]
   if(ordinaryScope)delete unsavedFields[ordinaryFieldKey(ordinaryScope)]
   stateToGraph(state,operationWorkspace,false,preserveCamera,frameScope||ordinaryScope||preserveOrdinary?unsavedFields:null)
   notice.value='草稿已保存'
   return true
 }catch(e){
   if(ordinaryScope){
     ordinaryBlocked.set(operationWorkspace,{scope:ordinaryScope,revision:operationRevision,record:ordinaryScope.record})
     notice.value='参数保存结果未确认，已保留输入；请重新读取核对，不会自动重发。'+e.message
     return false
   }
   if(moveTargetScope){
     moveTargetBlocked.set(operationWorkspace,{host:moveTargetScope.host,old:moveTargetScope.scope.edge.tuple,next:moveTargetScope.next})
     notice.value='连线目标移动结果未确认，请重新读取核对；不会自动重发。'+e.message
     return false
   }
   if(frameScope){
     frameBlocked.add(operationWorkspace)
     if(active.value===operationWorkspace&&graph.value===frameScope.graph){
       const key=frameFieldKey(frameScope),record=fieldDrafts.value[key]
       if(sameFrameDraftField(frameScope,record))fieldDrafts.value[key]=makeFrameDraftRecord(frameScope,{...record.draft,blocked:true})
     }
     notice.value='时间范围保存结果未确认，已保留本地输入；请重新读取并核对，不会自动重发。'+e.message
     return false
   }
   if(topologyScope){
     topologyBlocked.value.add(operationWorkspace)
     notice.value='节点排列结果未确认，请重新读取当前草稿核对；不会自动重发。'+e.message
     return false
   }
   if(hasDisconnect)edgeDisconnectBlocked.add(operationWorkspace)
   if(lastSaved)graph.value=copyGraph(lastSaved)
   if(e.status===409&&firstOrdinaryDraft(unsavedFields)){
     notice.value='草稿已改变，保留未保存输入；请处理这些输入后重新读取。'
   }else if(e.status===409){
     try{stateToGraph(await requestAuthoring('load',active.value),active.value,false,preserveCamera);fieldDrafts.value=unsavedFields;notice.value='草稿已在另一个窗口更改，已重新读取，未重复提交。'}
     catch{notice.value=e.message+'；重新读取失败，请手动重新读取。'}
   }else notice.value=e.message
   if(hasDisconnect&&active.value===operationWorkspace)notice.value='断线结果未确认，请重新读取当前草稿并核对。'+(notice.value||'')
   // Replacing the graph above invalidates its projection; the post-DOM
   // graph watcher owns the rebuild.
 }finally{busy.value=false}
}
async function applyHistory(action){
 if(!canAuthor||templateCreateWriting.value||annotationDraft.value||busy.value||currentMoveBlocked.value||!active.value||browsing.value||composing.value||drag||selection.active())return
 if(frameDraftWouldBeLost()||!await gestureBarrier()||frameDraftWouldBeLost())return
 if(!canAuthor||templateCreateWriting.value||annotationDraft.value||busy.value||currentMoveBlocked.value||!active.value||browsing.value||composing.value||drag||selection.active()||!(action==='undo'?canUndo.value:canRedo.value))return
 busy.value=true;notice.value='';plan.value=null;pendingPort.value=null
 try{
   stateToGraph(await requestAuthoring(action,active.value,{revision:revision.value}),active.value)
   notice.value=action==='undo'?'已撤销':'已重做'
 }catch(e){notice.value=e.message}
 finally{busy.value=false}
}
// A short-lived server-side snapshot token, strictly in this renderer's
// memory. Control+C/V never call navigator.clipboard or read pasted text.
const nodeClipboard=ref(null),clipboardCopyPending=ref(false),clipboardBlocked=new Set()
let copyTicket=0,clipboardPointer=null
function invalidateClipboardCopy(){if(clipboardCopyPending.value){copyTicket++;clipboardCopyPending.value=false}}
function clipboardDraftBlocked(){if(!Object.keys(fieldDrafts.value).length)return false;notice.value='请先处理未应用的节点参数，再复制或粘贴。';return true}
function clipboardAvailable(){return !batchBlocksParameters.value&&!Object.keys(fieldDrafts.value).length&&canArrange()&&!nudgePreview.active()&&!libraryDrag.active()&&!spaceArmed.value&&!spaceDragging.value&&!clipboardSpaceHeld&&!viewport.value?.querySelector('[role=dialog],dialog')}
function clipboardEligible(){return clipboardAvailable()&&!nodeMenu.value}
// Menu display uses the same admission, without rejecting its own open state.
// Requests still go through clipboardEligible after the menu has closed.
function clipboardMenuEligible(){return clipboardAvailable()&&!clipboardCopyPending.value&&composeIds.value.length>0&&!gestureSaving.value&&!gestures.pending()}
function clipboardFocus(event){
 const el=event.target
 return event.isTrusted&&!event.isComposing&&event.keyCode!==229&&!event.shiftKey&&el===document.activeElement&&
   (el===viewport.value||el?.matches?.('article[data-node-id]')&&viewport.value?.contains(el))&&
   (window.getSelection()?.isCollapsed!==false)
}
function rememberClipboardPointer(e){if(minimapOpen.value&&minimapTarget(e.target))return;if(e.isTrusted&&e.pointerType==='mouse'&&Number.isFinite(e.clientX)&&Number.isFinite(e.clientY))clipboardPointer={x:e.clientX,y:e.clientY}}
function forgetClipboardPointer(){clipboardPointer=null}
function clipboardAnchor(){
 const v=viewport.value;if(!v)return null
 const p=clipboardPointer,hit=p?document.elementFromPoint(p.x,p.y):null
 return clipboardWorldAnchor({pointer:hit&&v.contains(hit)?p:null,viewport:v.getBoundingClientRect(),pan:pan.value,zoom:zoom.value})
}
async function copySelectedNodes(){
 if(clipboardDraftBlocked()||!clipboardEligible()||clipboardCopyPending.value||!composeIds.value.length)return
 const id=active.value,scopeHost=host.value,ids=[...composeIds.value]
 const sameSelection=()=>id===active.value&&scopeHost===host.value&&JSON.stringify(ids)===JSON.stringify(composeIds.value)
 if(!await gestureBarrier()||clipboardDraftBlocked()||!clipboardEligible()||!sameSelection()||clipboardCopyPending.value)return
 const rev=revision.value,extra={revision:rev,ids},ticket=++copyTicket,started=performance.now()
 clipboardCopyPending.value=true
 try{
   const result=await requestAuthoring('clipboard-copy',id,extra)
   if(ticket!==copyTicket||!sameSelection()||rev!==revision.value||!clipboardEligible())return
   if(!validClipboardCopyReceipt(result,id,extra)||result.host!==scopeHost)throw Error('工作流复制结果未确认')
   nodeClipboard.value={token:result.clipboardToken,count:result.count,host:result.host,expires:started+clipboardTTL}
   notice.value='已复制 '+result.count+' 个节点；Ctrl+V 粘贴（同 DCC）'
 }catch(e){if(ticket===copyTicket)notice.value='复制失败，保留上次剪贴板。'+e.message}
 finally{if(ticket===copyTicket)clipboardCopyPending.value=false}
}
async function pasteCopiedNodes(){
 if(clipboardDraftBlocked()||!clipboardEligible()||clipboardCopyPending.value)return
 const id=active.value,scopeHost=host.value,clip=nodeClipboard.value
 if(!clip||performance.now()>=clip.expires){notice.value='剪贴板为空或已过期，请先 Ctrl+C 复制节点。';return}
 if(clip.host!==scopeHost){notice.value='剪贴板只能粘贴到同一 DCC 的工作流。';return}
 if(clipboardBlocked.has(id)){notice.value='上次粘贴结果未确认，请重新读取当前草稿并核对后再粘贴。';return}
 const anchor=clipboardAnchor();if(!anchor){notice.value='粘贴位置超出画布坐标范围。';return}
 if(!await gestureBarrier()||clipboardDraftBlocked()||!clipboardEligible()||id!==active.value||scopeHost!==host.value||clip!==nodeClipboard.value||performance.now()>=clip.expires)return
 const newIds=clipboardNewIds(clip.count,graph.value.nodes.map(n=>n.id));if(!newIds){notice.value='无法生成唯一粘贴节点标识，请重试。';return}
 const extra={revision:revision.value,clipboardToken:clip.token,newIds,...anchor},unsavedFields={...fieldDrafts.value}
 busy.value=true;notice.value='';plan.value=null
 try{
   const state=await requestAuthoring('clipboard-paste',id,extra)
   if(id!==active.value||state.host!==scopeHost)throw Error('工作流粘贴结果未确认')
   stateToGraph(state,id,false,true);selection.set(newIds,newIds.at(-1))
   notice.value='已粘贴 '+newIds.length+' 个节点'
 }catch(e){
   // HTTP status alone cannot prove the write did not happen (a proxy or
   // server may fail after the atomic commit). Never automatically replay.
   clipboardBlocked.add(id);fieldDrafts.value=unsavedFields;notice.value='粘贴结果未确认，请重新读取当前草稿并核对。'+e.message
 }finally{busy.value=false}
}
watch([active,revision,host,page,browsing,composing,composeIds,hardBusy,closeFrozen],invalidateClipboardCopy,{flush:'sync'})
watch([active,page,host],forgetClipboardPointer,{flush:'sync'})
function historyShortcut(event){
 if(closeFrozen.value||templatePanelOpen.value||templateTarget(event.target)||minimapTarget(event.target)||wireVisibilityTarget(event.target)||focusToggleTarget(event.target)||event.target?.closest?.('[data-testid=connection-peer-id],[data-testid=port-overview],[data-testid=composite-definition-inspector],[data-testid=composite-definition-toggle],.connection-view-tabs'))return
 if(!canAuthor||annotationDraft.value||page.value!=='graph'||event.defaultPrevented||event.isComposing||event.altKey)return
 if(event.target?.closest?.('input,textarea,select,[contenteditable=true],[role=combobox],dialog,[role=dialog],[role=menu]'))return
 if(event.key==='Escape'&&selection.active()){event.preventDefault();cancelOrdinaryDeferred();selection.cancel();return}
 if(!(event.ctrlKey||event.metaKey))return
 const key=event.key.toLowerCase()
 if((key==='c'||key==='v')&&clipboardFocus(event)){
   event.preventDefault()
   if(!event.repeat){if(key==='c')copySelectedNodes();else pasteCopiedNodes()}
   return
 }
 const inCanvas=event.target?.closest?.('.viewport,.selection-tools')
 if(inCanvas&&editable()&&!pendingPort.value&&!viewport.value?.querySelector('[role=dialog]')&&(key==='a'||key==='d')){
   event.preventDefault();if(!event.repeat){if(key==='a')selection.selectAll();else selection.duplicate()}return
 }
 if(key==='z'||key==='y'){event.preventDefault();applyHistory(key==='y'||event.shiftKey?'redo':'undo')}
}
async function readInstalled(){
 installedModules.value=[];installedNotice.value=''
 try{
   const result=await requestAuthoring('catalog',active.value,{revision:revision.value})
   installedModules.value=result.available?result.modules:[]
   installedNotice.value=result.available?'':result.message
 }catch(e){installedNotice.value=e.message}
}
function isInstalled(m){
 return installedModules.value.some(row=>row.ref===m.ref&&row.sha256===m.sha256)
}
async function saveEmbedded(m){
 if(!canAuthor||templateCreateWriting.value||busy.value||browsing.value||composing.value||!active.value||!libraryConfigured.value||!m.canSave)return
 if(!await gestureBarrier())return
 if(!canAuthor||templateCreateWriting.value||busy.value||browsing.value||composing.value||!active.value||!libraryConfigured.value||!m.canSave)return
 busy.value=true;notice.value=''
 try{
  const result=await requestAuthoring('save-embedded',active.value,{revision:revision.value,ref:m.ref,sha256:m.sha256})
  notice.value=result.status==='already-saved'?`本地模块库已有「${m.label}」的这个版本。`:`已保存到本地模块库：「${m.label}」。可在其他兼容工作流中添加。`
  await readInstalled()
 }catch(e){notice.value=e.message}finally{busy.value=false}
}
async function refreshInstalled(){
 if(!canAuthor||busy.value||browsing.value||!active.value)return
 if(!await gestureBarrier())return
 if(!canAuthor||busy.value||browsing.value||!active.value)return
 busy.value=true;try{await readInstalled()}finally{busy.value=false}
}
async function reloadDraft(e){if(canAuthor&&active.value){
 if(replacementIntent())return proveTemplateReplace(e,false)
 const id=active.value,ordinaryIntent=ordinaryBlocked.get(id)
 // Only this field's explicit verification may clear its own blocker.
 if(ordinaryIntent)return e?.isTrusted===true?load(id,null,null,null,null,ordinaryIntent):false
 const prior=frameBlocked.has(id)?{graph:graph.value,host:host.value,drafts:{...fieldDrafts.value}}:null
 const topologyReadback=topologyBlocked.value.has(id)?
   {workspace:id,host:host.value,graph:graph.value,layout:layout.value,revision:revision.value}:null
 const moveIntent=moveTargetBlocked.get(id),moveReadback=moveIntent?{intent:moveIntent,graph:graph.value,layout:layout.value,host:host.value,revision:revision.value,pageEpoch:movePageEpoch}:null
 const batchIntent=batchUnknown.get(id),batchReadback=batchIntent?{intent:batchIntent,workspace:id,host:host.value,graph:graph.value,layout:layout.value,revision:revision.value,pageEpoch:movePageEpoch,cameraEpoch,selected:selected.value,ids:[...composeIds.value]}:null
 if(await load(id,prior,topologyReadback,batchReadback,moveReadback)&&active.value===id){
   clipboardBlocked.delete(id);edgeDisconnectBlocked.delete(id)
   if(moveReadback&&host.value===moveReadback.host&&moveTargetBlocked.get(id)===moveIntent){
     moveTargetBlocked.delete(id)
     const match=graph.value.edges.some(e=>['source','output','target','input'].every(k=>e[k]===moveIntent.next[k]))&&
       !graph.value.edges.some(e=>['source','output','target','input'].every(k=>e[k]===moveIntent.old[k]))
     notice.value=match?'已重新读取：当前连线与上次目标一致；不会自动重发。':'已重新读取：当前连线与上次目标不一致；请核对，不会自动重发。'
   }
   if(prior&&host.value===prior.host&&prior.graph){
     notice.value='已重新读取时间范围；请核对保留的输入，修改后才会再次保存。已确认相同值或已不存在的字段不再保留。'
     frameBlocked.delete(id)
   }
   if(topologyReadback&&host.value===topologyReadback.host)topologyBlocked.value.delete(id)
   if(batchReadback&&host.value===batchReadback.host&&batchUnknown.get(id)===batchIntent&&(batchIntent.key!=='directory'||page.value==='graph'&&batchReadback.pageEpoch===movePageEpoch)){
     const matches=batchIntent.ids.filter(id=>graph.value.nodes.some(n=>n.id===id&&n.ref===batchIntent.ref&&sameJson(n.params[batchIntent.key],batchIntent.value))).length
     batchUnknown.delete(id);notice.value+=` 批量${batchLabel(batchIntent.key)}当前权威值：${matches}/${batchIntent.ids.length} 个匹配上次请求；不会自动重发。`
   }
 }
}}
function compositeScopeState(){
 return {workspace:active.value,host:host.value,revision:revision.value,graph:graph.value,
   rootGraph:detailStack[0]?.graph||graph.value,rootSpecs:rootSpecs.value,detail:detail.value,depth:detailStack.length,
   root:workspace.value,viewport:viewport.value,layout:layout.value,page:page.value,pageEpoch:movePageEpoch,cameraEpoch,
   zoom:zoom.value,pan:pan.value,selected:selected.value,ids:composeIds.value,drafts:fieldDrafts.value}
}
function compositeInspectionIdle(report=false,inFlight=false){
 const admission=authoringAdmission.snapshot()
 const refuse=text=>{if(report)notice.value=text;return false}
 if(!canAuthor||(!inFlight&&busy.value)||closeFrozen.value||projectionDisposed||document.hidden||page.value!=='graph'||composing.value||
    !workspace.value?.isConnected||!viewport.value?.isConnected)return false
 if(batchProposal.value)return refuse('请先应用或取消批量'+activeBatchLabel()+'提案，再进入复合节点。')
 if(currentMoveBlocked.value||frameBlocked.has(active.value)||batchUnknown.has(active.value)||topologyBlocked.value.has(active.value)||
    edgeDisconnectBlocked.has(active.value)||clipboardBlocked.has(active.value)||gestureFault.value||gestures.blocked())
   return refuse('请先重新读取并核对未确认的工作流保存，再进入复合节点。')
 if(gestureSaving.value||gestures.pending()||frameSaving||admission.ordinaryWrites)
   return refuse('正在保存工作流，请等待确认后再进入复合节点。')
 if(annotationDraft.value||findGestureActive()||clipboardCopyPending.value||nodeMenu.value||canvasFind.value||focusResizing.value||
    viewport.value.querySelector('[role=dialog],dialog'))
   return refuse('请先结束当前画布操作或标注，再进入复合节点。')
 // Buffered ordinary and typed inputs are not an operation: keep the exact
 // root draft map, render only confirmed child values and return to it.
 // Unlike batch proposals, switching to a read-only layer does not cancel
 // them or submit a write.
 return true
}
async function enterComposite(n,event){
 if(!isComposite(n)||event?.target?.closest?.('button')||event&&event.isTrusted!==true||!compositeInspectionIdle(true))return
 cameraMotion.flush()
 const scope=captureCompositeInspection(n,compositeScopeState(),catalog)
 if(!scope||!await gestureBarrier()||!compositeInspectionIdle(true)||!sameCompositeInspection(scope,compositeScopeState()))return
 // Busy remains the existing single-request gate. Watch only for the life of
 // this explicit read: even an away-and-back route/selection cannot revive it.
 busy.value=true;notice.value=''
 let retired=false
 const retire=()=>{retired=true}
 const stopScope=watch([graph,active,host,revision,detail,layout,rootSpecs,page,workspace,viewport,closeFrozen,composing,
   annotationDraft,batchProposal,gestureSaving,gestureFault,()=>Object.entries(fieldDrafts.value)],retire,{flush:'sync'})
 // Kit can re-select the same ID on a second click; that is not a change of
 // selection. Different IDs/focus retire permanently, even if later restored.
 const stopSelection=watch([composeIds,selected],()=>{
   if(selected.value!==scope.selected||!sameJson(composeIds.value,scope.ids))retire()
 },{flush:'sync'})
 const stop=()=>{stopScope();stopSelection()}
 const visibility=()=>{if(document.hidden)retire()}
 document.addEventListener('visibilitychange',visibility)
 const currentScope=()=>!retired&&compositeInspectionIdle(false,true)&&sameCompositeInspection(scope,compositeScopeState())
 try{
   const result=await requestAuthoring('inspect',scope.workspace,{revision:scope.revision,path:[...scope.path]})
   if(!currentScope())return
   if(!validCompositeInspection(scope,result))throw Error('复合节点读取结果未确认，保留当前画布。')
   // The read now belongs to this exact view. Disarm before setting the new
   // child layer so its legitimate selection/graph transition is not retired.
   stop();cameraMotion.flush();clearGesture()
   detailStack.push({graph:scope.graph,detail:scope.detail,selected:scope.selected,ids:[...scope.ids],zoom:scope.zoom,pan:{...scope.pan},plan:plan.value})
   detail.value=result;graph.value=copyGraph(result.graph);selection.only(graph.value.nodes[0]?.id)
   plan.value=null
   const child=graph.value,detailValue=detail.value,epoch=movePageEpoch,camera=cameraEpoch,childSelection=composeIds.value,childFocus=selected.value
   nextTick(()=>{if(!projectionDisposed&&!closeFrozen.value&&page.value==='graph'&&graph.value===child&&detail.value===detailValue&&
     movePageEpoch===epoch&&cameraEpoch===camera&&composeIds.value===childSelection&&selected.value===childFocus)fit(false)})
 }catch(e){if(currentScope())notice.value=e.message}
 finally{stop();document.removeEventListener('visibilitychange',visibility);busy.value=false}
}
function leaveComposite(){
 if(closeFrozen.value)return
 if(busy.value||!detailStack.length)return
 clearGesture()
 const parent=detailStack.pop();graph.value=parent.graph;detail.value=parent.detail;selection.set(parent.ids,parent.selected)
 zoom.value=parent.zoom;pan.value=parent.pan;plan.value=parent.plan;notice.value='';pendingPort.value=null
}
function newModule(m,embedded=false,dropPosition=null){
 if(!canAuthor||templateCreateWriting.value||busy.value||closeFrozen.value||!graph.value||browsing.value||composing.value)return
 const id='n_'+crypto.randomUUID().replaceAll('-','')
 cameraMotion.flush()
 const view=viewport.value?.getBoundingClientRect()
 const startPan={...pan.value}, startZoom=zoom.value, basis=active.value, startCameraEpoch=cameraEpoch
 const nodeHeight=libraryNodeHeight(m)
 // Measure existing rendered nodes only when adding, not on every camera frame.
 const heights=dropPosition?{}:Object.fromEntries(Array.from(workspace.value?.querySelectorAll('article[data-node-id]')||[],el=>[el.dataset.nodeId,el.offsetHeight]))
 const position=dropPosition||chooseNodePlacement({nodes:graph.value.nodes,notes:layout.value.notes,heights,viewport:view,pan:startPan,zoom:startZoom,width,height:nodeHeight})
 if(!position)return
 const op={kind:!embedded&&m.sha256?'add-installed':'add',id,ref:m.ref,params:{},...position}
 if(op.kind==='add-installed')op.sha256=m.sha256
 saveOps([op],{preserveCamera:true}).then(async saved=>{
   if(!saved||active.value!==basis||page.value!=='graph'||browsing.value||composing.value||!graph.value?.nodes.some(n=>n.id===id))return
   selection.only(id)
   if(dropPosition)return // Explicit cursor placement never moves the camera.
   await nextTick()
   // Never overwrite a camera gesture that happened while the node saved.
   if(active.value!==basis||page.value!=='graph'||browsing.value||composing.value||closeFrozen.value||cameraEpoch!==startCameraEpoch||zoom.value!==startZoom||pan.value.x!==startPan.x||pan.value.y!==startPan.y||drag)return
   const currentView=viewport.value?.getBoundingClientRect()
   if(!currentView)return
   pan.value=revealNodeAtZoom({position,viewport:currentView,pan:startPan,zoom:startZoom,width,height:Math.max(nodeHeight,workspace.value?.querySelector('article[data-node-id="'+id+'"]')?.offsetHeight||0)})
 })
}
function moveTargetIdle(){
 const admission=authoringAdmission.snapshot()
 return Boolean(!document.hidden&&edgeSelectionAvailable()&&!frameSaving&&!frameOutputUnavailable.value&&!topologyBlocked.value.has(active.value)&&
   // ordinaryUnknown remains sticky for trusted close; a new deliberate
   // move after explicit authoritative readback must not be disabled forever.
   !edgeDisconnectBlocked.has(active.value)&&!clipboardBlocked.has(active.value)&&!admission.ordinaryWrites&&
   !focusResizing.value&&projectionCurrent()&&!projectionIncomplete&&workspace.value&&viewport.value&&
   !document.activeElement?.closest?.('input,textarea,select,[contenteditable=true],[role=combobox]'))
}
function beginMoveTarget(node,port,direction,event){
 if(!isMoveTargetPress(event)||direction!=='input'||!moveTargetIdle())return
 const button=event.currentTarget,row=button?.closest?.('[data-port-direction="input"]'),article=row?.closest?.('article[data-node-id]')
 if(!button?.matches?.('button.zgy-gport__socket')||button.disabled||!article||!workspace.value.contains(article)||
    article.dataset.nodeId!==node.id||row.dataset.portId!==port.name||!graph.value.nodes.includes(node))return
 const scope=captureMoveTarget({id:node.id,port:port.name,direction,artifact:port.artifact},edgeAuthority(),rootSpecs.value)
 if(!scope)return
 const line=edges.value.find(e=>e.link===scope.edge.link&&e.key===scope.edge.key&&e.revision===scope.edge.rev)
 if(!line||!Number.isFinite(line.x1)||!Number.isFinite(line.y1))return
 const root=workspace.value.getBoundingClientRect(),view=viewport.value
 const move={scope,anchor:{x:root.left+line.x1*zoom.value,y:root.top+line.y1*zoom.value},graph:graph.value,layout:layout.value,workspace:active.value,
   host:host.value,revision:revision.value,pageEpoch:movePageEpoch,root:workspace.value,viewport:view,cameraEpoch,zoom:zoom.value,pan:pan.value,
   size:[view.clientWidth,view.clientHeight],theme:theme.value,quality:quality.value,embedded:embeddedModules.value,configured:libraryConfigured.value}
 event.preventDefault()
 wire.value?.begin({id:scope.edge.tuple.source,port:scope.edge.tuple.output,direction:'output',artifact:scope.source.artifact},event,move)
}
function moveTargetAdoptable(move){
 return Boolean(move&&move.graph===graph.value&&move.layout===layout.value&&move.workspace===active.value&&move.host===host.value&&
   move.revision===revision.value&&move.pageEpoch===movePageEpoch&&page.value==='graph'&&!browsing.value&&!composing.value&&
   move.scope.modules===rootSpecs.value&&move.embedded===embeddedModules.value&&move.configured===libraryConfigured.value)
}
function moveTargetCurrent(move){
 return moveTargetAdoptable(move)&&moveTargetIdle()&&move.root===workspace.value&&move.viewport===viewport.value&&
   move.cameraEpoch===cameraEpoch&&move.zoom===zoom.value&&move.pan===pan.value&&move.theme===theme.value&&move.quality===quality.value&&
   move.size[0]===viewport.value.clientWidth&&move.size[1]===viewport.value.clientHeight
}
async function commitMoveTarget(move,dest){
 if(!moveTargetCurrent(move))return
 const planned=planMoveTarget(move.scope,dest,edgeAuthority(),rootSpecs.value)
 if(!planned)return
 const operations=planned.ops,moveTargetScope={...move,next:operations[1]}
 let verify=null
 const guard=()=>{
   if(!moveTargetCurrent(move))return false
   const current=planMoveTarget(move.scope,dest,edgeAuthority(),rootSpecs.value)
   if(!current||current.target.node!==planned.target.node||current.target.port!==planned.target.port||!sameJson(current.ops,operations))return false
   verify=createMoveTargetReceiptVerifier(move.scope,dest,edgeAuthority(),layout.value,
     {modules:rootSpecs.value,embedded:embeddedModules.value,moduleLibraryConfigured:libraryConfigured.value},{graph:lastSaved,layout:lastLayout},operations)
   return Boolean(verify)
 }
 return saveOps(operations,{preserveCamera:true,guard,verifyDisconnectReceipt:state=>verify?.(state)===true,moveTargetScope})
}
function socketPress(node,port,direction,event){
 if(closeFrozen.value||templateCreateWriting.value)return
 if(event.button===0&&event.isPrimary!==false&&waitForWire(event))return
 if(event.altKey){beginMoveTarget(node,port,direction,event);return}
 wire.value?.begin({id:node.id,port:port.name,direction,artifact:port.artifact},event)
}
function disconnect(e){return disconnectScope(captureGraphEdge(e,edgeAuthority()))}
function editParameter(spec,event){
 if(templateCreateWriting.value||closeFrozen.value||currentMoveBlocked.value||batchBlocksParameters.value||ordinaryBlocked.has(active.value))return
 if(spec.kind==='boolean')saveOps([{kind:'params',id:current.value.id,values:{[spec.key]:event.target.checked}}],{preserveOrdinary:true})
}
const fieldDrafts=ref({})
const ordinaryBlocked=reactive(new Map())
const ordinaryPresentation=shallowRef(null)
const ordinaryPending=computed(()=>firstOrdinaryDraft(fieldDrafts.value))
const ordinaryOutputUnavailable=computed(()=>Boolean(canAuthor&&(ordinaryPending.value||ordinaryBlocked.has(active.value))))
let ordinarySaving=null,ordinaryDeferred=null
const ordinaryIME=new WeakSet(),ordinaryFocus=new WeakMap()
function ordinaryPin(ref,doc){return doc?.composites?.find(m=>m.module_id+'@'+m.version===ref)?.sha256||(ref.startsWith('builtin.')?catalog.get(ref)?.pinSha256:undefined)}
const ordinaryScopes=computed(()=>{
 const rows=new Map(),node=current.value
 if(canAuthor&&!browsing.value&&!composing.value&&node&&selectedSpec.value){
   for(const p of selectedSpec.value.parameters)if(ordinaryKind(p.kind)&&Object.hasOwn(node.params,p.key)){
     const scope={graph:graph.value,node,workspace:active.value,host:host.value,id:node.id,ref:node.ref,pin:ordinaryPin(node.ref,graph.value),key:p.key,kind:p.kind,base:node.params[p.key]}
     rows.set(p.key,{...scope,owner:JSON.stringify([scope.workspace,scope.host,scope.id,scope.ref,scope.key,scope.kind])})
   }
 }
 return rows
})
function ordinaryScopeFor(p){const scope=ordinaryScopes.value.get(p.key);return scope?.kind===p.kind?scope:null}
function ordinaryFocusInput(p,event){
 const scope=ordinaryScopeFor(p),el=event.target
 if(scope&&el?.isConnected&&el.dataset.ordinaryOwner===scope.owner){
   if(ordinaryDeferred?.key===ordinaryFieldKey(scope))cancelOrdinaryDeferred()
   ordinaryFocus.set(el,scope)
 }
}
function ordinaryEventScope(p,event){
 const scope=ordinaryScopeFor(p),el=event?.target
 return scope&&el?.isConnected&&el.dataset.ordinaryOwner===scope.owner&&ordinaryFocus.get(el)===scope?scope:null
}
function ordinaryOwner(p){return ordinaryScopeFor(p)?.owner}

function ordinaryScopeCurrent(scope){
 return Boolean(scope&&scope.graph===graph.value&&scope.workspace===active.value&&scope.host===host.value&&!browsing.value&&!composing.value&&
   graph.value.nodes.includes(scope.node)&&scope.node.id===scope.id&&scope.node.ref===scope.ref&&ordinaryPin(scope.ref,graph.value)===scope.pin&&
   specFor(scope.ref)?.parameters?.some(p=>p.key===scope.key&&p.kind===scope.kind)&&sameJson(scope.node.params[scope.key],scope.base))
}
function ordinaryDraftFor(p){
 const scope=ordinaryScopeFor(p),r=scope&&fieldDrafts.value[ordinaryFieldKey(scope)]
 return scope&&sameOrdinaryField(scope,r)?r:null
}
function ordinaryStatus(p){
 const r=ordinaryDraftFor(p)
 if(!r)return ''
 const intent=ordinaryBlocked.get(r.workspace)
 if(intent)return sameOrdinaryField(intent.scope,r)?'结果未确认 · 请重新读取核对':'未保存 · 请先核对另一参数'
 return r.valid?'未保存 · 离开输入框自动保存':'未保存 · 请修正或按 Esc 恢复'
}
function ordinaryMessage(){
 const intent=ordinaryBlocked.get(active.value)
 const r=intent?fieldDrafts.value[ordinaryFieldKey(intent.scope)]:ordinaryPending.value
 if(!r)return '参数保存结果未确认，请重新读取核对。'
 return '「'+(specFor(r.ref)?.label||r.id)+'」(节点 '+r.id+'，属性 '+r.key+') '+(ordinaryBlocked.has(r.workspace)?'保存结果未确认，请重新读取核对。':'仍有未保存输入，请返回该属性修正或按 Esc 恢复。')
}
const frameBlocked=reactive(new Set())
const batchProposal=shallowRef(null),batchDraft=shallowRef(null),batchUnknown=reactive(new Map())
const batchLabel=key=>key==='directory'?'输出目录':'时间范围'
function activeBatchLabel(){return batchLabel(batchProposal.value?.selection.key||batchUnknown.get(active.value)?.key)}
const batchBlocksParameters=computed(()=>Boolean(batchProposal.value||batchUnknown.has(active.value)))
const frameOutputUnavailable=computed(()=>Boolean(canAuthor&&(batchBlocksParameters.value||frameBlocked.has(active.value)||unresolvedFrameDraft(fieldDrafts.value,graph.value,active.value,host.value))))
// This cold gate is specific to the original replacement workspace.
// The normal canvas has no controller work when template writes are idle.
function replacementOutputInFlight(){return templateWorkWriting.value&&replacementController().inFlight(active.value)}
function frameOutputGuard(action){
 if(ordinaryOutputUnavailable.value){notice.value=ordinaryMessage()+' 未'+action+'。';return true}
 if(replacementOutputInFlight()){notice.value='原工作区替换正在核对，未'+action+'。';return true}
 if(currentMoveBlocked.value){notice.value=blockedReadbackNotice.value;return true}
 if(!frameOutputUnavailable.value)return false
 notice.value='请先完成或重新读取核对'+activeBatchLabel()+'，未'+action+'。';return true
}
let frameSaving=null
const frameScopes=computed(()=>{
 const node=current.value,spec=selectedSpec.value,rows=new Map()
 if(!node||!spec)return rows
 const basis={graph:graph.value,node,workspace:active.value,host:host.value,revision:revision.value,id:node.id,ref:node.ref}
 for(const p of spec.parameters)if(p.kind==='frames'&&Object.hasOwn(node.params,p.key)&&storedFrameRange(node.params[p.key]))
   rows.set(p.key,{...basis,key:p.key,base:node.params[p.key]===null?null:[...node.params[p.key]]})
 return rows
})
function frameScopeFor(p){return p.kind==='frames'?frameScopes.value.get(p.key)||null:null}
function frameScopeAdoptable(scope){
 return Boolean(scope&&canAuthor&&!browsing.value&&!composing.value&&
   scope.workspace===active.value&&scope.host===host.value&&scope.revision===revision.value&&scope.graph===graph.value&&
   graph.value.nodes.includes(scope.node)&&scope.node.id===scope.id&&scope.node.ref===scope.ref&&
   specFor(scope.ref)?.parameters?.some(p=>p.key===scope.key&&p.kind==='frames')&&
   sameJson(scope.node.params[scope.key],scope.base))
}
function frameScopeCurrent(scope){return !templateCreateWriting.value&&!currentMoveBlocked.value&&!closeFrozen.value&&!annotationDraft.value&&page.value==='graph'&&frameScopeAdoptable(scope)}
function frameDraftWouldBeLost(ignoreBatchUnknown=false,allowMoveRead=false,allowOrdinary=false){
 if(!allowOrdinary&&ordinaryOutputUnavailable.value){notice.value=ordinaryMessage()+' 本次操作未提交。';return true}
 if(!allowMoveRead&&currentMoveBlocked.value){notice.value=blockedReadbackNotice.value;return true}
 if(batchProposal.value){notice.value='请先应用或取消批量'+activeBatchLabel()+'提案。';return true}
 if(!ignoreBatchUnknown&&batchUnknown.has(active.value)){notice.value='请先重新读取并核对上次批量'+activeBatchLabel()+'保存结果。';return true}
 const pending=unresolvedFrameDraft(fieldDrafts.value,graph.value,active.value,host.value)
 if(!pending)return false
 const label=specFor(pending.ref)?.label||pending.id
 notice.value='「'+label+'」(节点 '+pending.id+'，属性 '+pending.key+') 仍有未保存的时间范围，请返回该属性补全或按 Esc 恢复；本次操作未提交。'
 return true
}
function frameDraftFor(p){
 const scope=frameScopeFor(p)
 return scope?displayFrameDraft(scope,fieldDrafts.value[frameFieldKey(scope)]):null
}
function bufferFrameRange(scope,draft){
 if(batchBlocksParameters.value||!frameScopeCurrent(scope)||hardBusy.value||current.value!==scope.node||!isFrameRangeDraft(draft))return
 fieldDrafts.value[frameFieldKey(scope)]=makeFrameDraftRecord(scope,draft)
}
function cancelFrameRange(scope){
 if(!frameScopeCurrent(scope)||hardBusy.value)return
 const key=frameFieldKey(scope),record=fieldDrafts.value[key]
 if(sameFrameDraftField(scope,record))delete fieldDrafts.value[key]
}
async function commitFrameRange(scope,draft){
 if(batchBlocksParameters.value||!frameScopeCurrent(scope)||hardBusy.value||frameSaving)return
 const key=frameFieldKey(scope),record=fieldDrafts.value[key]
 if(!sameFrameDraftField(scope,record)||record.draft!==draft||!sameJson(scope.base,record.base)||draft.blocked)return
 const parsed=parseFrameRangeDraft(draft)
 if(!parsed.valid)return
 if(sameJson(parsed.value,scope.base)){delete fieldDrafts.value[key];return}
 if(frameBlocked.has(scope.workspace)){notice.value='请先重新读取并核对上次时间范围保存结果。';return}
 frameSaving=record
 try{
   const guard=()=>frameScopeCurrent(scope)&&fieldDrafts.value[key]===record
   const saved=await saveOps([{kind:'params',id:scope.id,values:{[scope.key]:parsed.value}}],{preserveCamera:true,guard,frameScope:scope})
   if(!saved&&!frameBlocked.has(scope.workspace)&&active.value===scope.workspace)notice.value='时间范围尚未保存，已保留本地输入。'
 }finally{if(frameSaving===record)frameSaving=null}
}
const batchSelection=computed(()=>{
 const ids=composeIds.value
 if(ids.length<2||ids.length>64)return null
 const ref=graph.value?.nodes.find(n=>n.id===ids[0])?.ref
 const select=ref===OUTPUT_REF?outputBatchSelection:frameBatchSelection
 return select(graph.value,ids,host.value,rootSpecs.value,data.modules)
})
function batchCanApply(){
 return Boolean(batchSelection.value&&canArrange()&&(batchSelection.value.key!=='directory'||!clipboardBlocked.has(active.value)&&!edgeDisconnectBlocked.has(active.value)&&!focusResizing.value&&!viewport.value?.querySelector('[role=dialog],dialog'))&&!frameSaving&&!frameBlocked.has(active.value)&&!topologyBlocked.value.has(active.value)&&!batchUnknown.has(active.value)&&!findGestureActive()&&!gestureSaving.value&&!gestures.pending()&&!clipboardCopyPending.value&&!nodeMenu.value&&!canvasFind.value&&!Object.keys(fieldDrafts.value).length)
}
function batchAdoptable(scope){
 return Boolean(scope&&scope.graph===graph.value&&scope.layout===layout.value&&scope.workspace===active.value&&scope.host===host.value&&scope.revision===revision.value&&!browsing.value&&!composing.value)
}
function batchCurrent(scope){return Boolean(scope&&batchAdoptable(scope)&&
 (scope.selection.key!=='directory'||page.value==='graph'&&movePageEpoch===scope.pageEpoch)&&sameJson(scope.selection,batchSelection.value))}
function startParameterBatch(e){
 if(e.isTrusted!==true||batchProposal.value||!batchCanApply())return
 batchProposal.value={graph:graph.value,layout:layout.value,workspace:active.value,host:host.value,revision:revision.value,selection:batchSelection.value,pageEpoch:movePageEpoch}
 batchDraft.value=batchSelection.value.key==='directory'?outputBatchDraft(batchSelection.value):{mode:'',start:'',end:'',blocked:false}
}
function cancelParameterBatch(){
 batchProposal.value=null;batchDraft.value=null
}
function updateParameterBatch(draft){
 if(!mutationBusy.value&&batchCurrent(batchProposal.value))batchDraft.value=draft
}
watch([graph,layout,active,host,revision,composeIds,browsing,composing,page],()=>{
 if(batchProposal.value&&!batchCurrent(batchProposal.value)){
   const label=activeBatchLabel();cancelParameterBatch();notice.value='选区或草稿已改变，批量提案已取消；仍使用已保存的'+label+'。'
 }
},{flush:'sync'})
async function applyParameterBatch(){
 const scope=batchProposal.value,draft=batchDraft.value
 if(!batchCurrent(scope)||!batchCanApply())return
 const key=scope.selection.key,label=batchLabel(key),output=key==='directory'
 const parsed=output?parseOutputBatchDraft(draft):parseFrameRangeDraft(draft);if(!parsed.valid)return
 if(scope.selection.values.every(v=>sameJson(v,parsed.value))){cancelParameterBatch();notice.value=label+'未改变，无需保存。';return}
 if(!await gestureBarrier()||batchProposal.value!==scope||batchDraft.value!==draft||!batchCurrent(scope)||!batchCanApply())return
 const operations=scope.selection.ids.map(id=>({kind:'params',id,values:{[key]:copyGraph(parsed.value)}}))
 const makeVerifier=output?createOutputBatchReceiptVerifier:createFrameBatchReceiptVerifier
 const verify=makeVerifier(scope,{graph:graph.value,layout:layout.value,workspace:active.value,host:host.value,revision:revision.value},{graph:lastSaved,layout:lastLayout},{modules:rootSpecs.value,embedded:embeddedModules.value,moduleLibraryConfigured:libraryConfigured.value},operations,data.modules)
 if(!verify){notice.value='批量'+label+'基线未确认，保留提案。';return}
 const intent={host:scope.host,workspace:scope.workspace,ref:scope.selection.ref,ids:[...scope.selection.ids],key,value:copyGraph(parsed.value)}
 busy.value=true;notice.value='';plan.value=null
 try{
   const state=await requestAuthoring('edit',scope.workspace,{revision:scope.revision,operations},verify)
   const adopt=batchAdoptable(scope)&&(!output||batchProposal.value===scope&&batchCurrent(scope))
   cancelParameterBatch()
   if(!adopt){
     batchUnknown.set(scope.workspace,intent);notice.value='批量'+label+'已确认保存；原工作区已变化，请返回重新读取。';return
   }
   stateToGraph(state,scope.workspace,false,true);notice.value='批量'+label+'已保存。'
 }catch(e){
   cancelParameterBatch();batchUnknown.set(scope.workspace,intent);notice.value='批量'+label+'保存结果未确认，请重新读取核对；不会自动重发。'+e.message
 }finally{busy.value=false}
}
function bufferInput(p,event){
 if(templateCreateWriting.value||closeFrozen.value||currentMoveBlocked.value||batchBlocksParameters.value||hardBusy.value||ordinaryBlocked.has(active.value))return
 const scope=ordinaryEventScope(p,event);if(!scope)return
 const text=event.target.value,key=ordinaryFieldKey(scope)
 ordinaryPresentation.value={scope,text}
 if(ordinaryDirty(scope,text)){
   fieldDrafts.value[key]=makeOrdinaryRecord(scope,text);plan.value=null
 }else if(sameOrdinaryField(scope,fieldDrafts.value[key]))delete fieldDrafts.value[key]
}
function fieldValue(p){
 const scope=ordinaryScopeFor(p),record=ordinaryDraftFor(p)
 if(record)return record.text
 const presentation=ordinaryPresentation.value
 if(scope&&presentation&&presentation.scope.graph===scope.graph&&presentation.scope.node===scope.node&&presentation.scope.key===scope.key)return presentation.text
 return ordinaryText(p.kind,current.value?.params[p.key])
}
function ordinaryCompositionStart(event){ordinaryIME.add(event.target)}
function ordinaryCompositionEnd(p,event){ordinaryIME.delete(event.target);bufferInput(p,event)}
function cancelOrdinaryDeferred(){
 const d=ordinaryDeferred;if(!d)return
 ordinaryDeferred=null;d.stopScope();d.stopActor()
}
function ordinaryCommitCurrent(scope,record){
 return ordinaryScopeCurrent(scope)&&fieldDrafts.value[ordinaryFieldKey(scope)]===record&&!ordinaryBlocked.has(scope.workspace)
}
async function submitOrdinary(scope,record,parsed,admit=null){
 if(ordinarySaving||mutationBusy.value||currentMoveBlocked.value||batchBlocksParameters.value||!ordinaryCommitCurrent(scope,record)||admit&&!admit())return
 ordinarySaving=record
 try{
   const guard=()=>ordinaryCommitCurrent(scope,record)&&(!admit||admit())
   await saveOps([{kind:'params',id:scope.id,values:{[scope.key]:parsed.value}}],{preserveCamera:true,guard,ordinaryScope:{...scope,record}})
 }finally{if(ordinarySaving===record)ordinarySaving=null}
}
function deferOrdinaryBlur(scope,record,parsed,element){
 // A genuine blur caused by pressing another node header can occur after
 // Kit has acquired its pending pointer actor, before the click finishes.
 // This is a single deferred *first* admission, never a network retry.
 cancelOrdinaryDeferred()
 const key=ordinaryFieldKey(scope),epoch=movePageEpoch
 const d={key,stopScope:()=>{},stopActor:()=>{},started:false}
 const current=()=>ordinaryDeferred===d&&ordinaryCommitCurrent(scope,record)&&page.value==='graph'&&movePageEpoch===epoch&&!closeFrozen.value&&!projectionDisposed&&!document.hidden
 ordinaryDeferred=d
 d.stopScope=watch([graph,active,host,page,browsing,composing,closeFrozen,()=>fieldDrafts.value[key]],()=>{
   if(!current())cancelOrdinaryDeferred()
 },{flush:'sync'})
 // A threshold-crossing actor can briefly clear its pending flag and set
 // the active one in the same stack. Observe the stable end, not that gap.
 d.stopActor=watch(()=>selection.active(),activeGesture=>{
   if(activeGesture||ordinaryDeferred!==d||d.started)return
   d.started=true;d.stopActor()
   const admit=()=>current()&&document.activeElement!==element
   // Keep sticky scope/refocus retirement until first admission actually
   // crosses the barrier. A later valid ACK can settle during passive page
   // navigation, but the extra admission guard can never authorize a replay.
   submitOrdinary(scope,record,parsed,admit).finally(()=>{
     if(ordinaryDeferred===d)cancelOrdinaryDeferred()
   })
 },{flush:'post'})
}
function commitOrdinary(p,event){
 const scope=ordinaryEventScope(p,event)
 if(!scope)return
 const key=ordinaryFieldKey(scope),record=fieldDrafts.value[key]
 const presentation=ordinaryPresentation.value
 if(presentation&&presentation.scope.node===scope.node&&presentation.scope.key===scope.key)ordinaryPresentation.value=null
 if(ordinaryIME.has(event.target)||!sameOrdinaryField(scope,record)||!sameJson(record.base,scope.base)||ordinarySaving||
    ordinaryBlocked.has(scope.workspace)||mutationBusy.value||currentMoveBlocked.value||batchBlocksParameters.value)return
 const parsed=parseOrdinaryField(p.kind,record.text)
 if(!parsed.valid)return
 if(sameJson(parsed.value,scope.base)){delete fieldDrafts.value[key];return}
 if(event.isTrusted&&selection.active()){deferOrdinaryBlur(scope,record,parsed,event.target);return}
 submitOrdinary(scope,record,parsed)
}
function ordinaryKeydown(p,event){
 if(!event.isTrusted||event.isComposing||event.keyCode===229||ordinaryIME.has(event.target)||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return
 if(event.key==='Enter'){event.preventDefault();event.target.blur();return}
 if(event.key!=='Escape'||ordinarySaving||mutationBusy.value||ordinaryBlocked.has(active.value)||currentMoveBlocked.value||batchBlocksParameters.value)return
 const scope=ordinaryEventScope(p,event),record=scope&&fieldDrafts.value[ordinaryFieldKey(scope)]
 if(!scope||!sameOrdinaryField(scope,record))return
 event.preventDefault();event.stopPropagation()
 ordinaryPresentation.value=null
 delete fieldDrafts.value[ordinaryFieldKey(scope)]
 event.target.value=ordinaryText(p.kind,scope.base)
}
async function runPreflight(){
 if(!canAuthor||busy.value||!active.value||browsing.value)return
 if(frameOutputGuard('预检')||!await gestureBarrier()||frameOutputGuard('预检'))return
 if(!canAuthor||busy.value||!active.value||browsing.value)return
 busy.value=true;notice.value='';plan.value=null
 try{plan.value=await requestAuthoring('preflight',active.value,{revision:revision.value});notice.value=plan.value.message}
 catch(e){notice.value=e.message}
 finally{busy.value=false}
}

const width=248
const panning=ref(false),annotationMoving=ref(false),spaceArmed=ref(false),spaceDragging=ref(false)
const spaceClicks=createSpaceClickGuard()
let clipboardSpaceHeld=false
let observer, frame=0, drag=null, nativeReady=false, cameraEpoch=0
// Geometry carries the exact graph object whose links and node DOM were
// measured. Coordinate-only gestures mutate that object in place and never
// invalidate this identity. Full structural receipts replace it.
let projectedGraph=null,projectedWorkspace=null,projectionDisposed=false,projectionIncomplete=false
const cameraMotion=createPanCoalescer(value=>{pan.value=value})
async function load(id,frameReadback=null,topologyReadback=null,batchReadback=null,moveReadback=null,ordinaryIntent=null){
 if(templateWorkWriting.value&&replacementController().inFlight(id)){notice.value='原工作区替换正在核对，请等待确认后重新读取。';return false}
 libraryDrag.cancel();selection.cancelGroup()
 const readbackCurrent=()=>Boolean(frameReadback&&frameBlocked.has(id)&&id===active.value&&!browsing.value&&!composing.value&&!closeFrozen.value&&page.value==='graph'&&frameReadback.graph===graph.value&&frameReadback.host===host.value)
 const topologyReadbackCurrent=()=>Boolean(topologyReadback&&topologyBlocked.value.has(id)&&topologyReadback.workspace===id&&
   active.value===id&&topologyReadback.host===host.value&&topologyReadback.graph===graph.value&&topologyReadback.layout===layout.value&&
   topologyReadback.revision===revision.value&&page.value==='graph'&&!browsing.value&&!composing.value&&!closeFrozen.value)
 const batchReadbackCurrent=()=>Boolean(batchReadback&&batchUnknown.get(id)===batchReadback.intent&&batchReadback.workspace===id&&active.value===id&&batchReadback.host===host.value&&batchReadback.intent.host===host.value&&batchReadback.graph===graph.value&&batchReadback.layout===layout.value&&batchReadback.revision===revision.value&&(batchReadback.intent.key!=='directory'||batchReadback.pageEpoch===movePageEpoch&&batchReadback.cameraEpoch===cameraEpoch&&batchReadback.selected===selected.value&&sameJson(batchReadback.ids,composeIds.value))&&page.value==='graph'&&!browsing.value&&!composing.value&&!closeFrozen.value)
 const moveReadbackCurrent=()=>Boolean(moveReadback&&moveTargetBlocked.get(id)===moveReadback.intent&&active.value===id&&
   host.value===moveReadback.host&&host.value===moveReadback.intent.host&&graph.value===moveReadback.graph&&layout.value===moveReadback.layout&&
   revision.value===moveReadback.revision&&movePageEpoch===moveReadback.pageEpoch&&page.value==='graph'&&!browsing.value&&!composing.value&&!closeFrozen.value)
 const ordinaryReadbackEpoch=movePageEpoch
 const ordinaryReadbackCurrent=()=>Boolean(ordinaryReadbackEpoch===movePageEpoch&&ordinaryIntent&&ordinaryBlocked.get(id)===ordinaryIntent&&id===active.value&&page.value==='graph'&&!browsing.value&&!composing.value&&!closeFrozen.value&&ordinaryScopeCurrent(ordinaryIntent.scope))
 function readbackAllowed(){
   if(ordinaryOutputUnavailable.value&&!ordinaryReadbackCurrent()&&!(frameReadback&&readbackCurrent()&&!ordinaryBlocked.has(id))){notice.value=ordinaryMessage();return false}
   if(browsing.value&&Object.keys(fieldDrafts.value).length){notice.value='父工作流有未应用输入，请先返回父层处理后再切换或重新读取。';return false}
   if(moveReadback&&!moveReadbackCurrent()){notice.value=moveReadbackNotice;return false}
   if(batchProposal.value){notice.value='请先取消批量'+activeBatchLabel()+'提案。';return false}
   if(batchReadback&&!batchReadbackCurrent()){notice.value='批量'+batchLabel(batchReadback.intent.key)+'读回范围已改变，请返回原工作区重新读取。';return false}
   // Topology recovery alone does not grant permission to discard frame drafts.
   if(frameReadback?!readbackCurrent():frameDraftWouldBeLost(Boolean(batchReadback),true,Boolean(ordinaryIntent)))return false
   if(topologyReadback&&!topologyReadbackCurrent()){notice.value='节点排列读回范围已改变，请返回原工作区重新读取。';return false}
   return true
 }
 if(busy.value||!id||!readbackAllowed())return
 if(!await gestureBarrier())return
  if(busy.value||!id||!readbackAllowed())return
  if(templateWorkWriting.value&&replacementController().inFlight(id)){notice.value='原工作区替换正在核对，请等待确认后重新读取。';return false}
  clearGesture();pendingPort.value=null;plan.value=null;notice.value=''
  if(canAuthor&&moveTargetBlocked.get(id)?.kind==='template-replace'){
    const prior=replacementController().prior(id)
    if(!prior){notice.value=replaceReadbackNotice;return false}
    if(id!==active.value){stateToGraph(copyGraph(prior),id,true);installedModules.value=[];installedNotice.value='当前工作区待核对，暂不刷新模块库。'}
    notice.value=replaceReadbackNotice;return false
  }
  if(canAuthor){
    busy.value=true
    try{
      const state=await requestAuthoring('load',id)
      if(moveReadback&&(!moveReadbackCurrent()||!validAuthoringReadback(state,moveReadback.host)))throw Error(moveReadbackNotice)
      if(batchReadback&&(!batchReadbackCurrent()||!validAuthoringReadback(state,batchReadback.host)||batchReadback.intent.key==='directory'&&!validOutputBatchReadback(state,batchReadback.host,data.modules)))throw Error('批量'+batchLabel(batchReadback.intent.key)+'读回未确认，保留当前画布；请重新读取。')
      if(topologyReadback&&(!topologyReadbackCurrent()||!validAuthoringReadback(state,topologyReadback.host)))
        throw Error('节点排列读回未确认，保留当前画布；请重新读取。')
      if(frameReadback&&(!readbackCurrent()||!validFrameReadback(state,frameReadback.host)))throw Error('时间范围读回未确认，保留现有输入。')
      let retained=frameReadback?restoreFrameReadbackDrafts(frameReadback.graph,state.graph,frameReadback.drafts,id,frameReadback.host):null
      if(frameReadback){
        if(firstOrdinaryDraft(fieldDrafts.value)&&!sameJson(state.graph.composites,graph.value.composites))throw Error('模块定义已改变，保留现有输入。')
        for(const [key,r] of Object.entries(fieldDrafts.value).filter(([,r])=>ordinaryRecord(r))){
          const n=state.graph.nodes.find(n=>n.id===r.id)
          if(!retained[key]||n?.ref!==r.ref||ordinaryPin(r.ref,state.graph)!==r.pin||!state.modules.find(m=>m.ref===r.ref)?.parameters.some(p=>p.key===r.key&&p.kind===r.fieldKind)||!sameJson(n.params?.[r.key],r.base))
            throw Error('其他未保存参数基线已改变，保留现有输入。')
        }
      }
      if(ordinaryIntent){
        const scope=ordinaryIntent.scope,key=ordinaryFieldKey(scope),record=fieldDrafts.value[key]
        if(!ordinaryReadbackCurrent()||!validAuthoringReadback(state,scope.host)||!sameJson(state.graph.composites,graph.value.composites)||!state.revision.startsWith('stored:')||state.revision===ordinaryIntent.revision||record!==ordinaryIntent.record||!sameOrdinaryField(scope,record))
          throw Error('参数读回未确认，保留输入；不会自动重发。')
        const parsed=parseOrdinaryField(record.fieldKind,record.text)
        const target=state.graph.nodes.find(n=>n.id===scope.id)
        if(!parsed.valid||target?.ref!==scope.ref||ordinaryPin(scope.ref,state.graph)!==scope.pin||!state.modules.find(m=>m.ref===scope.ref)?.parameters.some(p=>p.key===scope.key&&p.kind===scope.kind)||!sameJson(target.params?.[scope.key],parsed.value))
          throw Error('当前权威值与上次参数请求不匹配，继续保留未确认输入。')
        // Replacing the root is safe only when every other buffered field
        // still names the same existing field and exact saved base.
        retained={...fieldDrafts.value,...retained};delete retained[key]
        for(const r of Object.values(retained).filter(ordinaryRecord)){
          const n=state.graph.nodes.find(n=>n.id===r.id)
          if(n?.ref!==r.ref||ordinaryPin(r.ref,state.graph)!==r.pin||!state.modules.find(m=>m.ref===r.ref)?.parameters.some(p=>p.key===r.key&&p.kind===r.fieldKind)||!sameJson(n.params?.[r.key],r.base))throw Error('其他未保存参数基线已改变，保留现有输入。')
        }
        notice.value='已重新读取：当前参数与上次请求一致；不会自动重发。'
      }
      const keepView=Boolean(ordinaryIntent)||batchReadback?.intent.key==='directory'
      stateToGraph(state,id,!keepView,keepView,retained);if(ordinaryIntent)ordinaryBlocked.delete(id);await readInstalled();return true
    }
    catch(e){notice.value=e.message;return false}
    finally{busy.value=false}
    return
  }
  const t=data.templates.find(x=>x.id===id);if(!t)return
  host.value=t.host;graph.value=copyGraph(t.graph);active.value=id;selection.only(graph.value.nodes[0]?.id);zoom.value=1;pan.value={x:36,y:40};nextTick(()=>fit(false))
}
function switchHost(value){load(data.templates.find(t=>t.host===value)?.id)}
function scheduleEdges(){if(frame)return;frame=requestAnimationFrame(()=>{frame=0;measureEdges()})}
function projectionCurrent(){return projectedGraph===graph.value&&projectedWorkspace===workspace.value}
function refreshGraphProjection(force=false){
 if(projectionDisposed)return false
 if(force)projectedWorkspace=null
 if(projectionCurrent()||!graph.value)return true
 // A regular queued measurement can be superseded by this structural pass.
 // New Vue DOM is already patched in the post watcher; publish once before
 // the next user task/paint instead of waiting for the ordinary rAF lane.
 if(frame){cancelAnimationFrame(frame);frame=0}
 if(measureEdges())return true
 // A hidden/unmounted/incomplete graph is not ready. Do not hit or drag its
 // predecessor's links. Keep the identity dirty, with one bounded rAF retry
 // while visible; later show/resize/input checkpoints can recover it.
 if(edges.value.length)edges.value=[]
 if(page.value==='graph'&&workspace.value&&viewport.value?.clientWidth&&viewport.value?.clientHeight)scheduleEdges()
 return false
}
function measureEdges(){
 const target=graph.value,rootEl=workspace.value,view=viewport.value,structural=!projectionCurrent()
 if(projectionDisposed||nudgePreview.active()||selection.active()||page.value!=='graph'||!rootEl||!target||!view||(structural&&(!view.clientWidth||!view.clientHeight)))return false
 const root=rootEl.getBoundingClientRect(), sockets=new Map(),heights={}
 const mapHeights=minimapOpen.value?new Map():null
 const articles=rootEl.querySelectorAll('article[data-node-id]')
 if(structural&&articles.length!==target.nodes.length)return false
 const ids=structural?new Set(target.nodes.map(n=>n.id)):null
 for(const el of articles){
   const id=el.dataset.nodeId
   if(ids&&(!ids.delete(id)||el.offsetWidth<=0))return false
   if(layout.value.groups.length) heights[id]=el.offsetHeight
   if(mapHeights)mapHeights.set(id,heights[id]??el.offsetHeight)
   el.querySelectorAll('[data-port-id]').forEach(port=>{
     const socket=port.querySelector('button');if(!socket)return;const r=socket.getBoundingClientRect()
     const x=(r.left+r.width/2-root.left)/zoom.value,y=(r.top+r.height/2-root.top)/zoom.value
     if(r.width>0&&r.height>0&&Number.isFinite(x)&&Number.isFinite(y))
       sockets.set(id+'|'+port.dataset.portDirection+'|'+port.dataset.portId,{x,y})
   })
 }
 if(ids?.size)return false
 const next=[]
 for(const [i,e] of target.edges.entries()){
   const a=sockets.get(e.source+'|output|'+e.output),b=sockets.get(e.target+'|input|'+e.input)
   // Preserve the prior editor's degraded behavior for a truly absent
   // visible port (e.g. unsupported preview metadata): omit that edge,
   // never retain a previous graph's path or block every unrelated node.
   if(!a||!b)continue
   next.push({id:'edge-'+i,key:JSON.stringify([e.source,e.output,e.target,e.input]),link:e,revision:revision.value,x1:a.x,y1:a.y,x2:b.x,y2:b.y})
 }
 nodeHeights.value=heights
 if(mapHeights&&minimapOpen.value){
   if(!minimapFits(view))closeMinimap()
   else minimapSnapshot.value={model:minimapGeometry(target.nodes,width,mapHeights),size:Object.freeze({width:view.clientWidth,height:view.clientHeight}),graph:target,root:rootEl,viewport:view,revision:revision.value,host:host.value,active:active.value}
 }
 edges.value=next
 projectedGraph=target;projectedWorkspace=rootEl
 projectionIncomplete=next.length!==target.edges.length
 // A partial but CURRENT graph is safe for its other nodes. Attempt one
 // ordinary retry for delayed DOM, not a loop on a missing port. If it is
 // deferred by a real gesture, the idle checkpoint below can retry.
 if(structural&&projectionIncomplete)scheduleEdges()
 if(!nativeReady && embeddedPreview && graph.value.nodes.length===4 && edges.value.length===5){
   nativeReady=true
   nextTick(()=>window.__TAURI__.core.invoke('studio_ready',{
     productVersion:data.productVersion,kitVersion:kit.version,
     nodes:workspace.value.querySelectorAll('.zgy-gnode').length,
     edges:workspace.value.querySelectorAll('.zgy-gedge').length
   }).catch(e=>{nativeReady=false;console.error('Native readiness:',e)}))
 }
 return true
}
function fit(remeasure=true){
 if(closeFrozen.value||gridSnap.value&&selection.active())return
 libraryDrag.cancel();selection.cancelGroup();cameraEpoch++
 if(drag)clearGesture();else cameraMotion.flush()
 if(!viewport.value||!graph.value)return
 const rootLayout=!browsing.value&&canAuthor?layout.value:{notes:[],groups:[]}
 if(!graph.value.nodes.length&&!rootLayout.notes.length){zoom.value=1;pan.value={x:36,y:40};edges.value=[];return}
 const margin=rootLayout.groups.length?40:0
 const x=Math.max(...graph.value.nodes.map(n=>n.x+width+margin),...rootLayout.notes.map(n=>n.x+212)),y=Math.max(...graph.value.nodes.map(n=>n.y+Math.max(210,nodeHeights.value[n.id]||0)+margin),...rootLayout.notes.map(n=>n.y+125))
 const minX=Math.min(0,...graph.value.nodes.map(n=>n.x-margin),...rootLayout.notes.map(n=>n.x)),minY=Math.min(0,...graph.value.nodes.map(n=>n.y-margin),...rootLayout.notes.map(n=>n.y))
 const rect=viewport.value.getBoundingClientRect()
 zoom.value=Math.max(.25,Math.min(1,(rect.width-65)/(x-minX),(rect.height-65)/(y-minY)))
 pan.value={x:Math.max(32,(rect.width-(x-minX)*zoom.value)/2)-minX*zoom.value,y:Math.max(32,(rect.height-(y-minY)*zoom.value)/2)-minY*zoom.value};if(remeasure!==false)nextTick(scheduleEdges)
}
function wheel(e){if(closeFrozen.value)return;if(libraryDrag.active())libraryDrag.cancel();if(selection.active()||annotationMoving.value)return;cameraMotion.flush();const r=viewport.value.getBoundingClientRect(),px=e.clientX-r.left,py=e.clientY-r.top,old=zoom.value
 const z=Math.max(.25,Math.min(2.5,old*Math.exp(-e.deltaY*.0015)))
 if(z===old)return
 cameraEpoch++
 // 缩放和平移共同作用于端口及 SVG；端点已经是逻辑坐标，不重测。
 pan.value={x:px-(px-pan.value.x)*z/old,y:py-(py-pan.value.y)*z/old};zoom.value=z
 // A wheel event during a captured pan changes the camera origin. Rebase the
 // drag to its most recent real move so the next move cannot undo that anchor.
 if(drag){drag.x=drag.lastX;drag.y=drag.lastY;drag.px=pan.value.x;drag.py=pan.value.y}}
// Ignore a double-click synthesized from a drag, never a fresh pair of clicks
// immediately after panning. Middle-button movements are not left clicks.
const lastLeftDrags=[]
function showNodeSearch(e){
 if(closeFrozen.value||templateCreateWriting.value)return
 if(e.shiftKey||drag||selection.active()||e.type==='dblclick'&&lastLeftDrags.some(Boolean))return
 if(waitForWire(e))return
 wire.value?.openPalette(e)
}
function openWireInsert(line,event,atPointer=true){
 if(!editable()||selection.active()||drag||!line||atPointer&&!currentVisibleWire(line)||!edgeDraftsReady())return
 if(waitForWire(event))return
 if(line.revision!==revision.value||!graph.value.edges.includes(line.link))return
 // Double-click's first native click may have selected this line. Restore
 // its exact pre-click node selection so insertion keeps its old semantics.
 const scope=selectedEdge.value
 if(event.type==='dblclick'&&scope?.key===line.key&&sameEdgeSelection(scope,edgeAuthority()))selection.set(scope.priorIds,scope.priorFocus)
 clearEdgeSelection();event.preventDefault()
 const rect=viewport.value.getBoundingClientRect()
 const pt=atPointer?{x:event.clientX,y:event.clientY}:{
   x:rect.left+pan.value.x+zoom.value*(line.x1+line.x2)/2,
   y:rect.top+pan.value.y+zoom.value*(line.y1+line.y2)/2}
 wire.value?.openInsert(line.link,pt,event.currentTarget)
}
function spacePanEligible(){
 return Boolean(graph.value&&page.value==='graph'&&!hardBusy.value&&!composing.value&&!annotationDraft.value&&!nodeMenu.value&&!drag&&!selection.active()&&!annotationMoving.value&&!nudgePreview.active()&&!libraryDrag.active()&&!pendingPort.value&&!wire.value?.interactionActive&&
   !viewport.value?.querySelector('[role=dialog],dialog'))
}
function spaceKeyUp(e){if(e.isTrusted&&isSpace(e)){spaceArmed.value=false;clipboardSpaceHeld=false}}
// SVG paths are not focus targets: their native pointerdown may blur the
// viewport to body before the next click/dblclick. Keep the edge in that
// narrow case; a real outside pointer/focus or window blur still clears it.
function canvasBlur(e){if(!templatePanelOpen.value&&e?.relatedTarget&&!templateTarget(e.relatedTarget)&&!minimapTarget(e.relatedTarget)&&!wireVisibilityTarget(e.relatedTarget)&&!focusToggleTarget(e.relatedTarget))clearEdgeSelection();keyboard.cancel();cancelSpacePan()}
function edgeOutside(e){if(selectedEdge.value&&!viewport.value?.contains(e.target)&&!templateTarget(e.target)&&!minimapTarget(e.target)&&!wireVisibilityTarget(e.target)&&!focusToggleTarget(e.target))clearEdgeSelection()}
function spaceVisibility(){if(document.hidden){cancelSpacePan();selection.cancelGroup()}}
function checkSpaceCapture(e){
 if(drag?.kind==='space'&&e.pointerId===drag.pointer&&(e.type==='pointercancel'||!viewport.value?.hasPointerCapture(e.pointerId)))cancelSpacePan()
}
function cancelSpacePan(){
 spaceArmed.value=false;clipboardSpaceHeld=false
 if(drag?.kind!=='space')return
 const pointer=drag.pointer;drag=null;spaceDragging.value=false;panning.value=false;cameraMotion.cancel()
 recordLeftDrag(true)
 if(viewport.value?.hasPointerCapture(pointer))viewport.value.releasePointerCapture(pointer)
}
function canvasPointerDown(e){
 selection.freshHeaderTail(e)
 if(e.target?.closest?.('.canvas-find')||minimapTarget(e.target))return
 if(graph.value&&!projectionCurrent()&&e.isTrusted&&!refreshGraphProjection()&&e.target?.closest?.('article[data-node-id],[data-insert-edge]')){
   // No valid geometry for this graph yet. Do not let a stale edge or a node
   // gesture take a snapshot of the preceding graph. Ordinary pan/search
   // and toolbar admission stay independent.
   e.preventDefault();e.stopImmediatePropagation();return
 }
 if(e.isTrusted&&e.isPrimary&&e.button===0&&!spaceArmed.value&&!e.target?.matches?.('.zgy-gedge__hit'))clearEdgeSelection()
 cameraMotion.flush();keyboard.cancel();spaceClicks.fresh(e)
 if(startSocketPan(e))return
 if(!spaceArmed.value||!primaryLeft(e))return
 if(!spacePanEligible()){spaceArmed.value=false;return}
 if(!viewport.value?.contains(e.target)||e.target.closest?.('[role=dialog],dialog,[role=menu],.wire-panel,input,textarea,select,a,[contenteditable=true]'))return
 // Capture at viewport before Kit node/port/annotation handlers can claim it.
 // Canvas furniture buttons remain usable normally; a previously armed Space
 // makes their mouse press a camera gesture instead of editing/connecting.
 e.preventDefault();e.stopImmediatePropagation();spaceClicks.capture(e.pointerId)
 try{beginCameraPan(e,'space')}
 catch{drag=null;panning.value=false;spaceDragging.value=false;spaceArmed.value=false;cameraMotion.cancel()}
}
function canvasClick(e){
 if(e.target?.closest?.('.canvas-find')||minimapTarget(e.target))return
 if(e.isTrusted&&e.detail===0&&e.target?.closest?.('[data-port-id]')&&!projectionCurrent()&&!refreshGraphProjection()){
   e.preventDefault();e.stopImmediatePropagation();return
 }
 if(selection.suppressHeaderClick(e)||spaceClicks.click(e)){e.preventDefault();e.stopImmediatePropagation();return}
 canvasKeyClick(e);focusNodeCanvas(e)
}
function canvasDoubleClick(e){
 if(minimapTarget(e.target))return
 if(selection.suppressHeaderDouble(e)||spaceClicks.double(e)){e.preventDefault();e.stopImmediatePropagation()}
}
function beginCameraPan(e,kind='normal',alreadyCaptured=false){
 if(!alreadyCaptured)e.preventDefault();cameraMotion.flush()
 cameraEpoch++;panning.value=true;drag={kind,pointer:e.pointerId,button:e.button,moved:false,x:e.clientX,y:e.clientY,lastX:e.clientX,lastY:e.clientY,px:pan.value.x,py:pan.value.y,
   terminalMouse:kind==='normal'&&trustedPrimaryMouse(e),downX:e.clientX,downY:e.clientY,seenMove:false}
 if(kind==='space')spaceDragging.value=true
 if(!alreadyCaptured)viewport.value.setPointerCapture(e.pointerId)
}
function startSocketPan(e){
 // No extra socket lookup for the ordinary left/Space or non-mouse paths.
 if(e.button!==1||e.isTrusted!==true||e.isPrimary!==true||e.pointerType!=='mouse')return false
 const allowed=()=>page.value==='graph'&&!closeFrozen.value&&!annotationMoving.value&&!selection.active()&&!drag
 if(!allowed())return false
 const view=viewport.value,root=workspace.value,basis=graph.value
 if(!socketMiddlePanTarget(e,view,root,basis,specFor)||!trySocketPanCapture(view,e.pointerId))return false
 // Capture can only belong to this new press. Recheck scope before assigning
 // the ordinary actor, and release just that capture if admission changed.
 if(!allowed()||view!==viewport.value||root!==workspace.value||basis!==graph.value){
   releaseSocketPanCapture(view,e.pointerId);return false
 }
 const wasPanning=panning.value
 try{beginCameraPan(e,'normal',true)}
 catch{
   if(drag?.kind==='normal'&&drag.pointer===e.pointerId){drag=null;panning.value=false;cameraMotion.cancel()}
   else if(!drag&&!wasPanning)panning.value=false
   releaseSocketPanCapture(view,e.pointerId);return false
 }
 e.preventDefault();e.stopImmediatePropagation();return true
}
function startPan(e){
 if(closeFrozen.value)return
 if(annotationMoving.value)return
 if(e.target===viewport.value&&e.button===0){viewport.value.focus({preventScroll:true});wire.value?.cancel()}
 if(selection.beginBox(e)||selection.active())return
 if(drag||e.button!==1&&!(e.button===0&&e.target===viewport.value))return
 beginCameraPan(e)
}
function recordLeftDrag(value){lastLeftDrags.push(value);if(lastLeftDrags.length>2)lastLeftDrags.shift()}
function movePan(e){
 if(selection.updateBox(e))return
 if(!drag||e.pointerId!==drag.pointer)return
 if(drag.terminalMouse&&!drag.seenMove&&e.type==='pointermove'&&trustedPrimaryMouse(e))drag.seenMove=true
 const dx=e.clientX-drag.x,dy=e.clientY-drag.y
 drag.lastX=e.clientX;drag.lastY=e.clientY
 if(Math.hypot(dx,dy)>=5)drag.moved=true
 const point={x:drag.px+dx,y:drag.py+dy}
 // A camera change invalidates a transient wire immediately, not one frame later.
 if((point.x!==pan.value.x||point.y!==pan.value.y)&&(pendingPort.value||wire.value?.interactionActive))wire.value?.cameraChanged()
 cameraMotion.push(point)
}
function endPan(e){
 if(selection.finishBox(e)){lastLeftDrags.push(true);if(lastLeftDrags.length>2)lastLeftDrags.shift();return}
 if(!drag||e.pointerId!==drag.pointer)return
 if(drag.kind==='space'){
   if(e.type==='pointerup')movePan(e)
   else spaceArmed.value=false
   cameraMotion.flush();drag=null;spaceDragging.value=false;panning.value=false;recordLeftDrag(true);return
 }
 const endpoint=normalPanEndpoint(drag,e)
 if(endpoint){
   // Classify the complete drag before the ordinary blank-click path clears
   // selection. A wheel may have rebased the absolute motion origin.
   if(endpoint.moved)drag.moved=true
   if(endpoint.update)movePan(e)
 }
 cameraMotion.flush()
 if(drag.button===0){
   if(!drag.moved&&e.type==='pointerup'&&!browsing.value&&!composing.value)selection.set([])
   recordLeftDrag((e.type==='pointercancel'||e.type==='lostpointercapture')||drag.moved||Math.hypot(e.clientX-drag.x,e.clientY-drag.y)>=5)
 }
 drag=null;panning.value=false
}
function captureLost(e){
 selection.captureLost(e)
 // 捕获丢失不一定对应 pointerup；只结束与此事件匹配的平移。
 if(drag?.pointer===e.pointerId)endPan(e)
}
async function exportGraph(){
 if(frameOutputGuard('导出')||!await gestureBarrier()||frameOutputGuard('导出'))return
 if(busy.value||browsing.value||composing.value||!graph.value)return
 const a=document.createElement('a');const url=URL.createObjectURL(new Blob([JSON.stringify(graph.value,null,2)],{type:'application/json'}));a.href=url;a.download=active.value+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function clearGesture(preserveCamera=false){
 cancelOrdinaryDeferred();clearEdgeSelection();invalidateClipboardCopy();cancelSpacePan();libraryDrag.cancel();cameraMotion.flush();keyboard.cancel();selection.cancel()
 if(preserveCamera===true){annotationMoving.value=false;return}
 const pointer=drag?.pointer;drag=null;panning.value=false;annotationMoving.value=false
 if(pointer!==undefined&&viewport.value?.hasPointerCapture(pointer))viewport.value.releasePointerCapture(pointer)
}
// Library pointer identity is a pinned local module record, never a DOM
// attribute or external drag payload. Dynamic module/graph changes invalidate
// the drag, and only its matching pointerup may issue a structural add.
const {previewState:libraryPreviewState,highlightKey:libraryEdgeKey,active:libraryDragActive,setActive:setLibraryDragActive,publish:publishLibraryPreview}=createLibraryDragPresentation()
const libraryNodeHeight=m=>Math.max(210,90+32*Math.max(m.inputs?.length||0,m.outputs?.length||0))
const libraryRows=source=>source==='builtin'?filtered.value:source==='installed'?filteredInstalled.value:source==='embedded'?filteredEmbedded.value:[]
const moduleChoiceSha=(m,source)=>source==='builtin'?m?.pinSha256:m?.sha256
const pinMatches=(m,identity)=>m?.ref===identity.ref&&(m.sha256||'')===identity.sha256&&moduleChoiceSha(m,identity.source)===identity.choiceSha
const libraryModuleMemos=new WeakMap()
function libraryModule(identity){
 const rows=libraryRows(identity.source)
 // Revalidate only when the cached filtered catalog array changes; the
 // frozen drag identity and source pin remain authoritative throughout.
 let cached=libraryModuleMemos.get(identity)
 if(!cached||cached.rows!==rows){
   cached={rows,module:rows===identity.rows?identity.module:rows.find(m=>pinMatches(m,identity))}
   libraryModuleMemos.set(identity,cached)
 }
 return pinMatches(cached.module,identity)?cached.module:null
}
function libraryAllowed(identity,el=null){
 return Boolean(editable()&&!gestureSaving.value&&!selection.active()&&!annotationMoving.value&&!panning.value&&!nudgePreview.active()&&
   !annotationDraft.value&&!pendingPort.value&&!wire.value?.interactionActive&&
   (!el||el.isConnected)&&identity.workspace===active.value&&identity.revision===revision.value&&identity.host===host.value&&libraryModule(identity))
}
function libraryObstacles(){
 const root=workspace.value
 const heights=Object.fromEntries(Array.from(root?.querySelectorAll('article[data-node-id]')||[],el=>[el.dataset.nodeId,el.offsetHeight]))
 const obstacles=graph.value.nodes.map(n=>({x:n.x,y:n.y,w:width,h:heights[n.id]||210}))
 const notes=Object.fromEntries(Array.from(root?.querySelectorAll('.canvas-note[data-annotation-id]')||[],el=>[el.dataset.annotationId,el.offsetHeight]))
 for(const n of layout.value.notes)obstacles.push({x:n.x,y:n.y,w:212,h:notes[n.id]||125})
 // Group bodies are visual backgrounds, but don't cover their edit labels.
 const bounds=viewport.value?.getBoundingClientRect()
 if(bounds)for(const el of root?.querySelectorAll('[data-testid="group-label"]')||[]){
   const rect=el.getBoundingClientRect()
   obstacles.push({x:(rect.left-bounds.left-pan.value.x)/zoom.value,y:(rect.top-bounds.top-pan.value.y)/zoom.value,w:rect.width/zoom.value,h:rect.height/zoom.value})
 }
 return obstacles
}
function libraryScopeCurrent(identity){
 return Boolean(identity&&(!identity.wireVisibility||identity.wireVisibility===wireVisibilityToken.value)&&
   identity.graph===graph.value&&identity.edges===edges.value&&identity.viewport===viewport.value&&
   identity.root===workspace.value&&projectionCurrent()&&identity.workspace===active.value&&identity.revision===revision.value&&identity.host===host.value&&
   identity.cameraEpoch===cameraEpoch&&identity.zoom===zoom.value&&identity.pan.x===pan.value.x&&identity.pan.y===pan.value.y&&
   page.value==='graph'&&!browsing.value&&!composing.value&&!closeFrozen.value&&identity.element.isConnected)
}
function libraryWireAllowed(identity){
 return libraryScopeCurrent(identity)&&!edgeDisconnectBlocked.has(identity.workspace)&&!annotationDraft.value&&
   !Object.keys(fieldDrafts.value).length&&!gestures.pending()&&!authoringAdmission.snapshot().ordinaryWrites
}
function libraryPlacement(point,identity,phase){
 // Only start / genuine in-viewport pointerup read the whole obstacle set.
 if(phase==='release')cameraMotion.flush()
 if(!libraryScopeCurrent(identity))return null
 const bounds=viewport.value?.getBoundingClientRect()
 if(!bounds||point.x<bounds.left||point.y<bounds.top||point.x>=bounds.right||point.y>=bounds.bottom)return null
 return dropNodePlacement({point,viewport:bounds,pan:pan.value,zoom:zoom.value,width,height:identity.height,
   obstacles:phase==='release'?libraryObstacles():identity.obstacles})
}
function libraryPlainLocate(point,identity,phase){
 const placement=libraryPlacement(point,identity,phase)
 if(!placement)return null
 const hit=classifyPlainLibraryHit(document.elementFromPoint(point.x,point.y),viewport.value)
 if(hit.mode==='outside')return null
 return {...placement,mode:hit.mode,valid:placement.valid&&hit.mode==='blank',phase:hit.mode==='blank'?'idle':'invalid'}
}
function libraryProbe(point,identity,phase){
 const placement=libraryPlacement(point,identity,phase)
 if(!placement)return null
 const el=viewport.value,hit=classifyLibraryHit(document.elementsFromPoint(point.x,point.y),el,identity.wireHits)
 if(hit.mode==='outside')return null
 const eligible=hit.mode==='wire'&&libraryWireAllowed(identity)&&canTryWire(identity,hit.entry)
 return {...placement,...hit,eligible,valid:placement.valid&&hit.mode!=='blocked'}
}
const libraryWireDrop=createLibraryWireDrop({probe:libraryProbe,scopeCurrent:identity=>libraryScopeCurrent(identity)&&libraryAllowed(identity),
 request:authoringAdmission.insertChoices,publish:(value,identity)=>publishLibraryPreview(value?{...value,label:identity.label}:null)})
async function libraryCommit(identity,point,placement){
 const m=libraryModule(identity)
 if(!m||!libraryScopeCurrent(identity)||!libraryAllowed(identity)||!placement?.valid)return
 if(placement.mode==='blank'){
   newModule(m,identity.source==='embedded',placement.position);return
 }
 const permit=placement.permit
 if(placement.mode!=='wire'||!permit)return
 const {entry,choice,position}=permit
 const edgeScope={graph:identity.graph,workspace:identity.workspace,host:identity.host,rev:identity.revision,
   key:entry.key,link:entry.line.link,tuple:entry.tuple}
 // A permit is single-use data from the just-retired gesture. No late
 // choices response or geometry inference is allowed to trigger an edit.
 const stillPermitted=()=>libraryWireAllowed(identity)&&libraryModule(identity)&&sameEdgeSelection(edgeScope,edgeAuthority())&&
   choice.source===identity.source&&choice.ref===identity.ref&&choice.sha256===identity.choiceSha
 if(!stillPermitted())return
 const id='n_'+crypto.randomUUID().replaceAll('-','')
 const ops=makeSpliceOps(entry.tuple,choice,id,position)
 if(!ops)return
 const saved=await saveOps(ops,{preserveCamera:true,insertScope:{graph:identity.graph,workspace:identity.workspace,revision:identity.revision},
   insertChoice:{source:choice.source,ref:choice.ref,sha256:choice.sha256},insertPermitGuard:stillPermitted})
 if(saved&&active.value===identity.workspace&&page.value==='graph'&&!browsing.value&&!composing.value&&graph.value?.nodes.some(n=>n.id===id))selection.only(id)
}
const libraryDrag=createLibraryDrag({allowed:libraryAllowed,
 locate:(point,identity,phase)=>identity.wireCapable?libraryWireDrop.observe(point,identity,phase):libraryPlainLocate(point,identity,phase),
 commit:libraryCommit,start:identity=>{setLibraryDragActive(true);if(identity.wireCapable)libraryWireDrop.start(identity)},
 retire:identity=>{setLibraryDragActive(false);if(identity.wireCapable)libraryWireDrop.retire(identity)},
 track:(point,identity)=>{if(identity.wireCapable)libraryWireDrop.track(point,identity)},publish:publishLibraryPreview})
function beginLibraryDrag(event,m,source){
 if(event.isTrusted!==true)return
 libraryDrag.resetSuppression()
 if(event.button!==0||event.pointerType!=='mouse'||event.target?.closest('button,input,textarea,select,a,label,[role=button],[contenteditable=true]'))return
 const rows=libraryRows(source)
 if(!rows.includes(m))return
 const ports=values=>Object.freeze((values||[]).map(({name,artifact})=>Object.freeze({name,artifact})))
 const identity={source,ref:m.ref,sha256:m.sha256||'',choiceSha:moduleChoiceSha(m,source),workspace:active.value,revision:revision.value,
   host:host.value,label:m.label,height:libraryNodeHeight(m),element:event.currentTarget,rows,module:m,inputs:ports(m.inputs),outputs:ports(m.outputs),obstacles:[]}
 if(!libraryAllowed(identity,event.currentTarget)||!projectionCurrent()&&!refreshGraphProjection())return
 cameraMotion.flush()
 const wireCapable=canSpliceLibraryModule(identity)
 if(onlySelectedWires.value){
   const token=wireVisibilityToken.value
   const expected=token.effective?relatedCanvasEdges(edges.value,new Set(token.selection),token.pendingId,token.selectedKey,token.active):edges.value
   if(!exactRenderedWireKeys(expected,workspace.value.querySelectorAll('[data-insert-edge] .zgy-gedge__hit')))return
   identity.wireVisibility=token
 }
 Object.assign(identity,{graph:graph.value,edges:edges.value,root:workspace.value,viewport:viewport.value,
   cameraEpoch,pan:Object.freeze({...pan.value}),zoom:zoom.value,obstacles:libraryObstacles(),wireCapable,
   wireHits:wireCapable?indexLibraryWireHits({root:workspace.value,viewport:viewport.value,edges:edges.value,authority:edgeAuthority(),describe:specFor}):null})
 libraryDrag.begin(event,Object.freeze(identity),m.label)
}
function libraryDoubleClick(event,m,embedded=false){
 if(!libraryDrag.suppressClick(event))newModule(m,embedded)
}
watch([active,revision,host,page,browsing,busy,composing,closeFrozen,gestureSaving,gestureFault,annotationDraft,theme,quality,graph,edges,workspace,viewport],()=>libraryDrag.cancel(),{flush:'sync'})
// Default token is null and observes only the local toggle; structural
// selection/active-wire changes retire a hidden-hit drag only when opted in.
watch(wireVisibilityToken,(value,previous)=>{if(value!==previous&&(value||previous)&&libraryDrag.active())libraryDrag.cancel()},{flush:'sync'})
watch([page,browsing,active],()=>{cameraEpoch++;movePageEpoch++;clearGesture()},{flush:'sync'})
watch([closeFrozen,hardBusy,composing,annotationDraft],()=>{if(closeFrozen.value||hardBusy.value||composing.value||annotationDraft.value)cancelSpacePan()},{flush:'sync'})
watch(closeFrozen,value=>{if(value)selection.cancelBox()},{flush:'sync'})
// Retire local group preview on a structural or camera change before stale
// proxies can commit. Do not observe position-only ACK revision/count.
watch([graph,layout,edges,workspace,viewport,active,host,page,browsing,composing,hardBusy,annotationDraft,theme,quality,zoom,pan],()=>selection.cancelGroup(),{flush:'sync'})
// 模式切换可能插入一行控件，主题可能更改排版。仅实际布局变化才重测端口。
watch([composing,theme,quality,page],()=>{if(page.value==='graph')scheduleEdges()},{flush:'post'})
// Graph is a ref identity watch, NOT a deep watch: dragging/nudging in-place
// never invokes this structural pass. A hidden graph can recover on show.
watch([graph,page,workspace],([,currentPage],[,previousPage])=>{
 const becomingVisible=currentPage==='graph'&&previousPage!=='graph'
 if(projectionCurrent()&&!becomingVisible)return
 // A structural load/compose may already have queued its local fit in
 // nextTick. Let that fit's own DOM transform flush first, then measure
 // the final camera. Both waits are Vue microtasks, not browser frames.
 nextTick(()=>nextTick(()=>refreshGraphProjection(becomingVisible)))
},{flush:'post'})
// Only an incomplete projection can request an extra idle retry. Normal
// selection/keyboard gesture movement never introduces a geometry scan.
watch([()=>selection.active(),keyboardOffset],([active,offset])=>{
 if(!active&&!offset&&projectionIncomplete&&page.value==='graph')scheduleEdges()
},{flush:'post'})
watch([graph,active,host,revision,detail,page,layout,hardBusy,gestureSaving,composing,annotationDraft,pendingPort,theme,quality,()=>Object.keys(fieldDrafts.value).length],()=>closeCanvasFind(),{flush:'sync'})
// Map refresh follows settled state only, never reactive x/y motion.
watch([page,active,host,browsing],()=>{if(minimapOpen.value)closeMinimap()},{flush:'sync'})
watch([revision,gestureSaving,()=>selection.active(),keyboardOffset],()=>{
 if(minimapOpen.value&&!gestureSaving.value&&!selection.active()&&!keyboardOffset.value)scheduleEdges()
},{flush:'post'})
watch([graph,active,host,revision,detail,page,composeIds,hardBusy,gestureSaving,composing,annotationDraft,pendingPort],clearEdgeSelection,{flush:'sync'})
const occupied=computed(()=>new Set((graph.value?.edges||[]).flatMap(e=>[e.source+'|output|'+e.output,e.target+'|input|'+e.input])))
function connected(id,port,dir){return occupied.value.has(id+'|'+dir+'|'+port)}
onMounted(()=>{appearance.load();window.addEventListener('beforeunload',warnClose);window.addEventListener('blur',clearGesture);window.addEventListener('keydown',historyShortcut);window.addEventListener('pointerdown',edgeOutside,true);window.addEventListener('keyup',spaceKeyUp,true);window.addEventListener('pointermove',checkSpaceCapture,true);window.addEventListener('pointerup',checkSpaceCapture,true);window.addEventListener('pointercancel',checkSpaceCapture,true);document.addEventListener('visibilitychange',spaceVisibility);observer=new ResizeObserver(()=>{if(libraryDrag.active())libraryDrag.cancel();selection.cancelGroup();selection.retireHeaderTerminal();if(minimapOpen.value&&!minimapFits())closeMinimap();scheduleEdges()});observer.observe(viewport.value);load(choices.value[0].id);if(embeddedPreview)setTimeout(()=>{if(!nativeReady)measureEdges()},250)})
onBeforeUnmount(()=>{projectionDisposed=true;cancelOrdinaryDeferred();templateViewEpoch++;appearance.dispose();unsubscribeCloseAdmission();clearGesture();cameraMotion.cancel();window.removeEventListener('beforeunload',warnClose);window.removeEventListener('blur',clearGesture);window.removeEventListener('keydown',historyShortcut);window.removeEventListener('pointerdown',edgeOutside,true);window.removeEventListener('keyup',spaceKeyUp,true);window.removeEventListener('pointermove',checkSpaceCapture,true);window.removeEventListener('pointerup',checkSpaceCapture,true);window.removeEventListener('pointercancel',checkSpaceCapture,true);document.removeEventListener('visibilitychange',spaceVisibility);observer?.disconnect();cancelAnimationFrame(frame)})
</script>
<template>
<ZThemeProvider :theme="theme" :quality="quality">
<div class="studio-shell">
  <header class="topbar" :inert="templatePanelOpen||undefined"><div class="brand-mark">Z</div><div class="brand"><strong>Workflow Studio</strong><small>{{data.productVersion}} · {{modeLabel}}{{durableGestures?' · 实验恢复日志':''}}</small></div><div class="spacer"/>
  <ZSelect aria-label="制作软件" :disabled="hardBusy" :model-value="host" :options="[{value:'maya',label:'Maya'},{value:'blender',label:'Blender'}]" @update:model-value="switchHost"/>
  <ZSelect aria-label="界面主题" :disabled="appearanceDisabled||templateCreateWriting" :model-value="theme" :options="appearanceThemes" @update:model-value="!templateCreateWriting&&appearance.change('theme',$event)"/>
  <ZSelect class="appearance-quality" aria-label="界面画质" :disabled="appearanceDisabled||templateCreateWriting" :model-value="quality" :options="appearanceQualities" @update:model-value="!templateCreateWriting&&appearance.change('quality',$event)"/>
  <ZButton v-if="executionEnabled" @click="switchPage(page==='run'?'graph':'run')">{{page==='run'?'返回画布':'后台运行'}}</ZButton><ZButton @click="switchPage(page==='updates'?'graph':'updates')">更新管理</ZButton><StudioAction v-if="canAuthor" native data-testid="template-draft-list" :disabled="closeFrozen" @click="openTemplatePanel">模板草稿</StudioAction></header>
  <div v-show="page==='graph'" :inert="templatePanelOpen||undefined" class="workbench" :class="{'canvas-focus-mode':canvasFocus}">
    <aside class="library pane" :data-library-drag-enabled="editable()&&!gestureSaving&&!annotationDraft?'true':undefined"><div class="pane-heading"><small>WORKSPACE</small><h2>工作流</h2></div>
      <div class="templates"><StudioAction native  v-for="t in choices" :key="t.id" :class="{active:active===t.id}" :disabled="hardBusy" @click="load(t.id)"><span>{{t.name}}</span><small>{{t.nodes}} 节点</small></StudioAction></div>
      <GestureRecoveryPanel v-if="durableGestures&&active" :workspace="active" :current-session-id="gestureFault?null:gestureSessionId"/>
      <ZSearchField v-model="search" placeholder="搜索节点"/>
      <div class="library-filters">
        <select v-model="category" data-testid="library-category" aria-label="节点分类"><option value="all">全部分类</option><option v-for="c in categories" :key="c" :value="categoryValue(c)">{{c}}</option></select>
        <button type="button" data-testid="library-favorites-only" :aria-pressed="onlyFavorites" @click="onlyFavorites=!onlyFavorites">{{onlyFavorites?'★':'☆'}} 只看收藏</button>
      </div>
      <small v-if="storageNotice" role="status">{{storageNotice}}</small>
      <p v-if="onlyFavorites&&!filtered.length&&!filteredInstalled.length&&!filteredEmbedded.length" role="status" class="muted">当前条件下没有收藏的节点。关闭「只看收藏」可浏览并添加收藏。</p>
      <template v-if="canAuthor">
        <template v-if="filteredEmbedded.length"><div class="pane-heading"><small>WORKFLOW MODULES</small><h2>草稿内模块 <ZBadge>{{filteredEmbedded.length}}</ZBadge></h2><p class="muted">加号仅在本草稿复用；存入本地库后，其他工作流也能添加。</p></div>
        <p v-if="!libraryConfigured" class="muted">未配置本地模块库，仍可在当前草稿复用。</p>
        <div class="module-list embedded-list">
          <div v-for="m in filteredEmbedded" :key="m.ref" class="module-row" data-library-source="embedded" :data-library-ref="m.ref" @pointerdown="beginLibraryDrag($event,m,'embedded')" @click.capture="libraryDrag.suppressClick($event)" @dragstart.prevent @dblclick="libraryDoubleClick($event,m,true)">
            <span class="module-dot"/><div><strong>{{m.label}}</strong><small>{{m.dcc}} · {{m.ref.split('@').at(-1)}}</small><small>{{m.inputs.length}}入 / {{m.outputs.length}}出 · {{m.sha256.slice(0,8)}}</small>
              <StudioAction native  v-if="m.canSave" type="button" class="module-store" :disabled="!libraryConfigured||mutationBusy||currentMoveBlocked||browsing||composing" :aria-label="'保存到本地模块库 '+m.label" title="仅保存此模块及其依赖到项目，不发布，不复制实例参数。" @dblclick.stop @click.stop="saveEmbedded(m)">{{isInstalled(m)?'✓ 已在本地库':'保存到本地库'}}</StudioAction>
            </div>
            <LibraryFavorite :disabled="favoriteBusy||closeFrozen||templateCreateWriting" :module="m" source="embedded" :pressed="isFavorite(m,'embedded')" @toggle="toggleFavorite"/><StudioAction native  class="module-add" :disabled="mutationBusy||currentMoveBlocked||browsing||composing" :aria-label="'复用 '+m.label" @dblclick.stop @click.stop="newModule(m,true)">+</StudioAction>
          </div>
        </div></template>
        <div class="pane-heading"><small>INSTALLED</small><h2>已安装模块 <ZBadge>{{filteredInstalled.length}}</ZBadge></h2><StudioAction  :disabled="hardBusy||browsing" @click="refreshInstalled">刷新模块库</StudioAction></div>
        <p v-if="installedNotice" class="warning installed-status">{{installedNotice}}</p>
        <p v-else-if="!filteredInstalled.length" class="muted installed-status">{{search||category!=='all'||onlyFavorites?'没有匹配的已安装模块':'当前 DCC 没有已安装模块'}}</p>
        <div class="module-list installed-list"><div v-for="m in filteredInstalled" :key="m.ref" class="module-row" data-library-source="installed" :data-library-ref="m.ref" @pointerdown="beginLibraryDrag($event,m,'installed')" @click.capture="libraryDrag.suppressClick($event)" @dragstart.prevent @dblclick="libraryDoubleClick($event,m)"><span class="module-dot"/><div><strong>{{m.label}}</strong><small>{{m.dcc}} · {{m.ref.split('@').at(-1)}}</small><small>{{m.inputs.length}}入 / {{m.outputs.length}}出 · {{m.sha256.slice(0,8)}}</small></div><LibraryFavorite :disabled="favoriteBusy||closeFrozen||templateCreateWriting" :module="m" source="installed" :pressed="isFavorite(m,'installed')" @toggle="toggleFavorite"/><StudioAction native  class="module-add" :disabled="mutationBusy||currentMoveBlocked||browsing||composing" :aria-label="'添加已安装 '+m.label+' '+m.ref.split('@').at(-1)" @dblclick.stop @click.stop="newModule(m)">+</StudioAction></div></div>
      </template>
      <div class="pane-heading"><small>MODULES</small><h2>基础节点 <ZBadge>{{filtered.length}}</ZBadge></h2></div>
      <div class="module-list"><div v-for="m in filtered" :key="m.ref" class="module-row" data-library-source="builtin" :data-library-ref="m.ref" @pointerdown="beginLibraryDrag($event,m,'builtin')" @click.capture="libraryDrag.suppressClick($event)" @dragstart.prevent @dblclick="libraryDoubleClick($event,m)"><span class="module-dot"/><div><strong>{{m.label}}</strong><small>{{m.category}} · {{m.inputs.length}}入 / {{m.outputs.length}}出</small></div><LibraryFavorite :disabled="favoriteBusy||closeFrozen||templateCreateWriting" :module="m" source="builtin" :pressed="isFavorite(m,'builtin')" @toggle="toggleFavorite"/><StudioAction native  v-if="canAuthor" class="module-add" :disabled="mutationBusy||currentMoveBlocked||browsing||composing" :aria-label="'添加 '+m.label" @dblclick.stop @click.stop="newModule(m)">+</StudioAction></div></div>

    </aside>
    <main class="canvas-pane"><div class="canvas-toolbar"><div><div class="canvas-title-line"><small>{{host.toUpperCase()}}</small><button class="canvas-focus-toggle" type="button" data-testid="canvas-focus-toggle" :aria-pressed="canvasFocus" :aria-disabled="focusToggleBlocked" :aria-label="canvasFocus?'恢复侧栏':'专注画布'" :title="canvasFocus?'恢复模块库与节点属性':'隐藏模块库与节点属性（仅本次会话）'" @pointerdown.prevent @click="toggleCanvasFocus" @keydown.stop @keyup.stop><span class="focus-toggle-icon" aria-hidden="true">◫</span><span class="focus-toggle-label">{{canvasFocus?'恢复侧栏':'专注画布'}}</span></button></div><strong>{{graph?.name}}</strong><small v-if="browsing">复合节点内部 · 第 {{detail.path.length}} 层 · 只读</small></div><div class="spacer"/><StudioAction  v-if="browsing" :disabled="hardBusy" @click="leaveComposite">返回上一级</StudioAction><StudioAction  v-if="canAuthor" :disabled="mutationBusy||currentMoveBlocked||browsing||composing||(!canUndo&&!gestureSaving)" title="Ctrl+Z" @click="applyHistory('undo')">撤销</StudioAction><StudioAction  v-if="canAuthor" :disabled="mutationBusy||currentMoveBlocked||browsing||composing||!canRedo" title="Ctrl+Shift+Z" @click="applyHistory('redo')">重做</StudioAction><StudioAction  v-if="canAuthor&&!browsing&&!composing" :disabled="mutationBusy||currentMoveBlocked||!graph?.nodes.length" @click="startCompose">封装节点</StudioAction><label v-if="canAuthor" class="grid-snap-toggle" title="仅本次会话；20 世界单位坐标吸附，背景点阵不随吸附变化"><input type="checkbox" data-testid="grid-snap-toggle" aria-label="坐标吸附" :checked="gridSnap" :disabled="gridSnapToggleDisabled" @change="setGridSnap"/>坐标吸附</label><ZButton @click="fit">适应画布</ZButton><StudioAction  v-if="canAuthor" :disabled="hardBusy||currentMoveBlocked||browsing||composing||replacementOutputInFlight()||ordinaryOutputUnavailable" @click="runPreflight">执行预检</StudioAction><StudioAction  :disabled="hardBusy||currentMoveBlocked||browsing||composing||replacementOutputInFlight()||ordinaryOutputUnavailable" @click="exportGraph">导出 JSON</StudioAction></div>
    <div v-if="canAuthor&&!browsing&&!composing" class="selection-tools" data-testid="group-selection"><span>已选 {{composeIds.length}} 个节点</span><small>Ctrl / Shift 点选 · Shift 框选 · 方向键微移 · Del 删除 · Ctrl+C/V 复制/粘贴</small><select data-testid="selection-arrange" :data-save-blocked="composeIds.length>=2&&canArrangeVisual()&&arrangementLocked()?'true':undefined" aria-label="排列选中节点" title="按节点外框对齐、等距或按流程排列，可一次撤销" :disabled="composeIds.length<2||!canArrange()" @change="applyArrangement"><option value="">排列选区</option><option v-for="([mode,label],i) in arrangements" :key="mode" :value="mode" :disabled="i>=4&&composeIds.length<3">{{label}}</option><option :value="TOPOLOGY_ARRANGEMENT" :disabled="!topologyCanApply()">按流程排列（左→右）</option></select><StudioAction native data-testid="focus-selection" :disabled="!composeIds.length||!canFocusVisual()" :blocked="arrangementLocked()" title="F · 将选中节点居中显示" @click="focusSelection">聚焦选区</StudioAction><StudioAction native data-testid="delete-selection" :disabled="!canDeleteSelection()" title="Del · 删除明确选中的节点及其连线，可一次撤销" @click="deleteSelectedNodes" aria-keyshortcuts="Delete">删除选区</StudioAction><StudioAction native  data-testid="duplicate-selection" :disabled="mutationBusy||currentMoveBlocked||!composeIds.length" title="Ctrl+D · 立即创建副本，仅保留选区内部连线，不替换工作流剪贴板" aria-keyshortcuts="Control+D" @click="selection.duplicate">克隆选区</StudioAction><StudioAction native  data-testid="create-visual-group" :disabled="mutationBusy||currentMoveBlocked||!composeIds.length" @click="openAnnotation('group')">创建分组</StudioAction><StudioAction native  data-testid="create-canvas-note" :disabled="mutationBusy||currentMoveBlocked" @click="openAnnotation('note')">添加注释</StudioAction></div>
    <AnnotationEditor v-if="annotationDraft" :draft="annotationDraft" :busy="busy||closeFrozen" @submit="submitAnnotation" @cancel="!closeFrozen&&(annotationDraft=null)" @remove="removeAnnotation"/>
    <div v-if="composing" class="compose-bar"><span>已选 {{composeIds.length}} 个节点 · 勾选画布节点</span><input v-model="composeName" maxlength="100" :disabled="busy||closeFrozen||templateCreateWriting" aria-label="复合节点名称" placeholder="复合节点名称" @keydown.enter.prevent="commitCompose"/><StudioAction  :disabled="mutationBusy||!composeIds.length||!composeName.trim()" @click="commitCompose">确认封装</StudioAction><StudioAction  :disabled="hardBusy" @click="cancelCompose">取消</StudioAction></div>
    <div ref="viewport" class="viewport" :class="{'space-pan-ready':spaceArmed,'space-pan-dragging':spaceDragging}" tabindex="0" @keydown="canvasKeyDown" @keyup="keyboard.up" @blur="canvasBlur" @pointerdown.capture="canvasPointerDown" @dblclick.capture="canvasDoubleClick" @dblclick.self="showNodeSearch" @contextmenu="contextNode($event)" @contextmenu.self="showNodeSearch" @click.capture="canvasClick" @wheel.prevent="closeNodeMenu();keyboard.cancel();wheel($event)" @pointerdown="startPan" @pointermove.capture="rememberClipboardPointer" @pointerleave="forgetClipboardPointer" @pointermove="movePan" @pointerup="endPan" @pointercancel="endPan" @lostpointercapture="captureLost">
      <SelectionMarquee :state="marqueeState"/>
      <div v-if="graph" ref="workspace" class="workspace" :style="{transform:'translate('+pan.x+'px,'+pan.y+'px) scale('+zoom+')'}">
        <CanvasAnnotations v-if="canAuthor&&!browsing" :layout="layout" :nodes="graph.nodes" :zoom="zoom" :heights="nodeHeights" :revision="revision" :enabled="editable()" :selection="selection" @gesture="annotationMoving=$event" :commit="saveAnnotation" @open="openAnnotation"/>
        <CanvasGraphItems :nodes="graph.nodes" :edges="edges" :enabled="editable()" :busy="hardBusy||currentMoveBlocked||templateCreateWriting&&!browsing" :browsing="browsing"
          :composing="composing" :focus-wires="focusWires" :active-wire-visibility="activeWireVisibility" :compose-ids="composeIds" :selected-edge-key="selectedEdge?.key||''" :library-edge-key="libraryEdgeKey" :pending-port="pendingPort" :width="width"
          :spec-for="specFor" :connected="connected" :selection="selection"
          @open="enterComposite" @insert="openWireInsert" @socket="socketPress" @select-edge="selectCanvasEdge"/>
      </div>
      <CanvasMinimap v-if="minimapOpen" :model="minimapModel?.model" :size="minimapModel?.size" :pan="pan" :zoom="zoom" :allowed="minimapAllowed" @navigate="navigateMinimap" @close="closeMinimap"/>
      <CanvasFind v-if="canvasFind" :rows="canvasFind.rows" :readonly="browsing||!canAuthor" @choose="chooseCanvasFind" @close="closeCanvasFind"/>
      <NodeContextMenu v-if="nodeMenu" :point="nodeMenu.point" :items="nodeMenu.items" @activate="invokeNodeMenu" @close="closeNodeMenu"/>
      <WireInteraction ref="wire" :viewport="viewport" :workspace="active" :revision="revision"
        :graph="graph" :zoom="zoom" :pan="pan" :describe="specFor" :commit="saveOps" :move-target="commitMoveTarget" :is-favorite="isFavorite"
        :enabled="Boolean(canAuthor&&graph&&!busy&&!templateCreateWriting&&!currentMoveBlocked&&!closeFrozen&&!gestureSaving&&!gestureFault&&!browsing&&!composing&&page==='graph')"
        @pending="pendingPort=$event" @notice="notice=$event" @created="selection.only($event)"/>
      <LibraryDragPreview :state="libraryPreviewState"/>
    </div><footer class="canvas-footer"><span :role="gestureFault?'alert':undefined">{{keyboardOffset||(selectedEdge?'已选连接：'+selectedEdge.tuple.source+' / '+selectedEdge.tuple.output+' → '+selectedEdge.tuple.target+' / '+selectedEdge.tuple.input+' · Del 断开 · Esc 取消':notice)||(browsing?"只读子画布 · Ctrl+F 查找 · F 聚焦 · 中键 / Space+左键平移 · 滚轮缩放":canAuthor?"Ctrl+F 查找 · 拖动模块库到空白处添加 / 连线上停留插入 · 双击空白搜索 · 拖线筛选节点 · 单击连线 / Del 断开 · 右键连线插入节点 · 中键 / Space+左键平移":"Ctrl+F 查找 · 中键 / Space+左键平移 · 滚轮缩放 · 拖动节点调整布局")}}</span><StudioAction native v-if="gestureFault" @click="saveRecovery">导出待确认手势</StudioAction><StudioAction  v-if="canAuthor" :disabled="hardBusy" @click="reloadDraft">重新读取</StudioAction><button class="minimap-toggle" data-testid="canvas-minimap-toggle" type="button" :aria-pressed="minimapOpen" title="展开或收起小地图（仅本次会话）" @pointerdown.prevent @click="toggleMinimap" @keydown.stop @keyup.stop>小地图</button><button class="wire-visibility-toggle" type="button" data-testid="wire-visibility-toggle" aria-label="仅选区相关连线" :aria-pressed="onlySelectedWires" :aria-disabled="wireVisibilityBlocked" title="仅显示选中节点相关连线；无节点选区或封装时显示全部。再次点击恢复全部连线。" @pointerdown.prevent @click="toggleWireVisibility" @keydown.stop @keyup.stop>{{onlySelectedWires?'仅选区连线':'全部连线'}}</button><span>{{Math.round(zoom*100)}}%</span></footer></main>
    <aside class="inspector pane"><div class="pane-heading"><small>INSPECTOR</small><h2>节点属性</h2></div>
      <button v-if="canAuthor&&!browsing&&!composing&&batchSelection&&!batchProposal" :data-testid="batchSelection.key==='directory'?'output-batch-open':'frame-batch-open'" class="frame-batch-open" type="button" :disabled="!batchCanApply()" @click="startParameterBatch">批量设置{{batchLabel(batchSelection.key)}} · {{batchSelection.ids.length}} 个节点</button><ParameterBatchEditor v-if="batchProposal" :scope="batchProposal" :draft="batchDraft" :disabled="mutationBusy" @update="updateParameterBatch" @apply="applyParameterBatch" @cancel="cancelParameterBatch"/><p v-if="currentMoveBlocked" role="status">{{blockedReadbackNotice}}</p><p v-if="ordinaryOutputUnavailable" data-testid="ordinary-draft-status" role="status">{{ordinaryMessage()}}</p><p v-if="batchUnknown.has(active)" role="status">批量{{activeBatchLabel()}}结果未确认：{{batchUnknown.get(active).ids.length}} 个节点，目标 {{batchUnknown.get(active).key==='directory'?(batchUnknown.get(active).value||'清空目录'):batchUnknown.get(active).value===null?'源场景时间范围':batchUnknown.get(active).value.join(' – ')}}。请重新读取核对。</p>
      <p v-if="!composing&&composeIds.length>1" class="inspector-scope" role="note">选中 {{composeIds.length}} 个节点。以下属性只修改当前节点「{{selectedSpec?.label}}」。</p>
      <p v-if="composing" class="muted">勾选需要组合的节点，再输入名称。外部连接和实例参数自动保留；本次封装可一次撤销。</p><template v-else-if="current&&selectedSpec"><ZCard :title="selectedSpec.label"><p class="muted">{{selectedSpec.description}}</p><small class="ref-label">{{current.ref}}</small></ZCard>
      <div class="property" v-for="p in selectedSpec.parameters" :key="JSON.stringify([active,host,current.id,current.ref,p.key])"><label>{{p.label||p.key}}</label><FrameRangeEditor v-if="p.kind==='frames'" :value="current.params[p.key]" :draft="!browsing&&canAuthor?frameDraftFor(p):null"
        :scope="frameScopeFor(p)" :disabled="mutationBusy||currentMoveBlocked||batchBlocksParameters||ordinaryBlocked.has(active)" :readonly="!canAuthor||browsing" @draft="bufferFrameRange" @commit="commitFrameRange" @cancel="cancelFrameRange"/>
        <template v-else-if="canAuthor&&!browsing&&p.kind!=='host'"><input v-if="p.kind==='boolean'" type="checkbox" :checked="current.params[p.key]" :disabled="mutationBusy||currentMoveBlocked||batchBlocksParameters||ordinaryBlocked.has(active)" @change="editParameter(p,$event)"/><template v-else><input :data-ordinary-owner="ordinaryOwner(p)" :aria-label="p.label||p.key" :value="fieldValue(p)" :aria-invalid="ordinaryDraftFor(p)&&!ordinaryDraftFor(p).valid?true:undefined" :disabled="mutationBusy||currentMoveBlocked||batchBlocksParameters||ordinaryBlocked.has(active)" @focus="ordinaryFocusInput(p,$event)" @input="bufferInput(p,$event)" @blur="commitOrdinary(p,$event)" @compositionstart="ordinaryCompositionStart" @compositionend="ordinaryCompositionEnd(p,$event)" @keydown="ordinaryKeydown(p,$event)"/><small v-if="ordinaryStatus(p)" data-testid="ordinary-field-status" role="status">{{ordinaryStatus(p)}}</small></template></template><code v-else>{{JSON.stringify(current.params[p.key]??null)}}</code><small>{{p.description}}</small></div>
      <button type="button" class="connection-overview-toggle" data-testid="connection-overview-toggle" :aria-expanded="connectionsOpen" @pointerdown.prevent @click="toggleConnections">{{connectionsOpen?'收起连接一览':'连接一览 · 端口与上下游'}}</button>
      <template v-if="connectionsOpen">
        <div class="connection-view-tabs" role="group" aria-label="连接一览视图"><button type="button" data-testid="connections-view-links" :aria-pressed="connectionsView==='links'" @pointerdown.prevent @click="chooseConnectionView('links',$event)">连接</button><button type="button" data-testid="connections-view-ports" :aria-pressed="connectionsView==='ports'" @pointerdown.prevent @click="chooseConnectionView('ports',$event)">端口</button></div>
        <ConnectionOverview v-if="connectionsView==='links'&&connectionOverview" :projection="connectionOverview" :scope="connectionScope" :can-locate="connectionLocateReady" :multiple="composeIds.length!==1" @locate="locateConnection"/>
        <PortOverview v-else-if="connectionsView==='ports'" :projection="portOverview" :multiple="composeIds.length!==1"/>
      </template>
      <StudioAction  v-if="canAuthor&&isComposite(current)" :disabled="hardBusy||currentMoveBlocked" @click="enterComposite(current)">进入复合节点</StudioAction><StudioAction  v-if="canAuthor&&!browsing&&!composing&&isComposite(current)" data-testid="expand-composite" :disabled="mutationBusy||currentMoveBlocked" title="将当前实例展开一层，保留连线和参数，不修改模块库" @click="expandCurrent">展开为可编辑节点</StudioAction><template v-if="canAuthor&&!browsing"><StudioAction  :disabled="mutationBusy||currentMoveBlocked" @click="saveOps([{kind:'remove',id:current.id}])">{{composeIds.length>1?'仅删除当前节点':'删除节点'}}</StudioAction><div class="property" v-for="edge in graph.edges.filter(e=>e.target===current.id)" :key="edge.input"><label title="按住 Alt 拖动已连接的输入端口，可将原连线移动到另一个空闲同类型输入。">{{edge.input}} · 已连接</label><StudioAction  :disabled="mutationBusy||currentMoveBlocked" @click="openWireInsert(edges.find(e=>e.link===edge),$event,false)">在线上插入节点</StudioAction><StudioAction  :disabled="mutationBusy||currentMoveBlocked" @click="disconnect(edge)">断开 {{edge.input}}</StudioAction></div></template>
      <p class="muted">{{browsing?"内部实例参数已投影，此处只读，返回父图可修改模块参数。":canAuthor?"节点变更通过 Python 校验并自动保存独立草稿；预检不会启动 DCC。":"迁移预览：真实模板和参数只读，节点布局可调整。执行与保存到正式工作流库尚未接入。"}}</p></template><ZCard v-if="browsing" title="模块接口"><div class="property" v-for="p in detail.inputs" :key="'in-'+p.name"><label>输入 {{p.name}} · {{p.artifact}}</label><small>{{p.targets.map(t=>t.join('.')).join('、')}}</small></div><div class="property" v-for="p in detail.outputs" :key="'out-'+p.name"><label>输出 {{p.name}} · {{p.artifact}}</label><small>{{p.source.join('.')}}</small></div><CompositeDefinitionInspector v-if="page==='graph'" :key="compositeDefinitionKey" :root-graph="detailStack[0]?.graph" :layers="detailStack" :detail="detail" :revision="revision" :focused-id="selected" :disabled="hardBusy" :template-workspace="active" :template-host="host" :template-catalog="catalog" :template-workspaces="templateWorkspaces" :template-available="templateCreateAllowed" :template-visible="!templatePanelOpen" :template-busy="templateCreateBusy" :template-status="templateStatus" @create-template="createLocalTemplate"/><small class="ref-label">{{detail.ref}} · {{detail.sha256.slice(0,12)}}</small></ZCard><ZCard v-if="plan" title="执行预检"><p>{{plan.message}}</p><p>{{plan.tasks.length}} 个任务 · {{plan.outputs.length}} 个输出</p><div v-for="o in plan.outputs" :key="o.path" class="ref-label">{{o.path}}</div></ZCard>
    </aside>
  </div>
  <div v-if="executionEnabled" v-show="page==='run'" :inert="templatePanelOpen||undefined" class="update-panel"><RunPanel :visible="page==='run'" :workspace="active" :revision="revision" :disabled="busy||templateCreateWriting||gestureSaving||gestureFault||browsing||composing||!active||frameOutputUnavailable||currentMoveBlocked||ordinaryOutputUnavailable" :blocked-reason="ordinaryOutputUnavailable?ordinaryMessage():currentMoveBlocked?blockedReadbackNotice:frameOutputUnavailable?'请返回画布完成或重新读取核对时间范围，再开始新的后台任务。':''"/></div>
  <UpdateManager :inert="templatePanelOpen||undefined" v-if="page==='updates'" :studio-version="data.productVersion" :mode-label="modeLabel" :local-project="localProject" :embedded-preview="embeddedPreview" :can-author="canAuthor" @close="!closeFrozen&&(page='graph')"/>
  <footer class="statusbar" :inert="templatePanelOpen||undefined"><span class="status-dot"/>Web UI Kit {{kit.version}} <span>·</span> Python 核心目录 <strong>{{data.modules.filter(m=>m.visible&&m.enabled).length}} 节点 / {{data.templates.length}} 模板</strong><div class="spacer"/>{{canAuthor?"本机工作流基座已连接 · 未连接 DCC":"独立渲染预览 · 未连接 DCC"}}<div v-if="appearanceNotice" class="appearance-status" role="status" data-testid="appearance-status"><span :title="appearanceNotice">{{appearanceNotice}}</span><StudioAction native :disabled="appearanceLoading||closeFrozen" @click="appearance.load()">重新读取外观</StudioAction></div></footer>
 <TemplateDraftPanel v-if="templatePanelOpen" :index="templateIndex" :viewer="templateViewer" :busy="templatePanelBusy" :frozen="closeFrozen" :notice="templatePanelNotice" :error="templatePanelError" :unknown-rows="templateUnknownRows" :status-for="templateState" @refresh="refreshTemplatePanel" @close="closeTemplatePanel" @load="loadLocalTemplate" @close-viewer="closeTemplateViewer" :work-open="workOpen" :work-busy="workBusy" :work-read-blocked="workReadBlocked" :work-writing="templateCreateWriting" :work-value="workValue" :work-notice="workNotice" :work-error="workError" :work-state="workState" :work-status-for="workStatusFor" :work-buffer-for="workBufferFor" :work-catalog="catalog" @work-open="openTemplateWork" @work-refresh="refreshTemplateWork" @work-close="closeTemplateWork" @work-buffer="bufferTemplateWork" @work-submit="submitTemplateWork" @work-change="changeTemplateWork" @work-discard="discardTemplateWork" @work-adopt="adoptTemplateWork" :promotion-status="promotionStatus" :promotion-available="promotionAvailable" :promotion-row-status="promotionRowStatus" :promotion-notice="promotionNotice" :promotion-error="promotionError" @promotion-save="saveTemplatePromotion" @promotion-proof="proveTemplatePromotion" :replace-available="replaceAvailable" :replace-reverify="replaceReverify" :replace-status="replaceStatus" :replace-proof-available="replaceProofAvailable" :replace-notice="replaceNotice" :replace-error="replaceError" @replace-instance="replaceTemplateInstance" @replace-reverify="reverifyTemplateReplace" @replace-proof="proveTemplateReplace($event,true)"/>
</div>
</ZThemeProvider>
</template>

<style scoped>
.library-filters{display:flex;gap:6px;margin:7px 0;align-items:center;flex-wrap:wrap}
.library-filters select,.library-filters button{min-height:28px;border:1px solid rgba(145,160,180,.3);border-radius:6px;background:transparent;color:inherit;font:inherit;font-size:12px;padding:3px 6px;cursor:pointer}
.library-filters select option{color:CanvasText;background:Canvas}
.library-filters button[aria-pressed=true]{background:rgba(120,155,180,.22);font-weight:600}
.frame-batch-open{width:100%;margin:0 0 8px;padding:7px 9px;border:1px solid var(--zgy-soft-border,#53606f);border-radius:6px;background:var(--zgy-control-bg,#313641);color:inherit;font:inherit;cursor:pointer}.frame-batch-open:not(:disabled):hover{border-color:var(--zgy-accent,#81af9e)}.frame-batch-open:focus-visible{outline:2px solid var(--zgy-accent,#81af9e);outline-offset:-2px}.frame-batch-open:disabled{opacity:.46;cursor:default}
</style>

<style scoped>
.wire-visibility-toggle{flex:none;padding:0 3px;border:0;background:transparent;color:inherit;font:inherit;line-height:inherit;cursor:pointer;white-space:nowrap}.wire-visibility-toggle[aria-pressed=true]{color:var(--zgy-accent,#81af9e)}.wire-visibility-toggle[aria-disabled=true]{opacity:.5;cursor:default}.wire-visibility-toggle:focus-visible{outline:1px solid var(--zgy-accent,#81af9e)}
.minimap-toggle{flex:none;padding:0 3px;border:0;background:transparent;color:inherit;font:inherit;line-height:inherit;cursor:pointer;white-space:nowrap}.minimap-toggle[aria-pressed=true]{color:var(--zgy-accent,#81af9e)}.minimap-toggle:focus-visible{outline:1px solid var(--zgy-accent,#81af9e)}
.selection-tools select{max-width:8em;font:inherit;color:inherit;background:var(--zgy-surface,#25303b);border:1px solid #79849470;border-radius:5px;padding:3px 5px}.selection-tools select:disabled{opacity:.5}
</style>
