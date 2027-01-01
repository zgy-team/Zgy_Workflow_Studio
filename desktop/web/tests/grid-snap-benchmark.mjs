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
const durable=false
const snapMode=process.env.STUDIO_SNAP_BENCH_MODE||'off'
assert.ok(['baseline','off','on'].includes(snapMode))
const minimapMode=process.env.STUDIO_MINIMAP_BENCH_MODE||''
assert.ok(['','baseline','off','on'].includes(minimapMode))
if(minimapMode)assert.equal(snapMode,'off','minimap A/B must not change coordinate snap')
const connectionMode=process.env.STUDIO_CONNECTION_BENCH_MODE||''
assert.ok(['','baseline','candidate','off','on'].includes(connectionMode))
if(connectionMode){assert.equal(snapMode,'off');assert.equal(minimapMode,'','connection A/B must not change other view features')}

const wireMode=process.env.STUDIO_WIRE_BENCH_MODE||''
assert.ok(['','baseline','off','on'].includes(wireMode))
if(wireMode){assert.equal(snapMode,'off');assert.equal(minimapMode,'');assert.equal(connectionMode,'')}

const focusMode=process.env.STUDIO_FOCUS_BENCH_MODE||''
assert.ok(['','baseline','off','on'].includes(focusMode))
if(focusMode){assert.equal(snapMode,'off');assert.equal(minimapMode,'');assert.equal(connectionMode,'');assert.equal(wireMode,'')}

const portMode=process.env.STUDIO_PORT_BENCH_MODE||''
assert.ok(['','baseline','off','on'].includes(portMode))
if(portMode){assert.equal(snapMode,'off');assert.equal(minimapMode,'');assert.equal(connectionMode,'');assert.equal(wireMode,'');assert.equal(focusMode,'')}

