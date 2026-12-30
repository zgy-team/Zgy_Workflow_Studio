// Real-browser benchmark, not a deterministic CI timing gate. No DCC execution.
// STUDIO_BENCH_DIST can point at a preserved, already-built distribution.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdir, mkdtemp, readFile, readdir, rm, writeFile } from 'node:fs/promises'
import { cpus, platform, tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'
import { createLayerDiagnostic } from './canvas-layer-diagnostic.mjs'

const root = resolve(process.env.STUDIO_BENCH_ROOT || fileURLToPath(new URL('../../../', import.meta.url)))
const durable=process.env.STUDIO_BENCH_DURABLE==='1'
// Diagnostic tracing changes timings; never mix traced runs with comparison data.
// Set STUDIO_BENCH_TRACE to an isolated local JSON output path.
const tracePath=process.env.STUDIO_BENCH_TRACE
const layerPath=process.env.STUDIO_BENCH_LAYER_PATH
const theme=process.env.STUDIO_BENCH_THEME || 'liquid-dark'
const themes={'liquid-dark':'液态玻璃','daiqing-dark':'黛青 · 扁平','heritage':'国风 · 扁平'}
if(!Object.hasOwn(themes,theme) || (tracePath && layerPath))throw Error('Invalid theme or mixed diagnostic mode')
const batched=durable&&process.env.STUDIO_BENCH_BATCH==='1'
const appendAction=batched?'journal-append-batch':'journal-append'
const joinedProof=durable&&process.env.STUDIO_BENCH_JOINED_PROOF==='1'
const proofAction=joinedProof?'journal-proof-state':'gesture-receipt'
const bundledMarker=durable&&process.env.STUDIO_BENCH_BUNDLED_MARKER==='1'
const appendRows=p=>p.action==='journal-append-batch'?p.entries.map(row=>({...row,workspace:p.workspace})): [p]
const dist = resolve(process.env.STUDIO_BENCH_DIST || join(root, 'desktop/web/dist'))
const temp = await mkdtemp(join(tmpdir(), 'studio-large-canvas-'))
const drafts = join(temp, 'drafts'), draft = join(drafts, 'maya-fbx', 'workspace.json')
const example = JSON.parse(await readFile(join(root, 'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'), 'utf8'))
const graph = {schema:2, name:'百节点 FBX 编辑基准', nodes:[], edges:[], composites:[]}
const counts = {source:11, output:29, frames:29, result:31}
const visible = {source0:[0,0], output0:[400,0]}
for (const model of example.nodes) for(let i=0;i<counts[model.id];i++) {
  const id=model.id+i, idx=graph.nodes.length
  const [x,y]=visible[id] || [idx%10*350, 310+Math.floor(idx/10)*220]
  graph.nodes.push({...model,id,x,y})
}
function bind(source, port, target) {graph.edges.push({source, output:port, target,input:port})}
for(let i=0;i<29;i++){
  if(i)bind('source'+i%11, 'scene','output'+i)
  bind('source'+i%11,'scene','frames'+i)
}
for(let i=0;i<31;i++){
  bind('source'+i%11,'scene','result'+i)
  bind('output'+i%29,'destination','result'+i)
  bind('frames'+i%29,'timeline','result'+i)
}
assert.equal(graph.nodes.length,100); assert.equal(graph.edges.length,150)
await mkdir(join(drafts,'maya-fbx'),{recursive:true})
const initialLayout={groups:[],notes:[{id:'bench-note',text:'基准注释',x:750,y:0}]}
await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:initialLayout}))
const diskDoc=async()=>JSON.parse(await readFile(draft,'utf8'))
const disk=async()=>(await diskDoc()).graph
const journalDir=join(drafts,'maya-fbx','gesture-journals')
const journalFiles=async()=>(await readdir(journalDir).catch(e=>{if(e.code==='ENOENT')return [];throw e})).filter(n=>/^[a-f0-9]{32}\.json$/.test(n))
const audit=join(temp,'draft-replacements.log'),journalAudit=join(temp,'journal-replacements.jsonl')
await writeFile(audit,'');await writeFile(journalAudit,'')
const journalEvents=async()=>(await readFile(journalAudit,'utf8')).split('\n').filter(Boolean).map(JSON.parse)
const diskReplacements=async()=>(await readFile(audit,'utf8')).length
let server,browser,page,cdp,layerDiagnostic
const requests=[],errors=[],metrics={},receipts=[],endpoints={},gestureRequests=[],network=[]
const graphCommit=durable?(bundledMarker?'journal-commit-with-marker':'journal-commit'):'gesture-commit'
const gestureFinal=durable?'journal-confirm':'load'
const phase=['journal-append','journal-append-batch','journal-dispatch','journal-commit','journal-commit-with-marker','journal-load','gesture-commit','gesture-receipt','journal-proof-state','load','journal-confirm','journal-close']
function receipt(action,op){
  const start=performance.now()
  return Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/authoring') && r.request().postDataJSON().action===action),op()])
    .then(async ([r])=>{assert.equal(r.status(),200,await r.text());const value=await r.json(); receipts.push({action,roundTripMs:+(performance.now()-start).toFixed(2)}); return value})
}
// The FIFO writes the exact gesture once, independently queries its durable
// receipt, then reads the authoritative checkpoint. Register all waits before
// mouse release so even an immediate local reply cannot be missed.
async function gestureReceipt(op){
  const start=performance.now(),mark=network.length
  const isAction=(r,action)=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action
  const wait=action=>page.waitForResponse(r=>isAction(r,action))
  const commit=wait(graphCommit),proof=wait(proofAction),loaded=joinedProof?null:wait('load')
  const append=durable?wait(appendAction):null,bound=durable?wait('journal-dispatch'):null,
    confirm=durable?wait('journal-confirm'):null,close=durable?wait('journal-close'):null
  await op()
  const [c,p,l,a,b,f,z]=await Promise.all([commit,proof,loaded,append,bound,confirm,close])
  for(const response of [c,p,l,a,b,f,z].filter(Boolean))assert.equal(response.status(),200,await response.text())
  const sent=durable?appendRows(a.request().postDataJSON())[0]:c.request().postDataJSON(),query=p.request().postDataJSON()
  const committed=await c.json(),verified=await p.json(),state=joinedProof?verified.state:await l.json()
  assert.equal(sent.operation.kind,'translate');assert.equal(sent.workspace,'maya-fbx');assert.match(sent.gestureId,/^[a-f0-9]{32}$/)
  const basis=durable?b.request().postDataJSON().revision:sent.revision
  if(durable){
    const appended=await a.json(),boundRow=await b.json(),confirmed=await f.json()
    assert.deepEqual(appended.entries[0].operation,sent.operation);assert.deepEqual(appended.entries[0].before,sent.before);assert.deepEqual(appended.entries[0].after,sent.after)
    assert.equal(boundRow.entries[0].revision,basis);assert.equal(appended.entries[0].attempted,false)
    assert.deepEqual(query.operation,sent.operation);assert.equal(query.gestureId,sent.gestureId);assert.equal(query.revision,basis)
    assert.equal(confirmed.entries.length,0);assert.deepEqual(confirmed.confirmation.receipt,committed.receipt)
    assert.deepEqual(await journalFiles(),[])
  }else assert.deepEqual({...query,action:'gesture-commit'},sent,'receipt queries exact immutable gesture')
  assert.equal(committed.status,'current');assert.equal(verified.status,'current')
  assert.equal(committed.gestureId,sent.gestureId);assert.equal(verified.gestureId,sent.gestureId)
  assert.equal(committed.receipt.baseRevision,basis)
  assert.deepEqual(verified.receipt,committed.receipt);assert.equal(verified.requestDigest,committed.requestDigest)
  assert.match(committed.requestDigest,/^[a-f0-9]{64}$/)
  assert.equal(state.revision,committed.revision);assert.equal(state.revision,verified.revision);assert.notEqual(state.revision,basis)
  receipts.push({action:durable?'journal-confirm+close':'gesture-commit+receipt+load',roundTripMs:+(performance.now()-start).toFixed(2),
    stages:network.slice(mark).map(r=>({action:r.action,elapsedMs:+(r.responseAt-start).toFixed(2)}))})
  await settle();return state
}
const settle=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
async function center(loc){
  const b=await loc.boundingBox(); assert.ok(b,'missing hit target')
  const p={x:b.x+b.width/2,y:b.y+b.height/2}
  assert.equal(await loc.evaluate((el,{x,y})=>el.contains(document.elementFromPoint(x,y)),p),true,'pointer target occluded')
  return p
}
async function move(p){return page.mouse.move(p.x,p.y)}
async function stroke(p,dx,dy,steps){
  await page.mouse.move(p.x+dx,p.y+dy,{steps})
}
async function measure(name,operation){
  await settle()
  if(layerDiagnostic)await layerDiagnostic.begin(name)
  await page.evaluate(()=>window.startBench())
  if(tracePath)await page.evaluate(label=>performance.mark('studio-'+label+'-start'),name)
  const rendererMs=async()=>1000*(await cdp.send('Performance.getMetrics')).metrics.find(m=>m.name==='TaskDuration').value
  const at=requests.length,start=await rendererMs()
  await operation()
  if(tracePath)await page.evaluate(label=>performance.mark('studio-'+label+'-end'),name)
  metrics[name]=await page.evaluate(()=>window.endBench())
  metrics[name].rendererMainThreadTaskMs=+(await rendererMs()-start).toFixed(2)
  metrics[name].mutationRequests=requests.slice(at)
  if(layerDiagnostic)await layerDiagnostic.end(name)
  assert.ok(metrics[name].frames>=20,name+': not enough active rAF samples')
}
const header=id=>page.locator('[data-node-id="'+id+'"] header')
const port=(id,dir)=>page.locator('[data-node-id="'+id+'"] [data-port-direction="'+dir+'"][data-port-id="scene"] button')
// Compare real SVG endpoints to the visible sockets, in CSS pixels.
async function endpointError(){
  return page.evaluate(edge=>{
    const curve=document.querySelector('[data-insert-edge="edge-0"] .zgy-gedge__hit')
    if(!curve)throw Error('未找到实际连线')
    return Math.max(...[[edge.source,'output',edge.output,0],[edge.target,'input',edge.input,curve.getTotalLength()]]
      .map(([id,dir,port,length])=>{
        const el=document.querySelector('[data-node-id="'+id+'"] [data-port-direction="'+dir+'"][data-port-id="'+port+'"] button')
        const r=el.getBoundingClientRect(),pt=curve.getPointAtLength(length).matrixTransform(curve.getScreenCTM())
        return Math.hypot(pt.x-r.x-r.width/2,pt.y-r.y-r.height/2)
      }))
  },graph.edges[0])
}
const matrix=()=>page.locator('.workspace').evaluate(el=>el.style.transform)
try {
  server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',
    `import os,sys,json
from launch_web_studio import server_for
target=os.path.abspath(os.path.join(sys.argv[2],"maya-fbx","workspace.json"))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)) and os.path.abspath(os.fsdecode(args[1]))==target:
        with open(sys.argv[4],"ab") as log: log.write(b"1")
        if sys.argv[5]=="1":
            with open(sys.argv[6],"a",encoding="utf-8") as log: log.write(json.dumps({"kind":"graph"})+"\\n")
    if event=="os.rename" and sys.argv[5]=="1" and isinstance(args[1],(str,bytes)):
        dst=os.path.abspath(os.fsdecode(args[1]))
        if os.path.dirname(dst)==os.path.join(os.path.dirname(target),"gesture-journals") and dst.endswith(".json"):
            with open(args[0],"r",encoding="utf-8") as src: envelope=json.load(src)
            with open(sys.argv[6],"a",encoding="utf-8") as log: log.write(json.dumps({"kind":"journal","document":envelope["document"]})+"\\n")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3],durable_gestures=sys.argv[5]=="1")
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()`,
    dist,drafts,join(temp,'modules'),audit,durable?'1':'0',journalAudit],{cwd:root,stdio:['ignore','pipe','inherit']})
  const url=await new Promise((yes,no)=>{
    const timer=setTimeout(()=>no(Error('启动服务超时')),20000)
    server.stdout.on('data',c=>{const m=String(c).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}})
    server.once('error',no); server.once('exit',code=>{clearTimeout(timer);no(Error('服务退出 '+code))})
  })
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:{})})
  page=await browser.newPage({viewport:{width:1600,height:1000},deviceScaleFactor:1})
  cdp=await page.context().newCDPSession(page);await cdp.send('Performance.enable')
  page.setDefaultTimeout(20000)
  await page.addInitScript(()=>{
    const getRect=Element.prototype.getBoundingClientRect
    let sample=null
    Element.prototype.getBoundingClientRect=function(...args){
      if(sample)sample.rects++
      return getRect.apply(this,args)
    }
    function frame(t){
      if(!sample)return
      if(sample.prev!==null)sample.times.push(t-sample.prev)
      sample.prev=t;sample.frameId=requestAnimationFrame(frame)
    }
    window.startBench=()=>{
      sample={times:[],prev:null,rects:0,paths:0,moves:0,wheels:0}
      sample.obs=new MutationObserver(records=>{if(sample)sample.paths+=records.length})
      sample.obs.observe(document.querySelector('.workspace svg.wires'),{subtree:true,attributes:true,attributeFilter:['d']})
      sample.frameId=requestAnimationFrame(frame)
    }
    window.addEventListener('pointermove',()=>{if(sample)sample.moves++},{capture:true})
    window.addEventListener('wheel',()=>{if(sample)sample.wheels++},{capture:true,passive:true})
    window.endBench=()=>{
      const s=sample; sample=null; cancelAnimationFrame(s.frameId);s.obs.disconnect()
      const times=s.times.sort((a,b)=>a-b),pct=q=>(times[Math.max(0,Math.ceil(q*times.length)-1)]||0)
      return {frames:times.length,p50Ms:pct(.5),p95Ms:pct(.95),maxMs:pct(1),over16_7:times.filter(x=>x>16.7+1e-6).length,
        rectReads:s.rects, svgPathChanges:s.paths,pointerMoves:s.moves,wheelEvents:s.wheels}
    }
  })
  page.on('pageerror',err=>errors.push(err.message))
  page.on('request',r=>{if(r.url().endsWith('/api/authoring')){
    const a=r.postDataJSON().action;if(['edit','layout','undo','redo',graphCommit].includes(a))requests.push(a===graphCommit?'gesture-commit':a)
    if([graphCommit,proofAction].includes(a))gestureRequests.push(a===graphCommit?'gesture-commit':'gesture-receipt')
  }})
  page.on('response',r=>{if(r.url().endsWith('/api/authoring')){const payload=r.request().postDataJSON();if(phase.includes(payload.action))network.push({action:payload.action,payload,status:r.status(),responseAt:performance.now()})}})
  const load=await receipt('load',()=>page.goto(url))
  assert.equal(await page.locator('meta[name=studio-durable-gestures]').count(),durable?1:0)
  assert.equal(load.graph.nodes.length,100);assert.equal(load.graph.edges.length,150)
  await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===100 && document.querySelectorAll('.zgy-gedge').length===150)
  if(theme!=='liquid-dark'){
    await page.locator('.topbar').getByRole('combobox').nth(1).click()
    await page.getByRole('option',{name:themes[theme],exact:true}).click()
  }
  await page.waitForFunction(expected=>document.querySelector('.zgy-root')?.getAttribute('data-zgy-theme')===expected,theme)
  await settle()
  if(layerPath){layerDiagnostic=await createLayerDiagnostic(cdp);await settle()}
  if(tracePath)await cdp.send('Tracing.start',{categories:'devtools.timeline,disabled-by-default-devtools.timeline.frame,blink.user_timing,cc,v8.execute',transferMode:'ReturnAsStream'})
  endpoints.before=await endpointError()
  const before=await disk(), start=before.nodes.find(n=>n.id==='source0')
  const p=await center(header('source0'))
  await move(p);await page.mouse.down()
  await measure('drag',()=>stroke(p,35,20,64))
  await settle();endpoints.singleDrag=await endpointError()
  assert.deepEqual(await disk(),before);assert.deepEqual(requests,[]);assert.equal(await diskReplacements(),0)
  const moved=await gestureReceipt(()=>page.mouse.up())
  assert.notEqual(moved.graph.nodes.find(n=>n.id==='source0').x,start.x)
  assert.equal(moved.graph.edges.length,150);assert.deepEqual(await disk(),moved.graph); assert.equal(await diskReplacements(),1)
  await settle()
  const vp=await page.locator('.viewport').boundingBox(), origin={x:vp.x+vp.width*.61,y:vp.y+vp.height*.55}
  const oldTransform=await matrix()
  await move(origin);await page.mouse.down({button:'middle'})
  await measure('pan',()=>stroke(origin,32,18,64));await page.mouse.up({button:'middle'})
  assert.notEqual(await matrix(),oldTransform)
  const oldScale=await page.locator('.workspace').evaluate(el=>new DOMMatrix(getComputedStyle(el).transform).a)
  let peakScale
  await measure('zoom',async()=>{
    for(let i=0;i<32;i++){
      await page.mouse.wheel(0,i<16?-12:12)
      await page.evaluate(()=>new Promise(requestAnimationFrame))
      if(i===15)peakScale=await page.locator('.workspace').evaluate(el=>new DOMMatrix(getComputedStyle(el).transform).a)
    }
  })
  await settle();endpoints.after=await endpointError()
  assert.ok(Math.max(...Object.values(endpoints))<2,'连线端点偏离: '+JSON.stringify(endpoints))
  assert.ok(peakScale>oldScale);assert.deepEqual(requests,['gesture-commit']);assert.deepEqual(gestureRequests,['gesture-commit','gesture-receipt'])
  const a=await center(port('source0','output')),b=await center(port('output0','input'))
  await move(a);await page.mouse.down()
  await measure('wire',()=>page.mouse.move(b.x,b.y,{steps:48}))
  assert.equal(await diskReplacements(),1)
  const connected=await receipt('edit',()=>page.mouse.up())
  assert.equal(connected.graph.edges.length,151)
  assert.ok(connected.graph.edges.some(e=>e.source==='source0' && e.target==='output0' && e.output==='scene' && e.input==='scene'))
  assert.deepEqual(await disk(),connected.graph); assert.equal(await diskReplacements(),2)
  const undone=await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())
  assert.deepEqual(undone.graph,moved.graph);assert.deepEqual(await disk(),moved.graph)
  assert.deepEqual(requests,['gesture-commit','edit','undo']);assert.deepEqual(gestureRequests,['gesture-commit','gesture-receipt']);assert.deepEqual(errors,[])
  // 对同一大图执行双节点拖动并取消。检查预览中连线没有脱节，
  // 两个选择都跟手、旁边的节点不动，且不会落盘一个取消操作。
  await header('source0').click();await header('output0').click({modifiers:['Control']})
  const selected=()=>page.locator('.zgy-gnode[aria-selected="true"]').evaluateAll(es=>es.map(e=>e.dataset.nodeId).sort())
  assert.deepEqual(await selected(),['output0','source0'])
  const ids=['source0','output0','frames0']
  const positions=()=>Promise.all(ids.map(id=>header(id).boundingBox()))
  const positionsBefore=await positions(),pointer=await center(header('source0'))
  await move(pointer);await page.mouse.down()
  await measure('groupDrag',()=>stroke(pointer,28,16,64));await settle()
  const positionsAfter=await positions()
  for(let i=0;i<ids.length;i++){
    assert.ok(Math.abs(positionsAfter[i].x-positionsBefore[i].x-(i<2?28:0))<1)
    assert.ok(Math.abs(positionsAfter[i].y-positionsBefore[i].y-(i<2?16:0))<1)
  }
  endpoints.groupDrag=await endpointError()
  assert.ok(endpoints.groupDrag<2,'组移动端点误差: '+endpoints.groupDrag)
  await page.keyboard.press('Escape');await page.mouse.up();await settle()
  assert.deepEqual(await positions(),positionsBefore);assert.deepEqual(await disk(),moved.graph)
  assert.equal(await diskReplacements(),3);assert.deepEqual(requests,['gesture-commit','edit','undo']);assert.deepEqual(gestureRequests,['gesture-commit','gesture-receipt']);assert.deepEqual(errors,[])

  // Annotation drag preview on the same large graph; cancellation must not
  // persist layout or move any nodes.
  const noteHandle=page.getByTestId('note-label'),noteStart=await noteHandle.boundingBox(),notePoint=await center(noteHandle)
  await move(notePoint);await page.mouse.down()
  await measure('noteDrag',()=>stroke(notePoint,26,18,64));await settle()
  const noteMoved=await noteHandle.boundingBox()
  assert.ok(Math.abs(noteMoved.x-noteStart.x-26)<1.5&&Math.abs(noteMoved.y-noteStart.y-18)<1.5)
  await page.keyboard.press('Escape');await page.mouse.up();await settle()
  assert.deepEqual(await noteHandle.boundingBox(),noteStart);assert.equal(await diskReplacements(),3)
  assert.deepEqual(requests,['gesture-commit','edit','undo']);assert.deepEqual(errors,[])
  if(tracePath){
    const end=once(cdp,'Tracing.tracingComplete')
    await cdp.send('Tracing.end')
    const [{stream}]=await end
    let size=0;const parts=[]
    try{
      while(true){
        const r=await cdp.send('IO.read',{handle:stream,size:1024*1024})
        const data=Buffer.from(r.data,r.base64Encoded?'base64':'utf8')
        size+=data.length;if(size>128*1024*1024)throw new Error('Diagnostic trace exceeds 128 MiB')
        parts.push(data);if(r.eof)break
      }
      await writeFile(tracePath,Buffer.concat(parts))
    }finally{await cdp.send('IO.close',{handle:stream})}
  }
  // Same large graph, four nonzero releases with first real CAS ACK held.
  // This is a controlled backlog measurement separate from active frame metrics.
  await header('source0').click()
  const note=page.getByTestId('note-label')
  const baselineDoc=await diskDoc(),baselineBoxes=await positions(),noteBox=await note.boundingBox()
  const releases=[],networkAt=network.length,replacementsBefore=await diskReplacements(),journalAt=(await journalEvents()).length
  const rendererMs=async()=>1000*(await cdp.send('Performance.getMetrics')).metrics.find(m=>m.name==='TaskDuration').value
  await page.evaluate(()=>window.startBench());const pipelineRendererStart=await rendererMs()
  let firstHeld=false,releaseFirst,armed=true
  const waitCondition=async fn=>{const at=Date.now();while(Date.now()-at<20000){if(await fn())return;await new Promise(r=>setTimeout(r,10))}throw Error('FIFO benchmark timeout')}
  await page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(!armed||p.action!==graphCommit)return route.continue()
    armed=false;const response=await route.fetch();assert.equal(response.status(),200)
    firstHeld=true;await new Promise(r=>releaseFirst=r);await route.fulfill({response})
  })
  async function releaseDrag(label,loc,dx,dy){
    const p=await center(loc);await move(p);await page.mouse.down();await stroke(p,dx,dy,8)
    const at=performance.now();await page.mouse.up();releases.push({label,at});await settle()
  }
  const delta=[12,8]
  await releaseDrag('node',header('source0'),...delta)
  await waitCondition(()=>firstHeld)
  await header('output0').click({modifiers:['Control']})
  await releaseDrag('group',header('source0'),18,10)
  await releaseDrag('note',note,16,12)
  await releaseDrag('group2',header('source0'),-10,14)
  const projected=await positions(),noteProjected=await note.boundingBox()
  const offsets=[[20,32],[8,24],[0,0]]
  for(let i=0;i<3;i++){assert.ok(Math.abs(projected[i].x-baselineBoxes[i].x-offsets[i][0])<1.5);assert.ok(Math.abs(projected[i].y-baselineBoxes[i].y-offsets[i][1])<1.5)}
  assert.ok(Math.abs(noteProjected.x-noteBox.x-16)<1.5&&Math.abs(noteProjected.y-noteBox.y-12)<1.5)
  assert.equal(await diskReplacements(),replacementsBefore+1)
  const unlockAt=performance.now();releaseFirst()
  await waitCondition(()=>network.slice(networkAt).filter(r=>r.action===gestureFinal).length===4)
  if(durable)await waitCondition(async()=>network.slice(networkAt).some(r=>r.action==='journal-close')&&(await journalFiles()).length===0)
  await settle()
  const finished=performance.now(),pipeline=network.slice(networkAt)
  const pipelineFrames=await page.evaluate(()=>window.endBench());pipelineFrames.rendererMainThreadTaskMs=+(await rendererMs()-pipelineRendererStart).toFixed(2)
  assert(pipeline.every(r=>r.status===200))
  assert.equal(pipeline.filter(r=>r.action===graphCommit).length,4)
  assert.equal(pipeline.filter(r=>r.action===proofAction).length,4)
  if(joinedProof)assert.equal(pipeline.filter(r=>r.action==='load').length,0)
  if(bundledMarker)assert.equal(pipeline.filter(r=>r.action==='journal-load').length,0)
  assert.equal(await diskReplacements(),replacementsBefore+4)
  const pipelineWrites=pipeline.filter(r=>r.action===graphCommit),pipelineProof=pipeline.filter(r=>r.action===proofAction)
  const pipelineLoad=joinedProof?pipelineProof:pipeline.filter(r=>r.action==='load'),appendRequests=pipeline.filter(r=>r.action===appendAction),
    pipelineAppend=appendRequests.flatMap(r=>appendRows(r.payload).map(payload=>({...r,payload}))),
    pipelineBind=pipeline.filter(r=>r.action==='journal-dispatch'),pipelineConfirm=pipeline.filter(r=>r.action==='journal-confirm')
  if(durable){assert.equal(pipelineAppend.length,4);assert.equal(pipelineBind.length,4);assert.equal(pipelineConfirm.length,4);
    assert.equal(appendRequests.length,batched?2:4)
    if(batched)assert.deepEqual(appendRequests.map(r=>r.payload.entries.length),[1,3])}
  for(let i=0;i<4;i++){
    const payload=durable?pipelineAppend[i].payload:pipelineWrites[i].payload,proof=pipelineProof[i].payload
    assert.deepEqual(proof.operation,payload.operation);assert.equal(proof.gestureId,payload.gestureId)
    assert.equal(proof.revision,durable?pipelineBind[i].payload.revision:payload.revision)
  }
  const actualJournal=(await journalEvents()).slice(journalAt)
  if(durable){
    const graphEvents=actualJournal.map((event,i)=>event.kind==='graph'?i:-1).filter(i=>i>=0)
    assert.equal(graphEvents.length,4)
    for(let i=0;i<4;i++){
      const physical=actualJournal[graphEvents[i]-1].document
      assert.equal(physical.entries[0].sequence,i+1);assert.equal(physical.entries[0].attempted,true)
      assert.deepEqual(physical.entries[0].operation,pipelineAppend[i].payload.operation)
      assert.deepEqual(physical.entries[0].before,pipelineAppend[i].payload.before)
      assert.deepEqual(physical.entries[0].after,pipelineAppend[i].payload.after)
      assert.equal(physical.entries[0].revision,pipelineBind[i].payload.revision)
    }
    assert.equal(actualJournal.filter(e=>e.kind==='journal').length,12+appendRequests.length)
  }else assert.deepEqual(actualJournal,[])
  const saved=await diskDoc()
  assert.equal(saved.receipts.length,baselineDoc.receipts.length+4);assert.equal(saved.undo.length,baselineDoc.undo.length+4)
  assert.equal(saved.graph.edges.length,150)
  // Validate all four real persisted operations, including positions and layout,
  // using individual undo+redo snapshots; no batching can pass.
  const expected=JSON.parse(JSON.stringify(baselineDoc))
  const steps=[]
  for(let i=0;i<4;i++){
    const op=(durable?pipelineAppend[i]:pipelineWrites[i]).payload.operation
    if(op.kind==='translate'){for(const n of expected.graph.nodes)if(op.ids.includes(n.id)){n.x+=op.dx;n.y+=op.dy}}
    else if(op.kind==='move-note'){const n=expected.layout.notes.find(n=>n.id===op.id);Object.assign(n,{x:op.x,y:op.y})}
    steps.push(JSON.parse(JSON.stringify({graph:expected.graph,layout:expected.layout})))
  }
  assert.deepEqual(saved.graph,expected.graph);assert.deepEqual(saved.layout,expected.layout)
  for(let i=2;i>=-1;i--){
    const state=await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())
    const target=steps[i]||baselineDoc;assert.deepEqual(state.graph,target.graph);assert.deepEqual(state.layout,target.layout)
  }
  for(let i=0;i<4;i++){
    const state=await receipt('redo',()=>page.getByRole('button',{name:'重做',exact:true}).click())
    assert.deepEqual(state.graph,steps[i].graph);assert.deepEqual(state.layout,steps[i].layout)
  }
  assert.deepEqual(errors,[])
  const throughput={holdMs:+(unlockAt-releases[0].at).toFixed(2),backlogDrainAfterReleaseMs:+(finished-releases.at(-1).at).toFixed(2),
    backlogDrainAfterUnlockMs:+(finished-unlockAt).toFixed(2),perGesture:releases.map((r,i)=>({
      label:r.label,releaseToAppendMs:durable?+(pipelineAppend[i].responseAt-r.at).toFixed(2):null,
      releaseToCommitMs:+(pipelineWrites[i].responseAt-r.at).toFixed(2),
      releaseToProofMs:+(pipelineProof[i].responseAt-r.at).toFixed(2),releaseToLoadMs:+(pipelineLoad[i].responseAt-r.at).toFixed(2),
      releaseToConfirmMs:durable?+(pipelineConfirm[i].responseAt-r.at).toFixed(2):null})),
    requests:pipeline.map(x=>x.action),graphAtomicReplacements:4,journalAtomicReplacements:actualJournal.filter(e=>e.kind==='journal').length,undoRedoVerified:4,rendererInterval:pipelineFrames}
  await page.unroute('**/api/authoring')
  const result={mode:bundledMarker?"C-durable-batch-joined-proof-marker":joinedProof?"C-durable-batch-joined-proof":batched?"C-durable-batch":durable?"C-durable":"B-default",throughput,browser:browser.version(),os:platform(),cpu:cpus()[0]?.model,logicalCpus:cpus().length,
    viewport:[1600,1000],deviceScaleFactor:1,headless:true,nodes:100,edges:150,framesTargetMs:16.7,
    metrics,receipts,endpointErrorPx:endpoints,mutationRequests:requests,gestureRequests,draftAtomicReplacements:await diskReplacements(), thresholdMet:Object.values(metrics).every(s=>s.p95Ms<=16.7+1e-6)}
  assert.equal(result.draftAtomicReplacements,15)
  if(layerDiagnostic){
    const diagnostic=await layerDiagnostic.stop()
    await writeFile(layerPath,JSON.stringify({...diagnostic,theme,browser:browser.version(),metrics,endpointErrorPx:endpoints,graphAtomicWrites:result.draftAtomicReplacements,undoRedoVerified:throughput.undoRedoVerified},null,2))
  }
  console.log(JSON.stringify(result,null,2))
} finally{
  if(browser)await browser.close()
  if(server && server.exitCode===null && !server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}
  await rm(temp,{force:true,recursive:true})
}
