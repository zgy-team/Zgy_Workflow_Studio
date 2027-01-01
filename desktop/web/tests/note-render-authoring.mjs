// Real physical pointer+actual authoring. No instrumentation for timing unless
// explicitly using the research bundle+probe. Alternate baseline/candidate
// builds with the same env; compare printed viewport/camera/input points first.
// STUDIO_NOTE_DIST=... STUDIO_NOTE_COUNT=5|32|64 STUDIO_NOTE_MODE=bench|qa
// STUDIO_NOTE_THEME=liquid-dark|daiqing-dark|heritage STUDIO_NOTE_DPR=1|2
// STUDIO_NOTE_GESTURE=note|node|pan|zoom (bench only, distinct comparisons)
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {cpus,platform,tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'studio-note-render-')),drafts=join(tmp,'drafts'),workspace='maya-fbx',draft=join(drafts,workspace,'workspace.json'),audit=join(tmp,'replacements')
const dist=resolve(process.env.STUDIO_NOTE_DIST||join(root,'desktop/web/dist'))
const count=Number(process.env.STUDIO_NOTE_COUNT||32),dpr=Number(process.env.STUDIO_NOTE_DPR||1)
const mode=process.env.STUDIO_NOTE_MODE||'qa',gesture=process.env.STUDIO_NOTE_GESTURE||'note',theme=process.env.STUDIO_NOTE_THEME||'liquid-dark'
const themes={'liquid-dark':'液态玻璃','daiqing-dark':'黛青 · 扁平','heritage':'国风 · 扁平'}
const probeMode=process.env.STUDIO_NOTE_PROBE_MODE||null
assert.ok([5,32,64].includes(count)&&[1,2].includes(dpr)&&['bench','qa'].includes(mode)&&['note','node','pan','zoom'].includes(gesture)&&Object.hasOwn(themes,theme))
assert.ok(!probeMode||mode==='bench'&&['legacy-all','isolated'].includes(probeMode))
const model=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
const graph={schema:2,name:'百节点注释基准',nodes:[],edges:[],composites:[]}
const counts={source:11,output:29,frames:29,result:31}
for(const source of model.nodes)for(let i=0;i<counts[source.id];i++){
 const idx=graph.nodes.length,g=Math.floor(idx/5),m=idx%5
 graph.nodes.push({...source,id:source.id+i,x:g%5*970+m%3*308,y:Math.floor(g/5)*650+Math.floor(m/3)*270})
}
const bind=(source,port,target)=>graph.edges.push({source,output:port,target,input:port})
for(let i=0;i<29;i++){if(i)bind('source'+i%11,'scene','output'+i);bind('source'+i%11,'scene','frames'+i)}
for(let i=0;i<31;i++){bind('source'+i%11,'scene','result'+i);bind('output'+i%29,'destination','result'+i);bind('frames'+i%29,'timeline','result'+i)}
assert.equal(graph.nodes.length,100);assert.equal(graph.edges.length,150)
const baseText='镜头核对\n<b>原始文本</b>'
const layout={groups:Array.from({length:20},(_,i)=>({id:'group-'+i,title:'分组 '+i,nodeIds:graph.nodes.slice(i*5,i*5+5).map(n=>n.id)})),
 notes:Array.from({length:count},(_,i)=>({id:'note-'+i,text:i===0?baseText:'注释 '+i,x:i===0?680:i===1?1650:30+(i-2)%15*300,y:i<2?510:850+Math.floor((i-2)/15)*270}))}
