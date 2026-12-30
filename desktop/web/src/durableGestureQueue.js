// Opt-in durable gesture actor. Local projection stays independent of network;
// each journal mutation is serialized and reconciled by exact read-only proof.
import {applyPosition} from './gestureQueue.js'
const copy=x=>JSON.parse(JSON.stringify(x))
const stable=x=>Array.isArray(x)?x.map(stable):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,stable(x[k])])):x
const equal=(a,b)=>JSON.stringify(stable(a))===JSON.stringify(stable(b))
const hex32=/^[a-f0-9]{32}$/,hex64=/^[a-f0-9]{64}$/,rev=/^(?:stored|new):[a-f0-9]{64}$/
const random=()=>crypto.randomUUID().replaceAll('-','')
const checked=(pattern,value)=>typeof value==='string'&&pattern.test(value)

export function capturePosition(graph,layout,operation){
 const translate=operation.kind==='translate'
 if(!translate&&operation.kind!=='move-note')throw Error('不支持的手势')
 const identities=translate?operation.ids:[operation.id]
 const rows=translate?graph.nodes:layout.notes
 const before=identities.map(id=>{
   const row=rows.find(n=>n.id===id)
   if(!row)throw Error('手势对象不存在')
   return {id,x:row.x,y:row.y}
 })
 const after=before.map(row=>({id:row.id,x:translate?row.x+operation.dx:operation.x,y:translate?row.y+operation.dy:operation.y}))
 if(!identities.length||new Set(identities).size!==identities.length||before.some((b,i)=>
   ![b.x,b.y,after[i].x,after[i].y].every(n=>Number.isFinite(n)&&Math.abs(n)<=100000)||
   b.x===after[i].x&&b.y===after[i].y))throw Error('手势位置无效')
 return {before,after}
}
function receiptValid(r,entry){
 return r?.api===1&&r.workspace===entry.workspace&&r.gestureId===entry.gestureId&&checked(rev,r.revision)&&
  checked(hex64,r.requestDigest)&&r.receipt?.id===entry.gestureId&&r.receipt.baseRevision===entry.revision&&
  r.receipt.requestDigest===r.requestDigest&&checked(hex32,r.receipt.resultGeneration)
}
function receiptEqual(a,b,entry){
 return receiptValid(a,entry)&&receiptValid(b,entry)&&a.status==='current'&&b.status==='current'&&a.revision===b.revision&&
  a.requestDigest===b.requestDigest&&a.receipt.resultGeneration===b.receipt.resultGeneration
}
function journalMatches(value,session,expected){
 return value?.api===1&&value.workspace===session.workspace&&value.sessionId===session.sessionId&&
   value.nextSequence===expected.nextSequence&&value.halted===expected.halted&&equal(value.entries,expected.entries)&&
   (expected.absent?value.journalRevision===null:checked(hex64,value.journalRevision))
}
const empty=()=>({entries:[],nextSequence:1,halted:false,absent:true})

