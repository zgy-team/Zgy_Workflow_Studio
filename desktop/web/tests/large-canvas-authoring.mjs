// Real-browser benchmark, not a deterministic CI timing gate. No DCC execution.
// STUDIO_BENCH_DIST can point at a preserved, already-built distribution.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { cpus, platform, tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const libraryDragOnly=process.env.STUDIO_BENCH_LIBRARY_DRAG==='1'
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
await writeFile(draft,JSON.stringify({schema:1,graph,executables:{},pending:null}))
const disk=async()=>JSON.parse(await readFile(draft,'utf8')).graph
const audit=join(temp,'draft-replacements.log')
await writeFile(audit,'')
const diskReplacements=async()=>(await readFile(audit,'utf8')).length
let server,browser,page,cdp
const requests=[],errors=[],metrics={},receipts=[],endpoints={},gestureRequests=[]
function receipt(action,op){
  const start=performance.now()
  return Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/authoring') && r.request().postDataJSON().action===action),op()])
    .then(async ([r])=>{assert.equal(r.status(),200,await r.text());const value=await r.json(); receipts.push({action,roundTripMs:+(performance.now()-start).toFixed(2)}); return value})
}
// The FIFO writes the exact gesture once, independently queries its durable
// receipt, then reads the authoritative checkpoint. Register all waits before
// mouse release so even an immediate local reply cannot be missed.
async function gestureReceipt(op){
  const start=performance.now()
  const isAction=(r,action)=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action
  const commit=page.waitForResponse(r=>isAction(r,'gesture-commit'))
  const proof=page.waitForResponse(r=>isAction(r,'gesture-receipt'))
  const loaded=page.waitForResponse(r=>isAction(r,'load'))
  await op()
  const [c,p,l]=await Promise.all([commit,proof,loaded])
  for(const response of [c,p,l])assert.equal(response.status(),200,await response.text())
  const sent=c.request().postDataJSON(),query=p.request().postDataJSON()
  const committed=await c.json(),verified=await p.json(),state=await l.json()
  assert.equal(sent.operation.kind,'translate')
  assert.equal(sent.workspace,'maya-fbx')
  assert.match(sent.gestureId,/^[a-f0-9]{32}$/)
  assert.deepEqual({...query,action:'gesture-commit'},sent,'receipt queries exact immutable gesture')
  assert.equal(committed.status,'current');assert.equal(verified.status,'current')
  assert.equal(committed.gestureId,sent.gestureId);assert.equal(verified.gestureId,sent.gestureId)
  assert.equal(committed.receipt.baseRevision,sent.revision)
  assert.deepEqual(verified.receipt,committed.receipt);assert.equal(verified.requestDigest,committed.requestDigest)
  assert.match(committed.requestDigest,/^[a-f0-9]{64}$/)
  assert.equal(state.revision,committed.revision);assert.equal(state.revision,verified.revision)
  assert.notEqual(state.revision,sent.revision)
  receipts.push({action:'gesture-commit+receipt+load',roundTripMs:+(performance.now()-start).toFixed(2)})
  await settle()
  return state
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
  await page.evaluate(()=>window.startBench())
  const rendererMs=async()=>1000*(await cdp.send('Performance.getMetrics')).metrics.find(m=>m.name==='TaskDuration').value
  const at=requests.length,start=await rendererMs()
  await operation()
  metrics[name]=await page.evaluate(()=>window.endBench())
  metrics[name].rendererMainThreadTaskMs=+(await rendererMs()-start).toFixed(2)
  metrics[name].mutationRequests=requests.slice(at)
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
    `import os,sys
from launch_web_studio import server_for
target=os.path.abspath(os.path.join(sys.argv[2],"maya-fbx","workspace.json"))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)) and os.path.abspath(os.fsdecode(args[1]))==target:
        with open(sys.argv[4],"ab") as log: log.write(b"1")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()`,
    dist,drafts,join(temp,'modules'),audit],{cwd:root,stdio:['ignore','pipe','inherit']})
  const url=await new Promise((yes,no)=>{
    const timer=setTimeout(()=>no(Error('启动服务超时')),20000)
    server.stdout.on('data',c=>{const m=String(c).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}})
    server.once('error',no); server.once('exit',code=>{clearTimeout(timer);no(Error('服务退出 '+code))})
  })
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:{})})
  page=await browser.newPage({viewport:{width:1600,height:1000},deviceScaleFactor:1})
  cdp=await page.context().newCDPSession(page);await cdp.send('Performance.enable')
  page.setDefaultTimeout(20000)
  await page.addInitScript(libraryDragOnly=>{
    const getRect=Element.prototype.getBoundingClientRect
    let sample=null
    const offsetHeight=Object.getOwnPropertyDescriptor(HTMLElement.prototype,'offsetHeight')
    if(libraryDragOnly)Object.defineProperty(HTMLElement.prototype,'offsetHeight',{...offsetHeight,get(){if(sample)sample.heightReads++;return offsetHeight.get.call(this)}})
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
      sample={times:[],prev:null,rects:0,paths:0,moves:0,wheels:0,heightReads:0}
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
        rectReads:s.rects, svgPathChanges:s.paths,pointerMoves:s.moves,wheelEvents:s.wheels,...(libraryDragOnly?{heightReads:s.heightReads}:{})}
    }
  },libraryDragOnly)
  page.on('pageerror',err=>errors.push(err.message))
  page.on('request',r=>{if(r.url().endsWith('/api/authoring')){
    const a=r.postDataJSON().action;if(['edit','layout','undo','redo','gesture-commit'].includes(a))requests.push(a)
    if(['gesture-commit','gesture-receipt'].includes(a))gestureRequests.push(a)
  }})
  const load=await receipt('load',()=>page.goto(url))
  assert.equal(load.graph.nodes.length,100);assert.equal(load.graph.edges.length,150)
  await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===100 && document.querySelectorAll('.zgy-gedge').length===150)
  await settle()
  endpoints.before=await endpointError()
  if(libraryDragOnly){
    const before=await disk(),oldTransform=await matrix()
    const label=page.locator('.module-row[data-library-source="builtin"]').filter({has:page.getByRole('button',{name:'添加 输出位置',exact:true})}).locator('strong')
    await label.scrollIntoViewIfNeeded()
    const p=await center(label),vp=await page.locator('.viewport').boundingBox(),q={x:vp.x+vp.width*.54,y:vp.y+vp.height*.54}
    // Initiation may measure all actual node heights once. Only sample the
    // ongoing pointer moves after the first preview is already mounted.
    await move(p);await page.mouse.down();await page.mouse.move(q.x,q.y,{steps:16})
    const preview=page.locator('[data-testid="library-drag-preview"]')
    await preview.waitFor({state:'visible'})
    assert.equal(await preview.evaluate(el=>getComputedStyle(el).pointerEvents),'none')
    await measure('libraryDragPreview',()=>stroke(q,95,76,64))
    assert.equal(metrics.libraryDragPreview.heightReads,0,'node heights remeasured while dragging library card')
    assert.equal(metrics.libraryDragPreview.svgPathChanges,0)
    assert.deepEqual(requests,[]);assert.equal(await diskReplacements(),0)
    await page.keyboard.press('Escape');await page.mouse.up();await preview.waitFor({state:'detached'})
    assert.equal(await matrix(),oldTransform);assert.deepEqual(await disk(),before)
    assert.deepEqual(requests,[]);assert.equal(await diskReplacements(),0);assert.deepEqual(errors,[])
    console.log(JSON.stringify({purpose:'Library preview motion diagnostic, not a frame-rate acceptance gate',browser:browser.version(),os:platform(),cpu:cpus()[0]?.model,logicalCpus:cpus().length,viewport:[1600,1000],nodes:100,edges:150,metrics,mutationRequests:requests,draftAtomicReplacements:0},null,2))
  }else{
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
  const result={browser:browser.version(),os:platform(),cpu:cpus()[0]?.model,logicalCpus:cpus().length,
    viewport:[1600,1000],deviceScaleFactor:1,headless:true,nodes:100,edges:150,framesTargetMs:16.7,
    metrics,receipts,endpointErrorPx:endpoints,mutationRequests:requests,gestureRequests,draftAtomicReplacements:await diskReplacements(), thresholdMet:Object.values(metrics).every(s=>s.p95Ms<=16.7+1e-6)}
  assert.equal(result.draftAtomicReplacements,3)
  console.log(JSON.stringify(result,null,2))
  }
} finally{
  if(browser)await browser.close()
  if(server && server.exitCode===null && !server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}
  await rm(temp,{force:true,recursive:true})
}
