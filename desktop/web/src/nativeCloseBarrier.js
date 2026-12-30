// Unwired close-intent controller for the future trusted Native CloseRequested
// bridge. It never closes a window, sends graph writes or replays gestures.
const HEX32=/^[a-f0-9]{32}$/
const REVISION=/^(stored|new):[a-f0-9]{64}$/
const WORKSPACE=/^[a-z][a-z0-9-]{0,127}$/
const CANCELLED=Symbol('close cancelled')
const TIMEOUT=Symbol('close timed out')
const flags=['active','busy','drafts','unknown','fault']
const valid=(pattern,value)=>typeof value==='string'&&pattern.test(value)

function stateOf(readState){
 const source=readState()
 if(!source)throw Error('无法核对当前关闭状态')
 // Capture immutable primitives. A reactive adapter may mutate its returned
 // object while existing gestures drain, so do not retain that live object.
 const s=Object.freeze(Object.fromEntries(['workspace','revision','mode','pending','undurable',...flags].map(k=>[k,source[k]])))
 if(!valid(WORKSPACE,s.workspace)||!valid(REVISION,s.revision)||
    !['memory','durable'].includes(s.mode)||!Number.isInteger(s.pending)||s.pending<0||s.pending>128||
    !Number.isInteger(s.undurable)||s.undurable<0||s.undurable>s.pending||
    (s.mode==='memory'&&s.undurable!==s.pending)||flags.some(k=>typeof s[k]!=='boolean'))
   throw Error('无法核对当前关闭状态')
 return s
}
function blockers(s){
 if(s.active)return '当前画布操作尚未结束'
 if(s.busy)return '工作流请求尚未结束'
 if(s.drafts)return '仍有未提交的编辑内容'
 if(s.unknown||s.fault)return '存在未确认编辑，请保留窗口并备份'
 return null
}
function exact(value,identity,status){
 return value?.api===1&&value.closeId===identity.closeId&&value.workspace===identity.workspace&&
   value.revision===identity.revision&&value.status===status&&
   Object.keys(value).length===5
}

export function createNativeCloseBarrier({readState,freeze,drain,prepare,status,cancel,timeoutMs=15000}){
 if(!Number.isInteger(timeoutMs)||timeoutMs<1||timeoutMs>60000)throw Error('无效的关闭等待期限')
 let attempt=null
 const retired=new Set()
 const result=(status,reason)=>reason?{status,reason}:{status}
 async function bounded(task,a,interruptible=false){
   let timer
   const limit=new Promise(resolve=>{timer=setTimeout(()=>resolve(TIMEOUT),timeoutMs)})
   try{
     const work=Promise.resolve().then(task)
     return await Promise.race(interruptible?[work,limit,a.cancelSignal]:[work,limit])
   }finally{clearTimeout(timer)}
 }
 function finish(a,outcome){
   // Do not resume input after an ambiguous reservation release.
   try{if(a.frozen)freeze(false)}
   catch{a.phase='uncertain';a.releasePromise=null;return result('unknown','无法恢复编辑状态，请保留窗口')}
   retired.add(a.closeId)
   if(attempt===a)attempt=null
   return outcome
 }
 async function releaseReservation(a,outcome){
   if(!a.identity)return finish(a,outcome)
   if(a.releasePromise)return a.releasePromise
   a.phase='releasing'
   a.releasePromise=(async()=>{
     let response
     try{response=await bounded(()=>cancel(a.identity),a)}
     catch{/* Exact read-only query may prove a lost release acknowledgement. */}
     if(!exact(response,a.identity,'released')){
       try{response=await bounded(()=>status(a.identity),a)}catch{/* remain sealed/unknown */}
     }
     // "not-sealed" alone is insufficient: a timed out prepare may arrive
     // later. Only retired/released identity permits editing to resume.
     if(!exact(response,a.identity,'released')){
       a.phase='uncertain';a.releasePromise=null
       return result('unknown','关闭检查取消未确认，保留当前冻结窗口')
     }
     return finish(a,outcome)
   })()
   return a.releasePromise
 }
 async function run(a){
   let initial
   try{initial=stateOf(readState)}catch(e){return finish(a,result('blocked',e.message))}
   if(a.cancelled)return finish(a,result('cancelled'))
   const blocked=blockers(initial)
   if(blocked)return finish(a,result('blocked',blocked))
   a.frozen=true
   try{freeze(true)}catch{a.phase='uncertain';return result('unknown','无法冻结编辑，请保留窗口')}
   a.phase='draining'
   let drained
   try{drained=await bounded(drain,a,true)}catch{drained=false}
   if(a.cancelled||drained===CANCELLED)return finish(a,result('cancelled'))
   if(drained!==true)return finish(a,result('blocked','待保存手势尚未确认，请保留窗口'))
   let current
   try{current=stateOf(readState)}catch(e){return finish(a,result('blocked',e.message))}
   const reason=blockers(current)
   if(reason||current.pending!==0||current.undurable!==0||current.workspace!==initial.workspace||current.mode!==initial.mode){
     return finish(a,result('blocked',reason||'关闭时的工作区或待保存手势已变化'))
   }
   if(a.cancelled)return finish(a,result('cancelled'))
   a.identity=Object.freeze({closeId:a.closeId,workspace:current.workspace,revision:current.revision})
   a.phase='preparing'
   let response
   try{response=await bounded(()=>prepare(a.identity),a,true)}
   catch{/* The mutation may have succeeded. Read its exact identity only. */}
   if(a.cancelled||response===CANCELLED)return releaseReservation(a,result('cancelled'))
   if(!exact(response,a.identity,'sealed')){
     // An invalid, timed-out or lost prepare reply never causes another write.
     // Exact status can recover the already established reservation.
     try{response=await bounded(()=>status(a.identity),a,true)}catch{/* fail closed */}
   }
   if(a.cancelled||response===CANCELLED)return releaseReservation(a,result('cancelled'))
   if(!exact(response,a.identity,'sealed'))
     return releaseReservation(a,result('blocked','关闭检查未确认，保留当前窗口'))
   // The trusted native owner must separately verify the exact sealed
   // reservation for this window before it destroys the window/sidecar.
   a.phase='sealed'
   return result('sealed')
 }
 function request(closeId){
   if(!valid(HEX32,closeId))return Promise.resolve(result('blocked','关闭请求标识无效'))
   if(retired.has(closeId)||retired.size>=128)return Promise.resolve(result('blocked','关闭请求已结束或容量已达上限'))
   if(attempt)return attempt.closeId===closeId?attempt.promise:Promise.resolve(result('blocked','已有关闭检查'))
   let signal
   const a={closeId,cancelled:false,frozen:false,phase:'pending',identity:null,releasePromise:null,
     cancelSignal:new Promise(resolve=>{signal=resolve})}
   a.signal=signal
   attempt=a
   a.promise=Promise.resolve().then(()=>run(a))
   return a.promise
 }
 async function cancelRequest(closeId){
   const a=attempt
   if(!a||a.closeId!==closeId)return result('blocked','关闭请求身份不同')
   a.cancelled=true;a.signal(CANCELLED)
   if(a.phase==='sealed'||a.phase==='uncertain')
     return releaseReservation(a,result('cancelled'))
   if(a.phase==='releasing'&&a.releasePromise)return a.releasePromise
   return a.promise
 }
 return {request,cancel:cancelRequest,current:()=>attempt?{closeId:attempt.closeId,phase:attempt.phase,identity:attempt.identity}:null}
}