export function createDurableGestureQueue({request,readCheckpoint,capture,project,ack,changed,failed,id=random,sessionId=random}){
 const queue=[]
 let session=null,processing=null,fault=null,bytes=0
 const notify=()=>changed(queue.length,fault,session?.sessionId||null)
 const stop=e=>{fault=e;failed(e,queue.length);notify()}
 const call=(action,fields={})=>request(action,session.workspace,{sessionId:session.sessionId,...fields})
 const snapshot=()=>({entries:copy(session.entries),nextSequence:session.nextSequence,halted:session.halted})
 const adopt=value=>{session.entries=copy(value.entries);session.nextSequence=value.nextSequence;session.halted=value.halted;session.token=value.journalRevision}
 function open(workspace){
   const ident=sessionId()
   if(!checked(hex32,ident))throw Error('恢复会话标识生成失败')
   session={workspace,sessionId:ident,token:null,...empty()};notify()
 }
 async function mutate(action,fields,expected){
   const prior=session.token
   let value,reconciled=false
   try{value=await call(action,{journalRevision:prior,...fields})}
   catch{
     // An ACK may be lost after storage wrote. Only an exact immutable
     // snapshot can establish that mutation happened. Never issue it again.
     value=await call('journal-load');reconciled=true
   }
   if(!journalMatches(value,session,expected)||value.journalRevision===prior)
     throw Error('恢复日志写入尚未确认，已暂停保存')
   adopt(value)
   return {value,reconciled}
 }
 async function appendWaiting(){
   // No debounce on the first release. Whenever the serial token becomes
   // available, capture only the currently waiting (bounded) suffix. Later
   // releases stay projected locally and can form a separate batch.
   while(true){
     if(fault)throw fault
     const waiting=queue.filter(item=>!item.durable).slice(0,16)
     if(!waiting.length)return
     const expected=snapshot()
     const rows=waiting.map((item,offset)=>{
       if(item.workspace!==session.workspace)throw Error('工作区已改变，保留待保存手势')
       const sequence=session.nextSequence+offset
       // Record possible disk identity before issuing the mutation. Never
       // mark an individual row durable until the *entire* snapshot matches.
       item.sequence=sequence;item.sessionId=session.sessionId
       return Object.freeze({sequence,gestureId:item.gestureId,operation:item.operation,before:item.before,after:item.after})
     })
     Object.freeze(rows)
     expected.entries.push(...rows.map(row=>({...row,revision:null,attempted:false})))
     expected.nextSequence+=rows.length
     await mutate('journal-append-batch',{entries:rows},expected)
     for(const item of waiting)item.durable=true
   }
 }
 async function commit(entry,payload){
   const prior=session.token,expected=snapshot()
   expected.entries[0].attempted=true
   let response=null,received=false
   try{
     response=await call('journal-commit-with-marker',{journalRevision:prior,sequence:entry.sequence})
     received=true
   }catch{/* Reconcile exact attempted marker and receipt; never re-send. */}
   // Successful ACK carries the same locked snapshot as journal-load.
   // A malformed successful response fails closed; only a lost ACK needs
   // the independent read-only recovery, never another commit.
   const marker=received?response?.journal:await call('journal-load')
   if(!journalMatches(marker,session,expected)||marker.journalRevision===prior)
     throw Error('恢复日志派发状态未知，未重新提交')
   adopt(marker)
   // A malformed successful response is a protocol failure, not permission
   // to adopt state even if matching data is visible.
   if(received&&(!receiptValid(response,entry)||response.journalRevision!==marker.journalRevision))
     throw Error('手势提交回执格式无效')
   const proof=await request('journal-proof-state',session.workspace,payload)
   if(!receiptValid(proof,entry)||proof.status!=='current'||proof.revision===entry.revision||
      received&&!receiptEqual(response,proof,entry))
     throw Error('手势结果未知或草稿已改变，恢复日志保留')
   return proof
 }
 async function closeOwn(){
   if(!session||session.entries.length||!session.token)return
   try{
     const result=await call('journal-close',{journalRevision:session.token})
     if(result?.api!==1||result.workspace!==session.workspace||result.sessionId!==session.sessionId||result.status!=='closed')
       throw Error('关闭恢复日志未确认')
   }catch{
     const actual=await call('journal-load')
     if(!journalMatches(actual,session,empty()))throw Error('恢复日志仍保留，请在恢复列表查看')
   }
   session=null;notify()
 }
 async function drain(){
   while(!fault){
     try{
       if(!queue.length){
         await closeOwn()
         if(!queue.length)break
       }
       const entry=queue[0],checkpoint=readCheckpoint()
       if(checkpoint.workspace!==entry.workspace)throw Error('工作区已改变，保留待保存手势')
       if(!session)open(entry.workspace)
       if(session.workspace!==entry.workspace)throw Error('恢复会话工作区不匹配')
       await appendWaiting()
       if(fault)throw fault
       const predicted={graph:copy(checkpoint.graph),layout:copy(checkpoint.layout)}
       if(!equal(capturePosition(predicted.graph,predicted.layout,entry.operation),{before:entry.before,after:entry.after}))
         throw Error('手势基础位置已改变')
       applyPosition(predicted.graph,predicted.layout,entry.operation)
       entry.revision=checkpoint.revision
       const payload={revision:entry.revision,gestureId:entry.gestureId,operation:entry.operation}
       const bound=snapshot()
       bound.entries[0].revision=entry.revision
       await mutate('journal-dispatch',{sequence:entry.sequence,revision:entry.revision},bound)
       if(fault)throw fault
       const proof=await commit(entry,payload)
       const state=proof.state
       if(state?.api!==1||state.revision!==proof.revision||state.host!==checkpoint.host||
          state.canUndo!==true||state.canRedo!==false||
          typeof state.moduleLibraryConfigured!=='boolean'||!Array.isArray(state.modules)||!Array.isArray(state.embedded)||
          !equal(state.graph,predicted.graph)||!equal(state.layout,predicted.layout))
         throw Error('草稿已改变，未重播待保存手势')
       // Persist any later releases before confirmation so the journal's
       // continuation CAS is preserved even when they arrived in flight.
       await appendWaiting()
       const confirmed=snapshot();confirmed.entries.shift()
       const {value:result,reconciled}=await mutate('journal-confirm',{sequence:entry.sequence},confirmed)
       if(!reconciled&&!receiptEqual(result.confirmation,proof,entry))
         throw Error('恢复日志确认与原回执不一致')
       ack(state,entry.workspace)
       queue.shift();bytes-=entry.bytes;notify()
     }catch(e){stop(e);break}
   }
 }
 function enqueue(workspace,operation){
   if(fault)return false
   let op,gestureId,coords,size
   try{
     op=copy(operation);if(Array.isArray(op.ids))Object.freeze(op.ids);Object.freeze(op)
     gestureId=id()
     if(!checked(hex32,gestureId)||queue.some(item=>item.gestureId===gestureId))throw Error('手势标识生成失败')
     coords=copy(capture(op))
     for(const points of [coords.before,coords.after]){
       for(const point of points)Object.freeze(point)
       Object.freeze(points)
     }
     size=new TextEncoder().encode(JSON.stringify({operation:op,...coords})).length+256
   }catch(e){failed(e,queue.length);return false}
   if(queue.length>=128||bytes+size>256*1024){stop(Error('待保存手势达到上限'));return false}
   try{project(op)}catch(e){failed(e,queue.length);return false}
   queue.push({workspace,gestureId,operation:op,...coords,bytes:size,durable:false});bytes+=size;notify()
   if(!processing)processing=drain().finally(()=>{processing=null})
   return true
 }
 return {enqueue,async barrier(){if(processing)await processing;return !fault&&!queue.length},pending:()=>queue.length>0,
   blocked:()=>Boolean(fault),recovery:()=>queue.map(({workspace,gestureId,operation,before,after,revision,sessionId,sequence,durable})=>({workspace,gestureId,operation,before,after,revision:revision||null,sessionId:sessionId||null,sequence:sequence||null,durable}))}
}