// Diagnostic tracing changes timings; never mix traced runs with comparison data.
// Set STUDIO_BENCH_TRACE to an isolated local JSON output path.
const tracePath=undefined
const layerPath=undefined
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
    const selector=['source','output','target','input'].map(k=>'[data-edge-'+k+'="'+edge[k]+'"]').join('')
    const curve=document.querySelector(selector+' .zgy-gedge__hit')
    if(!curve)throw Error('未找到实际连线')
    return Math.max(...[[edge.source,'output',edge.output,0],[edge.target,'input',edge.input,curve.getTotalLength()]]
      .map(([id,dir,port,length])=>{
        const el=document.querySelector('[data-node-id="'+id+'"] [data-port-direction="'+dir+'"][data-port-id="'+port+'"] button')
        const r=el.getBoundingClientRect(),pt=curve.getPointAtLength(length).matrixTransform(curve.getScreenCTM())
        return Math.hypot(pt.x-r.x-r.width/2,pt.y-r.y-r.height/2)
      }))
  },wireMode?graph.edges.find(e=>e.source==='source0'||e.target==='source0'):graph.edges[0])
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
  page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:1})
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
      sample={times:[],prev:null,rects:0,paths:0,moves:0,wheels:0,mapStatic:0,mapMarker:0,connectionRows:0,portRows:0}
      sample.obs=new MutationObserver(records=>{if(sample)sample.paths+=records.length})
      sample.obs.observe(document.querySelector('.workspace svg.wires'),{subtree:true,attributes:true,attributeFilter:['d']})
      const minimap=document.querySelector('[data-testid=canvas-minimap-map]')
      if(minimap){
        sample.mapObs=new MutationObserver(records=>{if(sample)for(const r of records){
          if(r.attributeName==='d'||r.attributeName==='viewBox')sample.mapStatic++
          else sample.mapMarker++
        }})
        sample.mapObs.observe(minimap,{subtree:true,attributes:true,attributeFilter:['viewBox','d','x','y','width','height']})
      }
      // Both modes attach the same inspector observer, excluding tiny
      // aria-disabled/hint changes; the structural rows must stay stable on
      // drag/pan/zoom while the selected source is unchanged.
      sample.connObs=new MutationObserver(records=>{if(sample)for(const r of records){
        const el=r.target.nodeType===1?r.target:r.target.parentElement
        if(el?.closest?.('[data-testid=port-overview-row]'))sample.portRows++
        else for(const n of [...r.addedNodes,...r.removedNodes])
          if(n.nodeType===1&&(n.matches('[data-testid=port-overview-row]')||n.querySelector('[data-testid=port-overview-row]')))sample.portRows++
        if(el?.closest?.('[data-testid=connection-overview-row]'))sample.connectionRows++
        else for(const n of [...r.addedNodes,...r.removedNodes])
          if(n.nodeType===1&&(n.matches('[data-testid=connection-overview-row]')||n.querySelector('[data-testid=connection-overview-row]')))sample.connectionRows++
      }})
      if(document.querySelector('.inspector'))sample.connObs.observe(document.querySelector('.inspector'),{subtree:true,childList:true,characterData:true})
      sample.frameId=requestAnimationFrame(frame)
    }
    window.addEventListener('pointermove',()=>{if(sample)sample.moves++},{capture:true})
    window.addEventListener('wheel',()=>{if(sample)sample.wheels++},{capture:true,passive:true})
    window.endBench=()=>{
      const s=sample; sample=null; cancelAnimationFrame(s.frameId);s.obs.disconnect();s.mapObs?.disconnect();s.connObs?.disconnect()
      const times=s.times.sort((a,b)=>a-b),pct=q=>(times[Math.max(0,Math.ceil(q*times.length)-1)]||0)
      return {frames:times.length,p50Ms:pct(.5),p95Ms:pct(.95),maxMs:pct(1),over16_7:times.filter(x=>x>16.7+1e-6).length,
        rectReads:s.rects, svgPathChanges:s.paths,pointerMoves:s.moves,wheelEvents:s.wheels,minimapStaticChanges:s.mapStatic,minimapMarkerChanges:s.mapMarker,connectionStructuralChanges:s.connectionRows,portStructuralChanges:s.portRows}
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
  const toggle=page.getByTestId('grid-snap-toggle'),grid=page.getByTestId('canvas-snap-grid')
  if(snapMode==='baseline')assert.equal(await toggle.count(),0)
  else {assert.equal(await toggle.count(),1);assert.equal(await toggle.isChecked(),false);if(snapMode==='on')await toggle.check()}
  await settle();assert.equal(await grid.count(),0)
  if(minimapMode){
    const mapToggle=page.getByTestId('canvas-minimap-toggle'),map=page.getByTestId('canvas-minimap-map')
    if(minimapMode==='baseline')assert.equal(await mapToggle.count(),0)
    else {
      assert.equal(await mapToggle.count(),1);assert.equal(await mapToggle.getAttribute('aria-pressed'),'false')
      if(minimapMode==='on'){await mapToggle.click();await map.waitFor({state:'visible'});assert.equal(await mapToggle.getAttribute('aria-pressed'),'true')}
    }
    await settle();assert.equal(await map.count(),minimapMode==='on'?1:0)
  }
  if(connectionMode){
    const panel=page.getByTestId('connection-overview')
    if(connectionMode==='baseline')assert.equal(await panel.count(),0)
    else {
      const toggle=page.getByTestId('connection-overview-toggle')
      if(connectionMode==='off'||connectionMode==='on'){
        assert.equal(await toggle.getAttribute('aria-expanded'),'false')
        assert.equal(await panel.count(),0)
        if(connectionMode==='on')await toggle.click()
      }
      if(connectionMode!=='off'){await panel.waitFor({state:'visible'});assert.equal(await page.locator('article[data-node-id="source0"][aria-selected=true]').count(),1);assert.ok(await panel.getByTestId('connection-overview-row').count()>0)}
      else assert.equal(await panel.count(),0)
    }
    await settle()
  }
  const wireToggle=page.getByTestId('wire-visibility-toggle')
  if(wireMode){
    if(wireMode==='baseline')assert.equal(await wireToggle.count(),0)
    else {assert.equal(await wireToggle.count(),1);assert.equal(await wireToggle.getAttribute('aria-pressed'),'false');if(wireMode==='on')await wireToggle.click()}
    assert.deepEqual(await page.locator('article[aria-selected=true]').evaluateAll(es=>es.map(e=>e.dataset.nodeId)),['source0'])
    await settle()
  }
  const focusToggle=page.getByTestId('canvas-focus-toggle')
  const beforeFocusGeometry={viewport:await page.locator('.viewport').boundingBox(),camera:await matrix()}
  if(focusMode){
    if(focusMode==='baseline')assert.equal(await focusToggle.count(),0)
    else {
      assert.equal(await focusToggle.count(),1);assert.equal(await focusToggle.getAttribute('aria-pressed'),'false')
      if(focusMode==='on'){await focusToggle.click();await focusToggle.waitFor({state:'visible'});assert.equal(await focusToggle.getAttribute('aria-pressed'),'true')}
    }
    await settle()
    if(focusMode==='on'){assert.equal(await page.locator('.workbench>.library').isVisible(),false);assert.equal(await page.locator('.workbench>.inspector').isVisible(),false)}
    else {assert.equal(await page.locator('.workbench>.library').isVisible(),true);assert.equal(await page.locator('.workbench>.inspector').isVisible(),true)}
  }
  const portView=page.getByTestId('port-overview'),portTab=page.getByTestId('connections-view-ports'),portBefore={viewport:await page.locator('.viewport').boundingBox(),camera:await matrix()}
  if(portMode){
    assert.equal(await portView.count(),0);assert.equal(await portTab.count(),0)
    await settle()
    if(portMode==='on'){
      await page.getByTestId('connection-overview-toggle').click();await portTab.click();await portView.waitFor({state:'visible'})
      assert.ok(await portView.getByTestId('port-overview-row').count()>0)
    }
    await settle()
  }
  const expectedVisible=wireMode==='on'?graph.edges.filter(e=>e.source==='source0'||e.target==='source0').length:150
  const visibleBefore=await page.locator('svg.wires .zgy-gedge').count()
  assert.equal(visibleBefore,expectedVisible)
  const viewportBox=await page.locator('.viewport').boundingBox(),initialCamera=await matrix(),initialGrid=await page.locator('.viewport').evaluate(e=>({image:getComputedStyle(e).backgroundImage,size:getComputedStyle(e).backgroundSize}))
  if(focusMode==='on')assert.ok(viewportBox.width>beforeFocusGeometry.viewport.width,'focus must enlarge actual viewport')
  if(focusMode==='off'||focusMode==='baseline')assert.deepEqual({viewport:viewportBox,camera:initialCamera},beforeFocusGeometry,'default must not move camera or reflow viewport')
  if(portMode)assert.deepEqual({viewport:viewportBox,camera:initialCamera},portBefore,'port view must not reflow canvas or move camera')
  assert.match(initialGrid.image,/radial-gradient/);assert.equal(initialGrid.size,'19px 19px')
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
  const startScale=await page.locator('.workspace').evaluate(el=>new DOMMatrix(getComputedStyle(el).transform).a),node=moved.graph.nodes.find(n=>n.id==='source0')
  const expected=snapMode==='on'?[Math.round((start.x+35/startScale)/20)*20,Math.round((start.y+20/startScale)/20)*20]:[start.x+35/startScale,start.y+20/startScale]
  assert.ok(Math.abs(node.x-expected[0])<.15&&Math.abs(node.y-expected[1])<.15,JSON.stringify({node,expected}))
  // Camera cost measured on the exact original graph in all three modes, not variant drag endpoints.
  const undo=await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click());assert.deepEqual(undo.graph,before);assert.deepEqual(await disk(),before);assert.equal(await diskReplacements(),2)
  await settle();assert.equal(await matrix(),initialCamera)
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
  assert.ok(peakScale>oldScale);assert.deepEqual(requests,['gesture-commit','undo']);assert.deepEqual(gestureRequests,['gesture-commit','gesture-receipt'])
  const finalCamera=await matrix();assert.deepEqual(await disk(),before);assert.equal(await diskReplacements(),2);assert.deepEqual(errors,[])
  assert.equal(metrics.drag.pointerMoves,64);assert.equal(metrics.pan.pointerMoves,64);assert.equal(metrics.zoom.wheelEvents,32)
  if(minimapMode==='on'){
    assert.equal(metrics.pan.minimapStaticChanges,0,'camera pan must not regenerate graph minimap geometry');assert.equal(metrics.zoom.minimapStaticChanges,0,'camera zoom must not regenerate graph minimap geometry')
    assert.ok(metrics.pan.minimapMarkerChanges>0&&metrics.zoom.minimapMarkerChanges>0,'real camera moves should update minimap viewport marker')
  }
  if(['candidate','off','on'].includes(connectionMode))for(const name of ['drag','pan','zoom'])assert.equal(metrics[name].connectionStructuralChanges,0,name+': selected graph connection rows changed during physical motion')
  if(portMode)for(const name of ['drag','pan','zoom'])assert.equal(metrics[name].portStructuralChanges,0,name+': port rows changed during physical movement')
  const visibleAfter=await page.locator('svg.wires .zgy-gedge').count()
  assert.equal(visibleAfter,expectedVisible)
  console.log(JSON.stringify({portMode,portBefore,focusMode,beforeFocusGeometry,comparisonEquivalent:focusMode==='on'?false:true,wireMode,visibleBefore,visibleAfter,purpose:'100/150 real physical drag and independent camera cost; no trace; RAF is not physical paint',mode:portMode||focusMode||wireMode||connectionMode||minimapMode||snapMode,comparison:portMode?'port-overview':focusMode?'canvas-focus':wireMode?'wire-visibility':connectionMode?'connection':minimapMode?'minimap':'snap',snapMode,browser:browser.version(),theme,nodes:100,edges:150,viewport:[1900,1080],viewportBox,deviceScaleFactor:1,initialCamera,finalCamera,initialGrid,dragOrigin:p,panOrigin:origin,dragEnd:[node.x,node.y],initialGraphMatchesUndo:true,metrics,endpointErrorPx:endpoints,atomicDraftWrites:await diskReplacements(),requests,gestureRequests},null,2))
}finally{if(browser)await browser.close();if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}await rm(temp,{force:true,recursive:true})}
