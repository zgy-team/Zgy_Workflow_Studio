// Diagnostic only: actual browser wheel input delivery vs rendered frames.
// No camera implementation change. Test-only bundle outside normal dist.
// Build: STUDIO_RESEARCH_BUILD=1 STUDIO_RESEARCH_DIST=/tmp/studio-wheel-ab-1 node tests/research-wheel-burst.mjs
// Run same bundle: STUDIO_RESEARCH_DIST=/tmp/studio-wheel-ab-1 STUDIO_RESEARCH_CASE=ordinary|burst STUDIO_WHEEL_PATH=roundtrip|clamp STUDIO_BROWSER_EXECUTABLE=/tmp/chromium node tests/research-wheel-burst.mjs
// Ordinary uses real page.mouse.wheel + one rAF. Burst sends real CDP mouseWheel
// requests concurrently in fixed groups. Negative and positive phases are
// separated by a strict delivery/stability barrier to avoid cross-sign CDP
// coalescing; this is a controlled sign-separated experiment, not an exact
// continuous real-world wheel gesture. It explicitly records what Chromium
// actually delivered. No DOM-dispatched synthetic WheelEvent.
import assert from 'node:assert/strict'
import { spawn,execFileSync } from 'node:child_process'
import { once } from 'node:events'
import { mkdir, mkdtemp, readFile, rm, writeFile, realpath } from 'node:fs/promises'
import { cpus, platform, tmpdir } from 'node:os'
import { dirname, join, resolve, basename } from 'node:path'
import { fileURLToPath } from 'node:url'

