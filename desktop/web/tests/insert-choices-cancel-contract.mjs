import assert from 'node:assert/strict'
const deferred=()=>{let resolve,reject;const promise=new Promise((r,j)=>{resolve=r;reject=j});return {promise,resolve,reject}}
const rev='stored:'+'1'.repeat(64),extra={revision:rev,edge:{source:'a',output:'o',target:'b',input:'i'}}
const calls=[],timeouts=[],oldTimeout=AbortSignal.timeout
globalThis.document={querySelector:()=>({content:'local-test-session'})}
// Use the actual authoringClient with deterministic mock fetch/body, which
// keeps the signal attached through body consumption and no real HTTP.
AbortSignal.timeout=ms=>{
 assert.equal(ms,12000)
 const controller=new AbortController();timeouts.push(controller);return controller.signal
}
globalThis.fetch=async(url,options)=>{
 const result=deferred(),body=deferred(),call={url,options,result,body}
 calls.push(call)
 const onAbort=()=>{const error=options.signal.reason;result.reject(error);body.reject(error)}
 options.signal.addEventListener('abort',onAbort,{once:true})
 // Deferred body may not be reached if the HTTP phase rejected.
 body.promise.catch(()=>{})
 return await result.promise
}
const {authoringAdmission:a,requestAuthoring,requestGestureAuthoring}=await import('../src/authoringClient.js')
const read=(signal=new AbortController().signal)=>a.insertChoices('maya-blank',extra,signal)
const response=(body,ok=true)=>({ok,status:ok?200:409,json:()=>body.promise})
const state=()=>({api:1,revision:rev,host:'maya',graph:{schema:2,nodes:[],edges:[],composites:[]},layout:{groups:[],notes:[]},canUndo:true,canRedo:false,modules:[],embedded:[],moduleLibraryConfigured:false})
const check=(callsCount,inFlight,writes=0,unknown=false)=>{
 assert.equal(calls.length,callsCount)
 assert.equal(a.snapshot().ordinaryInFlight,inFlight)
 assert.equal(a.snapshot().ordinaryWrites,writes)
 assert.equal(a.snapshot().ordinaryUnknown,unknown)
}
try{
 const pre=new AbortController();pre.abort()
 await assert.rejects(read(pre.signal),{name:'AbortError'});check(0,0)
 await assert.rejects(read({}),/取消信号/);check(0,0)
 await assert.rejects(a.insertChoices('maya-blank',{action:'edit'},new AbortController().signal),/字段无效/);check(0,0)
 a.freeze(true);await assert.rejects(read(),/关闭检查/);check(0,0);a.freeze(false)
 const controller=new AbortController(),pending=read(controller.signal)
 const call=calls[0];check(1,1)
 assert.equal(call.url,'/api/authoring')
 assert.deepEqual(JSON.parse(call.options.body),{...extra,api:1,action:'insert-choices',workspace:'maya-blank'})
 assert.notEqual(call.options.signal,controller.signal)
 call.result.resolve(response(call.body));await Promise.resolve()
 controller.abort();assert.equal(call.options.signal.aborted,true)
 // Accounting never decrements synchronously at the abort event.
 check(1,1);await assert.rejects(pending,{name:'AbortError'});check(1,0)
 // Timeout still cancels the body/request and does not mark read unknown.
 const slow=read();check(2,1);timeouts[1].abort(new DOMException('timed out','TimeoutError'))
 await assert.rejects(slow,{name:'TimeoutError'});check(2,0)
 // Successful complete read removes the external abort listener: later
 // retiring a ready row must not abort the completed transport.
 const ready=new AbortController(),p=read(ready.signal),r=calls[2]
 r.result.resolve(response(r.body));r.body.resolve({api:1,choices:[]});await p
 ready.abort();assert.equal(r.options.signal.aborted,false);check(3,0)
 // A cancelled read does not cancel preview or a write, and cannot erase
 // unknown receipt protection. Ordinary/gesture requests retain own timeout.
 const live=new AbortController(),reading=read(live.signal)
 const preview=requestAuthoring('insert-preview','maya-blank',{})
 const write=requestAuthoring('edit','maya-blank',{operations:[]})
 check(6,3,1)
 const [readCall,previewCall,writeCall]=calls.slice(3)
 live.abort();await assert.rejects(reading,{name:'AbortError'});check(6,2,1)
 assert.equal(readCall.options.signal.aborted,true)
 assert.equal(previewCall.options.signal.aborted,false);assert.equal(writeCall.options.signal.aborted,false)
 previewCall.result.resolve(response(previewCall.body));previewCall.body.resolve({api:1});await preview;check(6,1,1)
 writeCall.result.reject(Error('lost edit receipt'));await assert.rejects(write,/lost edit receipt/);check(6,0,0,true)
 await assert.rejects(requestAuthoring('edit','maya-blank',{operations:[]},live.signal),/验证上下文/);check(6,0,0,true)
 await assert.rejects(requestAuthoring('insert-preview','maya-blank',{},live.signal),/验证上下文/);check(6,0,0,true)
 const drain=requestGestureAuthoring('gesture-receipt','maya-blank',{},live.signal)
 const d=calls[6];assert.equal(d.options.signal.aborted,false)
 d.result.resolve(response(d.body));d.body.resolve({api:1});await drain;check(7,0,0,true)
 await a.resource('status',()=>Promise.resolve({state:'idle'}));check(7,0,0,true)
 const next=read(),n=calls[7];n.result.resolve(response(n.body));n.body.resolve({api:1});await next;check(8,0,0,true)
}finally{AbortSignal.timeout=oldTimeout;delete globalThis.document;delete globalThis.fetch}
console.log('PASS: fixed cancellable read, real client signal/body timeout composition, admission accounting, no write cancellation or unknown clearing.')
