// Manual Windows ephemeral runner ONLY. Actual unchanged fixed EXE WebView2
// with process-scoped diagnostics; no production flags, IPC, signing or update.
// CDP events/RAF are renderer measurements, not OS mouse-to-photon latency.
import assert from 'node:assert/strict'
import {spawn,execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {createServer} from 'node:net'
import {mkdir,readFile,writeFile,readdir,realpath,lstat,mkdtemp} from 'node:fs/promises'
import {createHash} from 'node:crypto'
import {join,resolve,relative,isAbsolute} from 'node:path'
import {cpus,platform,release} from 'node:os'
import {chromium} from '@playwright/test'
const sleep=ms=>new Promise(r=>setTimeout(r,ms))
let stage='preconditions',outputChecked=false
// Failure reports contain only fixed stage/codes and counts. Never serialize
// a caught Error, command output, path, process/port ID, address or URL.
class ProbeFailure extends Error {constructor(code){super(code);this.code=code}}
const observations={polls:0,maxListenerRows:0,ownedWebViews:null,processExited:null,cleanupFailed:false,finalTreeUnavailable:false}
const fail=code=>{throw new ProbeFailure(code)}
const viewIds=tree=>new Set(tree.filter(p=>String(p.Name).toLowerCase()==='msedgewebview2.exe').map(p=>p.ProcessId))
function requireThat(ok,msg){if(!ok)throw Error(msg)}
const sha=b=>createHash('sha256').update(b).digest('hex')
const checkTimeout=async(fn,ms,label)=>{const end=Date.now()+ms;while(Date.now()<end){const value=await fn();if(value)return value;await sleep(250)}throw label instanceof ProbeFailure?label:Error(label)}
const root=resolve(process.env.STUDIO_FIXED_DIAGNOSTIC_ROOT||'.'),out=resolve(process.env.STUDIO_FIXED_DIAGNOSTIC_OUT||'.')
const order=process.env.STUDIO_FIXED_DIAGNOSTIC_ORDER||'',calibrationPath=process.env.STUDIO_FIXED_DIAGNOSTIC_CALIBRATION
const marker='.native-gesture-diagnostic-ci'
const below=(dir,path)=>{const r=relative(dir,path);return r!==''&&!r.startsWith('..')&&!isAbsolute(r)}
const app=join(root,'launchers/windows/native/ZgyWorkflowStudio.exe'),dist=join(root,'desktop/web/dist'),config=join(root,'config','workflow_studio'),drafts=join(config,'web_graph'),nativeDraft=join(drafts,'maya-fbx','workspace.json')
const expectedShellSha='dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366'
const ps=script=>execFileSync('powershell.exe',['-NoProfile','-NonInteractive','-Command',script],{encoding:'utf8',windowsHide:true,timeout:12000,stdio:['ignore','pipe','ignore']}).trim()
function ownTree(pid){
 const json=ps("Get-CimInstance Win32_Process -ErrorAction Stop | Select-Object ProcessId,ParentProcessId,Name | ConvertTo-Json -Compress")
 const rows=JSON.parse(json),all=Array.isArray(rows)?rows:[rows],ids=new Set([pid])
 let growing=true;while(growing){growing=false;for(const p of all)if(ids.has(p.ParentProcessId)&&!ids.has(p.ProcessId)){ids.add(p.ProcessId);growing=true}}
 return all.filter(p=>ids.has(p.ProcessId))
}
function listeners(port){
 try{
   // An empty match is expected, but a failed query must never look like
   // "no listener". Return only rows for the single reserved port.
   const raw=ps("$ErrorActionPreference='Stop'; $rows=@(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object LocalPort -EQ "+port+" | Select-Object LocalAddress,OwningProcess); ConvertTo-Json -InputObject $rows -Compress")
   const rows=JSON.parse(raw)
   if(!Array.isArray(rows)||!rows.every(r=>typeof r?.LocalAddress==='string'&&Number.isInteger(r.OwningProcess)))fail('SOCKET_PROBE_ERROR')
   return rows
 }catch{fail('SOCKET_PROBE_ERROR')}
}
function checkedListener(port,pid){
 const rows=listeners(port)
 observations.maxListenerRows=Math.max(observations.maxListenerRows,rows.length)
 if(!rows.length)return false
 // The ephemeral debugger has full renderer access. Fail before attachment
 // if unexpectedly exposed or owned by any other process.
 if(!rows.every(r=>['127.0.0.1','::1'].includes(r.LocalAddress)))fail('NON_LOOPBACK')
 let ids
 try{ids=viewIds(ownTree(pid))}catch{fail('TREE_PROBE_ERROR')}
 observations.ownedWebViews=ids.size
 if(!rows.every(r=>ids.has(r.OwningProcess)))fail('WRONG_OWNER')
 return true
}
async function freePort(){
 const s=createServer();await new Promise((yes,no)=>{s.once('error',no);s.listen(0,'127.0.0.1',yes)})
 const p=s.address().port;await new Promise((yes,no)=>s.close(e=>e?no(e):yes()));return p
}
function waitExit(proc,ms){
 if(proc.exitCode!==null||proc.signalCode!==null)return Promise.resolve(true)
 return new Promise(resolve=>{const onExit=()=>{clearTimeout(t);resolve(true)};const t=setTimeout(()=>{proc.removeListener('exit',onExit);resolve(false)},ms);proc.once('exit',onExit)})
}
async function closeShell(proc,port){
 if(proc&&(proc.exitCode===null&&proc.signalCode===null)){
   try{ps("$p=Get-Process -Id "+proc.pid+" -ErrorAction SilentlyContinue;if($p){[void]$p.CloseMainWindow()}")}catch{}
   if(!await waitExit(proc,12000)){
     // Only the exact process spawned by this diagnostic and its children.
     // Never terminate all Edge/WebView2 by image name.
     requireThat(proc.exitCode===null&&proc.signalCode===null,'owned process changed during cleanup')
     try{execFileSync('taskkill.exe',['/PID',String(proc.pid),'/T','/F'],{stdio:'ignore',windowsHide:true,timeout:12000})}catch{}
     requireThat(await waitExit(proc,6000),'owned fixed shell did not exit')
     throw Error('normal native close failed; owned process tree retired')
   }
 }
 if(port)await checkTimeout(()=>listeners(port).length===0,10000,'owned CDP listener did not retire')
 if(proc)requireThat(proc.exitCode===0,'fixed shell ended without normal success')
}
async function treeHash(dir){
 const rows=[]
 async function visit(path){
   for(const name of (await readdir(path)).sort()){
     const file=join(path,name),st=await lstat(file);requireThat(!st.isSymbolicLink(),'resource tree link not permitted')
     if(st.isDirectory())await visit(file);else {requireThat(st.isFile(),'nonregular resource');rows.push([relative(dir,file).replaceAll('\\','/'),sha(await readFile(file))])}
   }
 }
 await visit(dir);return sha(JSON.stringify(rows))
}
const coreVersion=async()=>{const s=await readFile(join(root,'workflow_studio/version.py'),'utf8'),m=s.match(/^__version__ = "([^"]+)"\s*$/m);requireThat(m,'core version unavailable');return m[1]}
async function fixture(){
 const model=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const graph={schema:2,name:'固定壳交互诊断 · 合成图',nodes:[],edges:[],composites:[]}
 const counts={source:11,output:29,frames:29,result:31},visible={source0:[0,0],output0:[400,0],source1:[0,250],output1:[400,250]}
 for(const row of model.nodes)for(let i=0;i<counts[row.id];i++){
   const id=row.id+i,k=graph.nodes.length,[x,y]=visible[id]||[k%10*350,560+Math.floor(k/10)*220]
   graph.nodes.push({...row,id,x,y})
 }
 const bind=(source,port,target)=>graph.edges.push({source,output:port,target,input:port})
 for(let i=0;i<29;i++){if(i)bind('source'+i%11,'scene','output'+i);bind('source'+i%11,'scene','frames'+i)}
 for(let i=0;i<31;i++){bind('source'+i%11,'scene','result'+i);bind('output'+i%29,'destination','result'+i);bind('frames'+i%29,'timeline','result'+i)}
 assert.equal(graph.nodes.length,100);assert.equal(graph.edges.length,150)
 return {schema:3,graph,layout:{groups:[],notes:[]},executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[]}
}
async function seed(file,doc){
 await mkdir(resolve(file,'..'),{recursive:true})
 // Fresh archive / isolated arm only. Never replace an existing draft.
 await writeFile(file,JSON.stringify(doc),{flag:'wx'})
}
async function identity(page,version){
 try{
   const u=new URL(page.url());if(u.protocol!=='http:'||u.hostname!=='127.0.0.1'||u.pathname!=='/'||u.search||u.hash)return null
   const info=await page.evaluate(()=>{
     const meta=n=>document.querySelector('meta[name="'+n+'"]')?.content
     const v=document.querySelector('.viewport'),w=document.querySelector('.workspace'),r=v?.getBoundingClientRect()
     return {hasSession:Boolean(meta('studio-session')),core:meta('studio-core-version'),product:meta('studio-product-version'),
       kit:meta('studio-ui-kit-version'),host:meta('studio-host'),resource:meta('studio-resource-status')||'project',manifest:Boolean(meta('studio-resource-manifest')),
       execution:Boolean(meta('studio-execution')),owner:Boolean(meta('studio-owner-dev')),durable:Boolean(meta('studio-durable-gestures')),
       manager:Boolean(meta('studio-native-resource-manager')),nodes:document.querySelectorAll('article[data-node-id]').length,
       edges:document.querySelectorAll('svg.wires .zgy-gedge').length,ready:Boolean(document.querySelector('.statusbar')?.textContent?.includes('本机工作流基座已连接')),
       theme:document.querySelector('[data-zgy-theme]')?.getAttribute('data-zgy-theme'),quality:document.querySelector('[data-zgy-quality]')?.getAttribute('data-zgy-quality')||null,
       controls:{theme:document.querySelector('[aria-label="界面主题"]')?.textContent||'',quality:document.querySelector('[aria-label="界面画质"]')?.textContent||''},
       visible:document.visibilityState==='visible',focused:document.hasFocus(),screen:[screen.width,screen.height],
       window:[innerWidth,innerHeight],dpr:devicePixelRatio,viewport:r?{x:r.x,y:r.y,width:r.width,height:r.height}:null,camera:w?.style.transform}
   })
   if(!info.hasSession||info.core!==version||info.product!==version||info.host!=='local-project'||info.manifest||info.execution||info.owner||info.durable||info.manager||
      !info.kit||!info.ready||!info.visible||info.nodes!==100||info.edges!==150||!info.viewport||!info.viewport.width||!info.viewport.height)return null
   return info
 }catch{return null}
}
async function selectExactPage(browser,version){
 return checkTimeout(async()=>{
   const valid=[]
   for(const context of browser.contexts())for(const page of context.pages()){
      const info=await identity(page,version);if(info)valid.push({page,info})
   }
   requireThat(valid.length<=1,'multiple eligible WebView2 pages; refusing ambiguous target')
   return valid[0]||false
 },26000,'fixed shell did not expose exact visible project target')
}
const settle=page=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const button=(page,name)=>page.getByRole('button',{name,exact:true})
const node=(page,id)=>page.locator('article[data-node-id="'+id+'"]'),header=(page,id)=>node(page,id).locator('.zgy-gnode__header')
const port=(page,id,d,name='scene')=>node(page,id).locator('[data-port-direction="'+d+'"][data-port-id="'+name+'"] button')
const camera=page=>page.locator('.workspace').evaluate(e=>e.style.transform)
const near=(a,b,t=1.5)=>requireThat(Math.abs(a-b)<t,'physical final geometry mismatch')
function comparable(a,b){
 for(const k of ['window','dpr','viewport','camera','theme','quality','controls','kit','core','product','resource','visible','focused'])assert.deepEqual(a[k],b[k],k+' comparison is not equivalent')
}
async function fit(page){await button(page,'适应画布').click();await settle(page)}
async function point(loc){
 const r=await loc.boundingBox();requireThat(r,'missing real target')
 const p={x:Math.round(r.x+r.width*.4),y:Math.round(r.y+r.height*.5)}
 requireThat(await loc.evaluate((el,q)=>el.contains(document.elementFromPoint(q.x,q.y)),p),'physical target occluded')
 return p
}
async function blank(page){
 return page.locator('.viewport').evaluate(v=>{const r=v.getBoundingClientRect();for(let y=r.top+30;y<r.bottom-30;y+=21)for(let x=r.left+30;x<r.right-30;x+=19)if(document.elementFromPoint(x,y)===v)return{x,y};throw Error('no actual blank canvas')})
}
async function readInputStudy(page,cdp,{name,selector,attribute,points,eventType},dispatch){
 // Same test-only observers in both environments. First mutation callback
 // and first RAF observing changed projection are distinct measurements.
 // No per-frame hooks in the shipped bundle; no smoke-readiness substitution.
 const metric=async()=>1000*(await cdp.send('Performance.getMetrics')).metrics.find(m=>m.name==='TaskDuration').value
 const start=await metric()
 await page.evaluate(({selector,attribute,eventType})=>{
   const value=()=>document.querySelector(selector)?.getAttribute(attribute)||null
   const sample={base:value(),firstInput:null,firstMutation:null,firstRAF:null,prev:null,frames:[],inputs:[],active:true,raf:null}
   const watcher=new MutationObserver(()=>{if(sample.firstInput!==null&&sample.firstMutation===null&&value()!==sample.base)sample.firstMutation=performance.now()-sample.firstInput})
   const target=document.querySelector(selector)
   if(target)watcher.observe(target,{attributes:true,attributeFilter:[attribute]})
   else watcher.observe(document.querySelector('.viewport'),{childList:true,subtree:true,attributes:true,attributeFilter:[attribute]})
   const onInput=e=>{if(e.isTrusted){const t=performance.now();sample.firstInput??=t;sample.inputs.push({x:e.clientX,y:e.clientY,buttons:e.buttons,alt:e.altKey,delta:e.type==='wheel'?e.deltaY:null})}}
   window.addEventListener(eventType,onInput,true)
   const tick=t=>{if(!sample.active)return;if(sample.prev!==null)sample.frames.push(t-sample.prev);sample.prev=t;if(sample.firstInput!==null&&sample.firstRAF===null&&value()!==sample.base)sample.firstRAF=performance.now()-sample.firstInput;sample.raf=requestAnimationFrame(tick)}
   sample.raf=requestAnimationFrame(tick);window.__fixedResearchSampler={sample,watcher,onInput,eventType}
 },{selector,attribute,eventType})
 try{await dispatch();await settle(page)}catch(error){await page.evaluate(()=>{const x=window.__fixedResearchSampler;if(x){x.sample.active=false;cancelAnimationFrame(x.sample.raf);x.watcher.disconnect();window.removeEventListener(x.eventType,x.onInput,true);delete window.__fixedResearchSampler}}).catch(()=>{});throw error}
 const result=await page.evaluate(()=>{
   const {sample:s,watcher,onInput,eventType}=window.__fixedResearchSampler;s.active=false;cancelAnimationFrame(s.raf);watcher.disconnect();window.removeEventListener(eventType,onInput,true);delete window.__fixedResearchSampler
   const p=(v,q)=>v.length?[...v].sort((a,b)=>a-b)[Math.ceil(v.length*q)-1]:null
   return {firstEffectiveMutationMs:s.firstMutation,firstChangedSampledRAFMs:s.firstRAF,frames:s.frames.length,rafP50:p(s.frames,.5),rafP95:p(s.frames,.95),rafMax:p(s.frames,1),inputs:s.inputs}
 })
 const taskMs=await metric()-start
 requireThat(result.inputs.length===points.length,'not all expected trusted CDP input events arrived')
 requireThat(result.frames>=10&&Number.isFinite(result.firstEffectiveMutationMs)&&Number.isFinite(result.firstChangedSampledRAFMs),'no observable effective motion/RAF')
 // Match actual trusted CSS coordinates, buttons, modifier and wheel delta.
 for(let i=0;i<points.length;i++){const a=result.inputs[i],p=points[i];near(a.x,p.x,.8);near(a.y,p.y,.8);assert.equal(a.buttons,p.buttons);assert.equal(a.alt,p.alt);if(p.delta!==undefined)near(a.delta,p.delta,.1)}
 return {name,points,taskMs,...result}
}
const lineSelector=e=>'[data-edge-source="'+e.source+'"][data-edge-output="'+e.output+'"][data-edge-target="'+e.target+'"][data-edge-input="'+e.input+'"]'
const action=r=>r.url().endsWith('/api/authoring')?r.request().postDataJSON()?.action:''
async function runGestures(page,browser,version,draft,seedDoc,calibration,screenshotPath){
 await page.bringToFront();await fit(page);const info=await identity(page,version);requireThat(info,'project identity changed')
 if(calibration)comparable(info,calibration)
 // Native shell and headed Edge must use the same actual camera/viewport
 // and unmodified resource. Any divergence invalidates a numerical pair.
 const cdp=await page.context().newCDPSession(page);await cdp.send('Performance.enable')
 const ver=await cdp.send('Browser.getVersion')
 const observed=[],errors=[]
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))observed.push(r.postDataJSON()?.action)})
 page.on('pageerror',()=>errors.push('pageerror'))
 const read=()=>readFile(draft,'utf8'),base=await read()
 const results=[],wait=a=>page.waitForResponse(r=>action(r)===a),mut=()=>observed.filter(a=>['edit','layout','undo','redo','gesture-commit'].includes(a))
 const dragPoints=(p,buttons,alt=false)=>Array.from({length:64},(_,i)=>({x:p.x+i+1,y:p.y+Math.round((i+1)*26/64),buttons,alt}))
 const deliver=async(points,wheel=false)=>{for(const p of points){if(wheel)await page.mouse.wheel(0,p.delta);else await page.mouse.move(p.x,p.y);await page.evaluate(()=>new Promise(requestAnimationFrame))}}
 // Single actual node drag -> one persisted gesture, independent proof/load,
 // then undo. RAF sample covers only held physical CDP pointer delivery.
 const h=header(page,'source0');await h.click();await settle(page)
 let p=await point(h),r=await h.boundingBox(),pts=dragPoints(p,1)
 await page.mouse.move(p.x,p.y);await page.mouse.down()
 results.push(await readInputStudy(page,cdp,{name:'node-drag',selector:'article[data-node-id="source0"]',attribute:'style',points:pts,eventType:'pointermove'},()=>deliver(pts)))
 const live=await h.boundingBox();near(live.x-r.x,64);near(live.y-r.y,26);assert.equal(await read(),base);assert.deepEqual(mut(),[])
 const c=wait('gesture-commit'),proof=wait('gesture-receipt'),load=wait('load');await page.mouse.up()
 const [cr,pr,lr]=await Promise.all([c,proof,load]);for(const res of [cr,pr,lr])requireThat(res.status()===200,'actual gesture receipt failed')
 const req=cr.request().postDataJSON(),ack=await cr.json(),checked=await pr.json(),loaded=await lr.json()
 assert.deepEqual(req.operation.ids,['source0']);assert.equal(req.operation.kind,'translate');assert.deepEqual(ack,checked);assert.deepEqual({...pr.request().postDataJSON(),action:'gesture-commit'},req);assert.equal(loaded.revision,ack.revision)
 const saved=JSON.parse(await read());assert.deepEqual(saved.graph,loaded.graph);assert.deepEqual(saved.layout,seedDoc.layout)
 const beforeNode=seedDoc.graph.nodes.find(n=>n.id==='source0'),afterNode=saved.graph.nodes.find(n=>n.id==='source0')
 near(afterNode.x-beforeNode.x,req.operation.dx,.01);near(afterNode.y-beforeNode.y,req.operation.dy,.01);assert.deepEqual(saved.graph.edges,seedDoc.graph.edges)
 assert.deepEqual(saved.graph.nodes.filter(n=>n.id!=='source0'),seedDoc.graph.nodes.filter(n=>n.id!=='source0'))
 await settle(page)
 const undo=wait('undo');await button(page,'撤销').click();requireThat((await undo).status()===200,'undo failed');await settle(page)
 assert.deepEqual(JSON.parse(await read()).graph,seedDoc.graph);assert.deepEqual(mut(),['gesture-commit','undo'])
 const checkpoint=await read(),count=observed.length
 // Camera-only from identical fit; no graph or history writes.
 await fit(page);const panBefore=await camera(page);p=await blank(page);pts=dragPoints(p,4)
 await page.mouse.move(p.x,p.y);await page.mouse.down({button:'middle'})
 results.push(await readInputStudy(page,cdp,{name:'middle-pan',selector:'.workspace',attribute:'style',points:pts,eventType:'pointermove'},()=>deliver(pts)))
 await page.mouse.up({button:'middle'});await settle(page)
 const matrix=await page.evaluate(()=>{const x=new DOMMatrix(document.querySelector('.workspace').style.transform);return[x.e,x.f]})
 const prior=await page.evaluate(v=>{const x=new DOMMatrix(v);return[x.e,x.f]},panBefore)
 near(matrix[0]-prior[0],64);near(matrix[1]-prior[1],26);assert.equal(await read(),checkpoint)
 await fit(page);const vp=await page.locator('.viewport').boundingBox();p={x:Math.round(vp.x+vp.width*.55),y:Math.round(vp.y+vp.height*.45)}
 await page.mouse.move(p.x,p.y);const z0=await page.locator('.workspace').evaluate(el=>new DOMMatrix(el.style.transform).a)
 pts=Array.from({length:32},(_,i)=>({...p,buttons:0,alt:false,delta:i<16?-15:15}))
 let peak
 results.push(await readInputStudy(page,cdp,{name:'wheel-zoom',selector:'.workspace',attribute:'style',points:pts,eventType:'wheel'},async()=>{
  for(let i=0;i<pts.length;i++){await deliver([pts[i]]);if(i===15)peak=await page.locator('.workspace').evaluate(el=>new DOMMatrix(el.style.transform).a)}
 }))
 requireThat(peak>z0,'no actual zoom');assert.equal(await read(),checkpoint)
 // Alt held actual connected input -> another empty input, preview only;
 // Escape cancels without a CAS. The old exact SVG line stays present.
 await fit(page);const old={source:'source1',output:'scene',target:'output1',input:'scene'},oldPath=page.locator(lineSelector(old)+' .zgy-gedge__hit')
 requireThat(await oldPath.count()===1,'old connected edge unavailable')
 const oldD=await oldPath.getAttribute('d'),a=await point(port(page,'output1','input')),b=await point(port(page,'output0','input'))
 // Interpolated CSS points are logged and compared exactly. Use a short
 // horizontal arc to obtain distinct points at the native fit scale.
 pts=Array.from({length:64},(_,i)=>{const f=(i+1)/64;return{x:Math.round(a.x+(b.x-a.x)*f+64*Math.sin(Math.PI*f)),y:Math.round(a.y+(b.y-a.y)*f),buttons:1,alt:true}})
 // Keep the measured native CDP sequence distinct even at fractional fit.
 for(let i=0;i<pts.length-1;i++){const last=i?pts[i-1]:a;if(pts[i].x===last.x&&pts[i].y===last.y)pts[i].x++}
 if(pts.at(-1).x===pts.at(-2).x&&pts.at(-1).y===pts.at(-2).y)pts.at(-2).x++
 for(let i=0;i<pts.length;i++){const last=i?pts[i-1]:a;requireThat(pts[i].x!==last.x||pts[i].y!==last.y,'duplicate actual input point')}
 near(pts.at(-1).x,b.x,.1);near(pts.at(-1).y,b.y,.1)
 await page.keyboard.down('Alt');await page.mouse.move(a.x,a.y);await page.mouse.down()
 results.push(await readInputStudy(page,cdp,{name:'alt-move-target-cancel',selector:'[data-wire-preview] path',attribute:'d',points:pts,eventType:'pointermove'},()=>deliver(pts)))
 requireThat(await oldPath.getAttribute('d')===oldD&&await page.locator('[data-wire-preview]').count()===1,'old wire or preview changed unexpectedly')
 await page.keyboard.press('Escape');await page.mouse.up();await page.keyboard.up('Alt');await settle(page)
 assert.equal(await page.locator('[data-wire-preview]').count(),0);assert.equal(await page.locator('.wire-panel').count(),0);assert.equal(await oldPath.getAttribute('d'),oldD)
 assert.equal(await read(),checkpoint);assert.equal(observed.length,count);assert.deepEqual(errors,[])
 // CDP screenshot is web surface evidence only, not desktop composition.
 await page.screenshot({path:screenshotPath})
 return {identity:info,runtime:{product:ver.product,revision:ver.revision,protocolVersion:ver.protocolVersion},browserVersion:browser.version(),results,checks:{commits:1,undo:1,otherWrites:0,finalEdges:150}}
}
async function nativeArm(version,doc,calibration,smoke=false){
 let proc,browser,port,primary
 try{
  await seed(nativeDraft,doc);port=await freePort();if(listeners(port).length)fail('PORT_IN_USE')
  const userData=await mkdtemp(join(root,'diagnostic-webview-'))
  stage='native launch'
  const env={...process.env,WEBVIEW2_USER_DATA_FOLDER:userData,WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS:'--remote-debugging-address=127.0.0.1 --remote-debugging-port='+port}
  delete env.WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER
  proc=spawn(app,['--project-authoring'],{cwd:root,stdio:'ignore',windowsHide:false,env})
  await once(proc,'spawn')
  stage='native owned loopback CDP listener'
  await checkTimeout(()=>{
   observations.polls++
   if(proc.exitCode!==null||proc.signalCode!==null)fail('PROCESS_EXIT')
   return checkedListener(port,proc.pid)
  },25000,new ProbeFailure('NO_LISTENER'))
  stage='native CDP exact target'
  browser=await chromium.connectOverCDP('http://127.0.0.1:'+port,{timeout:10000})
  const {page}=await selectExactPage(browser,version)
  requireThat(checkedListener(port,proc.pid),'CDP owner changed')
  await page.bringToFront();await fit(page)
  const info=await identity(page,version);requireThat(info,'fixed project identity mismatch')
  if(smoke){await page.screenshot({path:join(out,'fixed-attach.png')});return {identity:info,attach:true,verifiedShellSha:expectedShellSha}}
  stage='native fixed shell gestures'
  const report=await runGestures(page,browser,version,nativeDraft,doc,calibration,join(out,'fixed-webview.png'))
  requireThat(checkedListener(port,proc.pid),'native listener changed during measurement');return report
 }catch(error){
  primary=error
  if(proc){observations.processExited=proc.exitCode!==null||proc.signalCode!==null
   // Only a terminal, pre-attachment snapshot, never part of a gesture or
   // a substitute for positive, per-listener ownership verification.
   if(!observations.processExited&&stage==='native owned loopback CDP listener'&&observations.ownedWebViews===null){
    try{observations.ownedWebViews=viewIds(ownTree(proc.pid)).size}catch{observations.finalTreeUnavailable=true}
   }
  }
  throw error
 }finally{
  try{if(proc)await closeShell(proc,port)}catch{
   observations.cleanupFailed=true
   if(!primary)fail('CLEANUP_FAILURE')
  }finally{if(browser)await browser.close().catch(()=>{})}
 }
}
async function edgeArm(version,doc,calibration){
 let proc,browser
 const edgeRoot=await mkdtemp(join(root,'diagnostic-edge-')),edgeDraft=join(edgeRoot,'drafts','maya-fbx','workspace.json')
 try{
  await seed(edgeDraft,doc)
  // Identical archived read-only project assets; separate synthetic drafts.
  const status=calibration.resource==='project'?'None':JSON.stringify(calibration.resource)
  requireThat(['project','publisher_unconfigured','publisher_invalid','verification_unavailable','project_requested','readiness_rollback'].includes(calibration.resource),'unknown fixed resource mode')
  stage='Edge local authoring service'
  const py=join(root,'.venv','Scripts','python.exe')
  proc=spawn(py,['-I','-S','-B','-u','-c',`import sys
sys.path.insert(0,sys.argv[1])
from launch_web_studio import server_for
s=server_for(sys.argv[2],sys.argv[3],module_directory=sys.argv[4],native_project=True,resource_deployment_status=${status})
print("READY",s.server_port,flush=True)
s.serve_forever()`,root,dist,join(edgeRoot,'drafts'),join(edgeRoot,'modules')],{cwd:root,stdio:['ignore','pipe','ignore'],windowsHide:true})
  const webPort=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('isolated Edge sidecar timeout')),15000);proc.stdout.on('data',b=>{const m=String(b).match(/READY (\d+)/);if(m){clearTimeout(t);yes(Number(m[1]))}});proc.once('error',no);proc.once('exit',()=>no(Error('isolated Edge sidecar exited')))})
  stage='headed Edge comparison'
  browser=await chromium.launch({channel:'msedge',headless:false})
  const context=await browser.newContext({viewport:{width:calibration.window[0],height:calibration.window[1]},deviceScaleFactor:calibration.dpr})
  const page=await context.newPage();page.setDefaultTimeout(15000);await page.goto('http://127.0.0.1:'+webPort+'/')
  await checkTimeout(()=>identity(page,version),20000,'Edge could not show matching graph')
  return await runGestures(page,browser,version,edgeDraft,doc,calibration,join(out,'edge-webview.png'))
 }finally{
  if(browser)await browser.close().catch(()=>{})
  if(proc&&proc.exitCode===null&&proc.signalCode===null){proc.kill();requireThat(await waitExit(proc,6000),'owned Edge sidecar did not exit')}
 }
}
try{
 requireThat(platform()==='win32'&&process.env.GITHUB_ACTIONS==='true'&&process.env.RUNNER_TEMP,'manual ephemeral Windows Actions runner only')
 const temp=await realpath(process.env.RUNNER_TEMP),realRoot=await realpath(root)
 requireThat(below(temp,realRoot)&&below(temp,out)&&await readFile(join(realRoot,marker),'utf8')==='isolated-native-gesture-ci','isolated archive marker missing')
 requireThat(['smoke','native-first','edge-first'].includes(order),'invalid diagnostic order')
 await mkdir(out,{recursive:true})
 requireThat(below(temp,await realpath(out)),'diagnostic output escaped runner');outputChecked=true
 const info=JSON.parse(await readFile(join(root,'launchers/windows/native/BUILD_INFO.json'),'utf8'))
 requireThat(info.shell_version==='0.1.51-dev'&&info.sha256===expectedShellSha&&sha(await readFile(app))===expectedShellSha,'fixed shell provenance mismatch')
 const version=await coreVersion(),resourceHash=await treeHash(dist),doc=await fixture()
 const context={shellVersion:info.shell_version,shellSha256:expectedShellSha,core:version,resourceHash,graphHash:sha(JSON.stringify(doc.graph)),host:{os:platform(),release:release(),cpu:cpus()[0]?.model,logicalCpus:cpus().length},
   interpretation:'CDP trusted renderer events and sampled RAF only; Win32 SendInput/physical desktop latency blocked: interactive desktop and foreground window input proof not implemented.'}
 if(order==='smoke'){
  const result=await nativeArm(version,doc,null,true)
  requireThat(sha(await readFile(app))===expectedShellSha&&await treeHash(dist)===resourceHash,'fixed artifact or resource bytes changed')
  await writeFile(join(out,'calibration.json'),JSON.stringify({...context,...result},null,2))
 }else{
  requireThat(calibrationPath&&below(temp,await realpath(calibrationPath)),'calibration outside isolated runner')
  const calibration=JSON.parse(await readFile(calibrationPath,'utf8'))
  requireThat(calibration.attach===true&&calibration.shellSha256===expectedShellSha&&calibration.core===version&&calibration.resourceHash===resourceHash&&calibration.graphHash===context.graphHash,'calibration identity changed')
  let native,edge
  if(order==='native-first'){native=await nativeArm(version,doc,calibration.identity);edge=await edgeArm(version,doc,calibration.identity)}
  else {edge=await edgeArm(version,doc,calibration.identity);native=await nativeArm(version,doc,calibration.identity)}
  comparable(native.identity,edge.identity)
  for(let i=0;i<native.results.length;i++){assert.equal(native.results[i].name,edge.results[i].name);assert.deepEqual(native.results[i].points,edge.results[i].points)}
  requireThat(sha(await readFile(app))===expectedShellSha&&await treeHash(dist)===resourceHash,'fixed artifact or resource bytes changed')
  await writeFile(join(out,'pair.json'),JSON.stringify({...context,order,native,edge},null,2))
  const metrics=arm=>arm.results.map(({name,firstEffectiveMutationMs,firstChangedSampledRAFMs,rafP95,taskMs})=>({name,firstEffectiveMutationMs,firstChangedSampledRAFMs,rafP95,taskMs}))
  console.log('Matched renderer samples '+JSON.stringify({order,native:metrics(native),edge:metrics(edge)}))
 }
 console.log('PASS fixed-shell diagnostic '+order+' (renderer only)')
}catch(error){
 // Do not log arbitrary CDP/frontend error strings, URL, session token,
 // WebSocket address, user paths, or screenshot of a non-target window.
 const report={stage,code:error instanceof ProbeFailure?error.code:'DIAGNOSTIC_ERROR',...observations}
 console.error('BLOCKED fixed-shell diagnostic '+JSON.stringify(report)+'; no latency result')
 if(outputChecked)await writeFile(join(out,'blocked.json'),JSON.stringify(report,null,2),{flag:'wx'}).catch(()=>{})
 process.exitCode=1
}
