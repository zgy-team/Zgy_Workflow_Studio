// Test-only same-bundle ordinary library-drag investigation. No production
// source edits, no DCC execution, no install/update/publish. The transformed
// output is deliberately outside desktop/web/dist. Do not ship this bundle.
// Build once: STUDIO_RESEARCH_BUILD=1 STUDIO_RESEARCH_DIST=/tmp/studio-library-ab-1 node tests/research-library-render-ab.mjs
// Run each in alternating order, same dist:
// STUDIO_RESEARCH_DIST=/tmp/studio-library-ab-1 STUDIO_RESEARCH_CASE=candidate STUDIO_BROWSER_EXECUTABLE=/tmp/chromium node tests/research-library-render-ab.mjs
// Final production source: isolated-ghost uses the actual LibraryDragPreview and
// presentation helper; candidate reconstructs the old parent-render ghost test-only.
// Other diagnostic cases: legacy-locate, legacy-ghost, stable-highlight.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdir, mkdtemp, readFile, rm, writeFile, realpath } from 'node:fs/promises'
import { cpus, platform, tmpdir } from 'node:os'
import { dirname, join, resolve, basename } from 'node:path'
import { fileURLToPath } from 'node:url'

const root=fileURLToPath(new URL('../../../',import.meta.url))
const web=fileURLToPath(new URL('../',import.meta.url))
const mode=process.env.STUDIO_RESEARCH_CASE||'candidate'
const modes=['candidate','legacy-locate','legacy-ghost','stable-highlight','isolated-ghost']
assert.ok(modes.includes(mode),'invalid research mode')
const dist=resolve(process.env.STUDIO_RESEARCH_DIST||'/tmp/studio-library-ab-1')
assert.equal(dirname(dist),'/tmp','research build must be in /tmp directly')
assert.ok(/^studio-library-ab-[a-zA-Z0-9_-]+$/.test(basename(dist)),'unsafe research dist name')
assert.notEqual(dist,resolve(web,'dist'))
const marker='studio-library-research-only.json'
const probe='__STUDIO_LIBRARY_RENDER_AB_ONLY__'
function exact(source,before,after){
 const i=source.indexOf(before);assert.ok(i>=0,'research transform missing '+before)
 assert.equal(source.indexOf(before,i+before.length),-1,'research transform ambiguous '+before)
 return source.slice(0,i)+after+source.slice(i+before.length)
}
function transformApp(code){
 code=exact(code,"shallowRef, watch} from 'vue'","shallowRef, watch, onBeforeUpdate} from 'vue'")
 // Use the exact production component template for both branches rather than
 // recreating production isolation with an experimental JS-render component.
 const inlineGhost=componentTemplate.match(/<div v-if="libraryPreview" data-testid="library-drag-preview"[\s\S]*?<\/div>/)?.[0]
 assert.ok(inlineGhost&&inlineGhost.includes("释放插入"),'missing exact production ghost')
 const legacyGhost='      <div v-else-if="researchCase===\'legacy-ghost\'&&libraryPreview" data-testid="library-drag-preview" class="library-drag-preview" :class="{\'invalid\':!libraryPreview.valid}" :style="libraryPreview.style" aria-hidden="true">\n        <strong>{{libraryPreview.label}}</strong><small>{{libraryPreview.valid?\'释放添加\':\'此处无法放置\'}}</small>\n      </div>'
 code=exact(code,'      <LibraryDragPreview :state="libraryPreviewState"/>',
  '      <LibraryDragPreview v-if="researchCase===\'isolated-ghost\'" :state="libraryPreviewState"/>\n'+legacyGhost+'\n      '+inlineGhost.replace('v-if="libraryPreview"','v-else-if="libraryPreview"'))
 code=exact(code,"const {previewState:libraryPreviewState,highlightKey:libraryEdgeKey,active:libraryDragActive,setActive:setLibraryDragActive,publish:publishLibraryPreview}=createLibraryDragPresentation()",`const {previewState:libraryPreviewState,highlightKey:libraryEdgeKey,active:libraryDragActive,setActive:setLibraryDragActive,publish:productionPublishLibraryPreview}=createLibraryDragPresentation()
// All modes share the same probe hooks. Counter output is not physical paint.
const researchCase=window.${probe}?.mode||'candidate'
const libraryPreview=ref(null)
function researchSlotTick(){window.${probe}?.updated('providerSlot')}
onBeforeUpdate(()=>window.${probe}?.updated('app'))
const publishLibraryPreview=value=>{
 window.${probe}?.updated('publish',value)
 if(researchCase==='isolated-ghost'||researchCase==='stable-highlight')productionPublishLibraryPreview(value)
 if(researchCase!=='isolated-ghost')libraryPreview.value=value
}`)
 code=exact(code,':library-edge-key="libraryEdgeKey"',
  `:library-edge-key="(researchSlotTick(),researchCase==='stable-highlight'||researchCase==='isolated-ghost'?libraryEdgeKey:(libraryPreview?.highlight||''))"`)
 // Restore the .90 ordinary locate calculation only during preview. Keep
 // current authoritative pointerup checks/CAS untouched; fixture cancels.
 const old='function libraryPlainLocate(point,identity,phase){'
 code=exact(code,old,`${old}
 if(researchCase==='legacy-locate'&&phase==='move'){
  const el=viewport.value,bounds=el?.getBoundingClientRect()
  const placement=dropNodePlacement({point,viewport:bounds,pan:pan.value,zoom:zoom.value,width,height:identity.height,obstacles:identity.obstacles})
  if(!placement)return null
  const hit=document.elementFromPoint(point.x,point.y)
  if(!hit||!el.contains(hit))return null
  if(hit.closest('article[data-node-id],.canvas-note,[data-port-id],[data-insert-edge],.wire-panel,button,input,textarea,select,a,[role=dialog]'))placement.valid=false
  // Preserve .91 ghost shape so only ordinary locate differs.
  const mode=hit===el?'blank':'blocked'
  return {...placement,mode,valid:placement.valid&&mode==='blank',phase:mode==='blank'?'idle':'invalid'}
 }`)
 return code
}
function transformGhost(code){
 code=exact(code,"import {computed} from 'vue'","import {computed,onBeforeUpdate} from 'vue'")
 return exact(code,"const libraryPreview=computed",`onBeforeUpdate(()=>window.${probe}?.updated('ghost'))\nconst libraryPreview=computed`)
}
const componentTemplate=await readFile(join(web,'src','LibraryDragPreview.vue'),'utf8')
function transformGraph(code){
 code=exact(code,"import {computed} from 'vue'","import {computed,onBeforeUpdate} from 'vue'")
 return exact(code,'const selected=computed',`onBeforeUpdate(()=>window.${probe}?.updated('graphItems'))\nconst selected=computed`)
}
function transformEdge(code){
 // Hook import independently of any unrelated edge source changes.
 return exact(code,'<script setup>',`<script setup>\nimport {onBeforeUpdate as __researchEdgeUpdate} from 'vue'\n__researchEdgeUpdate(()=>window.${probe}?.updated('edgeItems'))`)
}
function transformMain(code){
 return exact(code,"createApp(App).mount('#app')",`const researchApp=createApp(App)
researchApp.mixin({beforeUpdate(){window.${probe}?.vueUpdated(this.$options?.name||this.$options?.__name||'(anonymous)')}})
researchApp.mount('#app')`)
}
function testPlugin(){
 const counts=new Map()
 return {
  name:'studio-library-render-ab-only',enforce:'pre',
  transform(code,id){
   if(id.includes('?'))return
   const supported=[['App.vue',transformApp],['CanvasGraphItems.vue',transformGraph],['CanvasEdgeItem.vue',transformEdge],['LibraryDragPreview.vue',transformGhost],['main.js',transformMain]]
   for(const [name,fn] of supported)if(id.endsWith('/src/'+name)||id.endsWith('\\src\\'+name)){
     counts.set(name,(counts.get(name)||0)+1)
     return {code:fn(code),map:null}
   }
  },
  closeBundle(){for(const name of ['App.vue','CanvasGraphItems.vue','CanvasEdgeItem.vue','LibraryDragPreview.vue','main.js'])assert.equal(counts.get(name),1,name+' not transformed once')}
 }
}
if(process.env.STUDIO_RESEARCH_CHECK==='1'){
 const {parse,compileScript,compileTemplate}=await import('@vue/compiler-sfc')
 for(const [name,fn] of [['App.vue',transformApp],['CanvasGraphItems.vue',transformGraph],['CanvasEdgeItem.vue',transformEdge],['LibraryDragPreview.vue',transformGhost]]){
   const {descriptor,errors}=parse(fn(await readFile(join(web,'src',name),'utf8')),{filename:name});assert.deepEqual(errors,[])
   const script=compileScript(descriptor,{id:'research-check'}),tpl=compileTemplate({id:'research-check',filename:name,source:descriptor.template.content,compilerOptions:{bindingMetadata:script.bindings}});assert.deepEqual(tpl.errors,[])
 }
 transformMain(await readFile(join(web,'src','main.js'),'utf8'))
 console.log('research static transforms parsed and compiled (no vite or browser)')
}else if(process.env.STUDIO_RESEARCH_BUILD==='1'){
 const {build}=await import('vite')
 const cfg=(await import('../vite.config.js')).default
 // If present, require the unique marker before emptying the research output.
 try{await realpath(dist);assert.equal(JSON.parse(await readFile(join(dist,marker),'utf8')).probe,probe,'refusing to replace an unrelated directory')}
 catch(e){if(e.code!=='ENOENT')throw e;try{await realpath(dist);throw Error('refusing to replace unmarked research directory')}catch(b){if(b.code!=='ENOENT')throw b}}
 await build({...cfg,configFile:false,root:web,plugins:[testPlugin(),...cfg.plugins],
   build:{...cfg.build,outDir:dist,emptyOutDir:true}})
 await writeFile(join(dist,marker),JSON.stringify({probe,modes,forResearchOnly:true})+'\n')
 console.log('research bundle only:',dist)
} else await run()

