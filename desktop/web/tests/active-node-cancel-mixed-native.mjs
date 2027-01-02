// Independent native mixed-click diagnostic for cancelled composite node body.
// Default uses ordinary Playwright native fresh click without click-count override.
// Optional native CDP count2 is a distinct explicit input stimulus, not a claim
// of spontaneous OS click grouping. No synthetic DOM event or production hook.
// All scenes/history are synthetic; no DCC or user workspace.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createHash} from 'node:crypto'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-cancelled-composite-mixed-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),file=join(drafts,'maya-fbx','workspace.json'),audit=join(tmp,'replacements.log')
const dist=resolve(process.env.STUDIO_NODE_CANCEL_MIXED_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_NODE_CANCEL_MIXED_DPR||1),py=process.env.STUDIO_PYTHON||'python'
assert.ok([1,2].includes(dpr))
let server,browser,page,compositeId,cdp
const calls=[],errors=[],unexpected=[],requestRecords=new Map(),key='__STUDIO_TEST_ONLY_MIXED_CANCEL_NATIVE_EVENTS__'
const button=name=>page.getByRole('button',{name,exact:true}),header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header'),area=()=>page.locator('.viewport')
const ready=()=>expect(button('刷新模块库')).toBeEnabled()
const redraw=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const matrix=()=>page.locator('.workspace').evaluate(el=>{const t=new DOMMatrixReadOnly(getComputedStyle(el).transform);return {x:t.e,y:t.f,z:t.a}})
const selected=()=>page.locator('article[data-node-id][aria-selected=true]').evaluateAll(nodes=>nodes.map(n=>n.dataset.nodeId).sort())
const positions=()=>page.locator('article[data-node-id]').evaluateAll(nodes=>Object.fromEntries(nodes.map(n=>{const r=n.getBoundingClientRect();return [n.dataset.nodeId,{x:r.left+r.width/2,y:r.top+r.height/2}]})))
const native=()=>page.evaluate(k=>window[k].slice(),key),reset=()=>page.evaluate(k=>window[k].length=0,key)
const near=(a,b,t=.5,label='')=>assert.ok(Math.abs(a-b)<t,`${label} actual ${a}, expected ${b}`)
const hash=b=>createHash('sha256').update(b).digest('hex')
const writes=async()=> (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const disk=()=>readFile(file),actions=m=>calls.slice(m.at).map(r=>r.action)
const wait=async(fn,label,timeout=20000)=>{const start=Date.now();while(Date.now()-start<timeout){if(await fn())return;await new Promise(r=>setTimeout(r,25))}throw Error('wait timeout '+label)}
function readScope(){return calls.map(r=>({method:r.method,action:r.action,status:r.status,done:r.done}))}
async function mark(){await redraw();const bytes=await disk();return {at:calls.length,bytes,doc:JSON.parse(bytes),writes:await writes(),selected:await selected(),camera:await matrix(),positions:await positions(),edges:await edges(),focus:await focus()}}
async function fit(){await button('适应画布').click();await redraw()}
async function chooseMembers(ids){
 if(ids.length){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']})}
 else{
  const point=await area().evaluate(el=>{const r=el.getBoundingClientRect();for(let y=1;y<10;y++)for(let x=1;x<10;x++){const p={x:Math.round(r.left+r.width*x/10),y:Math.round(r.top+r.height*y/10)};if(document.elementFromPoint(p.x,p.y)===el)return p}throw Error('no real blank canvas hit')})
  await page.mouse.click(point.x,point.y)
 }
 await redraw();assert.deepEqual(await selected(),[...ids].sort())
}
const focus=async()=>{const row=page.locator('.inspector .ref-label').first();return await row.count()?row.textContent():null}
const edges=()=>page.locator('[data-edge-source][data-edge-target]').evaluateAll(es=>es.map(e=>{
 const tuple=['source','output','target','input'].map(k=>e.getAttribute('data-edge-'+k))
 const paths=[...e.querySelectorAll('path')].map(p=>p.getAttribute('d'))
 return {tuple,paths}
}).sort((a,b)=>JSON.stringify(a.tuple).localeCompare(JSON.stringify(b.tuple))))
async function witness(m){
 assert.deepEqual(await disk(),m.bytes,'whole graph/history bytes retained')
 assert.deepEqual(await writes(),m.writes,'zero atomic disk writes')
 assert.deepEqual(actions(m),[],'zero API traffic after measurement start')
 assert.deepEqual(await matrix(),m.camera,'independent camera stays fixed')
 assert.deepEqual(await positions(),m.positions,'all node projections restored')
 assert.deepEqual(await edges(),m.edges,'all rendered semantic paths restored')
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
}
async function headerHit(id){return header(id).evaluate(el=>{
 const r=el.getBoundingClientRect()
 for(const fx of [.36,.48,.24,.61])for(const fy of [.45,.38,.60]){
  const x=Math.round(r.left+r.width*fx),y=Math.round(r.top+r.height*fy),hit=document.elementFromPoint(x,y)
  if(hit&&el.contains(hit)&&!hit.closest('button,input,label,select,textarea,a'))return{x,y}
 }
 throw Error('no native non-control header hit')
})}
async function bodyHit(id){
 return page.locator('article[data-node-id="'+id+'"]').evaluate(el=>{
  const body=el.getBoundingClientRect(),head=el.querySelector('header').getBoundingClientRect()
  for(let y=Math.ceil(head.bottom)+2;y<body.bottom-2;y+=3)for(const fx of [.5,.42,.58,.36,.64,.25,.75]){
   const x=Math.round(body.left+body.width*fx),hit=document.elementFromPoint(x,y)
   if(hit&&el.contains(hit)&&!hit.closest('.zgy-gnode__header,button,input,label,select,textarea,a,[data-port-id], [role=button], [contenteditable=true]'))
    return{x,y}
  }
  throw Error('no real nonheader/noncontrol body hit')
 })
}
async function focused(id,doc){assert.equal(await focus(),id===null?null:doc.graph.nodes.find(n=>n.id===id).ref)}
async function activeDrag(id,m,ids,dx=28,dy=17){
 const p=await headerHit(id);await page.mouse.move(p.x,p.y);await reset()
 await page.mouse.down({button:'left'})
 await page.mouse.move(p.x+dx,p.y+dy,{steps:5});await redraw()
 const rows=await native(),down=rows.find(e=>e.type==='pointerdown'),moves=rows.filter(e=>e.type==='pointermove')
 assert(down?.trusted&&down.primary&&down.pointerType==='mouse'&&down.header===id&&down.button===0&&down.buttons===1)
 near(down.x,p.x,.01);near(down.y,p.y,.01)
 assert(moves.length>=1&&moves.every(e=>e.trusted&&e.primary&&e.pointerType==='mouse'&&e.id===down.id&&e.header===id&&e.buttons===1&&e.headerCapture))
 assert(rows.some(e=>e.type==='gotpointercapture'&&e.trusted&&e.id===down.id&&e.header===id&&e.headerCapture))
 assert(!rows.some(e=>['pointerup','pointercancel','lostpointercapture'].includes(e.type)),'must be real active held drag')
 near(moves.at(-1).x,p.x+dx,.01);near(moves.at(-1).y,p.y+dy,.01)
 assert.equal(await header(id).evaluate((el,q)=>el.hasPointerCapture(q),down.id),true)
 await expect(page.getByTestId('grid-snap-toggle')).toBeDisabled()
 assert.deepEqual(await selected(),[...ids].sort());await focused(id,m.doc)
 const projected=await positions()
 for(const [node,prior] of Object.entries(m.positions)){
  near(projected[node].x,prior.x+(ids.includes(node)?dx:0),.5,'real active x '+node)
  near(projected[node].y,prior.y+(ids.includes(node)?dy:0),.5,'real active y '+node)
 }
 const movedEdges=await edges()
 assert.deepEqual(movedEdges.map(e=>e.tuple),m.edges.map(e=>e.tuple))
 assert(movedEdges.some((e,i)=>JSON.stringify(e.paths)!==JSON.stringify(m.edges[i].paths)),'real active path must move')
 for(let i=0;i<movedEdges.length;i++)if(![movedEdges[i].tuple[0],movedEdges[i].tuple[2]].some(n=>ids.includes(n)))assert.deepEqual(movedEdges[i],m.edges[i],'nonincident path unchanged')
 assert.deepEqual(await disk(),m.bytes);assert.deepEqual(await writes(),m.writes);assert.deepEqual(actions(m),[]);assert.deepEqual(await matrix(),m.camera)
 return {p,pointerId:down.id,dx,dy,previewSelection:await selected(),previewFocus:await focus(),heldNative:rows}
}
async function settledNoWrite(m,label){
 // JS enqueues an admitted drag synchronously at pointerup. Wait across two
 // real paint frames and a bounded idle observation before declaring no CAS.
 await redraw();await page.waitForTimeout(350);await redraw()
 assert.deepEqual(actions(m),[],label+' no graph/API traffic');assert.deepEqual(await writes(),m.writes,label+' no atomic replacements');assert.deepEqual(await disk(),m.bytes,label+' graph/history/raw bytes unchanged');assert.deepEqual(await matrix(),m.camera,label+' no camera movement');assert.deepEqual(await positions(),m.positions,label+' no residual DOM projection')
 assert.deepEqual(await edges(),m.edges);assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
}
async function parentNoWrite(m){
 await redraw();assert.deepEqual(await disk(),m.bytes);assert.deepEqual(await writes(),m.writes)
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
}
async function inspectOutcome(m,label){
 // Native dblclick may have invoked the real asynchronous inspector. Let
 // it settle; never manufacture a missing dblclick or pretend a request
 // happened. Initial browser delivery is recorded separately.
 await page.waitForTimeout(350);await redraw()
 const traffic=actions(m),entered=traffic.includes('inspect')
 if(entered){
  await wait(()=>calls.slice(m.at).some(r=>r.action==='inspect'&&r.done),label+' actual inspect receipt')
  assert.deepEqual(actions(m),['inspect'])
  const r=calls[m.at];assert.equal(r.status,200);assert.deepEqual(r.payload.path,[compositeId]);assert.equal(r.payload.revision,'stored:'+hash(m.bytes))
  assert.deepEqual(r.body.path,[compositeId])
  await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible()
  await parentNoWrite(m)
  await button('返回上一级').click();await ready();await redraw()
 }else{
  assert.deepEqual(traffic,[]);await expect(page.getByText(/复合节点内部/)).toHaveCount(0)
 }
 await parentNoWrite(m)
 assert.deepEqual(await positions(),m.positions);assert.deepEqual(await edges(),m.edges);assert.deepEqual(await matrix(),m.camera)
 return {entered,traffic}
}
async function freshTap(point,explicitCount2){
 if(!explicitCount2){await page.mouse.click(point.x,point.y);return}
 // Reuses the independently measured native Chrome protocol from the
 // header-terminal regression. This is ONE fresh genuine press/release
 // with explicitly supplied count=2; no JS click/dblclick is dispatched.
 const common={x:point.x,y:point.y,button:'left',clickCount:2,modifiers:0,pointerType:'mouse'}
 await cdp.send('Input.dispatchMouseEvent',{...common,type:'mousePressed',buttons:1,force:.5})
 await cdp.send('Input.dispatchMouseEvent',{...common,type:'mouseReleased',buttons:0})
}
async function mixedCancel(){
 await chooseMembers(['source','output']);const m=await mark();await focused('output',m.doc)
 const motion=await activeDrag(compositeId,m,[compositeId])
 let point
 try{
  await header(compositeId).evaluate((el,q)=>{if(!el.hasPointerCapture(q))throw Error('actual capture absent');el.releasePointerCapture(q)},motion.pointerId)
  await page.mouse.move(motion.p.x+motion.dx+1,motion.p.y+motion.dy+1)
  await wait(async()=> (await native()).some(e=>e.type==='lostpointercapture'&&e.trusted&&e.id===motion.pointerId&&e.header===compositeId),'actual established capture loss')
  await redraw();await witness(m);assert.deepEqual(await selected(),m.selected);assert.equal(await focus(),m.focus)
  point=await bodyHit(compositeId);await page.mouse.move(point.x,point.y);await redraw()
  const beforeRelease=(await native()).filter(e=>e.type==='pointermove'&&e.id===motion.pointerId).at(-1)
  assert(beforeRelease?.trusted&&beforeRelease.targetNode===compositeId&&beforeRelease.header===null&&!beforeRelease.targetControl&&beforeRelease.buttons===1)
  await witness(m)
 }finally{await page.mouse.up({button:'left'})}
 // Immediately send a truly fresh single click at the exact original tail
 // release coordinate. Do not add a reset, sleep, clickCount change in the
 // default run, or any synthetic event between the two physical inputs.
 const explicitCount2=process.env.STUDIO_NODE_CANCEL_MIXED_COUNT2==='1'
 await freshTap(point,explicitCount2);await redraw()
 const rows=await native(),presses=rows.filter(e=>e.type==='pointerdown'&&e.trusted),ups=rows.filter(e=>e.type==='pointerup'&&e.trusted),clicks=rows.filter(e=>e.type==='click'&&e.trusted),doubles=rows.filter(e=>e.type==='dblclick'&&e.trusted)
 assert.equal(presses.length,2,'cancelled drag plus exactly one new physical press');assert.equal(ups.length,2,'two actual physical releases');assert.equal(clicks.length,2,'two actually delivered clicks (old tail and fresh press)')
 assert(presses[1].targetNode===compositeId&&presses[1].header===null&&!presses[1].targetControl&&presses[1].buttons===1)
 assert(ups.every(e=>e.targetNode===compositeId&&e.header===null&&!e.targetControl&&e.buttons===0))
 assert(clicks.every(e=>e.targetNode===compositeId&&e.header===null&&!e.targetControl&&e.detail>0))
 for(const e of [presses[1],...ups,...clicks]){near(e.x,point.x,.01);near(e.y,point.y,.01)}
 const sameArticleTail=clicks[0].targetIsArticle&&clicks[0].targetTag==='ARTICLE'&&clicks[0].id===motion.pointerId&&clicks[0].x===ups[0].x&&clicks[0].y===ups[0].y
 const observedMixed=sameArticleTail&&clicks[1].detail===2&&doubles.some(e=>e.targetNode===compositeId&&e.detail===2&&e.x===point.x&&e.y===point.y)
 const r=await inspectOutcome(m,'one fresh tap after cancelled article tail')
 assert.deepEqual(await selected(),[compositeId],'genuinely fresh single tap must still select composite')
 await focused(compositeId,m.doc)
 const evidence={stimulus:explicitCount2?'EXPLICIT_NATIVE_CDP_COUNT2_NOT_OS_AUTOMATIC':'ORDINARY_NATIVE_SINGLE_CLICK_NO_COUNT_OVERRIDE',point,prior:m.selected,priorFocus:m.focus,selectionBeforeFreshPress:presses[1].selection,focusBeforeFreshPress:presses[1].focus,clicks,doubles,sameArticleTail,observedMixed,entered:r.entered,traffic:r.traffic,native:rows,zeroWrites:true,graphSHA:hash(m.bytes)}
 console.log('CANCELLED COMPOSITE MIXED NATIVE '+JSON.stringify(evidence))
 // Only assert absence of unintended entry for an actually delivered mixed
 // event. A quiet UA is a negative observation, not proof of mixed guard.
 if(process.env.STUDIO_NODE_CANCEL_MIXED_EXPECT_SAFE==='1'){
  if(observedMixed)assert(!r.entered,'actual native mixed dblclick spuriously entered composite')
  else assert(!r.entered,'single genuine click must not enter')
 }
 // Two new genuine physical clicks at the same body point: let the browser
 // decide actual detail/dblclick, and demand inspect on delivered fresh 1/2.
 const next=await mark(),p=await bodyHit(compositeId);await page.mouse.move(p.x,p.y);await reset()
 await page.mouse.dblclick(p.x,p.y);await redraw()
 const genuine=await native(),two=genuine.filter(e=>e.type==='click'&&e.trusted),double=genuine.filter(e=>e.type==='dblclick'&&e.trusted)
 assert.equal(two.length,2);assert(two.every(e=>e.targetNode===compositeId&&!e.targetControl&&e.header===null))
 const freshDouble=two[0].detail===1&&two[1].detail===2&&double.length===1&&double[0].detail===2&&double[0].targetNode===compositeId
 const confirmed=await inspectOutcome(next,'two truly fresh native taps')
 if(freshDouble)assert(confirmed.entered,'actual new trusted detail1/2 dblclick must still enter composite')
 else if(double.length===0)assert(!confirmed.entered,'no actual doubleclick event cannot justify inspect')
 // Other actual detail patterns are logged without claiming standard doubleclick behavior.
 console.log('CANCELLED COMPOSITE TWO FRESH NATIVE '+JSON.stringify({actualDetails:two.map(e=>e.detail),double,freshDouble,entered:confirmed.entered,native:genuine,zeroWrites:true}))
 return evidence
}
try{
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8')),pos={source:[0,0],output:[380,0],frames:[380,300],result:[800,145]}
 for(const n of graph.nodes)[n.x,n.y]=pos[n.id]
 await mkdir(join(drafts,'maya-fbx'),{recursive:true});await writeFile(file,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))
 const setup=spawnSync(py,['-B','-c',`import sys
from workflow_studio.authoring import GraphAuthoring
api=GraphAuthoring(sys.argv[1]);w='maya-fbx'
def call(action,state=None,**extra):
 if state:extra['revision']=state['revision']
 return api.dispatch(dict(api=1,action=action,workspace=w,**extra))
s=call('load');s=call('compose',s,ids=['frames'],name='QA mixed cancel connected composite');s=call('edit',s,operations=[dict(kind='rename',name='Active cancel fixture history A')]);s=call('edit',s,operations=[dict(kind='rename',name='Active cancel fixture history B')]);call('undo',s)`,drafts],{cwd:root,encoding:'utf8'});assert.equal(setup.status,0,setup.stderr);const doc=JSON.parse(await disk());assert(doc.undo.length>0&&doc.redo.length>0);compositeId=doc.graph.nodes.find(n=>n.ref.startsWith('local.graph.'))?.id;assert(compositeId&&doc.graph.edges.some(e=>e.source===compositeId||e.target===compositeId))
 await writeFile(audit,'')
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.normcase(os.path.realpath(sys.argv[2]))
def audit(event,args):
 if event=='os.rename' and isinstance(args[1],(str,bytes)):
  target=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
  if target.startswith(base+os.sep):
   with open(sys.argv[4],'a',encoding='utf8',newline='\\r\\n') as f:f.write(os.path.basename(target)+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3]);print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('server startup')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('exit',c=>no(Error('server exit '+c)))})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})});page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 await page.addInitScript(k=>{const rows=[];Object.defineProperty(window,k,{value:rows});for(const type of ['pointerdown','pointermove','pointerup','pointercancel','gotpointercapture','lostpointercapture','click','dblclick','wheel','keydown'])window.addEventListener(type,e=>{const h=e.target?.closest?.('.zgy-gnode__header'),article=h?.closest('article[data-node-id]'),targetArticle=e.target?.closest?.('article[data-node-id]'),view=document.querySelector('.viewport');rows.push({type:e.type,trusted:e.isTrusted,id:e.pointerId,primary:e.isPrimary,pointerType:e.pointerType,x:e.clientX,y:e.clientY,button:e.button,buttons:e.buttons,header:article?.dataset.nodeId||null,targetNode:targetArticle?.dataset.nodeId||null,targetIsArticle:Boolean(targetArticle&&e.target===targetArticle),targetTag:e.target?.tagName??null,targetClass:e.target?.getAttribute?.('class')??null,targetControl:Boolean(e.target?.closest?.('button,input,label,select,textarea,a,[data-port-id],[role=button],[contenteditable=true]')),headerCapture:Number.isInteger(e.pointerId)&&Boolean(h?.hasPointerCapture(e.pointerId)),viewportCapture:Number.isInteger(e.pointerId)&&Boolean(view?.hasPointerCapture(e.pointerId)),detail:e.detail,key:e.key??null,deltaY:e.deltaY,deltaMode:e.deltaMode,selection:[...document.querySelectorAll('article[data-node-id][aria-selected=true]')].map(n=>n.dataset.nodeId).sort(),focus:document.querySelector('.inspector .ref-label')?.textContent??null})},{capture:true,passive:true})},key)
 page.on('request',r=>{const path=new URL(r.url()).pathname;if(path.startsWith('/api/')){const payload=path==='/api/authoring'&&r.method()==='POST'?r.postDataJSON():null,record={method:r.method(),path,action:payload?.action,payload,done:false};calls.push(record);requestRecords.set(r,record)}if(path.startsWith('/api/execution'))unexpected.push(path)})
 page.on('response',async r=>{const record=requestRecords.get(r.request());if(record){record.status=r.status();try{record.body=await r.json()}catch(e){record.error=String(e)}record.done=true}})
 page.on('pageerror',e=>errors.push(e.message));page.on('download',d=>unexpected.push(d.suggestedFilename()))
 await page.goto(url);await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelectorAll('article[data-node-id]').length===4);await ready();await fit();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 cdp=await page.context().newCDPSession(page)
 await mixedCancel()

}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
