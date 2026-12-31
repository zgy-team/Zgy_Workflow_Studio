// True Shift marquee rendering A/B, production child vs restored old parent
// render dependencies. Isolated synthetic fixture; no DCC or user data.
// Build: STUDIO_RESEARCH_BUILD=1 STUDIO_RESEARCH_DIST=/tmp/studio-marquee-ab-1 node tests/research-marquee-render-ab.mjs
// Run same bundle, alternate 3+3:
// STUDIO_RESEARCH_DIST=/tmp/studio-marquee-ab-1 STUDIO_RESEARCH_CASE=legacy-parent STUDIO_BROWSER_EXECUTABLE=/tmp/chromium node tests/research-marquee-render-ab.mjs
// STUDIO_RESEARCH_CASE=isolated uses actual production SelectionMarquee.
import assert from 'node:assert/strict'
import { spawn, execFileSync } from 'node:child_process'
import { once } from 'node:events'
import { mkdir, mkdtemp, readFile, rm, writeFile, realpath } from 'node:fs/promises'
import { cpus, platform, tmpdir } from 'node:os'
import { dirname, join, resolve, basename } from 'node:path'
import { fileURLToPath } from 'node:url'

const root=fileURLToPath(new URL('../../../',import.meta.url))
const web=fileURLToPath(new URL('../',import.meta.url))
const mode=process.env.STUDIO_RESEARCH_CASE||'isolated'
const modes=['legacy-parent','isolated']
assert.ok(modes.includes(mode),'invalid research mode')
const dist=resolve(process.env.STUDIO_RESEARCH_DIST||'/tmp/studio-marquee-ab-1')
assert.equal(dirname(dist),'/tmp','research build must be in /tmp directly')
assert.ok(/^studio-marquee-ab-[a-zA-Z0-9_-]+$/.test(basename(dist)),'unsafe research dist name')
assert.notEqual(dist,resolve(web,'dist'))
const marker='studio-marquee-research-only.json'
const probe='__STUDIO_MARQUEE_RENDER_AB_ONLY__'
function exact(source,before,after){
 const i=source.indexOf(before);assert.ok(i>=0,'research transform missing '+before)
 assert.equal(source.indexOf(before,i+before.length),-1,'research transform ambiguous '+before)
 return source.slice(0,i)+after+source.slice(i+before.length)
}
function transformApp(code){
 code=exact(code,"shallowRef, watch} from 'vue'","shallowRef, watch, onBeforeUpdate} from 'vue'")
 const inline=componentTemplate.match(/<i v-if="marquee" class="selection-marquee"[^\n]*?\/>/)?.[0]
 assert.ok(inline&&inline.includes('marquee.left'),'missing exact production marquee')
 code=exact(code,'      <SelectionMarquee :state="marqueeState"/>',
  '      <SelectionMarquee v-if="researchCase===\'isolated\'" :state="marqueeState"/>\n      '+inline.replace('v-if="marquee"','v-else-if="legacyMarquee"').replaceAll('marquee.','legacyMarquee.'))
 code=exact(code,'const {ids:composeIds,marqueeState}=selection',`const {ids:composeIds,marqueeState}=selection
const researchCase=window.${probe}?.mode||'isolated'
const legacyMarquee=computed(()=>marqueeState.rectangle.value)
function researchSlotTick(){window.${probe}?.updated('providerSlot')}
onBeforeUpdate(()=>window.${probe}?.updated('app'))`)
 return exact(code,':library-edge-key="libraryEdgeKey"',':library-edge-key="(researchSlotTick(),libraryEdgeKey)"')
}
function transformSelection(code){
 // Restore the exact previous active dependency only in the legacy branch.
 code=exact(code,'active:()=>nodeDown.value||boxActive.value',`active:()=>nodeDown.value||(window.${probe}?.mode==='legacy-parent'?Boolean(marqueeState.rectangle.value):boxActive.value)`)
 // Record geometry per physical update with no render-time read or DOM work.
 return exact(code,'    boxActive.value=true',`    window.${probe}?.published(marqueeState.rectangle.value)
    boxActive.value=true`)
}
function transformMarquee(code){
 code=exact(code,"import {computed} from 'vue'","import {computed,onBeforeUpdate} from 'vue'")
 return exact(code,"const marquee=computed",`onBeforeUpdate(()=>window.${probe}?.updated('marquee'))\nconst marquee=computed`)
}
function transformAnnotations(code){
 return exact(code,'<script setup>',`<script setup>\nimport {onBeforeUpdate as __researchAnnotationsUpdate} from 'vue'\n__researchAnnotationsUpdate(()=>window.${probe}?.updated('annotations'))`)
}
const componentTemplate=await readFile(join(web,'src','SelectionMarquee.vue'),'utf8')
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
  name:'studio-marquee-render-ab-only',enforce:'pre',
  transform(code,id){
   if(id.includes('?'))return
   const supported=[['App.vue',transformApp],['CanvasGraphItems.vue',transformGraph],['CanvasEdgeItem.vue',transformEdge],['SelectionMarquee.vue',transformMarquee],['CanvasAnnotations.vue',transformAnnotations],['useCanvasSelection.js',transformSelection],['main.js',transformMain]]
   for(const [name,fn] of supported)if(id.endsWith('/src/'+name)||id.endsWith('\\src\\'+name)){
     counts.set(name,(counts.get(name)||0)+1)
     return {code:fn(code),map:null}
   }
  },
  closeBundle(){for(const name of ['App.vue','CanvasGraphItems.vue','CanvasEdgeItem.vue','SelectionMarquee.vue','CanvasAnnotations.vue','useCanvasSelection.js','main.js'])assert.equal(counts.get(name),1,name+' not transformed once')}
 }
}
if(process.env.STUDIO_RESEARCH_CHECK==='1'){
 const {parse,compileScript,compileTemplate}=await import('@vue/compiler-sfc')
 for(const [name,fn] of [['App.vue',transformApp],['CanvasGraphItems.vue',transformGraph],['CanvasEdgeItem.vue',transformEdge],['SelectionMarquee.vue',transformMarquee],['CanvasAnnotations.vue',transformAnnotations]]){
   const {descriptor,errors}=parse(fn(await readFile(join(web,'src',name),'utf8')),{filename:name});assert.deepEqual(errors,[])
   const script=compileScript(descriptor,{id:'research-check'}),tpl=compileTemplate({id:'research-check',filename:name,source:descriptor.template.content,compilerOptions:{bindingMetadata:script.bindings}});assert.deepEqual(tpl.errors,[])
 }
 transformMain(await readFile(join(web,'src','main.js'),'utf8'))
 transformSelection(await readFile(join(web,'src','useCanvasSelection.js'),'utf8'))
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
 const temp=await mkdtemp(join(tmpdir(),'studio-marquee-ab-run-'))
 const drafts=join(temp,'drafts'),draft=join(drafts,'maya-fbx','workspace.json')
 const modules=join(temp,'modules')
 execFileSync(process.env.STUDIO_PYTHON||'python',['-B','tests/web_library_wire_fixture.py',drafts,modules],{cwd:root})
 const doc=JSON.parse(await readFile(draft,'utf8'))
 assert.equal(doc.graph.nodes.length,100);assert.equal(doc.graph.edges.length,150)
 // Real graph furniture present during all measurements, not empty props.
 doc.layout={groups:[{id:'benchmark_group',title:'基准分组',nodeIds:['source2','output2']}],
   notes:[{id:'benchmark_note',text:'真实标注基准',x:630,y:820}]}
 await writeFile(draft,JSON.stringify(doc))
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
  page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:1})
  page.setDefaultTimeout(20000)
  cdp=await page.context().newCDPSession(page);await cdp.send('Performance.enable')
  await page.addInitScript(({probe,mode})=>{
   let sample=null
   const counters={app:0,providerSlot:0,graphItems:0,edgeItems:0,marquee:0,annotations:0,publish:0}
   const getRect=Element.prototype.getBoundingClientRect
   const height=Object.getOwnPropertyDescriptor(HTMLElement.prototype,'offsetHeight')
   const hit=Document.prototype.elementFromPoint,stack=Document.prototype.elementsFromPoint
   const query=Element.prototype.querySelectorAll
   Element.prototype.getBoundingClientRect=function(...args){if(sample){sample.rects++;if(this.matches?.('article[data-node-id]'))sample.nodeRects++};return getRect.apply(this,args)}
   Object.defineProperty(HTMLElement.prototype,'offsetHeight',{...height,get(){if(sample)sample.heights++;return height.get.call(this)}})
   Document.prototype.elementFromPoint=function(...args){if(sample)sample.hits++;return hit.apply(this,args)}
   Document.prototype.elementsFromPoint=function(...args){if(sample)sample.stacks++;return stack.apply(this,args)}
   Element.prototype.querySelectorAll=function(...args){if(sample&&/article\[data-node-id\]|zgy-gedge__hit|data-insert-edge/.test(String(args[0])))sample.indexQueries++;return query.apply(this,args)}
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
    mode,updated(key){if(sample)counters[key]++},
    published(value){if(sample){counters.publish++;sample.rectangles.push([value.left,value.top,value.width,value.height])}},
    vueUpdated(name){if(sample)sample.vue[name]=(sample.vue[name]||0)+1},
    start(){
     assertNoSample()
     Object.keys(counters).forEach(k=>counters[k]=0)
     const s=sample={at:performance.now(),times:[],inputToSampledRAF:[],prev:null,latestInput:null,moves:0,rects:0,nodeRects:0,heights:0,paths:0,hits:0,stacks:0,indexQueries:0,rectangles:[],vue:{}}
     s.obs=new MutationObserver(records=>observerRecords(records,s))
     s.obs.observe(document.querySelector('.workspace svg.wires'),{subtree:true,attributes:true,attributeFilter:['d']})
     s.frameId=requestAnimationFrame(frame)
    },
    end(){const s=sample;const elapsedMs=performance.now()-s.at;sample=null;cancelAnimationFrame(s.frameId)
     observerRecords(s.obs.takeRecords(),s);s.obs.disconnect()
     return {elapsedMs,frames:s.times.length,p50Ms:percentile(s.times,.5),p95Ms:percentile(s.times,.95),maxMs:percentile(s.times,1),over16_7:s.times.filter(x=>x>16.7+1e-6).length,
      trustedPointerMoves:s.moves,inputToSampledRAFSamples:s.inputToSampledRAF.length,inputToSampledRAFP50Ms:percentile(s.inputToSampledRAF,.5),inputToSampledRAFP95Ms:percentile(s.inputToSampledRAF,.95),
      rectReads:s.rects,nodeRectReads:s.nodeRects,heightReads:s.heights,svgPathChanges:s.paths,elementHits:s.hits,hitStacks:s.stacks,wireIndexQueries:s.indexQueries,updates:{...counters},vueUpdates:s.vue,rectanglePublishes:s.rectangles}
    }
   }
   function assertNoSample(){if(sample)throw Error('research sample already active')}
  },{probe,mode})
  page.on('pageerror',err=>errors.push(err.message))
  page.on('request',req=>{if(req.url().endsWith('/api/authoring'))requests.push(req.postDataJSON().action)})
  const load=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON().action==='load')
  await page.goto(url);const loaded=await load;assert.equal(loaded.status(),200);if((await loaded.json()).graph.nodes.length!==100){await page.getByRole('button',{name:/场景导出 FBX/}).click()}
  await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===100&&document.querySelectorAll('.zgy-gedge').length===150)
  assert.equal(await page.evaluate(p=>window[p].mode,probe),mode)
  const settle=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
  await settle()
  assert.equal(await page.locator('[data-testid="group-label"]').count(),1)
  assert.equal(await page.locator('.canvas-note').count(),1)
  const vp=await page.locator('.viewport').boundingBox();assert.ok(vp)
  // Deterministic physical Shift start on true blank viewport. Pick a large
  // mixed rectangle and retain a visible base node outside its boundaries.
  const geometry=await page.evaluate(()=>{
   const v=document.querySelector('.viewport'),r=v.getBoundingClientRect(),rows=[...v.querySelectorAll('article[data-node-id]')].map(n=>({id:n.dataset.nodeId,r:n.getBoundingClientRect(),header:n.querySelector('header')?.getBoundingClientRect()}))
   const inside=(x,y)=>x>=r.left+8&&x<=r.right-8&&y>=r.top+8&&y<=r.bottom-8
   function intersects(a,b,o){return o.right>=Math.min(a.x,b.x)&&o.left<=Math.max(a.x,b.x)&&o.bottom>=Math.min(a.y,b.y)&&o.top<=Math.max(a.y,b.y)}
   const starts=[]
   for(let y=Math.ceil(r.top)+20;y<r.bottom-20;y+=40)for(let x=Math.ceil(r.left)+20;x<r.right-20;x+=40)if(document.elementFromPoint(x,y)===v)starts.push({x,y})
   let best=null
   for(const a of starts)for(const [dx,dy] of [[500,400],[440,320],[330,280],[240,220],[-500,400],[-440,-320],[440,-320]]){
     const b={x:a.x+dx,y:a.y+dy}
     if(!inside(b.x,b.y))continue
     const hits=rows.filter(x=>intersects(a,b,x.r)).map(x=>x.id)
     if(hits.length<2||hits.length>80)continue
     const base=rows.find(x=>!hits.includes(x.id)&&x.header&&inside(x.header.x+x.header.width*.38,x.header.y+x.header.height/2)&&document.elementFromPoint(x.header.x+x.header.width*.38,x.header.y+x.header.height/2)?.closest('article[data-node-id]')?.dataset.nodeId===x.id&&!document.elementFromPoint(x.header.x+x.header.width*.38,x.header.y+x.header.height/2)?.closest('button,input,label'))
     if(!base)continue
     const score=Math.abs(dx*dy)+Math.min(hits.length,10)*1000
     if(!best||score>best.score)best={a,b,dx,dy,base:base.id,basePoint:{x:base.header.x+base.header.width*.38,y:base.header.y+base.header.height*.5},hits,score}
   }
   if(!best)throw Error('No physically selectable Shift rectangle with retained outside base')
   return best
  })
  const selected=()=>page.locator('article[data-node-id][aria-selected="true"]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
  const sorted=a=>[...new Set(a)].sort()
  await page.mouse.click(geometry.basePoint.x,geometry.basePoint.y);await settle();assert.deepEqual(await selected(),[geometry.base])
  const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform)
  const oldCamera=await camera(),beforeGraph=await readFile(draft,'utf8')
  const q=geometry.a,endpoint=geometry.b,warm={x:q.x+Math.round(geometry.dx/16),y:q.y+Math.round(geometry.dy/16)}
  const marquee=page.locator('.selection-marquee')
  await page.keyboard.down('Shift');await page.mouse.move(q.x,q.y);await page.mouse.down();await page.mouse.move(warm.x,warm.y,{steps:4})
  await marquee.waitFor({state:'visible'});assert.equal(await marquee.evaluate(el=>getComputedStyle(el).pointerEvents),'none')
  const view=()=>marquee.evaluate(e=>{const r=e.getBoundingClientRect();return {style:e.getAttribute('style'),rect:{x:r.x,y:r.y,width:r.width,height:r.height}}})
  const ghostBefore=await view()
  await settle()
  const metrics=async()=>Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map(m=>[m.name,m.value]))
  const beforeRequests=requests.length
  await page.evaluate(p=>window[p].start(),probe)
  const start=await metrics(),wall=performance.now()
  await page.mouse.move(endpoint.x,endpoint.y,{steps:64})
  const ms=performance.now()-wall
  const sample=await page.evaluate(p=>window[p].end(),probe),end=await metrics()
  const task={}
  for(const k of ['TaskDuration','ScriptDuration','LayoutDuration','RecalcStyleDuration','LayoutCount','RecalcStyleCount']){
   if(Number.isFinite(start[k])&&Number.isFinite(end[k]))task[k]=(end[k]-start[k])*(k.endsWith('Duration')?1000:1)
  }
  const ghostAfter=await view()
  assert.equal(ghostAfter.rect.width,Math.abs(endpoint.x-q.x));assert.equal(ghostAfter.rect.height,Math.abs(endpoint.y-q.y))
  assert.ok(sample.frames>=20&&sample.trustedPointerMoves===64,'physical sample insufficient')
  assert.equal(sample.heightReads,0);assert.equal(sample.nodeRectReads,0);assert.equal(sample.svgPathChanges,0);assert.equal(sample.wireIndexQueries,0)
  assert.ok(sample.rectanglePublishes.length>=20&&sample.rectanglePublishes.length<=64)
  assert.deepEqual(sample.rectanglePublishes.at(-1),[Math.min(q.x,endpoint.x)-vp.x,Math.min(q.y,endpoint.y)-vp.y,Math.abs(endpoint.x-q.x),Math.abs(endpoint.y-q.y)])
  assert.deepEqual(await selected(),[geometry.base],'select only on actual release')
  assert.deepEqual(requests.slice(beforeRequests),[],'marquee has no server request')
  assert.equal(await readFile(audit,'utf8'),'');assert.equal(await readFile(draft,'utf8'),beforeGraph)
  if(process.env.STUDIO_RESEARCH_SCREENSHOT){const shot=resolve(process.env.STUDIO_RESEARCH_SCREENSHOT);assert.ok(shot.startsWith('/tmp/studio-marquee-ab-')&&shot.endsWith('.png'));await page.screenshot({path:shot})}
  // Physical release selects exactly the rectangle intersection union old
  // selection. No save/undo operation, unchanged camera; cancel preserves it.
  await page.mouse.up();await page.keyboard.up('Shift');await marquee.waitFor({state:'detached'});await settle()
  const expected=sorted([geometry.base,...geometry.hits]),afterSelection=await selected()
  assert.deepEqual(afterSelection,expected);assert.equal(await camera(),oldCamera)
  await page.keyboard.down('Shift');await page.mouse.move(q.x,q.y);await page.mouse.down();await page.mouse.move(warm.x,warm.y,{steps:4})
  await marquee.waitFor({state:'visible'});await page.keyboard.press('Escape');await page.mouse.up();await page.keyboard.up('Shift');await marquee.waitFor({state:'detached'});await settle()
  assert.deepEqual(await selected(),expected);assert.equal(await camera(),oldCamera)
  // Current ordinary left blank drag is pan, NOT box selecting. Keep this
  // established behavior separate from the measured Shift marquee.
  await page.mouse.move(q.x,q.y);await page.mouse.down();await page.mouse.move(warm.x,warm.y,{steps:8});await settle();assert.equal(await marquee.count(),0)
  await page.mouse.up();await settle();const afterPan=await camera();assert.notEqual(afterPan,oldCamera);assert.deepEqual(await selected(),expected)
  assert.equal(await readFile(draft,'utf8'),before);assert.equal(await readFile(audit,'utf8'),'');assert.deepEqual(errors,[])
  assert.deepEqual(requests.slice(beforeRequests),[])
  console.log(JSON.stringify({purpose:'same research bundle physical Shift marquee diagnostic; sampled RAF is not physical paint; task totals depend on duration',mode,browser:browser.version(),os:platform(),cpu:cpus()[0]?.model,logicalCpus:cpus().length,viewport:vp,camera:oldCamera,nodes:100,edges:150,geometry,warm,endpoint,ghostBefore,ghostAfter,selectionBefore:[geometry.base],selectionAfter:afterSelection,ordinaryLeftBehavior:'pan-not-marquee',afterPan,wallElapsedMs:ms,metrics:sample,cdp:task,taskPerInputMs:task.TaskDuration/64,taskPerFrameMs:task.TaskDuration/sample.frames,taskPerRendererElapsed:task.TaskDuration/sample.elapsedMs,requestsDuringStroke:requests.slice(beforeRequests),atomicDraftWrites:0},null,2))
 }finally{
  if(browser)await browser.close()
  if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}
  await rm(temp,{force:true,recursive:true})
 }
}
