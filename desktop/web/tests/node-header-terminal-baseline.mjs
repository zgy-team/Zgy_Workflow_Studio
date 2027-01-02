// DIAGNOSTIC ONLY: actual old native header down/up, no hidden terminal move.
// This script does not assume the hypothesized defect. If a complete gesture
// is persisted correctly, it reports that evidence instead of calling it lost.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createHash} from 'node:crypto'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-header-terminal-baseline-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),file=join(drafts,'maya-fbx','workspace.json'),audit=join(tmp,'replacements.log')
const dist=resolve(process.env.STUDIO_HEADER_TERMINAL_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_HEADER_TERMINAL_DPR||1),py=process.env.STUDIO_PYTHON||'python'
assert.ok([1,2].includes(dpr))
let server,browser,page,cdp
const calls=[],errors=[],unexpected=[],observations=[],requestRecords=new Map(),key='__STUDIO_TEST_ONLY_HEADER_NATIVE_EVENTS__'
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
const movePoint=(p,v)=>({x:p.x+v[0],y:p.y+v[1]})
const wait=async(fn,label,timeout=20000)=>{const start=Date.now();while(Date.now()-start<timeout){if(await fn())return;await new Promise(r=>setTimeout(r,25))}throw Error('wait timeout '+label)}
function readScope(){return calls.map(r=>({method:r.method,action:r.action,status:r.status,done:r.done}))}
async function mark(){await redraw();const bytes=await disk();return {at:calls.length,bytes,doc:JSON.parse(bytes),writes:await writes(),selected:await selected(),camera:await matrix(),positions:await positions()}}
async function fit(){await button('适应画布').click();await redraw()}
async function chooseMembers(ids){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']});await redraw();assert.deepEqual(await selected(),[...ids].sort())}
async function scale(mode){
 await fit();let m=await matrix();if(mode==='fit'){assert(m.z<.95&&m.z>=.25);return}
 // PRE-gesture only: actual trusted wheel with bounded DPR correction,
 // independent observed delta, never inject camera state or a hidden move.
 const r=await area().boundingBox(),p={x:Math.round(r.x+80),y:Math.round(r.y+90)},anchor={x:p.x-r.x,y:p.y-r.y};let multiplier=dpr
 for(let i=0;i<3&&Math.abs(m.z-1)>=.004;i++){
  const before=m,dy=Math.log(m.z)/.0015*multiplier;await reset();await cdp.send('Input.dispatchMouseEvent',{type:'mouseWheel',x:p.x,y:p.y,deltaX:0,deltaY:dy,modifiers:0});await redraw()
  const rows=(await native()).filter(x=>x.type==='wheel');assert.equal(rows.length,1);const w=rows[0];assert(w.trusted&&w.deltaMode===0&&Number.isFinite(w.deltaY)&&w.deltaY!==0);near(w.x,p.x,.01);near(w.y,p.y,.01);const ratio=w.deltaY/dy;assert(ratio>0&&Number.isFinite(ratio));m=await matrix();near(m.z,Math.max(.25,Math.min(2.5,before.z*Math.exp(-w.deltaY*.0015))),.0002);near((anchor.x-before.x)/before.z,(anchor.x-m.x)/m.z,.5);near((anchor.y-before.y)/before.z,(anchor.y-m.y)/m.z,.5);multiplier=1/ratio
 }
 assert(Math.abs(m.z-1)<.004,'actual measured 1x setup: '+m.z)
}
async function headerHit(id,vectors){return header(id).evaluate((el,vectors)=>{const r=el.getBoundingClientRect();for(const fx of [.36,.48,.24,.61])for(const fy of [.45,.38,.6]){const x=Math.round(r.left+r.width*fx),y=Math.round(r.top+r.height*fy);if(vectors.every(([dx,dy])=>{const hit=document.elementFromPoint(x+dx,y+dy);return hit&&el.contains(hit)&&!hit.closest('button,input,label,select,textarea,a')}))return {x,y}}throw Error('no actual non-control header hit corridor')},vectors)}
async function mouse(type,p,buttons=type==='mouseReleased'?0:1){
 // Pinned Playwright-like CDP protocol; releasing at a distinct coordinate
 // is the diagnostic input, never add a last move between down and up.
 const params={type,x:p.x,y:p.y,button:type==='mouseMoved'?(buttons?'left':'none'):'left',buttons,modifiers:0,pointerType:'mouse'}
 if(type==='mousePressed'||type==='mouseMoved')params.force=buttons ? .5 : 0
 if(type!=='mouseMoved')params.clickCount=1
 await cdp.send('Input.dispatchMouseEvent',params)
}
async function stage(p){await mouse('mouseMoved',p,0);await reset();await mouse('mousePressed',p)}
function verifyEvents(rows,id,start,moves,up){
 const pointer=rows.filter(r=>['pointerdown','pointermove','pointerup'].includes(r.type)),first=pointer.find(r=>r.type==='pointerdown')
 assert(first?.trusted&&first.primary&&first.pointerType==='mouse'&&first.header===id,'trusted real primary header press')
 const same=pointer.filter(r=>r.id===first.id);assert.deepEqual(same.map(r=>r.type),['pointerdown',...moves.map(()=> 'pointermove'),'pointerup'],'actual native sequence excludes synthetic/hidden release move')
 assert(same.every(r=>r.trusted&&r.primary&&r.pointerType==='mouse'));assert.equal(first.button,0);assert.equal(first.buttons,1);assert.equal(same.at(-1).button,0);assert.equal(same.at(-1).buttons,0)
 const targets=[start,...moves,up];for(let i=0;i<targets.length;i++){near(same[i].x,targets[i].x,.01,'actual native x');near(same[i].y,targets[i].y,.01,'actual native y')}
 assert(rows.some(r=>r.type==='gotpointercapture'&&r.trusted&&r.id===first.id&&r.header===id&&r.headerCapture),'actual Kit header captured before release')
 assert(same.slice(1).every(r=>r.header===id&&r.headerCapture&&!r.viewportCapture),'native moves/up target exact captured header')
 assert(!rows.some(r=>r.type==='pointercancel'&&r.id===first.id),'unexpected native cancellation invalidates diagnostic')
 assert(!rows.some(r=>r.type==='dblclick'),'single gesture must not be confused with double-click')
 const clicks=rows.filter(r=>r.type==='click');assert(clicks.every(r=>r.trusted),'do not count untrusted click as native');assert(clicks.length<=1)
 return {pointerId:first.id,down:start,moves,terminal:up,captureEvents:rows.filter(r=>['gotpointercapture','lostpointercapture','pointercancel'].includes(r.type)),clicks,events:same}
}
async function settledNoWrite(m,label){
 // JS enqueues an admitted drag synchronously at pointerup. Wait across two
 // real paint frames and a bounded idle observation before declaring no CAS.
 await redraw();await page.waitForTimeout(350);await redraw()
 assert.deepEqual(actions(m),[],label+' no graph/API traffic');assert.deepEqual(await writes(),m.writes,label+' no atomic replacements');assert.deepEqual(await disk(),m.bytes,label+' graph/history/raw bytes unchanged');assert.deepEqual(await matrix(),m.camera,label+' no camera movement');assert.deepEqual(await positions(),m.positions,label+' no residual DOM projection')
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
}
async function actualCommit(m,label,ids,terminal){
 await wait(()=>{const a=calls.slice(m.at);return a.some(r=>r.action==='load'&&r.done)||a.some(r=>r.done&&r.status!==200)},label+' actual commit/proof/readback')
 const records=calls.slice(m.at);assert.deepEqual(records.map(r=>r.action),['gesture-commit','gesture-receipt','load'],label+' exactly one write plus two reads')
 assert(records.every(r=>r.method==='POST'&&r.status===200&&r.done),JSON.stringify(readScope()))
 const req=records[0].payload,proofReq=records[1].payload,commit=records[0].body,proof=records[1].body,load=records[2].body
 assert.equal(req.workspace,'maya-fbx');assert.equal(req.revision,'stored:'+hash(m.bytes));assert.match(req.gestureId,/^[a-f0-9]{32}$/);assert.deepEqual(req.operation.kind,'translate');assert.deepEqual([...req.operation.ids].sort(),[...ids].sort());assert.equal(new Set(req.operation.ids).size,ids.length)
 near(req.operation.dx*m.camera.z,terminal[0],.1,label+' independent world dx');near(req.operation.dy*m.camera.z,terminal[1],.1,label+' independent world dy')
 assert.deepEqual(proofReq,{...req,action:'gesture-receipt'});assert.equal(commit.status,'current');assert.equal(proof.status,'current');assert.equal(commit.revision,proof.revision);assert.deepEqual(commit.receipt,proof.receipt);assert.equal(load.revision,commit.revision)
 const raw=await disk(),doc=JSON.parse(raw),expected=structuredClone(m.doc.graph);for(const node of expected.nodes)if(ids.includes(node.id)){node.x+=req.operation.dx;node.y+=req.operation.dy}
 assert.notDeepEqual(raw,m.bytes);assert.equal(load.revision,'stored:'+hash(raw));assert.deepEqual(doc.graph,expected);assert.deepEqual(load.graph,expected);assert.deepEqual(doc.layout,m.doc.layout);assert.deepEqual(doc.executables,m.doc.executables);assert.deepEqual(doc.pending,m.doc.pending);assert.notEqual(doc.generation,m.doc.generation);assert.deepEqual(doc.undo,[...m.doc.undo,{graph:m.doc.graph,layout:m.doc.layout}]);assert.deepEqual(doc.redo,[])
 assert.equal(doc.receipts.length,(m.doc.receipts||[]).length+1);assert.equal(doc.receipts.at(-1).id,req.gestureId);assert.deepEqual(await writes(),[...m.writes,'workspace.json'])
 await redraw();assert.deepEqual(await matrix(),m.camera);const projected=await positions();for(const [id,prior] of Object.entries(m.positions)){near(projected[id].x,prior.x+(ids.includes(id)?terminal[0]:0),.5,label+' actual node x '+id);near(projected[id].y,prior.y+(ids.includes(id)?terminal[1]:0),.5,label+' actual node y '+id)}
 assert.deepEqual(await selected(),[...ids].sort());assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
 return {raw,doc,operation:req.operation,gestureId:req.gestureId,revision:load.revision}
}
async function undoConfirmed(m,witness,label){
 await expect(button('撤销')).toBeEnabled();const i=calls.length,prior=await writes(),waiter=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='undo');await button('撤销').click();const r=await waiter;assert.equal(r.status(),200);const response=await r.json();await ready();await redraw();const raw=await disk(),doc=JSON.parse(raw)
 assert.equal(r.request().postDataJSON().revision,witness.revision);assert.equal(response.revision,'stored:'+hash(raw));assert.deepEqual(response.graph,m.doc.graph);assert.deepEqual(doc.graph,m.doc.graph);assert.deepEqual(doc.layout,m.doc.layout);assert.deepEqual(doc.undo,m.doc.undo);assert.deepEqual(doc.redo,[{graph:witness.doc.graph,layout:witness.doc.layout}]);assert.deepEqual(await writes(),[...prior,'workspace.json']);assert.deepEqual(calls.slice(i).map(x=>x.action),['undo'],label+' exactly one independent undo')
}
async function runCase(label,mode,{members=['source'],target='source',middle=[],terminal=[12,7],expectation='hypothesis'}={}){
 await scale(mode);await chooseMembers(members);const p=await headerHit(target,[[0,0],...middle,terminal]),m=await mark();const moves=middle.map(v=>movePoint(p,v)),up=movePoint(p,terminal)
 await stage(p);for(const t of moves)await mouse('mouseMoved',t);await mouse('mouseReleased',up);await redraw()
 // Before assertions, record exact observable native sequence; no artificial
 // event or hidden final move is allowed to turn this into a different test.
 const rows=await native(),evidence=verifyEvents(rows,target,p,moves,up);if(expectation==='hypothesis'||expectation==='control')assert(up.x!==(moves.at(-1)||p).x||up.y!==(moves.at(-1)||p).y)
 await page.waitForTimeout(350);const traffic=actions(m),after=await disk(),afterSelection=await selected()
 const outcome={label,mode,dpr,expectation,selectedBefore:m.selected,selectedAfter:afterSelection,terminal,middle,evidence,traffic,diskChanged:!after.equals(m.bytes),writes:(await writes()).slice(m.writes.length)}
 if(traffic.length||!after.equals(m.bytes)){
  assert.notEqual(expectation,'click','a real stationary click must not commit a move')
  const witness=await actualCommit(m,label,members,terminal);outcome.result='TERMINAL_EDIT_COMMITTED';outcome.actualOperation=witness.operation;observations.push(outcome);console.log('HEADER NATIVE BASELINE '+JSON.stringify(outcome));await undoConfirmed(m,witness,label)
 }else{
  await settledNoWrite(m,label);assert.notEqual(expectation,'control','normal started real drag must commit one exact CAS')
  if(expectation==='click'){assert.equal(evidence.clicks.length,1);assert.deepEqual(afterSelection,[target]);outcome.result='NATIVE_CLICK_NO_WRITE'}
  else{assert(Math.hypot(...terminal)>=3);outcome.result='TERMINAL_EDIT_LOST';outcome.selectionCollapsed=afterSelection.length<m.selected.length}
  observations.push(outcome);console.log('HEADER NATIVE BASELINE '+JSON.stringify(outcome))
 }
 assert.equal(await page.locator('[data-node-picker],[data-wire-picker],.node-context-menu').count(),0);assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
}
try{
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8')),pos={source:[0,0],output:[560,0],frames:[560,320],result:[1500,170]}
 for(const n of graph.nodes)[n.x,n.y]=pos[n.id]
 await mkdir(join(drafts,'maya-fbx'),{recursive:true});await writeFile(file,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))
 const setup=spawnSync(py,['-B','-c',`import sys
from workflow_studio.authoring import GraphAuthoring
api=GraphAuthoring(sys.argv[1]);w='maya-fbx'
def call(action,state=None,**extra):
 if state:extra['revision']=state['revision']
 return api.dispatch(dict(api=1,action=action,workspace=w,**extra))
s=call('load');s=call('edit',s,operations=[dict(kind='rename',name='Header fixture history A')]);s=call('edit',s,operations=[dict(kind='rename',name='Header fixture history B')]);call('undo',s)`,drafts],{cwd:root,encoding:'utf8'});assert.equal(setup.status,0,setup.stderr);const doc=JSON.parse(await disk());assert(doc.undo.length>0&&doc.redo.length>0)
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
 await page.addInitScript(k=>{const rows=[];Object.defineProperty(window,k,{value:rows});for(const type of ['pointerdown','pointermove','pointerup','pointercancel','gotpointercapture','lostpointercapture','click','dblclick','wheel'])window.addEventListener(type,e=>{const h=e.target?.closest?.('.zgy-gnode__header'),article=h?.closest('article[data-node-id]'),view=document.querySelector('.viewport');rows.push({type:e.type,trusted:e.isTrusted,id:e.pointerId,primary:e.isPrimary,pointerType:e.pointerType,x:e.clientX,y:e.clientY,button:e.button,buttons:e.buttons,header:article?.dataset.nodeId||null,headerCapture:Number.isInteger(e.pointerId)&&Boolean(h?.hasPointerCapture(e.pointerId)),viewportCapture:Number.isInteger(e.pointerId)&&Boolean(view?.hasPointerCapture(e.pointerId)),detail:e.detail,deltaY:e.deltaY,deltaMode:e.deltaMode})},{capture:true,passive:true})},key)
 page.on('request',r=>{const path=new URL(r.url()).pathname;if(path.startsWith('/api/')){const payload=path==='/api/authoring'&&r.method()==='POST'?r.postDataJSON():null,record={method:r.method(),path,action:payload?.action,payload,done:false};calls.push(record);requestRecords.set(r,record)}if(path.startsWith('/api/execution'))unexpected.push(path)})
 page.on('response',async r=>{const record=requestRecords.get(r.request());if(record){record.status=r.status();try{record.body=await r.json()}catch(e){record.error=String(e)}record.done=true}})
 page.on('pageerror',e=>errors.push(e.message));page.on('download',d=>unexpected.push(d.suggestedFilename()))
 cdp=await page.context().newCDPSession(page);await page.goto(url);await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelectorAll('article[data-node-id]').length===4);await ready();await redraw();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 for(const mode of ['fit','one']){
  await runCase('native stationary click selects actual header',mode,{members:['frames'],terminal:[0,0],expectation:'click'})
  await runCase('direct exactly 3 CSS px no move',mode,{terminal:[3,0]})
  await runCase('direct large terminal selected multi',mode,{members:['source','frames'],terminal:[15,9]})
  await runCase('actual <2px intermediate then large terminal',mode,{members:['source','frames'],middle:[[1,0]],terminal:[12,7]})
  await runCase('actual Kit threshold reached 2px then terminal',mode,{middle:[[2,0]],terminal:[12,7],expectation:'control'})
  await runCase('normal started multi drag exact terminal',mode,{members:['source','frames'],middle:[[14,8]],terminal:[26,15],expectation:'control'})
 }
 const cases=observations.filter(x=>x.expectation==='hypothesis'),lost=cases.filter(x=>x.result==='TERMINAL_EDIT_LOST').length,committed=cases.filter(x=>x.result==='TERMINAL_EDIT_COMMITTED').length;assert.equal(lost+committed,cases.length)
 console.log('HEADER BASELINE HYPOTHESIS '+JSON.stringify({dpr,cases:cases.length,lost,committed,result:lost===cases.length?'CONFIRMED_ALL':lost===0?'FALSE_ALL_CORRECTLY_COMMITTED':'MIXED_ONLY_REPRODUCED_CASES',controlsPassed:observations.filter(x=>x.expectation==='control').length,clicksPassed:observations.filter(x=>x.expectation==='click').length}))
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