const root=fileURLToPath(new URL('../../../',import.meta.url))
const web=fileURLToPath(new URL('../',import.meta.url))
const mode=process.env.STUDIO_RESEARCH_CASE||'ordinary'
const modes=['ordinary','burst']
assert.ok(modes.includes(mode),'invalid research mode')
const dist=resolve(process.env.STUDIO_RESEARCH_DIST||'/tmp/studio-wheel-ab-1')
assert.equal(dirname(dist),'/tmp','research build must be in /tmp directly')
assert.ok(/^studio-wheel-ab-[a-zA-Z0-9_-]+$/.test(basename(dist)),'unsafe research dist name')
assert.notEqual(dist,resolve(web,'dist'))
const marker='studio-wheel-research-only.json'
const probe='__STUDIO_WHEEL_BURST_ONLY__'
function exact(source,before,after){
 const i=source.indexOf(before);assert.ok(i>=0,'research transform missing '+before)
 assert.equal(source.indexOf(before,i+before.length),-1,'research transform ambiguous '+before)
 return source.slice(0,i)+after+source.slice(i+before.length)
}
function transformApp(code){
 code=exact(code,"shallowRef, watch} from 'vue'","shallowRef, watch, onBeforeUpdate} from 'vue'")
 const binding=code.includes('const {ids:composeIds,marqueeState}=selection')?'const {ids:composeIds,marqueeState}=selection':'const {ids:composeIds,marquee}=selection'
 code=exact(code,binding,`${binding}
function researchSlotTick(){window.${probe}?.updated('providerSlot')}
onBeforeUpdate(()=>window.${probe}?.updated('app'))`)
 code=exact(code,':library-edge-key="libraryEdgeKey"',':library-edge-key="(researchSlotTick(),libraryEdgeKey)"')
 // Read-only record of actual per-event clamp/anchor inputs. No await,
 // changes to event state, batching, or production camera branches.
 code=exact(code,' const z=Math.max(.25,Math.min(2.5,old*Math.exp(-e.deltaY*.0015)))',` const z=Math.max(.25,Math.min(2.5,old*Math.exp(-e.deltaY*.0015)))
 window.${probe}?.handled({trusted:e.isTrusted,delta:e.deltaY,x:e.clientX,y:e.clientY,px,py,old,z,panX:pan.value.x,panY:pan.value.y},e)`)
 code=exact(code,' if(z===old)return',` if(z===old){window.${probe}?.applied({z:zoom.value,x:pan.value.x,y:pan.value.y,clamped:true},e);return}`)
 code=exact(code,' pan.value={x:px-(px-pan.value.x)*z/old,y:py-(py-pan.value.y)*z/old};zoom.value=z',` pan.value={x:px-(px-pan.value.x)*z/old,y:py-(py-pan.value.y)*z/old};zoom.value=z
 window.${probe}?.applied({z:zoom.value,x:pan.value.x,y:pan.value.y,clamped:false},e)`)
 return code
}
function hookUpdate(code,key){
 return exact(code,'<script setup>',`<script setup>\nimport {onBeforeUpdate as __researchUpdate} from 'vue'\n__researchUpdate(()=>window.${probe}?.updated('${key}'))`)
}
function transformAnnotations(code){return hookUpdate(code,'annotations')}
function transformGroup(code){return hookUpdate(code,'visualGroup')}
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
  name:'studio-wheel-burst-only',enforce:'pre',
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
 const temp=await mkdtemp(join(tmpdir(),'studio-wheel-ab-run-'))
 const drafts=join(temp,'drafts'),draft=join(drafts,'maya-fbx','workspace.json')
 const modules=join(temp,'modules')
 execFileSync(process.env.STUDIO_PYTHON||'python',['-B','tests/web_library_wire_fixture.py',drafts,modules],{cwd:root})
 const graph=JSON.parse(await readFile(draft,'utf8')).graph
 assert.equal(graph.nodes.length,100);assert.equal(graph.edges.length,150)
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
  // Every corrected sample keeps the same exact event/applied tail trail.
  // The flag only requests verbose stderr on an otherwise successful run.
  const tailDiagnostic=true,verboseTail=process.env.STUDIO_WHEEL_TAIL_DIAGNOSTIC==='1'
  await page.addInitScript(({probe,mode,tailDiagnostic})=>{
   let sample=null,trail=null,eventSerial=0
   const eventIds=new WeakMap()
   const counters={app:0,providerSlot:0,graphItems:0,edgeItems:0,annotations:0,visualGroup:0}
   const getRect=Element.prototype.getBoundingClientRect
   const height=Object.getOwnPropertyDescriptor(HTMLElement.prototype,'offsetHeight')
   Element.prototype.getBoundingClientRect=function(...args){if(sample){sample.rectReads++;if(this.matches?.('article[data-node-id],[data-port-id]'))sample.nodeRectReads++}return getRect.apply(this,args)}
   Object.defineProperty(HTMLElement.prototype,'offsetHeight',{...height,get(){if(sample)sample.heightReads++;return height.get.call(this)}})
   const query=Element.prototype.querySelectorAll
   Element.prototype.querySelectorAll=function(...args){if(sample&&/data-insert-edge|article\[data-node-id\]|data-port-id/.test(String(args[0])))sample.graphScans++;return query.apply(this,args)}
   function frame(t){
    const s=sample;if(!s)return
    if(s.prev!==null)s.times.push(t-s.prev)
    const style=document.querySelector('.workspace')?.style.transform||''
    const updates=Object.fromEntries(Object.keys(counters).map(k=>[k,counters[k]-(s.updatesAtLastFrame[k]||0)]))
    const vueUpdates=Object.fromEntries(Object.keys(s.vue).map(k=>[k,s.vue[k]-(s.vueAtLastFrame[k]||0)]).filter(([,v])=>v!==0))
    s.frames.push({raf:t,previousRAF:s.prev,eventCount:s.wheels.length-s.wheelAtLastFrame,handledCount:s.handled.length-s.handledAtLastFrame,style,updates,vueUpdates})
    s.updatesAtLastFrame={...counters};s.vueAtLastFrame={...s.vue}
    s.wheelAtLastFrame=s.wheels.length;s.handledAtLastFrame=s.handled.length;s.prev=t
    s.frameId=requestAnimationFrame(frame)
   }
   const pct=(values,q)=>{const a=[...values].sort((x,y)=>x-y);return a.length?a[Math.max(0,Math.ceil(q*a.length)-1)]:null}
   // Read actual rendered transform atomically at diagnostic boundaries.
   // This is outside the measured RAF loop; raw getRect avoids counting the
   // diagnostic itself as a production geometry scan.
   function checkpoint(name){
     const w=document.querySelector('.workspace'),v=document.querySelector('.viewport'),r=getRect.call(v),m=new DOMMatrix(w.style.transform)
     return {name,time:performance.now(),camera:{x:m.e,y:m.f,z:m.a,style:w.style.transform},
       viewport:{x:r.x,y:r.y,width:r.width,height:r.height,scrollLeft:v.scrollLeft,scrollTop:v.scrollTop},
       events:trail?.wheels.length??0,handlers:trail?.handled.length??0,applied:trail?.applied.length??0}
   }

   window.addEventListener('wheel',e=>{
     if(!sample&&!trail)return
     // Assign event identity to match the actual bubble-handler call, rather
     // than assuming delta equality alone proves order.
     const row={trusted:e.isTrusted,delta:e.deltaY,dx:e.deltaX,deltaMode:e.deltaMode,x:e.clientX,y:e.clientY,time:performance.now(),inside:Boolean(e.target?.closest?.('.viewport'))}
     if(trail){row.serial=++eventSerial;row.eventTime=e.timeStamp;row.phase=sample?'measured':'tail';eventIds.set(e,row.serial);trail.wheels.push(row)}
     if(sample)sample.wheels.push(row)
   },{capture:true,passive:true})
   window[probe]={
    mode,updated(key){if(sample)counters[key]++},
    handled(value,e){if(trail){value={...value,serial:eventIds.get(e)??null,time:performance.now(),phase:sample?'measured':'tail'};trail.handled.push(value)}if(sample)sample.handled.push(value)},
    applied(value,e){if(trail)trail.applied.push({...value,serial:eventIds.get(e)??null,time:performance.now(),phase:sample?'measured':'tail'})},
    checkpoint(name){const row=checkpoint(name);if(trail)trail.checkpoints.push(row);return row},
    finishTrail(){if(!trail)return null;trail.checkpoints.push(checkpoint('tail-final'));const t=trail;trail=null;return t},
    vueUpdated(name){if(sample)sample.vue[name]=(sample.vue[name]||0)+1},
    start(){if(sample||trail)throw Error('sample already active')
     if(tailDiagnostic){trail={wheels:[],handled:[],applied:[],checkpoints:[]};eventSerial=0;trail.checkpoints.push(checkpoint('sample-start'))}
     Object.keys(counters).forEach(k=>counters[k]=0)
     const s=sample={at:performance.now(),prev:null,times:[],frames:[],wheels:[],handled:[],wheelAtLastFrame:0,handledAtLastFrame:0,updatesAtLastFrame:{},vueAtLastFrame:{},rectReads:0,nodeRectReads:0,heightReads:0,graphScans:0,pathChanges:0,vue:{}}
     s.observer=new MutationObserver(records=>s.pathChanges+=records.length)
     s.observer.observe(document.querySelector('.workspace svg.wires'),{subtree:true,attributes:true,attributeFilter:['d']})
     s.frameId=requestAnimationFrame(frame)
    },
    async finishBudget(planned,anchor,timeoutMs,retire=true){
     if(!sample||!trail)throw Error('no active wheel sample')
     const plannedRuns=[]
     for(const delta of planned){if(!Number.isFinite(delta)||!delta)throw Error('invalid planned delta')
       const sign=Math.sign(delta),last=plannedRuns.at(-1)
       if(last?.sign===sign)last.amount+=Math.abs(delta);else plannedRuns.push({sign,amount:Math.abs(delta)})
     }
     const expected={negative:planned.filter(x=>x<0).reduce((s,x)=>s-x,0),positive:planned.filter(x=>x>0).reduce((s,x)=>s+x,0)}
     // A coalesced event may consume several planned inputs of ONE sign,
     // never skip an earlier sign run or spend more than its exact budget.
     function observe(){
       let run=0,used=0,negative=0,positive=0,zeroEvents=0
       for(const e of sample.wheels){
         if(!e.trusted||!e.inside||e.deltaMode!==0||e.dx!==0||e.x!==anchor.x||e.y!==anchor.y||!Number.isFinite(e.delta))throw Error('invalid real wheel event '+JSON.stringify(e))
         // Chrome may deliver a genuine zero wheel event. It consumes NO
         // sign budget. Its same-event camera no-op must be verified below.
         if(e.delta===0){zeroEvents++;continue}
         const sign=Math.sign(e.delta),amount=Math.abs(e.delta),r=plannedRuns[run]
         if(!r||r.sign!==sign||used+amount>r.amount)throw Error('wheel order/over-budget '+JSON.stringify({run,used,e,r,expected}))
         if(sign<0)negative+=amount;else positive+=amount
         used+=amount
         if(used===r.amount){run++;used=0}
       }
       if(sample.handled.length>sample.wheels.length||trail.applied.length>sample.wheels.length)throw Error('extra handler/applied wheel')
       for(let i=0;i<sample.handled.length;i++){
         const e=sample.handled[i],w=sample.wheels[i],a=trail.applied[i]
         if(!w||!e.trusted||e.serial!==w.serial||e.delta!==w.delta||i>0&&Math.abs(e.old-sample.handled[i-1].z)>1e-10)throw Error('handler event/order/scale-chain mismatch '+JSON.stringify({i,e,w}))
         if(a&&(a.serial!==e.serial||Math.abs(a.z-e.z)>1e-10))throw Error('applied event/order/scale mismatch '+JSON.stringify({i,e,a}))
         if(w.delta===0&&(e.z!==e.old||a&&(!a.clamped||a.z!==e.old||a.x!==e.panX||a.y!==e.panY)))throw Error('zero wheel changed camera '+JSON.stringify({w,e,a}))
       }
       const complete=run===plannedRuns.length&&negative===expected.negative&&positive===expected.positive&&
         sample.handled.length===sample.wheels.length&&trail.applied.length===sample.wheels.length
       return {complete,negative,positive,zeroEvents,expected,run,used,wheels:sample.wheels.length,handlers:sample.handled.length,applied:trail.applied.length}
     }
     let timer,frameId,previous=null,stableFrames=0,firstCompleteAt=null,last=null
     const began=performance.now(),deadline=began+timeoutMs,api=this
     return await new Promise((resolve,reject)=>{
       const finish=(error,value)=>{clearTimeout(timer);if(frameId!==undefined)cancelAnimationFrame(frameId);error?reject(error):resolve(value)}
       const expired=()=>finish(Error('wheel delivery budget timeout '+JSON.stringify({last,expected,plannedRuns,timeoutMs})))
       function tick(t){
         try{
           if(performance.now()>deadline)return expired()
           last=observe()
           if(last.complete){
             firstCompleteAt??=performance.now()
             const w=document.querySelector('.workspace'),style=w.style.transform
             const signature=JSON.stringify([last.wheels,last.handlers,last.applied,style])
             stableFrames=previous===signature?stableFrames+1:0;previous=signature
             if(stableFrames>=2){
               // Actual camera and counts are read by end() here, within
               // this same evaluation; no intervening CDP metrics request.
               const budget={...last,plannedRuns,stableFrames,firstCompleteAtMs:firstCompleteAt-began,drainMs:performance.now()-began,lastRAF:t,timeoutMs}
               if(!retire){
                 // Explicit intermediate guard: no opposite-sign command
                 // has been sent yet. Keep live sample and tail recording.
                 const boundary=api.checkpoint('negative-phase-complete')
                 return finish(null,{...budget,boundary})
               }
               const measured=api.end()
               measured.deliveryBudget=budget
               return finish(null,measured)
             }
           }else{previous=null;stableFrames=0}
           frameId=requestAnimationFrame(tick)
         }catch(e){finish(e)}
       }
       timer=setTimeout(expired,timeoutMs);frameId=requestAnimationFrame(tick)
     })
    },
    end(){const s=sample;if(!s)throw Error('sample inactive');const endCheckpoint=checkpoint('sample-end');trail.checkpoints.push(endCheckpoint);sample=null;cancelAnimationFrame(s.frameId)
     s.pathChanges+=s.observer.takeRecords().length;s.observer.disconnect()
     return {endCheckpoint,elapsedMs:performance.now()-s.at,frames:s.frames,frameCount:s.times.length,p50Ms:pct(s.times,.5),p95Ms:pct(s.times,.95),maxMs:pct(s.times,1),over16_7:s.times.filter(x=>x>16.700001).length,wheels:s.wheels,handled:s.handled,unframedWheels:s.wheels.length-s.wheelAtLastFrame,unframedHandled:s.handled.length-s.handledAtLastFrame,rectReads:s.rectReads,nodeRectReads:s.nodeRectReads,heightReads:s.heightReads,graphScans:s.graphScans,pathChanges:s.pathChanges,updates:{...counters},vueUpdates:s.vue}
    }
   }
  },{probe,mode,tailDiagnostic})
  page.on('pageerror',err=>errors.push(err.message))
  page.on('request',req=>{if(req.url().endsWith('/api/authoring'))requests.push(req.postDataJSON().action)})
  const load=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON().action==='load')
  await page.goto(url);const loaded=await load;assert.equal(loaded.status(),200);assert.equal((await loaded.json()).graph.nodes.length,100)
  await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===100&&document.querySelectorAll('.zgy-gedge').length===150)
  assert.equal(await page.evaluate(p=>window[p].mode,probe),mode)
  const settle=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
  await settle()
  const beforeGraph=await readFile(draft,'utf8'),beforeRequests=requests.length
  const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrix(e.style.transform);return {x:m.e,y:m.f,z:m.a,style:e.style.transform}})
  const current=await camera(),vp=await page.locator('.viewport').boundingBox();assert.ok(vp)
  const anchor={x:Math.round(vp.x+vp.width*.51),y:Math.round(vp.y+vp.height*.53)}
  assert.ok(await page.evaluate(p=>document.querySelector('.viewport').contains(document.elementFromPoint(p.x,p.y)),anchor))
  await page.mouse.move(anchor.x,anchor.y);await settle()
  // Actual DOM endpoint and native hit oracle outside measured period.
  const geometry=()=>page.evaluate(()=>{
   const v=document.querySelector('.viewport'),w=v.querySelector('.workspace')
   const rect=v.getBoundingClientRect(),paths=[],errors=[]
   let native=null
   for(const e of w.querySelectorAll('[data-insert-edge]')){
     const curve=e.querySelector('.zgy-gedge__hit'),m=curve.getScreenCTM(),len=curve.getTotalLength()
     paths.push([e.getAttribute('data-insert-edge'),curve.getAttribute('d')])
     for(const [id,dir,port,l] of [[e.dataset.edgeSource,'output',e.dataset.edgeOutput,0],[e.dataset.edgeTarget,'input',e.dataset.edgeInput,len]]){
       const socket=w.querySelector('[data-node-id="'+id+'"] [data-port-direction="'+dir+'"][data-port-id="'+port+'"] button')
       if(!socket)throw Error('missing actual socket')
       const r=socket.getBoundingClientRect(),p=curve.getPointAtLength(l).matrixTransform(m)
       errors.push(Math.hypot(r.x+r.width/2-p.x,r.y+r.height/2-p.y))
     }
     if(!native&&e.dataset.edgeSource==='source1'&&e.dataset.edgeTarget==='output1')for(let i=15;i<85;i+=2){
       const p=curve.getPointAtLength(len*i/100).matrixTransform(m),x=Math.round(p.x),y=Math.round(p.y)
       if(x<=rect.x||x>=rect.right||y<=rect.y||y>=rect.bottom)continue
       const stack=document.elementsFromPoint(x,y)
       if(document.elementFromPoint(x,y)===curve&&stack[0]===curve&&stack.filter(n=>n.matches('.zgy-gedge__hit')).length===1){native={x,y,id:e.getAttribute('data-insert-edge'),nativeHits:1};break}
     }
   }
   return {paths,errors,native,scrollLeft:v.scrollLeft,scrollTop:v.scrollTop,selected:[...w.querySelectorAll('article[data-node-id][aria-selected="true"]')].map(n=>n.dataset.nodeId).sort()}
  })
  const initialVisual=await geometry();assert.equal(initialVisual.paths.length,150);assert.ok(initialVisual.native,'real initial unique wire not visible');assert.ok(Math.max(...initialVisual.errors)<1.5)
  const path=process.env.STUDIO_WHEEL_PATH||'roundtrip';assert.ok(['roundtrip','clamp'].includes(path))
  const deltas=path==='roundtrip'?[...Array(32).fill(-12),...Array(32).fill(12)]:[-2400,...Array(31).fill(-12),2400,...Array(31).fill(12)]
  const burstSize=Number(process.env.STUDIO_WHEEL_BURST_SIZE||8);assert.ok([2,4,8,16].includes(burstSize))
  const getMetrics=async()=>Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map(m=>[m.name,m.value]))
  const nextFrame=()=>page.evaluate(()=>new Promise(requestAnimationFrame))
  const start=await getMetrics();await page.evaluate(p=>window[p].start(),probe);const wall=performance.now(),commandTimeline=[]
  let sample,negativePhaseBudget,negativePhaseWallMs,dispatchWallMs
  try{
    // Deliberately separate sign phases. Acknowledging CDP commands alone
    // does NOT prove wheel events reached the renderer; the first phase must
    // exhaust its observed real negative budget before any positive dispatch.
    for(const [phase,offset] of [['negative',0],['positive',32]]){
      const phaseDeltas=deltas.slice(offset,offset+32)
      assert.ok(phaseDeltas.every(d=>phase==='negative'?d<0:d>0))
      if(mode==='ordinary'){
        for(const [j,delta] of phaseDeltas.entries()){
          const row={seq:offset+j,phase,delta,sentMs:performance.now()-wall};commandTimeline.push(row)
          await page.mouse.wheel(0,delta);row.ackMs=performance.now()-wall;await nextFrame()
        }
      }else{
        for(let i=0;i<phaseDeltas.length;i+=burstSize){
          await Promise.all(phaseDeltas.slice(i,i+burstSize).map(async(deltaY,j)=>{
            const row={seq:offset+i+j,phase,delta:deltaY,sentMs:performance.now()-wall};commandTimeline.push(row)
            await cdp.send('Input.dispatchMouseEvent',{type:'mouseWheel',x:anchor.x,y:anchor.y,deltaX:0,deltaY});row.ackMs=performance.now()-wall
          }))
          await nextFrame()
        }
      }
      if(phase==='negative'){
        negativePhaseBudget=await page.evaluate(({probe,phaseDeltas,anchor})=>window[probe].finishBudget(phaseDeltas,anchor,5000,false),{probe,phaseDeltas,anchor})
        assert.equal(negativePhaseBudget.complete,true);assert.equal(negativePhaseBudget.positive,0)
        assert.equal(negativePhaseBudget.negative,negativePhaseBudget.expected.negative)
        negativePhaseWallMs=performance.now()-wall
      }
    }
    dispatchWallMs=performance.now()-wall
    sample=await page.evaluate(({probe,deltas,anchor})=>window[probe].finishBudget(deltas,anchor,5000,true),{probe,deltas,anchor})
  }catch(error){const failure=await page.evaluate(p=>{const api=window[p],sample=api.end(),trail=api.finishTrail();return {sample,trail}},probe)
    console.error('WHEEL_BUDGET_FAILURE '+JSON.stringify({path,mode,burstSize,anchor,plannedDeltas:deltas,commandTimeline,negativePhaseBudget,error:String(error),...failure}));throw error}
  const end=await getMetrics()
  const task={}
  for(const k of ['TaskDuration','ScriptDuration','LayoutDuration','RecalcStyleDuration','LayoutCount','RecalcStyleCount'])if(Number.isFinite(start[k])&&Number.isFinite(end[k]))task[k]=(end[k]-start[k])*(k.endsWith('Duration')?1000:1)
  const actual=sample.endCheckpoint.camera,postMetricCamera=await camera(),finalVisual=await geometry()
  let tailSummary
  {
    // Tail is a separate strict check, never included in sample RAF metrics.
    // A later real event makes the sample INVALID, not a passing correction.
    await page.evaluate(p=>window[p].checkpoint('post-original-camera-and-geometry'),probe)
    await page.waitForTimeout(350);await settle()
    const trail=await page.evaluate(p=>window[p].finishTrail(),probe)
    const finalCheckpoint=trail.checkpoints.at(-1),sampleCheckpoint=sample.endCheckpoint
    const noExtra=trail.wheels.length===sample.wheels.length&&trail.handled.length===sample.handled.length&&trail.applied.length===sample.wheels.length
    const sameCamera=finalCheckpoint.camera.style===sampleCheckpoint.camera.style&&postMetricCamera.style===sampleCheckpoint.camera.style
    const sameViewport=JSON.stringify(finalCheckpoint.viewport)===JSON.stringify(sampleCheckpoint.viewport)
    tailSummary={noExtra,sameCamera,sameViewport,checkpoints:trail.checkpoints,wheelCount:trail.wheels.length,handledCount:trail.handled.length,appliedCount:trail.applied.length}
    function oracle(input){
      let s={...current};const px=anchor.x-vp.x,py=anchor.y-vp.y
      for(const e of input){const z=Math.max(.25,Math.min(2.5,s.z*Math.exp(-e.delta*.0015)));if(z!==s.z)s={x:px-(px-s.x)*z/s.z,y:py-(py-s.y)*z/s.z,z}}
      return s
    }
    const chain=trail.handled.map((e,i)=>({serial:e.serial,priorZ:i?trail.handled[i-1].z:current.z,old:e.old,
      expectedZ:Math.max(.25,Math.min(2.5,e.old*Math.exp(-e.delta*.0015))),z:e.z,
      sameEvent:trail.wheels[i]?.serial===e.serial,delta:e.delta,deltaCapture:trail.wheels[i]?.delta,
      applied:trail.applied.find(a=>a.serial===e.serial)??null}))
    // stderr diagnostic is emitted BEFORE strict assertions and survives a
    // failing process; stdout remains the successful benchmark record only.
    if(verboseTail||!noExtra||!sameCamera||!sameViewport)console.error('WHEEL_TAIL_DIAGNOSTIC '+JSON.stringify({path,mode,burstSize,anchor,viewport:vp,current,
      commandTimeline,plannedDeltas:deltas,negativePhaseBudget,negativePhaseWallMs,dispatchWallMs,originalActual:actual,originalObserved:oracle(sample.wheels),wholeObserved:oracle(trail.wheels),
      sampleWheelCount:sample.wheels.length,sampleHandledCount:sample.handled.length,trail,chain,
      intendedDeltaSum:deltas.reduce((a,b)=>a+b,0),sampleDeltaSum:sample.wheels.reduce((a,b)=>a+b.delta,0),wholeDeltaSum:trail.wheels.reduce((a,b)=>a+b.delta,0),
      measuredFrames:sample.frames,originalTask:task,originalWrites:await readFile(audit,'utf8')}))
    assert.ok(noExtra&&sameCamera&&sameViewport,'late wheel/application or camera/viewport drift after budget-complete sample '+JSON.stringify(tailSummary))
    assert.deepEqual(trail.wheels,sample.wheels);assert.deepEqual(trail.handled,sample.handled)
    for(let i=0;i<trail.applied.length;i++){const a=trail.applied[i],h=sample.handled[i];assert.equal(a.serial,h.serial);assert.equal(a.z,h.z);if(h.delta===0){assert.equal(h.z,h.old);assert.equal(a.clamped,true);assert.equal(a.x,h.panX);assert.equal(a.y,h.panY)}}
  }
  assert.ok(sample.wheels.length>0&&sample.handled.length===sample.wheels.length,'actual input was lost/rejected')
  assert.ok(sample.wheels.every(e=>e.trusted&&e.inside&&e.deltaMode===0&&e.x===anchor.x&&e.y===anchor.y),JSON.stringify(sample.wheels))
  assert.ok(sample.handled.every((e,i)=>e.trusted&&e.delta===sample.wheels[i].delta),'unexpected browser handler order')
  assert.equal(sample.unframedWheels,0);assert.equal(sample.unframedHandled,0)
  // Simulate observed events individually, including each clamp. Comparing
  // planned deltas as though all 64 arrived would be false under coalescing.
  const near=(x,y,tol,msg)=>assert.ok(Math.abs(x-y)<=tol,JSON.stringify({x,y,tol,msg}))
  function reduce(input){
    let s={...current}
    const px=anchor.x-vp.x,py=anchor.y-vp.y
    for(const delta of input){const z=Math.max(.25,Math.min(2.5,s.z*Math.exp(-delta*.0015)));if(z!==s.z)s={x:px-(px-s.x)*z/s.z,y:py-(py-s.y)*z/s.z,z}}
    return s
  }
  const intendedFinal=reduce(deltas),observedFinal=reduce(sample.wheels.map(e=>e.delta))
  assert.equal(sample.deliveryBudget.complete,true);assert.equal(sample.deliveryBudget.negative,sample.deliveryBudget.expected.negative);assert.equal(sample.deliveryBudget.positive,sample.deliveryBudget.expected.positive)
  assert.equal(sample.deliveryBudget.zeroEvents,sample.wheels.filter(e=>e.delta===0).length)
  near(actual.z,intendedFinal.z,.00001,'complete planned sign-run budget scale');near(actual.x,intendedFinal.x,.1,'complete planned sign-run budget anchored pan x');near(actual.y,intendedFinal.y,.1,'complete planned sign-run budget anchored pan y')
  near(actual.z,observedFinal.z,.00001,'actual scale follows each real event');near(actual.x,observedFinal.x,.1,'anchored pan x');near(actual.y,observedFinal.y,.1,'anchored pan y')
  for(const e of sample.handled){near(e.z,Math.max(.25,Math.min(2.5,e.old*Math.exp(-e.delta*.0015))),1e-10,'individual clamp');near(e.px,anchor.x-vp.x,.01,'actual anchor x');near(e.py,anchor.y-vp.y,.01,'actual anchor y')}
  for(let i=1;i<sample.handled.length;i++)near(sample.handled[i].old,sample.handled[i-1].z,1e-10,'exact handler state continuity')
  assert.deepEqual(finalVisual.paths,initialVisual.paths);assert.equal(sample.pathChanges,0)
  assert.equal(sample.heightReads,0);assert.equal(sample.nodeRectReads,0);assert.equal(sample.graphScans,0)
  assert.ok(Math.max(...finalVisual.errors)<1.5);assert.ok(finalVisual.native,'real final unique wire not visible')
  assert.equal(finalVisual.scrollLeft,initialVisual.scrollLeft);assert.equal(finalVisual.scrollTop,initialVisual.scrollTop);assert.deepEqual(finalVisual.selected,initialVisual.selected)
  assert.deepEqual(requests.slice(beforeRequests),[]);assert.equal(await readFile(audit,'utf8'),'');assert.equal(await readFile(draft,'utf8'),beforeGraph);assert.deepEqual(errors,[])
  const frameHistogram={}
  for(const f of sample.frames)frameHistogram[f.eventCount]=(frameHistogram[f.eventCount]||0)+1
  const effectiveFrameHistogram={}
  const changed=sample.handled.filter(e=>e.z!==e.old).length
  let at=0
  for(const f of sample.frames){const n=sample.handled.slice(at,at+f.handledCount).filter(e=>e.z!==e.old).length;at+=f.handledCount;effectiveFrameHistogram[n]=(effectiveFrameHistogram[n]||0)+1}
  const multiEventFrames=sample.frames.filter(f=>f.eventCount>1).length,multiEffectiveFrames=Object.entries(effectiveFrameHistogram).filter(([n])=>Number(n)>1).reduce((s,[,v])=>s+v,0)
  const deliveredExact=sample.wheels.length===64&&sample.wheels.every((e,i)=>e.delta===deltas[i])
  console.log(JSON.stringify({purpose:'real sign-separated wheel-delivery diagnosis only; strict phase barrier, not an exact continuous wheel gesture; sampled RAF not physical paint; no camera optimization',mode,path,burstSize,browser:browser.version(),os:platform(),cpu:cpus()[0]?.model,viewport:vp,anchor,plannedInputs:deltas.length,actualTrustedInputs:sample.wheels.length,deliveredExact,plannedDeltas:deltas,signPhaseBarrier:true,negativePhaseBudget,negativePhaseWallMs,zeroTrustedEvents:sample.deliveryBudget.zeroEvents,actualDeltaSum:sample.wheels.reduce((s,e)=>s+e.delta,0),changedEvents:changed,multiEventFrames,multiEffectiveFrames,frameHistogram,effectiveFrameHistogram,current,intendedFinal,observedFinal,actual,dispatchWallMs,tailSummary,metrics:sample,cdp:task,taskPerRealInputMs:task.TaskDuration/sample.wheels.length,taskPerFrameMs:task.TaskDuration/Math.max(1,sample.frameCount),initialNative:initialVisual.native,finalNative:finalVisual.native,initialWorstEndpointError:Math.max(...initialVisual.errors),finalWorstEndpointError:Math.max(...finalVisual.errors),atomicDraftWrites:0,interpretation:multiEffectiveFrames?'multiple effective wheel events observed in sampled frames; quantify any rendering overhead before proposing coalescing':'no multi-effective-wheel frame observed; do not infer a benefit from sending CDP commands concurrently'},null,2))
 }finally{
  if(browser)await browser.close()
  if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}
  await rm(temp,{force:true,recursive:true})
 }
}
