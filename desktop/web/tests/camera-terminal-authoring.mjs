// Exact native pointer release regression for the real local Web authoring UI.
// The CDP input agent sends actual Chromium mouse events, not JS pointer
// events. A pre-app window capture observer proves the delivered terminal
// pointerup has distinct coordinates even when no last pointermove exists.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-camera-terminal-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),draft=join(drafts,'maya-fbx','workspace.json'),audit=join(tmp,'replacements.log')
const dist=resolve(process.env.STUDIO_CAMERA_TERMINAL_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_CAMERA_TERMINAL_DPR||1)
const reproduce=process.env.STUDIO_CAMERA_TERMINAL_EXPECT_OLD==='1',py=process.env.STUDIO_PYTHON||'python'
assert.ok([1,2].includes(dpr))
let browser,server,page,cdp,graphBytes
const requests=[],errors=[],forbidden=[],evidence=[]
const eventsKey='__STUDIO_TEST_ONLY_NATIVE_POINTER_OBSERVATIONS__'
const area=()=>page.locator('.viewport'),ws=()=>page.locator('.workspace'),header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const button=name=>page.getByRole('button',{name,exact:true})
const redraw=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
const near=(a,b,t=.5,label='')=>assert.ok(Math.abs(a-b)<t,`${label} actual ${a}, expected ${b}, diff ${a-b}`)
const matrix=()=>ws().evaluate(e=>{const m=new DOMMatrixReadOnly(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
const selected=()=>page.locator('article[data-node-id][aria-selected=true]').evaluateAll(els=>els.map(el=>el.dataset.nodeId).sort())
const socket=()=>page.locator('article[data-node-id="source"] [data-port-direction="output"] button').first().boundingBox()
const wire=()=>page.locator('[data-insert-edge] .zgy-gedge__hit').first().evaluate(el=>el.getAttribute('d'))
const writes=async()=> (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const mark=async()=>({i:requests.length,writes:await writes(),wire:await wire()})
const journal=()=>page.evaluate(k=>window[k].slice(),eventsKey)
const resetEvents=()=>page.evaluate(k=>{window[k].length=0},eventsKey)
const offset=(p,[dx,dy])=>({x:p.x+dx,y:p.y+dy})
const mask=b=>({left:1,middle:4})[b]
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
async function readOnly(m,label){
 await redraw();assert.deepEqual(requests.slice(m.i),[],`${label}: unexpected GET/POST API traffic`)
 assert.deepEqual(await writes(),m.writes,`${label}: atomic filesystem write`)
 assert.deepEqual(await readFile(draft),graphBytes,`${label}: persisted graph/undo/redo changed`)
 assert.equal(await wire(),m.wire,`${label}: logical wire path changed`)
 assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[])
 // No node menu/search/dialog may result from a drag or click threshold.
 assert.equal(await page.locator('[data-node-picker],[data-insert-picker],[data-wire-picker],[data-wire-replace],.node-context-menu').count(),0,`${label}: stray canvas overlay`)
}
async function choose(themeLabel,theme){
 if(await page.locator('.zgy-root').getAttribute('data-zgy-theme')===theme)return
 const wait=response('appearance-set');await page.getByRole('combobox',{name:'界面主题'}).click();await page.getByRole('option',{name:themeLabel,exact:true}).click()
 const r=await wait;assert.equal(r.status(),200);await expect(page.locator('.zgy-root')).toHaveAttribute('data-zgy-theme',theme);await expect(page.getByRole('combobox',{name:'界面主题'})).toBeEnabled();await redraw()
}
async function selectNodes(){
 await header('source').click();await header('frames').click({modifiers:['Control']})
 assert.deepEqual(await selected(),['frames','source']);await redraw()
}
async function fit(){await button('适应画布').click();await redraw()}
async function blankHit(vectors=[[0,0]]){
 return area().evaluate((el,vectors)=>{
   const r=el.getBoundingClientRect()
   // Require every intended terminal/move point to be a real blank viewport
   // hit before the gesture; do not accidentally target a node, port or wire.
   for(let y=Math.ceil(r.top+70);y<r.bottom-70;y+=19)for(let x=Math.ceil(r.left+70);x<r.right-70;x+=19){
     if(vectors.every(([dx,dy])=>document.elementFromPoint(x+dx,y+dy)===el))return {x,y}
   }
   throw Error('no genuine blank hit corridor')
 },vectors)
}
async function mouse(type,p,b='left',pointerType='mouse',buttons=type==='mouseReleased'?0:mask(b)){
 // Chromium capture is released if a held middle move is encoded with
 // button:none despite buttons:4. Mirror the actual pinned Playwright
 // RawMouseImpl protocol, except deliberately distinct terminal position.
 // Never inject an extra move, wait, pointer event or relax trust/order.
 const event={type,x:p.x,y:p.y,button:type==='mouseMoved'?(buttons?b:'none'):b,buttons,modifiers:0,pointerType}
 if(type==='mouseMoved'||type==='mousePressed')event.force=buttons ? .5 : 0
 if(type!=='mouseMoved')event.clickCount=1
 await cdp.send('Input.dispatchMouseEvent',event)
}
async function stage(p,b,pointerType='mouse'){
 // A pre-position BEFORE clearing the observer is allowed; no additional
 // pointer move is delivered between our last intended move and release.
 await mouse('mouseMoved',p,b,pointerType,0);await resetEvents()
 await mouse('mousePressed',p,b,pointerType)
}
function sequence(rows,{p,moves=[],up,b='left',pointerType='mouse'}){
 const pointerRows=rows.filter(e=>['pointerdown','pointermove','pointerup'].includes(e.type))
 const down=pointerRows.find(e=>e.type==='pointerdown');assert(down,'missing actual native pointerdown')
 const matching=pointerRows.filter(e=>e.id===down.id)
 assert.deepEqual(matching.map(e=>e.type),['pointerdown',...moves.map(()=> 'pointermove'),'pointerup'], 'no implicit/artificial pointermove between final move and up')
 assert(matching.every(e=>e.trusted&&e.primary&&e.pointerType===pointerType),'requires real trusted primary pointer')
 assert.equal(down.button,b==='middle'?1:0);assert.equal(down.buttons,mask(b));assert(down.viewport,'native down must target actual viewport where expected')
 const pts=[p,...moves,up]
 for(let i=0;i<pts.length;i++){near(matching[i].x,pts[i].x,.01,'native x');near(matching[i].y,pts[i].y,.01,'native y')}
 assert.equal(matching.at(-1).button,down.button);assert.equal(matching.at(-1).buttons,0)
 const previous=moves.at(-1)||p
 assert(up.x!==previous.x||up.y!==previous.y,'fixture requires physically distinct terminal point')
 assert.equal(rows.filter(e=>e.type==='pointercancel'&&e.id===down.id).length,0)
 return {trusted:true,pointerType,button:b,pointerId:down.id,down:p,moves,terminal:up}
}
async function assertTransform(before,dx,dy,label,checkSocket){
 const after=await matrix();near(after.x,before.x+dx,.5,label+' x');near(after.y,before.y+dy,.5,label+' y');near(after.z,before.z,1e-5,label+' zoom')
 if(checkSocket){const s=await socket();near(s.x,checkSocket.x+dx,.5,label+' socket x');near(s.y,checkSocket.y+dy,.5,label+' socket y')}
 await redraw();assert.deepEqual(await matrix(),after,label+' stale RAF changed settled camera');return after
}
async function scale(mode){
 await fit();let m=await matrix()
 if(mode==='fit'){assert.ok(m.z<.95&&m.z>=.25,`fixture should fit below 1x: ${m.z}`);return}
 // Actual pre-gesture anchored wheel, no injected camera state. Chromium
 // normalizes CDP wheel delta by device scale on DPR2; start with that
 // conversion, then at most two measured corrections from trusted events.
 // This setup occurs before mark()/stage() and cannot insert an event into
 // the scoped drag or weaken its terminal-coordinate oracle.
 const r=await area().boundingBox(),p={x:Math.round(r.x+80),y:Math.round(r.y+90)},anchor={x:p.x-r.x,y:p.y-r.y}
 let multiplier=dpr
 for(let i=0;i<3&&Math.abs(m.z-1)>=.004;i++){
  const prior=m,dy=Math.log(prior.z)/.0015*multiplier
  await resetEvents();await cdp.send('Input.dispatchMouseEvent',{type:'mouseWheel',x:p.x,y:p.y,deltaX:0,deltaY:dy,modifiers:0});await redraw()
  const rows=(await journal()).filter(e=>e.type==='wheel');assert.equal(rows.length,1,'exact real wheel setup event')
  const wheel=rows[0];assert(wheel.trusted&&wheel.deltaMode===0&&Number.isFinite(wheel.deltaY)&&wheel.deltaY!==0,'trusted actual CSS pixel wheel delta')
  near(wheel.x,p.x,.01,'wheel setup native x');near(wheel.y,p.y,.01,'wheel setup native y')
  const ratio=wheel.deltaY/dy;assert(ratio>0&&Number.isFinite(ratio),'actual wheel delta direction')
  m=await matrix();near(m.z,Math.max(.25,Math.min(2.5,prior.z*Math.exp(-wheel.deltaY*.0015))),.0002,'wheel zoom from actual native delta')
  near((anchor.x-prior.x)/prior.z,(anchor.x-m.x)/m.z,.5,'wheel setup world anchor x')
  near((anchor.y-prior.y)/prior.z,(anchor.y-m.y)/m.z,.5,'wheel setup world anchor y')
  multiplier=1/ratio
 }
 assert.ok(Math.abs(m.z-1)<.004,`local wheel zoom must be ~1x: ${m.z}`)
}
async function dragCase(label,{b='left',middle=[],terminal=[3,4],expected=terminal,keep=true,space=false,pointerType='mouse',mode='fit'}){
 await scale(mode);await selectNodes();if(space){await area().focus();await page.keyboard.down('Space');await expect(area()).toHaveClass(/space-pan-ready/)}
 const p=await blankHit([[0,0],...middle,terminal]),before=await matrix(),s=await socket(),m=await mark()
 await stage(p,b,pointerType)
 if(space)await expect(area()).toHaveClass(/space-pan-dragging/)
 const moves=middle.map(v=>offset(p,v));for(const t of moves)await mouse('mouseMoved',t,b,pointerType)
 const up=offset(p,terminal);await mouse('mouseReleased',up,b,pointerType)
 if(space)await page.keyboard.up('Space')
 await redraw();const native=sequence(await journal(),{p,moves,up,b,pointerType});const after=await matrix(),actual={x:after.x-before.x,y:after.y-before.y,selected:await selected()}
 const result={label,mode,dpr,native,actual,expected:{x:expected[0],y:expected[1],selected:keep?['frames','source']:[]}}
 evidence.push(result)
 // Always print the first actual counterexample before a strict failure.
 if(reproduce||Math.abs(actual.x-expected[0])>=.5||Math.abs(actual.y-expected[1])>=.5||JSON.stringify(actual.selected)!==JSON.stringify(result.expected.selected))console.log('NATIVE CAMERA TERMINAL WITNESS '+JSON.stringify(result))
 if(reproduce){
   assert.ok(Math.abs(actual.x-expected[0])>=.5||Math.abs(actual.y-expected[1])>=.5||JSON.stringify(actual.selected)!==JSON.stringify(result.expected.selected),'old build unexpectedly already satisfies candidate contract')
   await readOnly(m,label);return result
 }
 await assertTransform(before,...expected,label,s);assert.deepEqual(await selected(),result.expected.selected,label+' selection')
 await readOnly(m,label)
 return result
}
async function wheelCase(b){
 const midway=b==='left'?[4,0]:[2,1],terminal=b==='left'?[6,0]:[15,9]
 // Left total travel crosses five from original press, but the final part
 // after wheel rebase is only two pixels (must still preserve selection).
 await fit();await selectNodes();const p=await blankHit([[0,0],midway,terminal]),m=await mark(),base=await matrix()
 await stage(p,b);const mid=offset(p,midway);await mouse('mouseMoved',mid,b);await redraw();const a=await matrix();near(a.x-base.x,midway[0]);near(a.y-base.y,midway[1])
 const rect=await area().boundingBox(),anchor={x:mid.x-rect.x,y:mid.y-rect.y}
 await cdp.send('Input.dispatchMouseEvent',{type:'mouseWheel',x:mid.x,y:mid.y,deltaX:0,deltaY:-90,buttons:mask(b)});await redraw()
 const zoomed=await matrix();assert(zoomed.z>a.z);near((anchor.x-a.x)/a.z,(anchor.x-zoomed.x)/zoomed.z,.5,'wheel world anchor x');near((anchor.y-a.y)/a.z,(anchor.y-zoomed.y)/zoomed.z,.5,'wheel world anchor y')
 const end=offset(p,terminal);await mouse('mouseReleased',end,b);await redraw()
 sequence(await journal(),{p,moves:[mid],up:end,b})
 await assertTransform(zoomed,terminal[0]-midway[0],terminal[1]-midway[1],'wheel terminal '+b);assert.deepEqual(await selected(),['frames','source']);await readOnly(m,'wheel terminal '+b)
}
async function immediateNext(label){
 // No Fit, reselect or new projection: direct next input on the very same
 // camera and selected nodes after a previous gesture retired.
 assert.deepEqual(await selected(),['frames','source'])
 const p=await blankHit([[0,0],[8,6]]),before=await matrix(),s=await socket(),m=await mark()
 await stage(p,'left');const end=offset(p,[8,6]);await mouse('mouseReleased',end,'left');await redraw()
 sequence(await journal(),{p,moves:[],up:end,b:'left'});await assertTransform(before,8,6,label,s)
 assert.deepEqual(await selected(),['frames','source']);await readOnly(m,label)
}
async function lostCapture(){
 await fit();await selectNodes();const p=await blankHit([[0,0],[16,9],[40,25]]),m=await mark(),start=await matrix()
 await stage(p,'middle');const mid=offset(p,[16,9]);await mouse('mouseMoved',mid,'middle');await redraw();const held=await matrix();near(held.x-start.x,16);near(held.y-start.y,9)
 const down=(await journal()).find(e=>e.type==='pointerdown');assert(down?.trusted)
 // Real browser pointer capture loss, not a dispatched fake lost event.
 await area().evaluate((el,id)=>{if(!el.hasPointerCapture(id))throw Error('real pointer capture required');el.releasePointerCapture(id)},down.id)
 const end=offset(p,[40,25]);await mouse('mouseMoved',end,'middle');await redraw()
 const rows=await journal();assert(rows.some(e=>e.type==='lostpointercapture'&&e.id===down.id&&e.trusted),'real capture loss event')
 assert.deepEqual(await matrix(),held);await mouse('mouseReleased',offset(p,[56,30]),'middle');await redraw();assert.deepEqual(await matrix(),held)
 assert.deepEqual(await selected(),['frames','source']);await readOnly(m,'capture loss');await immediateNext('immediate next after real capture loss')
}
async function cancelAndWrong(){
 await fit();await selectNodes();const p=await blankHit([[0,0],[12,6],[35,18]]),m=await mark(),start=await matrix()
 await stage(p,'middle');const mid=offset(p,[12,6]);await mouse('mouseMoved',mid,'middle');await redraw();const held=await matrix(),down=(await journal()).find(e=>e.type==='pointerdown')
 assert(down?.trusted);near(held.x-start.x,12);near(held.y-start.y,6)
 // Fault-injection only (explicitly untrusted): wrong pointer cannot close
 // the active real gesture; its impossible terminal point cannot move camera.
 await area().evaluate((el,id)=>el.dispatchEvent(new PointerEvent('pointerup',{pointerId:id+987,button:1,buttons:0,clientX:5,clientY:5,pointerType:'mouse',isPrimary:true,bubbles:true})),down.id)
 await redraw();assert.deepEqual(await matrix(),held);assert((await journal()).some(e=>e.type==='pointerup'&&e.id!==down.id&&!e.trusted))
 // The actual matching terminal remains accepted even after wrong-pointer noise.
 const end=offset(p,[35,18]);await mouse('mouseReleased',end,'middle');await redraw();sequence(await journal(),{p,moves:[mid],up:end,b:'middle'})
 await assertTransform(start,35,18,'wrong pointer does not retire');await readOnly(m,'wrong pointer')
 // Same-id synthetic CANCEL deliberately tests the existing cancel branch,
 // not a claimed native mouse cancellation. Native loss/touchcancel below
 // are separate real browser evidence. It must not sample spoof terminal.
 await fit();await selectNodes();const q=await blankHit([[0,0],[10,6],[33,22]]),mark2=await mark();await stage(q,'left');await mouse('mouseMoved',offset(q,[10,6]),'left');await redraw()
 const saved=await matrix(),id=(await journal()).find(e=>e.type==='pointerdown').id
 await area().evaluate((el,id)=>el.dispatchEvent(new PointerEvent('pointercancel',{pointerId:id,button:0,clientX:7,clientY:7,pointerType:'mouse',isPrimary:true,bubbles:true})),id)
 await redraw();assert.deepEqual(await matrix(),saved);await mouse('mouseReleased',offset(q,[33,22]),'left');await redraw();assert.deepEqual(await matrix(),saved)
 assert.deepEqual(await selected(),['frames','source']);await readOnly(mark2,'cancel injection no terminal');await immediateNext('immediate next after cancel')
}
async function touchCancel(){
 await fit();await selectNodes();const p=await blankHit([[0,0],[15,8]]),m=await mark(),start=await matrix()
 await resetEvents();await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:p.x,y:p.y,id:71}]})
 await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:p.x+15,y:p.y+8,id:71}]});await redraw()
 const moved=await matrix();near(moved.x-start.x,15,.5,'touch move x');near(moved.y-start.y,8,.5,'touch move y')
 await cdp.send('Input.dispatchTouchEvent',{type:'touchCancel',touchPoints:[]});await redraw()
 const rows=await journal(),down=rows.find(e=>e.type==='pointerdown'&&e.pointerType==='touch');assert(down?.trusted&&down.viewport)
 assert(rows.some(e=>e.type==='pointercancel'&&e.id===down.id&&e.trusted&&e.pointerType==='touch'),'actual native touchCancel did not deliver pointercancel')
 assert.deepEqual(await matrix(),moved);assert.deepEqual(await selected(),['frames','source']);await readOnly(m,'native touch cancellation')
}
async function resizeCase(){
 await fit();await selectNodes();const p=await blankHit([[0,0],[8,5],[25,16]]),m=await mark(),start=await matrix()
 await stage(p,'left');const mid=offset(p,[8,5]);await mouse('mouseMoved',mid,'left');await redraw()
 await page.setViewportSize({width:1760,height:1000});await redraw();const end=offset(p,[25,16]);await mouse('mouseReleased',end,'left');await redraw()
 sequence(await journal(),{p,moves:[mid],up:end,b:'left'});await assertTransform(start,25,16,'resize while captured');assert.deepEqual(await selected(),['frames','source'])
 // ResizeObserver legitimately remeasures the same logical endpoint path;
 // camera/revision still exact, no network or graph write.
 await readOnly({...m,wire:await wire()},'resize terminal')
 await page.setViewportSize({width:1900,height:1080});await redraw()
}
try{
 // Real stored graph with nonempty both history stacks. Seed before the
 // browser starts; all scoped gestures must preserve its exact raw bytes.
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const pos={source:[0,0],output:[560,0],frames:[560,320],result:[1500,170]}
 for(const n of graph.nodes)[n.x,n.y]=pos[n.id]
 await mkdir(join(drafts,'maya-fbx'),{recursive:true});await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))
 const seeded=spawnSync(py,['-B','-c',`import sys
from workflow_studio.authoring import GraphAuthoring
api=GraphAuthoring(sys.argv[1]);w='maya-fbx'
def call(action,state=None,**extra):
 if state:extra['revision']=state['revision']
 return api.dispatch(dict(api=1,action=action,workspace=w,**extra))
s=call('load');s=call('edit',s,operations=[dict(kind='rename',name='Camera fixture history A')]);s=call('edit',s,operations=[dict(kind='rename',name='Camera fixture history B')]);call('undo',s)`,drafts],{cwd:root,encoding:'utf8'});assert.equal(seeded.status,0,seeded.stderr)
 graphBytes=await readFile(draft);const doc=JSON.parse(graphBytes);assert(doc.undo.length>0&&doc.redo.length>0,'fixture history must have both real stacks')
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
 const url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('server startup')),20000);server.stdout.on('data',buf=>{const m=String(buf).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('exit',code=>no(Error('server exit '+code)))})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 // Register before the SPA and its capture listeners, as some legitimate
 // gestures stopImmediatePropagation. Observer is passive/read-only.
 await page.addInitScript(key=>{const rows=[];Object.defineProperty(window,key,{value:rows,configurable:false});for(const type of ['pointerdown','pointermove','pointerup','pointercancel','gotpointercapture','lostpointercapture','wheel'])window.addEventListener(type,e=>{rows.push({type:e.type,trusted:e.isTrusted,id:e.pointerId,primary:e.isPrimary,pointerType:e.pointerType,x:e.clientX,y:e.clientY,button:e.button,buttons:e.buttons,deltaX:e.deltaX,deltaY:e.deltaY,deltaMode:e.deltaMode,viewport:e.target===document.querySelector('.viewport')})},{capture:true,passive:true})},eventsKey)
 page.on('request',r=>{const p=new URL(r.url()).pathname;if(p.startsWith('/api/'))requests.push({method:r.method(),path:p,action:r.method()==='POST'&&p==='/api/authoring'?r.postDataJSON()?.action:undefined});if(p.startsWith('/api/execution'))forbidden.push(p)})
 page.on('pageerror',e=>errors.push(e.message));page.on('download',e=>forbidden.push(e.suggestedFilename()))
 cdp=await page.context().newCDPSession(page);await page.goto(url);await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelectorAll('article[data-node-id]').length===4)
 await expect(button('刷新模块库')).toBeEnabled();await expect(page.getByRole('combobox',{name:'界面主题'})).toBeEnabled();await redraw()
 assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 if(reproduce){
   // Explicit OLD-only counterexample runner: both bad branches must really
   // receive distinct trusted pointerup coordinates and miss the expected
   // point (left also loses selection). Default candidate mode never accepts
   // these failures. This is not a skipped/forgiven regression.
   const left=await dragCase('OLD direct left at exactly five px',{terminal:[3,4]});assert.deepEqual(left.actual,{x:0,y:0,selected:[]})
   const middle=await dragCase('OLD middle terminal after intermediate move',{b:'middle',middle:[[10,6]],terminal:[27,17]});near(middle.actual.x,10,.5);near(middle.actual.y,6,.5);assert.deepEqual(middle.actual.selected,['frames','source'])
   console.log('REPRODUCED actual old build: distinct native terminal omitted in two camera gestures; left erroneously cleared selection; no network/disk changes.')
 }else{
  for(const [label,theme] of [['液态玻璃','liquid-dark'],['黛青 · 扁平','daiqing-dark'],['国风 · 扁平','heritage']]){
   await choose(label,theme)
   for(const mode of ['fit','one']){
    await dragCase(theme+' '+mode+' direct threshold left',{mode,terminal:[3,4]})
    await immediateNext(theme+' '+mode+' immediate next genuine drag')
    await dragCase(theme+' '+mode+' middle direct terminal',{mode,b:'middle',terminal:[3,4]})
    await dragCase(theme+' '+mode+' middle late terminal',{mode,b:'middle',middle:[[10,6]],terminal:[27,17]})
    await dragCase(theme+' '+mode+' direct below threshold left',{mode,terminal:[2,2],expected:[0,0],keep:false})
    await dragCase(theme+' '+mode+' small native move then release',{mode,middle:[[1,1]],terminal:[2,2],keep:false})
    await dragCase(theme+' '+mode+' sticky moved returns inside threshold',{mode,middle:[[14,8]],terminal:[1,2]})
    await dragCase(theme+' '+mode+' no-move small middle',{mode,b:'middle',terminal:[2,2],expected:[0,0]})
    await dragCase(theme+' '+mode+' Space terminal unchanged',{mode,space:true,terminal:[2,2]})
   }
  }
  await wheelCase('left');await wheelCase('middle');await resizeCase();await lostCapture();await cancelAndWrong();await touchCancel()
  // Real pen path retains historical last-move-only semantics (outside this
  // mouse-specific correction). No additional terminal movement is invented.
  await dragCase('ordinary native pen unaffected',{pointerType:'pen',middle:[[11,7]],terminal:[26,16],expected:[11,7]})
  // Immediate separate drag after cancellation/retired capture, ordinary
  // trusted header selection, focus and fit remain usable and read-only.
  await dragCase('fresh direct left after retired gesture',{terminal:[8,6]})
  await fit();await selectNodes();const finalMark=await mark();await page.getByTestId('focus-selection').click();await redraw();assert.deepEqual(await selected(),['frames','source']);await fit();await readOnly({...finalMark,wire:await wire()},'normal focus/fit')
  assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[])
  console.log('PASS native camera terminal actual DPR'+dpr+'; '+evidence.length+' primary mouse/pen cases, three themes fit/1x plus wheel/rebase/resize/capture/native touchcancel/wrong-pointer admission; exact graph/history bytes; zero scoped API traffic and disk writes.')
 }
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
