// Deterministic structural geometry race regression. This is a test-only
// build, real Python store/HTTP/Chromium pointer input. The only fault
// injection holds scheduleEdges' own RAF, never the application's RAF API.
import assert from 'node:assert/strict'
import {spawn,execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath,pathToFileURL} from 'node:url'
import {createRequire} from 'node:module'

const variant=process.env.STUDIO_GEOMETRY_VARIANT||'candidate'
assert(['baseline','candidate'].includes(variant))
const root=resolve(process.env.STUDIO_GEOMETRY_ROOT||fileURLToPath(new URL('../../../',import.meta.url))),web=join(root,'desktop/web')
const require=createRequire(join(web,'package.json')), {chromium,expect}=require('@playwright/test'),{build}=require('vite')
const config=(await import(pathToFileURL(join(web,'vite.config.js')).href)).default
const python=process.env.STUDIO_PYTHON||'python',marker='__STUDIO_TEST_ONLY_STRUCTURE_GEOMETRY__'
const temp=await mkdtemp(join(tmpdir(),'studio-geometry-race-')),drafts=join(temp,'drafts'),modules=join(temp,'modules'),dist=join(temp,'dist'),audit=join(temp,'renames')
const ws='maya-blank',file=join(drafts,ws,'workspace.json'), originalEdge={source:'src',output:'scene',target:'dst',input:'scene'},insertRef='builtin.maya.scene.reference-swap@1.1.0'
const key=e=>JSON.stringify([e.source,e.output,e.target,e.input])
const disk=async()=>JSON.parse(await readFile(file,'utf8')),writes=async()=>(await readFile(audit,'utf8')).length
const requests=[],errors=[]
const mutations=()=>requests.filter(r=>['edit','layout','undo','redo','gesture-commit','clipboard-paste','compose'].includes(r.action))
let server,browser,page
// Only this App scheduler call is wrapped. Actual pan/drag/keyboard Vue
// scheduler and every other RAF remain native. A structural swap marker
// does not alter graph identity, UI state, or transport.
let transformed=false
const plugin={name:'geometry-race-test-only',enforce:'pre',transform(code,id){
 if(!/[/\\]src[/\\]App\.vue$/.test(id))return
 const scheduler='function scheduleEdges(){if(frame)return;frame=requestAnimationFrame(()=>{frame=0;measureEdges()})}'
 const measurement='function measureEdges(){'
 const swap='  selection.reconcile(reset)'
 assert(code.includes(scheduler)&&code.includes(measurement)&&code.includes(swap),'fixture source seam changed')
 transformed=true
 return code.replace(scheduler,'function scheduleEdges(){if(frame)return;frame=window.'+marker+'.schedule(()=>{frame=0;measureEdges()})}')
  .replace(measurement,measurement+'window.'+marker+'.measure({active:selection.active(),nudge:nudgePreview.active(),nodes:graph.value?.nodes.length,edges:graph.value?.edges.length});')
  .replace(swap,swap+'\n  window.'+marker+'.swap({nodes:graph.value.nodes.length,edges:graph.value.edges.length})')
}}
const match=(r,action)=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action
const response=action=>page.waitForResponse(r=>match(r,action))
const settle=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
const stateProbe=()=>page.evaluate(k=>window[k].state(),marker)
const header=id=>page.locator('article[data-node-id="'+id+'"] header')
const toolbar=name=>page.getByRole('button',{name,exact:true})
const picker=()=>page.locator('[data-insert-picker]')
const insertOption=()=>picker().locator('[data-insert-ref="'+insertRef+'"][data-insert-input="scene"][data-insert-output="scene"]')
async function center(loc){
 const r=await loc.boundingBox();assert(r)
 const p={x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)}
 assert(await loc.evaluate((el,p)=>el.contains(document.elementFromPoint(p.x,p.y)),p),'actual header occluded '+JSON.stringify(p))
 return p
}
async function geometry(){
 return page.evaluate(()=>{
  const viewport=document.querySelector('.viewport'),root=document.querySelector('.workspace'),vp=viewport.getBoundingClientRect(),cam=new DOMMatrixReadOnly(getComputedStyle(root).transform)
  const rows=[...root.querySelectorAll('article[data-node-id]')],ids=rows.map(n=>n.dataset.nodeId).sort(),ports=new Map(),edges=[]
  for(const n of rows)for(const p of n.querySelectorAll('[data-port-id]')){
   const b=p.querySelector('button');if(!b)continue
   const r=b.getBoundingClientRect();ports.set(JSON.stringify([n.dataset.nodeId,p.dataset.portDirection,p.dataset.portId]),{x:r.left+r.width/2,y:r.top+r.height/2})
  }
  for(const g of root.querySelectorAll('g.zgy-gedge')){
   const hit=g.querySelector('.zgy-gedge__hit'),line=g.querySelector('.zgy-gedge__line')
   const tuple=[g.dataset.edgeSource,g.dataset.edgeOutput,g.dataset.edgeTarget,g.dataset.edgeInput],a=ports.get(JSON.stringify([tuple[0],'output',tuple[1]])),b=ports.get(JSON.stringify([tuple[2],'input',tuple[3]]))
   const len=hit.getTotalLength(),m=hit.getScreenCTM(),p=hit.getPointAtLength(0).matrixTransform(m),q=hit.getPointAtLength(len).matrixTransform(m)
   let physical=null
   for(let i=2;i<19;i++){const s=hit.getPointAtLength(len*i/20).matrixTransform(m),x=Math.round(s.x),y=Math.round(s.y)
    if(x>vp.left+2&&x<vp.right-2&&y>vp.top+2&&y<vp.bottom-2&&[[0,0],[1,0],[-1,0],[0,1],[0,-1]].every(([dx,dy])=>document.elementFromPoint(x+dx,y+dy)===hit)){physical={x,y};break}
   }
   edges.push({key:JSON.stringify(tuple),d:hit.getAttribute('d'),lineD:line.getAttribute('d'),missing:!a||!b,
    error:a&&b?Math.max(Math.hypot(p.x-a.x,p.y-a.y),Math.hypot(q.x-b.x,q.y-b.y)):null,physical})
  }
  return {ids,edges,camera:{x:cam.e,y:cam.f,z:cam.a}}
 })
}
function matches(g,graph){
 const expected=graph.edges.map(key).sort(),actual=g.edges.map(e=>e.key).sort()
 return JSON.stringify(expected)===JSON.stringify(actual)&&JSON.stringify(g.ids)===JSON.stringify(graph.nodes.map(n=>n.id).sort())&&g.edges.every(e=>!e.missing&&e.d===e.lineD&&e.error<1)
}
async function readyGeometry(graph,timeout=5000){
 const deadline=Date.now()+timeout
 let g
 while(Date.now()<deadline){g=await geometry();if(matches(g,graph))return g;await settle()}
 assert.fail('complete native SVG/port projection did not settle '+JSON.stringify(g))
}
async function writeAction(action,op){
 const w=await writes(),n=mutations().length,r=response(action);await op()
 const res=await r;assert.equal(res.status(),200,await res.text());const body=await res.json()
 assert.equal(await writes(),w+1);assert.equal(mutations().length,n+1)
 const persisted=await disk();assert.deepEqual(persisted.graph,body.graph);assert.deepEqual(persisted.layout??{groups:[],notes:[]},body.layout)
 return {request:res.request().postDataJSON(),body,persisted}
}
async function undo(){return writeAction('undo',()=>toolbar('撤销').click())}
async function redo(){return writeAction('redo',()=>toolbar('重做').click())}
async function openInsert(graph){
 const g=await readyGeometry(graph),point=g.edges.find(e=>e.key===key(originalEdge))?.physical;assert(point,'fixture lacks real native wire hit')
 const r=response('insert-choices');await page.mouse.click(point.x,point.y,{button:'right'})
 const result=await r;assert.equal(result.status(),200);assert.deepEqual(result.request().postDataJSON().edge,originalEdge)
 await insertOption().waitFor({state:'visible'})
}
try{
 assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker),'no marker in normal product source')
 await build({...config,configFile:false,root:web,plugins:[plugin,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
 assert(transformed)
 execFileSync(python,['-B','-c',[
  'import sys','from pathlib import Path',"sys.path.insert(0,'tests')",
  'from test_insert_authoring import seed_graph,GraphAuthoring',
  "api=GraphAuthoring(Path(sys.argv[1]),module_directory=Path(sys.argv[2]))",
  'seed_graph(api)'
 ].join(';'),drafts,modules],{cwd:root})
 const original=await disk();assert.equal(original.graph.nodes.length,3);assert.equal(original.graph.edges.length,2)
 await writeFile(audit,'')
 server=spawn(python,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
target=os.path.normcase(os.path.realpath(os.path.join(sys.argv[2],"maya-blank","workspace.json")))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)) and os.path.normcase(os.path.realpath(os.fsdecode(args[1])))==target:
        with open(sys.argv[4],"ab") as out:out.write(b"1")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True);s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error('server startup timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);resolve(m[0])}});server.once('exit',()=>{clearTimeout(t);reject(Error('server exited'))});server.once('error',reject)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1680,height:980}})
 page.setDefaultTimeout(12000)
 await page.addInitScript(marker=>{
  let armed=false,swapped=false,held=null,releaseRequested=false,inTargetRAF=false
  const records=[]
  function record(kind,extra={}){records.push({kind,at:performance.now(),...extra})}
  function invoke(cb,t){inTargetRAF=true;try{cb(t)}finally{inTargetRAF=false}}
  window[marker]={
   arm(){armed=true;swapped=false;held=null;releaseRequested=false;records.length=0;record('arm')},
   swap(value){if(armed){swapped=true;record('swap',value)}},
   schedule(cb){return requestAnimationFrame(t=>{
    if(armed&&swapped&&!releaseRequested&&!held){held=cb;record('held-geometry-raf');return}
    invoke(cb,t)
   })},
   measure(value){if(armed)record('measure',{...value,source:inTargetRAF?'target-raf':'direct'})},
   release(){releaseRequested=true;const cb=held;held=null;record('release',{wasHeld:Boolean(cb)});if(cb)requestAnimationFrame(t=>invoke(cb,t))},
   state(){return {armed,swapped,held:Boolean(held),releaseRequested,records:[...records]}}
  }
 },marker)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 page.on('pageerror',e=>errors.push(e.message))
 await page.goto(url);await page.getByRole('button',{name:/空白工作流/}).click();await header('src').waitFor()
 await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
 await toolbar('适应画布').click();await readyGeometry(original.graph)
 // Real insertion plus ordinary undo/redo before injecting delay.
 await openInsert(original.graph)
 const insert=await writeAction('edit',()=>insertOption().click()),added=insert.request.operations[1]
 assert.equal(added.kind,'add');assert.equal(added.ref,insertRef);assert.deepEqual(insert.request.operations,[{kind:'disconnect',...originalEdge},added,
  {kind:'connect',source:'src',output:'scene',target:added.id,input:'scene',replace:false},
  {kind:'connect',source:added.id,output:'scene',target:'dst',input:'scene',replace:false}])
 const inserted=insert.persisted,insertedIds=inserted.graph.nodes.map(n=>n.id);assert(insertedIds.includes(added.id))
 await readyGeometry(inserted.graph)
 const ordinaryUndo=await undo();assert.deepEqual(ordinaryUndo.persisted.graph,original.graph);await readyGeometry(original.graph)
 const ordinaryRedo=await redo();assert.deepEqual(ordinaryRedo.persisted.graph,inserted.graph);await readyGeometry(inserted.graph)
 const beforeGate=await writes()
 // Wait for the real UI to be idle and the only targeted scheduler to drain.
 await settle();await page.evaluate(k=>window[k].arm(),marker)
 const gatedUndo=await undo();assert.deepEqual(gatedUndo.persisted.graph,original.graph)
 await page.waitForFunction(id=>!document.querySelector('article[data-node-id="'+id+'"]'),added.id)
 await expect(toolbar('重做')).toBeEnabled()
 // Candidate must rebuild in its post microtasks even if no target RAF is
 // released. Baseline is deliberately held before its ordinary measure.
 if(variant==='baseline')await page.waitForFunction(k=>window[k].state().held,marker)
 else await page.waitForFunction(k=>window[k].state().records.some(r=>r.kind==='measure'&&r.source==='direct'),marker)
 const afterUndo=await geometry(),afterUndoProbe=await stateProbe()
 assert(afterUndoProbe.swapped)
 assert.equal(matches(afterUndo,original.graph),variant==='candidate','structural DOM and SVG must match immediately after accepted undo in candidate')
 if(variant==='baseline'){
  const stale=afterUndo.edges.find(e=>!original.graph.edges.some(a=>key(a)===e.key)&&e.physical)
  assert(stale,'fixture must expose stale actual SVG hit')
  const n=requests.length,m=mutations().length
  await page.mouse.click(stale.physical.x,stale.physical.y,{button:'right'})
  // Dismiss a platform-native context menu if it opened; the stale
  // application edge must not start an insert choice or graph operation.
  await page.keyboard.press('Escape');await settle();assert.equal(requests.length,n,'stale line must never send insertion lookup');assert.equal(mutations().length,m);assert.equal(await writes(),beforeGate+1)
  assert.equal(await picker().count(),0)
 }
 // A fresh native node press and move, then release the held target-RAF
 // while selection is active. No artificial delay on node/edge/actor RAFs.
 const p=await center(header('src')),start=await geometry(),oldNode=gatedUndo.persisted.graph.nodes.find(n=>n.id==='src')
 await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(p.x+36,p.y+24,{steps:8})
 await page.evaluate(k=>window[k].release(),marker)
 if(variant==='baseline')await page.waitForFunction(k=>window[k].state().records.some(r=>r.kind==='measure'&&r.source==='target-raf'&&r.active),marker)
 else await settle()
 const heldPreview=await geometry(),heldProbe=await stateProbe()
 assert.equal(await writes(),beforeGate+1,'held drag may not write')
 const commit=response('gesture-commit'),proof=response('gesture-receipt'),load=response('load')
 await page.mouse.up()
 const [c,r,l]=await Promise.all([commit,proof,load]);for(const q of [c,r,l])assert.equal(q.status(),200)
 const sent=c.request().postDataJSON(),receipt=await c.json(),verified=await r.json(),loaded=await l.json()
 assert.deepEqual({...r.request().postDataJSON(),action:'gesture-commit'},sent)
 assert.deepEqual(receipt.receipt,verified.receipt);assert.equal(receipt.status,'current');assert.equal(loaded.revision,receipt.revision)
 assert.equal(sent.operation.kind,'translate');assert.deepEqual(sent.operation.ids,['src'])
 assert(Math.abs(sent.operation.dx*start.camera.z-36)<1.1&&Math.abs(sent.operation.dy*start.camera.z-24)<1.1,'actual fast gesture must be saved, not silently dropped')
 const saved=await disk()
 assert.deepEqual(saved.graph,loaded.graph);assert.deepEqual(saved.layout??{groups:[],notes:[]},original.layout??{groups:[],notes:[]})
 assert.deepEqual(saved.graph.edges,original.graph.edges);assert.deepEqual(saved.graph.nodes.find(n=>n.id==='src'),{...oldNode,x:oldNode.x+sent.operation.dx,y:oldNode.y+sent.operation.dy})
 assert.equal(await writes(),beforeGate+2)
 // No resize/theme/fit/reload or other user action before this observation.
 await settle();await page.waitForTimeout(150);await settle()
 const afterDrag=await geometry(),afterDragProbe=await stateProbe(),consistent=matches(afterDrag,saved.graph)
 assert.equal(consistent,variant==='candidate','baseline should reproduce deliberately scheduled lost reconstruction; candidate must stay exact.')
 if(variant==='candidate'){
  assert(matches(heldPreview,{...saved.graph,nodes:gatedUndo.persisted.graph.nodes}),'held motion must have true current graph edges and ports')
  const direct=afterDragProbe.records.filter(r=>r.kind==='measure'&&r.source==='direct')
  assert.equal(direct.length,1,'exactly one structural direct measure; ordinary drag must not trigger another')
  const dragStart=heldProbe.records.find(r=>r.kind==='release')?.at
  assert(!afterDragProbe.records.some(r=>r.kind==='measure'&&r.at>=dragStart&&r.active),'no full geometry measurement during normal drag')
 }
 // Ordinary history recovery subsequent to the experiment, not counted as
 // a fix. Both variants must continue actual CAS undo/redo normally.
 const u=await undo();assert.deepEqual(u.persisted.graph,original.graph);await readyGeometry(original.graph)
 const d=await redo();assert.deepEqual(d.persisted.graph,saved.graph);await readyGeometry(saved.graph)
 assert.equal(await writes(),beforeGate+4);assert.deepEqual(errors,[])
 console.log(JSON.stringify({variant,forcedSchedule:true,hazardReproduced:!consistent,afterUndo,afterUndoProbe,heldPreview,heldProbe,afterDrag,afterDragProbe,graphWrites:await writes(),mutations:mutations().map(r=>r.action),errors},null,2))
}finally{
 try{await page?.evaluate(k=>window[k]?.release(),marker).catch(()=>{})}catch{}
 await browser?.close()
 if(server&&server.exitCode===null&&server.signalCode===null){const done=once(server,'exit');server.kill();await done.catch(()=>{})}
 await rm(temp,{recursive:true,force:true})
}