const note=id=>page.locator('[data-testid="note-label"][data-annotation-id="'+id+'"]')
const node=id=>page.locator('article[data-node-id="'+id+'"] header')
const vp=()=>page.locator('.viewport')
const file=()=>readFile(draft,'utf8'),disk=async()=>JSON.parse(await file())
const writes=async()=> (await readFile(audit,'utf8')).length
const mutations=()=>requests.filter(p=>['layout','edit','gesture-commit','undo','redo'].includes(p.action))
const checkpoint=async()=>({file:await file(),writes:await writes(),mutations:mutations().length})
const statePart=x=>({graph:x.graph,layout:x.layout})
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const waitReady=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled({timeout:mode==='bench'?15000:5000})
const action=r=>r.url().endsWith('/api/authoring')?r.request().postDataJSON()?.action:null
const response=a=>page.waitForResponse(r=>action(r)===a)
const button=name=>page.getByRole('button',{name,exact:true})
const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform)
let browser,page,server,cdp
const requests=[],errors=[]
async function point(loc){
 const r=await loc.boundingBox();assert.ok(r)
 const q={x:Math.round(r.x+r.width*.42),y:Math.round(r.y+Math.min(r.height*.5,14))}
 assert.ok(await loc.evaluate((el,p)=>el.contains(document.elementFromPoint(p.x,p.y)),q),'real hit occluded')
 return q
}
async function noteDrag(id,dx=32,dy=22){
 const q=await point(note(id));await page.mouse.move(q.x,q.y);await page.mouse.down()
 await page.mouse.move(q.x+dx,q.y+dy,{steps:8});await settle();return q
}
async function unchanged(mark){await settle();assert.deepEqual(await checkpoint(),mark);assert.equal(await page.getByTestId('annotation-input').count(),0)}
async function visual(){
 return page.evaluate(()=>{
  const w=document.querySelector('.workspace'),rect=e=>{const r=e.getBoundingClientRect();return[r.x,r.y,r.width,r.height]},attr=(e,k)=>e.getAttribute(k)
  return {
   notes:[...w.querySelectorAll('.canvas-note')].map(e=>({id:e.dataset.annotationId,tag:e.tagName,style:attr(e,'style'),text:e.textContent,title:e.title,aria:attr(e,'aria-label'),disabled:e.disabled,rect:rect(e)})),
   groups:[...w.querySelectorAll('.visual-group')].map(e=>({id:e.dataset.annotationId,style:attr(e,'style'),text:e.textContent,rect:rect(e)})),
   nodes:[...w.querySelectorAll('article[data-node-id]')].map(e=>({id:e.dataset.nodeId,rect:rect(e),style:attr(e,'style'),selected:attr(e,'aria-selected')})),
   wires:[...w.querySelectorAll('[data-insert-edge]')].map(e=>({id:attr(e,'data-insert-edge'),d:e.querySelector('.zgy-gedge__hit').getAttribute('d')}))
  }
 })
}
function sameNonmoving(a,b,id){
 assert.deepEqual(b.notes.filter(n=>n.id!==id),a.notes.filter(n=>n.id!==id),'other native note DOM unchanged')
 assert.deepEqual(b.groups,a.groups);assert.deepEqual(b.nodes,a.nodes);assert.deepEqual(b.wires,a.wires)
}
const close=(a,b,tol=1.5)=>assert.ok(Math.abs(a-b)<tol,a+' ≠ '+b)
async function receiptGesture(up){
 const c=response('gesture-commit'),p=response('gesture-receipt'),l=response('load');await up()
 const [cr,pr,lr]=await Promise.all([c,p,l]);for(const r of [cr,pr,lr])assert.equal(r.status(),200,await r.text())
 const req=cr.request().postDataJSON(),commit=await cr.json(),proof=await pr.json(),loaded=await lr.json()
 assert.deepEqual({...pr.request().postDataJSON(),action:'gesture-commit'},req);assert.deepEqual(proof,commit);assert.equal(commit.status,'current');assert.equal(loaded.revision,commit.revision)
 await waitReady();await settle();assert.deepEqual(statePart(await disk()),statePart(loaded));return {req,loaded}
}
async function history(action,expected){
 const b=await checkpoint(),r=response(action);await button(action==='undo'?'撤销':'重做').click()
 assert.equal((await r).status(),200);await waitReady();await settle();assert.deepEqual(statePart(await disk()),expected);assert.equal(await writes(),b.writes+1);assert.equal(mutations().length,b.mutations+1)
}
async function qa(){
 let mark=await checkpoint();const initial=statePart(await disk()),oldCamera=await camera(),scale=await page.locator('.workspace').evaluate(e=>new DOMMatrix(getComputedStyle(e).transform).a)
 const before=await visual(),target=before.notes[0]
 assert.equal(target.tag,'BUTTON');assert.equal(target.title,baseText);assert.equal(target.aria,'编辑注释：'+baseText);assert.ok(target.text.includes('<b>原始文本</b>'))
 assert.equal(await note('note-0').locator('b').count(),0)
 // Actual click, then keyboard navigation between native note buttons.
 await note('note-0').click();await expect(page.getByTestId('annotation-input')).toHaveValue(baseText);await page.getByTestId('annotation-cancel').click()
 await note('note-0').focus();await page.keyboard.press('Tab');assert.equal(await note('note-1').evaluate(e=>e===document.activeElement),true)
 await page.keyboard.press('Enter');await expect(page.getByTestId('annotation-input')).toHaveValue('注释 1');await page.getByTestId('annotation-cancel').click()
 await unchanged(mark)
 let q=await noteDrag('note-0');const moving=await visual();sameNonmoving(before,moving,'note-0')
 close(moving.notes[0].rect[0]-target.rect[0],32);close(moving.notes[0].rect[1]-target.rect[1],22);await unchanged(mark)
 await page.keyboard.press('Escape');await page.mouse.up();await unchanged(mark);assert.deepEqual(await visual(),before)
 // Release native pointer capture; actual lostpointercapture fires.
 q=await noteDrag('note-0')
 await note('note-0').evaluate(el=>{el.dataset.qaLost='0';el.addEventListener('lostpointercapture',e=>{if(e.isTrusted)el.dataset.qaLost='1'},{once:true});if(!el.hasPointerCapture(1))throw Error('missing native capture');el.releasePointerCapture(1)})
 await page.mouse.move(q.x+33,q.y+22);await expect(note('note-0')).toHaveAttribute('data-qa-lost','1');await page.mouse.up();await unchanged(mark);assert.deepEqual(await visual(),before)
 // Blur event injected only to check registered lifecycle handler; unlike
 // lost capture and resize this is NOT a native OS focus transition.
 q=await noteDrag('note-0');await page.evaluate(()=>window.dispatchEvent(new Event('blur')))
 await page.mouse.up();await unchanged(mark);assert.deepEqual(await visual(),before)
 // Existing actor does not retire a drag on resize. Both actual original
 // and isolated renderer reproduced a single commit after native resize.
 // Keep the strict future gate opt-in; otherwise assert exact existing
 // behavior and undo it before checking unrelated authoring semantics.
 q=await noteDrag('note-0');await page.evaluate(()=>{window.__qaRealResize=false;window.addEventListener('resize',e=>{if(e.isTrusted)window.__qaRealResize=true},{once:true})})
 await page.setViewportSize({width:1850,height:1040});await page.waitForFunction(()=>window.__qaRealResize===true);await settle()
 if(process.env.STUDIO_NOTE_EXPECT_PRE_FIX_RESIZE!=='1'){
  await page.mouse.up();await unchanged(mark)
 }else{
  const resizeResult=await receiptGesture(()=>page.mouse.up())
  const row=initial.layout.notes[0],resizePos={id:row.id,x:Math.round(row.x+32/scale),y:Math.round(row.y+22/scale)}
  assert.deepEqual(resizeResult.req.operation,{kind:'move-note',...resizePos})
  const expectedResize=structuredClone(initial);Object.assign(expectedResize.layout.notes[0],resizePos)
  assert.deepEqual(statePart(resizeResult.loaded),expectedResize)
  assert.equal(await writes(),mark.writes+1);assert.equal(mutations().length,mark.mutations+1)
 }
 await page.setViewportSize({width:1900,height:1080});await settle()
 if(process.env.STUDIO_NOTE_EXPECT_PRE_FIX_RESIZE==='1'){await history('undo',initial);mark=await checkpoint()}
 assert.equal(await camera(),oldCamera);assert.deepEqual(await visual(),before)
 // Exact successful release and one CAS, then undo/redo of the entire layout.
 q=await noteDrag('note-0');const {req,loaded}=await receiptGesture(()=>page.mouse.up())
 const row=initial.layout.notes[0],pos={id:row.id,x:Math.round(row.x+32/scale),y:Math.round(row.y+22/scale)}
 assert.deepEqual(req.operation,{kind:'move-note',...pos});const expected=structuredClone(initial);Object.assign(expected.layout.notes[0],pos)
 assert.deepEqual(statePart(loaded),expected);assert.equal(await writes(),mark.writes+1);assert.equal(mutations().length,mark.mutations+1)
 assert.equal(await camera(),oldCamera);sameNonmoving(before,await visual(),'note-0')
 await history('undo',initial);assert.deepEqual(await visual(),before);await history('redo',expected);await history('undo',initial)
 // A real successful receipt held by transport: stage UI should retain the
 // correct target/camera, all other notes' geometry unchanged, and no duplicate.
 for(const outcome of ['success','conflict']){
  const start=await checkpoint(),original=statePart(await disk()),originalVisual=await visual()
  q=await noteDrag('note-0');let resolveFetched,rejectFetched,release,fetched=false
  const gate=new Promise(r=>release=r),entered=new Promise((r,j)=>{resolveFetched=r;rejectFetched=j})
  const handler=async route=>{
   const p=route.request().postDataJSON();if(fetched||p?.action!=='gesture-commit')return route.continue()
   fetched=true
   try{
    if(outcome==='conflict'){
     const token=await page.locator('meta[name=studio-session]').getAttribute('content')
     const winner=await page.request.post(route.request().url(),{headers:{Origin:new URL(url).origin,'X-Studio-Session':token},
      data:{api:1,action:'layout',workspace:p.workspace,revision:p.revision,operation:{kind:'edit-note',id:'note-1',text:'真实竞争者'}}})
     assert.equal(winner.status(),200)
    }
    const real=await route.fetch();resolveFetched({status:real.status(),p});await gate;await route.fulfill({response:real})
   }catch(e){rejectFetched(e);await route.abort().catch(()=>{})}
  }
  await page.route('**/api/authoring',handler);const ack=response('gesture-commit'),proof=outcome==='success'?response('gesture-receipt'):null,load=outcome==='success'?response('load'):null
  try{
   await page.mouse.up();const seen=await Promise.race([entered,new Promise((_,reject)=>setTimeout(()=>reject(Error('note ACK not held')),10000))])
   assert.equal(seen.status,outcome==='success'?200:409);await settle()
   assert.equal(mutations().length,start.mutations+1);sameNonmoving(originalVisual,await visual(),'note-0');assert.equal(await camera(),oldCamera)
   release();assert.equal((await ack).status(),seen.status)
   if(outcome==='success'){for(const r of await Promise.all([proof,load]))assert.equal(r.status(),200,await r.text());await waitReady();await expect.poll(async()=> (await disk()).layout.notes[0].x).toBe(pos.x);await settle()}
   else {await expect(page.locator('.canvas-footer')).toContainText(/待保存手势已暂停.*手势结果未知或草稿已改变/);assert.equal((await disk()).layout.notes[0].x,original.layout.notes[0].x);assert.equal((await disk()).layout.notes[1].text,'真实竞争者')}
   assert.equal(await writes(),start.writes+1);assert.equal(mutations().length,start.mutations+1)
  }finally{release();await page.unroute('**/api/authoring',handler)}
  if(outcome==='success')await history('undo',original)
 }
 console.log('PASS note authoring: '+theme+' DPR'+dpr+' notes='+count)
}
let url
try{
 await mkdir(join(drafts,workspace),{recursive:true});await writeFile(audit,'')
 await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
target=os.path.abspath(os.path.join(sys.argv[2],"maya-fbx","workspace.json"))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)) and os.path.abspath(os.fsdecode(args[1]))==target:
        with open(sys.argv[4],"ab") as f: f.write(b"1")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,join(tmp,'lib'),audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 // Bench sampler is identical for baseline and candidate; optional render
 // diagnostics are sampled in separate, explicitly labeled research builds.
 if(mode==='bench')await page.addInitScript(probeMode=>{
  let sample=null
  const count=(rows,id)=>{rows[id]=(rows[id]||0)+1}
  const tick=t=>{if(!sample)return;if(sample.last!==null)sample.frames.push(t-sample.last);sample.last=t;if(sample.input!==null){sample.latency.push(performance.now()-sample.input);sample.input=null}sample.raf=requestAnimationFrame(tick)}
  window.addEventListener('pointermove',e=>{if(sample&&e.isTrusted){sample.moves++;sample.input=performance.now()}},true)
  window.addEventListener('wheel',e=>{if(sample&&e.isTrusted){sample.wheels++;sample.input=performance.now()}},true)
  window.__qaNoteStart=()=>{sample={frames:[],latency:[],last:null,input:null,moves:0,wheels:0,updates:{},notes:{},noteStyles:{},raf:requestAnimationFrame(tick)}}
  window.__qaNoteEnd=()=>{const s=sample;sample=null;cancelAnimationFrame(s.raf);const p=(v,q)=>v.length?[...v].sort((a,b)=>a-b)[Math.ceil(v.length*q)-1]:null;return{frames:s.frames.length,p95:p(s.frames,.95),p50:p(s.frames,.5),max:p(s.frames,1),latencySamples:s.latency.length,inputP95:p(s.latency,.95),moves:s.moves,wheels:s.wheels,updates:s.updates,notes:s.notes,noteStyles:s.noteStyles}}
  if(probeMode)window.__STUDIO_NOTE_RENDER_AB_ONLY__={mode:probeMode,updated(id){if(sample)count(sample.updates,id)},note(id){if(sample)count(sample.notes,id)},noteStyle(id){if(sample)count(sample.noteStyles,id)}}
 },probeMode)
 await page.goto(url);await waitReady()
 if(theme!=='liquid-dark'){await page.getByRole('combobox',{name:'界面主题'}).click();const r=response('appearance-set');await page.getByRole('option',{name:themes[theme],exact:true}).click();assert.equal((await r).status(),200)}
 await page.waitForFunction(t=>document.querySelector('[data-zgy-theme]')?.getAttribute('data-zgy-theme')===t,theme)
 await button('适应画布').click();await settle();assert.equal(await page.locator('article[data-node-id]').count(),100);assert.equal(await page.locator('[data-insert-edge]').count(),150);assert.equal(await page.locator('.visual-group').count(),20);assert.equal(await page.locator('.canvas-note').count(),count);assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 if(mode==='qa')await qa()
 else {
  // Separate control paths use exact same input and saved fixture; don't pool
  // note/node/pan/zoom or diagnostics with uninstrumented performance.
  cdp=await page.context().newCDPSession(page);await cdp.send('Performance.enable')
  const task=async()=>1000*(await cdp.send('Performance.getMetrics')).metrics.find(x=>x.name==='TaskDuration').value
  const viewport=await vp().boundingBox(),oldCamera=await camera(),mark=await checkpoint(),original=await visual()
  const q=gesture==='note'?await point(note('note-0')):gesture==='node'?await point(node('source2')):{x:Math.round(viewport.x+viewport.width*.75),y:Math.round(viewport.y+viewport.height*.30)}
  await page.mouse.move(q.x,q.y)
  if(gesture!=='zoom'){await page.mouse.down({button:gesture==='pan'?'middle':'left'});await page.mouse.move(q.x+6,q.y+4,{steps:4});await settle()}
  const start=await task(),at=performance.now();await page.evaluate(()=>window.__qaNoteStart())
  for(let i=1;i<=64;i++){
   if(gesture==='zoom')await page.mouse.wheel(0,i<=32?15:-15)
   else await page.mouse.move(q.x+6+i,q.y+4+Math.round(i*24/64))
   // one RAF per actual physical move; no sleeps or per-frame layout query.
   await page.evaluate(()=>new Promise(r=>requestAnimationFrame(r)))
  }
  const sample=await page.evaluate(()=>window.__qaNoteEnd()),elapsedMs=performance.now()-at,taskMs=await task()-start,endCamera=await camera()
  assert.ok(sample.frames>=20);assert.equal(gesture==='zoom'?sample.wheels:sample.moves,64)
  assert.deepEqual(await checkpoint(),mark)
  if(gesture==='note'){
   const actual=await visual();sameNonmoving(original,actual,'note-0')
   close(actual.notes[0].rect[0]-original.notes[0].rect[0],70);close(actual.notes[0].rect[1]-original.notes[0].rect[1],28)
   if(probeMode==='isolated'){assert.deepEqual(Object.keys(sample.notes),['note-0']);assert.deepEqual(Object.keys(sample.noteStyles),['note-0']);assert.equal(sample.updates.annotations||0,0)}
   if(probeMode==='legacy-all')assert.equal(Object.keys(sample.notes).length,count)
  }else if(gesture==='node'&&probeMode==='isolated'){assert.deepEqual(sample.notes,{});assert.deepEqual(sample.noteStyles,{})}
  if(gesture==='note'||gesture==='node'){
   const {req}=await receiptGesture(()=>page.mouse.up());assert.equal(req.operation.kind,gesture==='note'?'move-note':'translate');assert.equal(await writes(),mark.writes+1)
   await history('undo',{graph,layout})
  }else {if(gesture==='pan')await page.mouse.up({button:'middle'});assert.deepEqual(await checkpoint(),mark)}
  console.log(JSON.stringify({purpose:'sampled RAF, not physical presentation; probe timings are diagnostic only',mode,probeMode,count,dpr,theme,gesture,browser:browser.version(),os:platform(),cpu:cpus()[0]?.model,viewport,camera:oldCamera,endCamera,origin:q,input:{warm:[6,4],moves:64,end:[70,28],wheel:15},sample,elapsedMs,taskMs}))
 }
 assert.deepEqual(errors,[])
}finally{if(browser)await browser.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
