// One in-flight immutable request. Projection is owned by the canvas;
// acknowledgements affect only the hidden checkpoint and history metadata.
const copy=value=>JSON.parse(JSON.stringify(value))
const stable=value=>Array.isArray(value)?value.map(stable):value&&typeof value==='object'?Object.fromEntries(Object.keys(value).sort().map(k=>[k,stable(value[k])])):value
const equal=(a,b)=>JSON.stringify(stable(a))===JSON.stringify(stable(b))
const rev=/^(stored|new):[a-f0-9]{64}$/
export function applyPosition(graph,layout,operation){
  if(operation.kind==='translate'){
    const ids=new Set(operation.ids)
    const rows=graph.nodes.filter(n=>ids.has(n.id))
    if(!ids.size||ids.size!==operation.ids.length||rows.length!==ids.size)throw Error('手势选区无效')
    if(!Number.isFinite(operation.dx)||!Number.isFinite(operation.dy)||Math.abs(operation.dx)>200000||Math.abs(operation.dy)>200000)throw Error('无效的画布位移')
    for(const n of rows)if(Math.abs(n.x+operation.dx)>100000||Math.abs(n.y+operation.dy)>100000)throw Error('节点超出画布范围')
    for(const n of rows){n.x+=operation.dx;n.y+=operation.dy}
  }else if(operation.kind==='move-note'){
    const row=layout.notes.find(n=>n.id===operation.id)
    if(!row||![operation.x,operation.y].every(n=>Number.isFinite(n)&&Math.abs(n)<=100000))throw Error('注释坐标无效')
    Object.assign(row,{x:operation.x,y:operation.y})
  }else throw Error('手势类型无效')
}
export function createGestureQueue({request,readCheckpoint,project,ack,changed,failed,id=()=>crypto.randomUUID().replaceAll('-','')}){
  const queue=[]
  let processing=null,fault=null,bytes=0
  const notify=()=>changed(queue.length,fault)
  const stop=(e)=>{fault=e;failed(e,queue.length);notify()}
  function receiptValid(r,entry){
    return r?.api===1&&r.workspace===entry.workspace&&r.gestureId===entry.gestureId&&rev.test(r.revision)&&
      /^[a-f0-9]{64}$/.test(r.requestDigest)&&r.receipt?.id===entry.gestureId&&
      r.receipt.baseRevision===entry.revision&&r.receipt.requestDigest===r.requestDigest&&
      /^[a-f0-9]{32}$/.test(r.receipt.resultGeneration)
  }
  async function drain(){
    while(queue.length&&!fault){
      const entry=queue[0],before=readCheckpoint()
      if(before.workspace!==entry.workspace){stop(Error('工作区已改变，保留未保存手势。'));break}
      const payload={revision:before.revision,gestureId:entry.gestureId,operation:entry.operation}
      entry.revision=before.revision
      const predicted={graph:copy(before.graph),layout:copy(before.layout)}
      try{
        applyPosition(predicted.graph,predicted.layout,entry.operation)
        let r,queried=false
        try{r=await request('gesture-commit',entry.workspace,payload)}
        catch(e){
          // Exact read-only query. Never repeat a write after an ambiguous result.
          if(e.status===400)throw e
          r=await request('gesture-receipt',entry.workspace,payload);queried=true
        }
        if(!receiptValid(r,entry)||r.status!=='current'||r.revision===entry.revision)throw Error('手势结果未知或草稿已改变')
        // The server canonicalizes Python JSON numbers. Query the exact
        // immutable request rather than guess its digest in JavaScript.
        // A current read-only receipt independently binds this operation.
        const proof=queried?r:await request('gesture-receipt',entry.workspace,payload)
        if(!receiptValid(proof,entry)||proof.status!=='current'||proof.revision!==r.revision||
           proof.requestDigest!==r.requestDigest||proof.receipt.resultGeneration!==r.receipt.resultGeneration)
          throw Error('手势回执与原始请求不一致')
        const state=await request('load',entry.workspace)
        if(state.revision!==r.revision||!equal(state.graph,predicted.graph)||!equal(state.layout,predicted.layout))throw Error('草稿已改变，未重播待保存手势')
        ack(state,entry.workspace)
        queue.shift();bytes-=entry.bytes;notify()
      }catch(e){stop(e);break}
    }
  }
  function enqueue(workspace,operation){
    if(fault)return false
    let op,gestureId,size
    try{
      op=copy(operation)
      if(Array.isArray(op.ids))Object.freeze(op.ids)
      Object.freeze(op)
      gestureId=id()
      if(!/^[a-f0-9]{32}$/.test(gestureId)||queue.some(row=>row.gestureId===gestureId))throw Error('手势标识生成失败')
      size=new TextEncoder().encode(JSON.stringify(op)).length+200
    }catch(e){failed(e,queue.length);return false}
    if(queue.length>=128||bytes+size>256*1024){stop(Error('待保存手势达到上限'));return false}
    try{project(op)}catch(e){failed(e,queue.length);return false}
    queue.push({workspace,gestureId,operation:op,bytes:size});bytes+=size;notify()
    if(!processing)processing=drain().finally(()=>{processing=null})
    return true
  }
  return {enqueue,async barrier(){if(processing)await processing;return !fault&&!queue.length},pending:()=>queue.length>0,blocked:()=>Boolean(fault),recovery:()=>queue.map(({workspace,gestureId,operation,revision})=>({workspace,gestureId,operation,revision:revision||null}))}
}
