// Group-rich real node drag: same bundle, original all-groups geometry vs
// actual CanvasVisualGroup. Synthetic 100-node/150-edge/20-group workspace.
// Build: STUDIO_RESEARCH_BUILD=1 STUDIO_RESEARCH_DIST=/tmp/studio-groups-ab-1 node tests/research-groups-render-ab.mjs
// Run alternating 3+3 per gesture (single/cross):
// STUDIO_RESEARCH_DIST=/tmp/studio-groups-ab-1 STUDIO_RESEARCH_CASE=legacy-all STUDIO_RESEARCH_GESTURE=single STUDIO_BROWSER_EXECUTABLE=/tmp/chromium node tests/research-groups-render-ab.mjs
// Other mode isolated uses actual production CanvasVisualGroup.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdir, mkdtemp, readFile, rm, writeFile, realpath } from 'node:fs/promises'
import {createHash} from 'node:crypto'
import { cpus, platform, tmpdir } from 'node:os'
import { dirname, join, resolve, basename } from 'node:path'
import { fileURLToPath } from 'node:url'

const root=fileURLToPath(new URL('../../../',import.meta.url))
const web=fileURLToPath(new URL('../',import.meta.url))
const mode=process.env.STUDIO_RESEARCH_CASE||'isolated'
const modes=['legacy-all','isolated']
assert.ok(modes.includes(mode),'invalid research mode')
const dist=resolve(process.env.STUDIO_RESEARCH_DIST||'/tmp/studio-groups-ab-1')
assert.equal(dirname(dist),'/tmp','research build must be in /tmp directly')
assert.ok(/^studio-groups-ab-[a-zA-Z0-9_-]+$/.test(basename(dist)),'unsafe research dist name')
assert.notEqual(dist,resolve(web,'dist'))
const marker='studio-groups-research-only.json'
const probe='__STUDIO_GROUPS_RENDER_AB_ONLY__'
function exact(source,before,after){
 const i=source.indexOf(before);assert.ok(i>=0,'research transform missing '+before)
 assert.equal(source.indexOf(before,i+before.length),-1,'research transform ambiguous '+before)
 return source.slice(0,i)+after+source.slice(i+before.length)
}
function transformApp(code){
 code=exact(code,"shallowRef, watch} from 'vue'","shallowRef, watch, onBeforeUpdate} from 'vue'")
 const selectionBinding=code.includes('const {ids:composeIds,marqueeState}=selection')?'const {ids:composeIds,marqueeState}=selection':'const {ids:composeIds,marquee}=selection'
 code=exact(code,selectionBinding,`${selectionBinding}
function researchSlotTick(){window.${probe}?.updated('providerSlot')}
onBeforeUpdate(()=>window.${probe}?.updated('app'))`)
 return exact(code,':library-edge-key="libraryEdgeKey"',':library-edge-key="(researchSlotTick(),libraryEdgeKey)"')
}
function transformAnnotations(code){
 code=exact(code,"import {computed,ref,watch,onBeforeUnmount,onMounted} from 'vue'","import {computed,ref,watch,onBeforeUnmount,onMounted,onBeforeUpdate} from 'vue'")
 code=exact(code,'const groups=computed(previous=>visualGroupRows(props.layout.groups,positions.value,previous))',`const groups=computed(previous=>{window.${probe}?.updated('rows');return visualGroupRows(props.layout.groups,positions.value,previous)})
const researchCase=window.${probe}?.mode||'isolated'
onBeforeUpdate(()=>window.${probe}?.updated('annotations'))
// Restore exactly the old group geometry calculation, with a diagnostic
// count independent of component render. Only one branch is mounted.
const legacyGroups=computed(()=>props.layout.groups.flatMap(group=>{
 const members=group.nodeIds.map(id=>positions.value.get(id)).filter(Boolean)
 if(!members.length)return []
 window.${probe}?.geometry(group.id)
 const x=Math.min(...members.map(n=>n.x))-14,y=Math.min(...members.map(n=>n.y))-38
 const right=Math.max(...members.map(n=>n.x))+248+14
 const bottom=Math.max(...members.map(n=>n.y+(props.heights[n.id]||130)))+14
 return [{group,style:{transform:'translate3d('+x+'px,'+y+'px,0)',width:(right-x)+'px',height:(bottom-y)+'px'}}]
}))`)
 code=exact(code,` <CanvasVisualGroup v-for="{group,members} in groups" :key="group.id" :group="group" :members="members"
  :height-for="heightFor" :enabled="enabled" @open="(type,row)=>emit('open',type,row)"/>`,` <template v-if="researchCase==='legacy-all'">
 <div v-for="{group,style} in legacyGroups" :key="group.id" class="visual-group" :style="style" :data-annotation-id="group.id">
  <button type="button" data-testid="group-label" :disabled="!enabled" @click.stop="emit('open','group',group)" :title="'编辑分组：'+group.title">{{group.title}} <small>{{group.nodeIds.length}}</small></button>
 </div>
 </template>
 <template v-else>
 <CanvasVisualGroup v-for="{group,members} in groups" :key="group.id" :group="group" :members="members"
  :height-for="heightFor" :enabled="enabled" @open="(type,row)=>emit('open',type,row)"/>
 </template>`)
 return exact(code,'function notePosition(n){',`function notePosition(n){
 window.${probe}?.note(n.id)`)
}
function transformGroup(code){
 code=exact(code,"import {computed} from 'vue'","import {computed,onBeforeUpdate} from 'vue'")
 return exact(code,'const style=computed(previous=>visualGroupStyle(props.members,props.heightFor,previous))',`onBeforeUpdate(()=>window.${probe}?.group(props.group.id))
const style=computed(previous=>{window.${probe}?.geometry(props.group.id);return visualGroupStyle(props.members,props.heightFor,previous)})`)
}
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
  name:'studio-groups-render-ab-only',enforce:'pre',
  transform(code,id){
   if(id.includes('?'))return
   const supported=[['App.vue',transformApp],['CanvasGraphItems.vue',transformGraph],['CanvasEdgeItem.vue',transformEdge],['CanvasAnnotations.vue',transformAnnotations],['CanvasVisualGroup.vue',transformGroup],['main.js',transformMain]]
   for(const [name,fn] of supported)if(id.endsWith('/src/'+name)||id.endsWith('\\src\\'+name)){
     counts.set(name,(counts.get(name)||0)+1)
     return {code:fn(code),map:null}
   }
  },
  closeBundle(){for(const name of ['App.vue','CanvasGraphItems.vue','CanvasEdgeItem.vue','CanvasAnnotations.vue','CanvasVisualGroup.vue','main.js'])assert.equal(counts.get(name),1,name+' not transformed once')}
 }
}
if(process.env.STUDIO_RESEARCH_CHECK==='1'){
 const {parse,compileScript,compileTemplate}=await import('@vue/compiler-sfc')
 for(const [name,fn] of [['App.vue',transformApp],['CanvasGraphItems.vue',transformGraph],['CanvasEdgeItem.vue',transformEdge],['CanvasAnnotations.vue',transformAnnotations],['CanvasVisualGroup.vue',transformGroup]]){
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
 const counts={source:11,output:29,frames:29,result:31}
 for(const model of example.nodes)for(let i=0;i<counts[model.id];i++){
  const id=model.id+i,idx=graph.nodes.length
  const g=Math.floor(idx/5),m=idx%5
  const x=g%5*970+m%3*308,y=Math.floor(g/5)*650+Math.floor(m/3)*270
  graph.nodes.push({...model,id,x,y})
 }
 function bind(source,port,target){graph.edges.push({source,output:port,target,input:port})}
 for(let i=0;i<29;i++){if(i)bind('source'+i%11,'scene','output'+i);bind('source'+i%11,'scene','frames'+i)}
 for(let i=0;i<31;i++){bind('source'+i%11,'scene','result'+i);bind('output'+i%29,'destination','result'+i);bind('frames'+i%29,'timeline','result'+i)}
 assert.equal(graph.nodes.length,100);assert.equal(graph.edges.length,150)
 await mkdir(join(drafts,'maya-fbx'),{recursive:true})
 const layout={groups:Array.from({length:20},(_,i)=>({id:'bench-group-'+i,title:'基准组 '+i,nodeIds:graph.nodes.slice(i*5,i*5+5).map(n=>n.id)})),notes:Array.from({length:5},(_,i)=>({id:'bench-note-'+i,text:'基准注释 '+i,x:i*970+680,y:565}))}
 assert.equal(layout.groups.length,20);assert.ok(layout.groups.every(g=>g.nodeIds.length===5))
 await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))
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
   const counters={app:0,providerSlot:0,graphItems:0,edgeItems:0,annotations:0,rows:0}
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
     if(r.attributeName==='style'&&r.target.matches?.('.visual-group')){const id=r.target.dataset.annotationId;s.groupStyleWrites[id]=(s.groupStyleWrites[id]||0)+1}
     if(r.attributeName==='style'&&r.target.matches?.('.canvas-note'))s.noteStyleWrites++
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
    geometry(id){if(sample)sample.groupGeometry[id]=(sample.groupGeometry[id]||0)+1},
    group(id){if(sample)sample.groupRender[id]=(sample.groupRender[id]||0)+1},
    note(id){if(sample)sample.noteRender[id]=(sample.noteRender[id]||0)+1},
    vueUpdated(name){if(sample)sample.vue[name]=(sample.vue[name]||0)+1},
    start(){
     assertNoSample()
     Object.keys(counters).forEach(k=>counters[k]=0)
     const s=sample={at:performance.now(),times:[],inputToSampledRAF:[],prev:null,latestInput:null,moves:0,rects:0,heights:0,paths:0,groupStyleWrites:{},noteStyleWrites:0,hits:0,stacks:0,indexQueries:0,groupGeometry:{},groupRender:{},noteRender:{},vue:{}}
     s.obs=new MutationObserver(records=>observerRecords(records,s))
     s.obs.observe(document.querySelector('.workspace'),{subtree:true,attributes:true,attributeFilter:['d','style']})
     s.frameId=requestAnimationFrame(frame)
    },
    end(){const s=sample;const elapsedMs=performance.now()-s.at;sample=null;cancelAnimationFrame(s.frameId)
     observerRecords(s.obs.takeRecords(),s);s.obs.disconnect()
     return {elapsedMs,frames:s.times.length,p50Ms:percentile(s.times,.5),p95Ms:percentile(s.times,.95),maxMs:percentile(s.times,1),over16_7:s.times.filter(x=>x>16.7+1e-6).length,
      trustedPointerMoves:s.moves,inputToSampledRAFSamples:s.inputToSampledRAF.length,inputToSampledRAFP50Ms:percentile(s.inputToSampledRAF,.5),inputToSampledRAFP95Ms:percentile(s.inputToSampledRAF,.95),
      rectReads:s.rects,heightReads:s.heights,svgPathChanges:s.paths,groupStyleWrites:s.groupStyleWrites,noteStyleWrites:s.noteStyleWrites,elementHits:s.hits,hitStacks:s.stacks,wireIndexQueries:s.indexQueries,updates:{...counters},vueUpdates:s.vue,groupGeometry:s.groupGeometry,groupRender:s.groupRender,noteRender:s.noteRender}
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
  assert.equal(await page.locator('.visual-group').count(),20);assert.equal(await page.locator('.canvas-note').count(),5)
  const gesture=process.env.STUDIO_RESEARCH_GESTURE||'single';assert.ok(['single','cross'].includes(gesture))
  const selectionIds=gesture==='single'?['source2']:['source2','source7']
  const affectedGroups=gesture==='single'?['bench-group-0']:['bench-group-0','bench-group-1']
  const selected=()=>page.locator('article[data-node-id][aria-selected="true"]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
  async function headerPoint(id){const el=page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header'),r=await el.boundingBox();assert.ok(r)
    const p={x:Math.round(r.x+r.width*.38),y:Math.round(r.y+r.height*.5)}
    assert.ok(await el.evaluate((el,p)=>el.contains(document.elementFromPoint(p.x,p.y)),p),'physical target occluded '+id)
    return p
  }
  let p=await headerPoint(selectionIds[0]);await page.mouse.click(p.x,p.y)
  if(gesture==='cross'){await page.keyboard.down('Control');const q=await headerPoint(selectionIds[1]);await page.mouse.click(q.x,q.y);await page.keyboard.up('Control')}
  await settle();assert.deepEqual(await selected(),selectionIds)
  const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform),oldCamera=await camera(),beforeGraph=await readFile(draft,'utf8')
  const vp=await page.locator('.viewport').boundingBox();assert.ok(vp)
  const visual=()=>page.evaluate(()=>{
    const w=document.querySelector('.workspace'),rect=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]}
    return {groups:[...w.querySelectorAll('.visual-group')].map(e=>({id:e.dataset.annotationId,style:e.getAttribute('style'),rect:rect(e),label:e.textContent,disabled:e.querySelector('button').disabled})),
      notes:[...w.querySelectorAll('.canvas-note')].map(e=>({id:e.dataset.annotationId,style:e.getAttribute('style'),rect:rect(e),text:e.textContent})),
      nodes:[...w.querySelectorAll('article[data-node-id]')].map(e=>({id:e.dataset.nodeId,rect:rect(e),selected:e.getAttribute('aria-selected')})),
      wires:[...w.querySelectorAll('[data-insert-edge]')].map(e=>({id:e.getAttribute('data-insert-edge'),source:e.dataset.edgeSource,target:e.dataset.edgeTarget,path:e.querySelector('.zgy-gedge__hit').getAttribute('d')})),
      toolbar:[...document.querySelectorAll('.canvas-toolbar button,.selection-tools button')].map(e=>({text:e.textContent,title:e.title,disabled:e.disabled,ariaDisabled:e.getAttribute('aria-disabled')}))}
  })
  const originalVisual=await visual()
  // Fixed physical stroke; prime real Kit drag threshold before measuring.
  p=await headerPoint(selectionIds[0]);const warm={x:p.x+6,y:p.y+4},endpoint={x:p.x+40,y:p.y+24}
  assert.ok(endpoint.x<vp.x+vp.width&&endpoint.y<vp.y+vp.height)
  await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(warm.x,warm.y,{steps:4});await settle()
  const beforeVisual=await visual()
  assert.deepEqual(await selected(),selectionIds)
  assert.notDeepEqual(beforeVisual.nodes.filter(n=>selectionIds.includes(n.id)),originalVisual.nodes.filter(n=>selectionIds.includes(n.id)))
  // Pixel clip is chosen independently from a visible nonmember border, not
  // any touched group. Endpoint pixel hash is outside measured interval.
  const clip=await page.evaluate(({affectedGroups})=>{
    const v=document.querySelector('.viewport').getBoundingClientRect()
    for(const el of document.querySelectorAll('.visual-group')){
      if(affectedGroups.includes(el.dataset.annotationId))continue
      const r=el.getBoundingClientRect(),x=Math.ceil(r.x+r.width*.65),y=Math.round(r.y)-3
      if(x>=v.x+4&&x+32<v.right-4&&y>=v.y+4&&y+7<v.bottom-4)return {x,y,width:32,height:7,id:el.dataset.annotationId}
    }
    throw Error('no visible nonmember border clip')
  },{affectedGroups})
  const pixel=async()=>{const {id,...r}=clip;return createHash('sha256').update(await page.screenshot({clip:r})).digest('hex')}
  const clipBefore=await pixel()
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
  await settle()
  const afterVisual=await visual(),clipAfter=await pixel()
  assert.ok(sample.frames>=20&&sample.trustedPointerMoves===64,'physical sample insufficient')
  assert.equal(sample.heightReads,0);assert.ok(sample.svgPathChanges>0)
  assert.deepEqual(requests.slice(beforeRequests),[],'held drag produces no API request')
  assert.equal(await readFile(audit,'utf8'),'');assert.equal(await readFile(draft,'utf8'),beforeGraph)
  // Nonmember group bounds and notes must never change. Member bounds are
  // allowed to move; source2/source7 are the unique rightmost members.
  const nonmember=x=>x.groups.filter(g=>!affectedGroups.includes(g.id))
  assert.deepEqual(nonmember(afterVisual),nonmember(originalVisual));assert.deepEqual(afterVisual.notes,originalVisual.notes)
  assert.ok(affectedGroups.every(id=>afterVisual.groups.find(g=>g.id===id).rect[2]>originalVisual.groups.find(g=>g.id===id).rect[2]))
  assert.equal(sample.noteStyleWrites,0);assert.ok(Object.keys(sample.groupStyleWrites).every(id=>affectedGroups.includes(id)))
  if(mode==='isolated'){
    assert.ok(Object.keys(sample.groupGeometry).every(id=>affectedGroups.includes(id)))
    assert.ok(Object.keys(sample.groupRender).every(id=>affectedGroups.includes(id)))
    assert.equal(Object.keys(sample.noteRender).length,0)
  }else assert.equal(Object.keys(sample.groupGeometry).length,20)
  const nodeMap=new Map(originalVisual.nodes.map(n=>[n.id,n])),wireMap=new Map(originalVisual.wires.map(e=>[e.id,e.path]))
  for(const row of afterVisual.nodes){const prior=nodeMap.get(row.id);if(selectionIds.includes(row.id)){
    assert.ok(Math.abs(row.rect[0]-prior.rect[0]-40)<1.5&&Math.abs(row.rect[1]-prior.rect[1]-24)<1.5)
  }else assert.deepEqual(row,prior)}
  assert.ok(afterVisual.wires.some(e=>e.path!==wireMap.get(e.id)))
  for(const e of afterVisual.wires)if(!selectionIds.includes(e.source)&&!selectionIds.includes(e.target))assert.equal(e.path,wireMap.get(e.id),'unrelated wire changed')
  const endpointErrors=await page.evaluate(ids=>{
    const result=[]
    for(const e of document.querySelectorAll('[data-insert-edge]')){
      const source=e.dataset.edgeSource,target=e.dataset.edgeTarget
      if(!ids.includes(source)&&!ids.includes(target))continue
      const curve=e.querySelector('.zgy-gedge__hit'),m=curve.getScreenCTM()
      if(!m)continue
      for(const [id,dir,port,length] of [[source,'output',e.dataset.edgeOutput,0],[target,'input',e.dataset.edgeInput,curve.getTotalLength()]]){
        const el=document.querySelector('[data-node-id="'+id+'"] [data-port-direction="'+dir+'"][data-port-id="'+port+'"] button')
        if(!el)throw Error('missing real affected socket')
        const r=el.getBoundingClientRect(),p=curve.getPointAtLength(length).matrixTransform(m)
        result.push(Math.hypot(p.x-r.x-r.width/2,p.y-r.y-r.height/2))
      }
    }
    return result
  },selectionIds)
  assert.ok(endpointErrors.length>0&&Math.max(...endpointErrors)<1.5,JSON.stringify(endpointErrors))
  // Authoritative one translate CAS and exact receipt/load; no second write.
  const reply=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
  const commit=reply('gesture-commit'),proof=reply('gesture-receipt'),refresh=reply('load')
  await page.mouse.up();const [c,r,l]=await Promise.all([commit,proof,refresh]);for(const res of [c,r,l])assert.equal(res.status(),200,await res.text())
  const sent=c.request().postDataJSON(),verified=await r.json(),committed=await c.json(),stored=await l.json()
  assert.equal(sent.operation.kind,'translate');assert.deepEqual([...sent.operation.ids].sort(),selectionIds)
  assert.deepEqual({...r.request().postDataJSON(),action:'gesture-commit'},sent)
  assert.deepEqual(verified.receipt,committed.receipt);assert.equal(stored.revision,committed.revision)
  assert.equal(await readFile(audit,'utf8'),'1');const afterDoc=JSON.parse(await readFile(draft,'utf8'))
  assert.deepEqual(afterDoc.graph,stored.graph);assert.deepEqual(afterDoc.layout,layout)
  for(const n of afterDoc.graph.nodes){const old=graph.nodes.find(x=>x.id===n.id);if(selectionIds.includes(n.id)){
    assert.ok(Math.abs(n.x-old.x-sent.operation.dx)<1.01&&Math.abs(n.y-old.y-sent.operation.dy)<1.01)
  }else assert.deepEqual(n,old)}
  assert.deepEqual(afterDoc.graph.edges,graph.edges);await settle();assert.equal(await camera(),oldCamera)
  assert.deepEqual(await selected(),selectionIds)
  const committedVisual=await visual()
  // Undo is its own explicit single mutation and returns original graph.
  const undo=reply('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await undo).status(),200)
  await settle();assert.equal(await readFile(audit,'utf8'),'11')
  const restored=JSON.parse(await readFile(draft,'utf8'));assert.deepEqual(restored.graph,graph);assert.deepEqual(restored.layout,layout)
  assert.deepEqual(requests.slice(beforeRequests).filter(a=>['edit','layout','undo','redo','gesture-commit'].includes(a)),['gesture-commit','undo'])
  assert.deepEqual(errors,[])
  console.log(JSON.stringify({purpose:'same-bundle group-rich real node drag; sampled RAF is not physical paint',mode,gesture,browser:browser.version(),os:platform(),cpu:cpus()[0]?.model,logicalCpus:cpus().length,viewport:vp,camera:oldCamera,nodes:100,edges:150,groups:20,notes:5,selectionIds,affectedGroups,origin:p,warm,endpoint,clip,clipBefore,clipAfter,originalVisual,beforeVisual,afterVisual,committedVisual,wallElapsedMs:ms,metrics:sample,cdp:task,taskPerInputMs:task.TaskDuration/64,taskPerFrameMs:task.TaskDuration/sample.frames,taskPerRendererElapsed:task.TaskDuration/sample.elapsedMs,endpointErrors,translate:sent.operation,atomicDraftWrites:2},null,2))
 }finally{
  if(browser)await browser.close()
  if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}
  await rm(temp,{force:true,recursive:true})
 }
}