async function run(){
 assert.equal(JSON.parse(await readFile(join(dist,marker),'utf8')).probe,probe,'wrong research bundle')
 const {chromium}=await import('@playwright/test')
 const temp=await mkdtemp(join(tmpdir(),'studio-library-render-ab-run-'))
 const drafts=join(temp,'drafts'),draft=join(drafts,'maya-fbx','workspace.json')
 const example=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const graph={schema:2,name:'百节点 FBX 编辑基准',nodes:[],edges:[],composites:[]}
 const counts={source:11,output:29,frames:29,result:31},visible={source0:[0,0],output0:[400,0]}
 for(const model of example.nodes)for(let i=0;i<counts[model.id];i++){
  const id=model.id+i,idx=graph.nodes.length
  const [x,y]=visible[id]||[idx%10*350,310+Math.floor(idx/10)*220]
  graph.nodes.push({...model,id,x,y})
 }
 function bind(source,port,target){graph.edges.push({source,output:port,target,input:port})}
 for(let i=0;i<29;i++){if(i)bind('source'+i%11,'scene','output'+i);bind('source'+i%11,'scene','frames'+i)}
 for(let i=0;i<31;i++){bind('source'+i%11,'scene','result'+i);bind('output'+i%29,'destination','result'+i);bind('frames'+i%29,'timeline','result'+i)}
 assert.equal(graph.nodes.length,100);assert.equal(graph.edges.length,150)
 await mkdir(join(drafts,'maya-fbx'),{recursive:true})
 await writeFile(draft,JSON.stringify({schema:1,graph,executables:{},pending:null}))
 const audit=join(temp,'draft-replacements.log');await writeFile(audit,'')
 const before=await readFile(draft,'utf8'),requests=[],errors=[]
 let server,browser,page,cdp
 try{
  server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
target=os.path.abspath(os.path.join(sys.argv[2],"maya-fbx","workspace.json"))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)) and os.path.abspath(os.fsdecode(args[1]))==target:
        with open(sys.argv[4],"ab") as log: log.write(b"1")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,join(temp,'modules'),audit],{cwd:root,stdio:['ignore','pipe','inherit']})
  const url=await new Promise((yes,no)=>{
   const timer=setTimeout(()=>no(Error('启动服务超时')),20000)
   server.stdout.on('data',c=>{const m=String(c).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}})
   server.once('error',no);server.once('exit',code=>{clearTimeout(timer);no(Error('服务退出 '+code))})
  })
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:{})})
  page=await browser.newPage({viewport:{width:1600,height:1000},deviceScaleFactor:1})
  page.setDefaultTimeout(20000)
  cdp=await page.context().newCDPSession(page);await cdp.send('Performance.enable')
  await page.addInitScript(({probe,mode})=>{
   let sample=null
   const counters={app:0,providerSlot:0,graphItems:0,edgeItems:0,ghost:0,publish:0}
   const getRect=Element.prototype.getBoundingClientRect
   const height=Object.getOwnPropertyDescriptor(HTMLElement.prototype,'offsetHeight')
   const hit=Document.prototype.elementFromPoint,stack=Document.prototype.elementsFromPoint
   const query=Element.prototype.querySelectorAll
   Element.prototype.getBoundingClientRect=function(...args){if(sample)sample.rects++;return getRect.apply(this,args)}
   Object.defineProperty(HTMLElement.prototype,'offsetHeight',{...height,get(){if(sample)sample.heights++;return height.get.call(this)}})
   Document.prototype.elementFromPoint=function(...args){if(sample)sample.hits++;return hit.apply(this,args)}
   Document.prototype.elementsFromPoint=function(...args){if(sample)sample.stacks++;return stack.apply(this,args)}
   Element.prototype.querySelectorAll=function(...args){if(sample&&String(args[0]).includes('[data-insert-edge]'))sample.indexQueries++;return query.apply(this,args)}
   const observerRecords=(records,s)=>{
    for(const r of records){
     if(r.attributeName==='d')s.paths++
    }
   }
   function frame(t){const s=sample;if(!s)return
    if(s.prev!==null)s.times.push(t-s.prev)
    s.prev=t
    if(s.latestInput!==null){s.inputToSampledRAF.push(performance.now()-s.latestInput);s.latestInput=null}
    s.frameId=requestAnimationFrame(frame)
   }
   const percentile=(values,q)=>{const sorted=[...values].sort((a,b)=>a-b);return sorted.length?sorted[Math.max(0,Math.ceil(q*sorted.length)-1)]:null}
   window.addEventListener('pointermove',e=>{if(sample&&e.isTrusted){sample.moves++;sample.latestInput=performance.now()}},{capture:true})
   window[probe]={
    mode,updated(key,value){if(sample){counters[key]++
      if(key==='publish')sample.ghosts.push(value?[value.mode,value.phase,value.valid,value.label,value.style?.transform,value.style?.width,value.style?.height]:null)
     }},
    vueUpdated(name){if(sample)sample.vue[name]=(sample.vue[name]||0)+1},
    start(){
     assertNoSample()
     Object.keys(counters).forEach(k=>counters[k]=0)
     const s=sample={at:performance.now(),times:[],inputToSampledRAF:[],prev:null,latestInput:null,moves:0,rects:0,heights:0,paths:0,hits:0,stacks:0,indexQueries:0,ghosts:[],vue:{}}
     s.obs=new MutationObserver(records=>observerRecords(records,s))
     s.obs.observe(document.querySelector('.workspace svg.wires'),{subtree:true,attributes:true,attributeFilter:['d']})
     s.frameId=requestAnimationFrame(frame)
    },
    end(){const s=sample;const elapsedMs=performance.now()-s.at;sample=null;cancelAnimationFrame(s.frameId)
     observerRecords(s.obs.takeRecords(),s);s.obs.disconnect()
     return {elapsedMs,frames:s.times.length,p50Ms:percentile(s.times,.5),p95Ms:percentile(s.times,.95),maxMs:percentile(s.times,1),over16_7:s.times.filter(x=>x>16.7+1e-6).length,
      trustedPointerMoves:s.moves,inputToSampledRAFSamples:s.inputToSampledRAF.length,inputToSampledRAFP50Ms:percentile(s.inputToSampledRAF,.5),inputToSampledRAFP95Ms:percentile(s.inputToSampledRAF,.95),
      rectReads:s.rects,heightReads:s.heights,svgPathChanges:s.paths,elementHits:s.hits,hitStacks:s.stacks,wireIndexQueries:s.indexQueries,updates:{...counters},vueUpdates:s.vue,ghostPublishes:s.ghosts}
    }
   }
   function assertNoSample(){if(sample)throw Error('research sample already active')}
  },{probe,mode})
  page.on('pageerror',err=>errors.push(err.message))
  page.on('request',req=>{if(req.url().endsWith('/api/authoring'))requests.push(req.postDataJSON().action)})
  const load=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON().action==='load')
  await page.goto(url);const loaded=await load;assert.equal(loaded.status(),200);assert.equal((await loaded.json()).graph.nodes.length,100)
  await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===100&&document.querySelectorAll('.zgy-gedge').length===150)
  assert.equal(await page.evaluate(p=>window[p].mode,probe),mode)
  const settle=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
  await settle()
  const label=page.locator('.module-row[data-library-source="builtin"]').filter({has:page.getByRole('button',{name:'添加 输出位置',exact:true})}).locator('strong')
  await label.scrollIntoViewIfNeeded()
  const b=await label.boundingBox();assert.ok(b)
  const p={x:b.x+b.width/2,y:b.y+b.height/2};assert.equal(await label.evaluate((el,p)=>el.contains(document.elementFromPoint(p.x,p.y)),p),true)
  const vp=await page.locator('.viewport').boundingBox();assert.ok(vp)
  const trajectory=process.env.STUDIO_RESEARCH_TRAJECTORY||'blank'
  assert.ok(['blank','original'].includes(trajectory))
  const path=await page.evaluate(({trajectory})=>{
   const v=document.querySelector('.viewport'),r=v.getBoundingClientRect()
   const origin={x:r.x+r.width*.54,y:r.y+r.height*.54}
   const clear=(x,y,dx,dy)=>{for(let i=0;i<=64;i++)if(document.elementFromPoint(x+dx*i/64,y+dy*i/64)!==v)return false;return true}
   if(trajectory==='original')return {x:origin.x,y:origin.y,dx:95,dy:76,pureBlank:clear(origin.x,origin.y,95,76)}
   // Find a physically blank deterministic stroke, independently of module code.
   // Largest first; use same fixed64 input count in every A/B case.
   for(const [dx,dy] of [[95,76],[64,48],[32,24],[16,12]]){
    const candidates=[origin]
    for(let y=r.top+12;y<r.bottom-dy-12;y+=20)for(let x=r.left+12;x<r.right-dx-12;x+=20)candidates.push({x,y})
    candidates.sort((a,b)=>(a.x-origin.x)**2+(a.y-origin.y)**2-(b.x-origin.x)**2-(b.y-origin.y)**2)
    for(const pt of candidates)if(pt.x+dx<r.right-2&&pt.y+dy<r.bottom-2&&clear(pt.x,pt.y,dx,dy))return {...pt,dx,dy,pureBlank:true}
   }
   throw Error('No physically blank trajectory on real fixture')
  },{trajectory})
  const q={x:path.x,y:path.y}
  if(trajectory==='blank')assert.equal(path.pureBlank,true)
  const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform)
  const oldCamera=await camera(),beforeGraph=await readFile(draft,'utf8')
  // Actual trusted pointer: identical library origin and 16-move initiation.
  await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(q.x,q.y,{steps:16})
  const preview=page.locator('[data-testid="library-drag-preview"]')
  await preview.waitFor({state:'visible'});assert.equal(await preview.evaluate(el=>getComputedStyle(el).pointerEvents),'none')
  // Capture layout and visual identity before measuring. Optional screenshot
  // after measurement is excluded from the performance interval.
  const view=()=>preview.evaluate(el=>({class:el.className,text:el.textContent,style:el.getAttribute('style'),rect:{x:el.getBoundingClientRect().x,y:el.getBoundingClientRect().y,width:el.getBoundingClientRect().width,height:el.getBoundingClientRect().height}}))
  const ghostBefore=await view()
  await settle()
  const metrics=async()=>Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map(m=>[m.name,m.value]))
  const beforeRequests=requests.length
  await page.evaluate(p=>window[p].start(),probe)
  const start=await metrics(),wall=performance.now()
  await page.mouse.move(q.x+path.dx,q.y+path.dy,{steps:64})
  const ms=performance.now()-wall
  const sample=await page.evaluate(p=>window[p].end(),probe),end=await metrics()
  const task={}
  for(const k of ['TaskDuration','ScriptDuration','LayoutDuration','RecalcStyleDuration','LayoutCount','RecalcStyleCount']){
   if(Number.isFinite(start[k])&&Number.isFinite(end[k]))task[k]=(end[k]-start[k])*(k.endsWith('Duration')?1000:1)
  }
  const ghostAfter=await view()
  assert.ok(sample.frames>=20&&sample.trustedPointerMoves===64,'physical sample insufficient')
  assert.equal(sample.heightReads,0);assert.equal(sample.svgPathChanges,0);assert.equal(sample.hitStacks,0);assert.equal(sample.wireIndexQueries,0)
  assert.deepEqual(requests.slice(beforeRequests),[],'ordinary drag must produce no requests')
  assert.equal(await readFile(audit,'utf8'),'')
  assert.equal(await readFile(draft,'utf8'),beforeGraph)
  if(process.env.STUDIO_RESEARCH_SCREENSHOT){const shot=resolve(process.env.STUDIO_RESEARCH_SCREENSHOT);assert.ok(shot.startsWith('/tmp/studio-library-ab-')&&shot.endsWith('.png'));await page.screenshot({path:shot})}
  await page.keyboard.press('Escape');await page.mouse.up();await preview.waitFor({state:'detached'});await settle()
  assert.equal(await camera(),oldCamera);assert.equal(await readFile(draft,'utf8'),before)
  assert.equal(await readFile(audit,'utf8'),'');assert.deepEqual(errors,[])
  assert.ok(!requests.some(x=>['edit','layout','undo','redo','gesture-commit','insert-choices','insert-preview'].includes(x)))
  console.log(JSON.stringify({purpose:'same research bundle physical ordinary-card diagnostic; sampled RAF is not physical paint; task totals depend on duration',mode,browser:browser.version(),os:platform(),cpu:cpus()[0]?.model,logicalCpus:cpus().length,viewport:vp,camera:oldCamera,nodes:100,edges:150,origin:p,start:q,delta:{x:path.dx,y:path.dy},trajectory,pureBlank:path.pureBlank,ghostBefore,ghostAfter,wallElapsedMs:ms,metrics:sample,cdp:task,taskPerInputMs:task.TaskDuration/64,taskPerFrameMs:task.TaskDuration/sample.frames,taskPerRendererElapsed:task.TaskDuration/sample.elapsedMs,requestsDuringStroke:requests.slice(beforeRequests),atomicDraftWrites:0},null,2))
 }finally{
  if(browser)await browser.close()
  if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}
  await rm(temp,{force:true,recursive:true})
 }
}
