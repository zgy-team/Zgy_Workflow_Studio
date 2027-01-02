// Strict candidate QA after the separate true old baseline reproducer.
// Exact trusted terminal-only native node edits, graph/receipt/history bytes,
// snap/capture cancellation, ordinary controls, and late previous ACK.
// Explicit synthetic faults are labeled; none are represented as native.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createHash} from 'node:crypto'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-header-terminal-candidate-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),file=join(drafts,'maya-fbx','workspace.json'),audit=join(tmp,'replacements.log')
const dist=resolve(process.env.STUDIO_HEADER_CANDIDATE_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_HEADER_CANDIDATE_DPR||1),py=process.env.STUDIO_PYTHON||'python'
assert.ok([1,2].includes(dpr))
let server,browser,page,cdp,compositeId
const calls=[],errors=[],unexpected=[],observations=[],requestRecords=new Map(),key='__STUDIO_TEST_ONLY_HEADER_CANDIDATE_EVENTS__'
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
 const target={one:1,min:.25,max:2.5}[mode];assert(target)
 // PRE-gesture only: actual trusted wheel with bounded DPR correction,
 // independent observed delta, never inject camera state or a hidden move.
 const r=await area().boundingBox(),p={x:Math.round(r.x+80),y:Math.round(r.y+90)},anchor={x:p.x-r.x,y:p.y-r.y};let multiplier=dpr
 for(let i=0;i<3&&Math.abs(m.z-target)>=.004;i++){
  const before=m,dy=Math.log(m.z/target)/.0015*multiplier;await reset();await cdp.send('Input.dispatchMouseEvent',{type:'mouseWheel',x:p.x,y:p.y,deltaX:0,deltaY:dy,modifiers:0});await redraw()
  const rows=(await native()).filter(x=>x.type==='wheel');assert.equal(rows.length,1);const w=rows[0];assert(w.trusted&&w.deltaMode===0&&Number.isFinite(w.deltaY)&&w.deltaY!==0);near(w.x,p.x,.01);near(w.y,p.y,.01);const ratio=w.deltaY/dy;assert(ratio>0&&Number.isFinite(ratio));m=await matrix();near(m.z,Math.max(.25,Math.min(2.5,before.z*Math.exp(-w.deltaY*.0015))),.0002);near((anchor.x-before.x)/before.z,(anchor.x-m.x)/m.z,.5);near((anchor.y-before.y)/before.z,(anchor.y-m.y)/m.z,.5);multiplier=1/ratio
 }
 assert(Math.abs(m.z-target)<.004,'actual measured zoom setup '+mode+': '+m.z)
}
async function headerHit(id,vectors){return header(id).evaluate((el,vectors)=>{const r=el.getBoundingClientRect();for(const fx of [.36,.48,.24,.61])for(const fy of [.45,.38,.6]){const x=Math.round(r.left+r.width*fx),y=Math.round(r.top+r.height*fy);if(vectors.every(([dx,dy])=>{const hit=document.elementFromPoint(x+dx,y+dy);return hit&&el.contains(hit)&&!hit.closest('button,input,label,select,textarea,a')}))return {x,y}}throw Error('no actual non-control header hit corridor')},vectors)}
async function mouse(type,p,buttons=type==='mouseReleased'?0:1,pointerType='mouse',clickCount=1,modifiers=0){
 // Pinned Playwright-like CDP protocol; releasing at a distinct coordinate
 // is the diagnostic input, never add a last move between down and up.
 const params={type,x:p.x,y:p.y,button:type==='mouseMoved'?(buttons?'left':'none'):'left',buttons,modifiers,pointerType}
 if(type==='mousePressed'||type==='mouseMoved')params.force=buttons ? .5 : 0
 if(type!=='mouseMoved')params.clickCount=clickCount
 await cdp.send('Input.dispatchMouseEvent',params)
}
async function stage(p,pointerType='mouse',clickCount=1,modifiers=0){await mouse('mouseMoved',p,0,pointerType,1,modifiers);await reset();await mouse('mousePressed',p,1,pointerType,clickCount,modifiers)}
function verifyEvents(rows,id,start,moves,up,{pointerType='mouse',allowDouble=false}={}){
 const pointer=rows.filter(r=>['pointerdown','pointermove','pointerup'].includes(r.type)),first=pointer.find(r=>r.type==='pointerdown')
 assert(first?.trusted&&first.primary&&first.pointerType===pointerType&&first.header===id,'trusted real primary header press')
 const same=pointer.filter(r=>r.id===first.id);assert.deepEqual(same.map(r=>r.type),['pointerdown',...moves.map(()=> 'pointermove'),'pointerup'],'actual native sequence excludes synthetic/hidden release move')
 assert(same.every(r=>r.trusted&&r.primary&&r.pointerType===pointerType));assert.equal(first.button,0);assert.equal(first.buttons,1);assert.equal(same.at(-1).button,0);assert.equal(same.at(-1).buttons,0)
 const targets=[start,...moves,up];for(let i=0;i<targets.length;i++){near(same[i].x,targets[i].x,.01,'actual native x');near(same[i].y,targets[i].y,.01,'actual native y')}
 assert(rows.some(r=>r.type==='gotpointercapture'&&r.trusted&&r.id===first.id&&r.header===id&&r.headerCapture),'actual Kit header captured before release')
 assert(same.slice(1).every(r=>r.header===id&&r.headerCapture&&!r.viewportCapture),'native moves/up target exact captured header')
 assert(!rows.some(r=>r.type==='pointercancel'&&r.id===first.id),'unexpected native cancellation invalidates diagnostic')
 if(!allowDouble)assert(!rows.some(r=>r.type==='dblclick'),'single gesture must not be confused with double-click')
 const clicks=rows.filter(r=>r.type==='click');assert(clicks.every(r=>r.trusted),'do not count untrusted click as native');assert(clicks.length<=1)
 return {pointerId:first.id,down:start,moves,terminal:up,doubleClicks:rows.filter(r=>r.type==='dblclick'),captureEvents:rows.filter(r=>['gotpointercapture','lostpointercapture','pointercancel'].includes(r.type)),clicks,events:same}
}
async function settledNoWrite(m,label){
 // JS enqueues an admitted drag synchronously at pointerup. Wait across two
 // real paint frames and a bounded idle observation before declaring no CAS.
 await redraw();await page.waitForTimeout(350);await redraw()
 assert.deepEqual(actions(m),[],label+' no graph/API traffic');assert.deepEqual(await writes(),m.writes,label+' no atomic replacements');assert.deepEqual(await disk(),m.bytes,label+' graph/history/raw bytes unchanged');assert.deepEqual(await matrix(),m.camera,label+' no camera movement');assert.deepEqual(await positions(),m.positions,label+' no residual DOM projection')
 assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
}
async function actualCommit(m,label,ids,terminal,world=null){
 await wait(()=>{const a=calls.slice(m.at);return a.some(r=>r.action==='load'&&r.done)||a.some(r=>r.done&&r.status!==200)},label+' actual commit/proof/readback')
 const records=calls.slice(m.at);assert.deepEqual(records.map(r=>r.action),['gesture-commit','gesture-receipt','load'],label+' exactly one write plus two reads')
 assert(records.every(r=>r.method==='POST'&&r.status===200&&r.done),JSON.stringify(readScope()))
 const req=records[0].payload,proofReq=records[1].payload,commit=records[0].body,proof=records[1].body,load=records[2].body
 assert.equal(req.workspace,'maya-fbx');assert.equal(req.revision,'stored:'+hash(m.bytes));assert.match(req.gestureId,/^[a-f0-9]{32}$/);assert.deepEqual(req.operation.kind,'translate');assert.deepEqual([...req.operation.ids].sort(),[...ids].sort());assert.equal(new Set(req.operation.ids).size,ids.length)
 const expectedCSS=world?world.map(v=>v*m.camera.z):terminal;if(world){assert.equal(req.operation.dx,world[0]);assert.equal(req.operation.dy,world[1])}
 near(req.operation.dx*m.camera.z,expectedCSS[0],.1,label+' independent world dx');near(req.operation.dy*m.camera.z,expectedCSS[1],.1,label+' independent world dy')
 assert.deepEqual(proofReq,{...req,action:'gesture-receipt'});assert.equal(commit.status,'current');assert.equal(proof.status,'current');assert.equal(commit.revision,proof.revision);assert.deepEqual(commit.receipt,proof.receipt);assert.equal(load.revision,commit.revision)
 const raw=await disk(),doc=JSON.parse(raw),expected=structuredClone(m.doc.graph);for(const node of expected.nodes)if(ids.includes(node.id)){node.x+=req.operation.dx;node.y+=req.operation.dy}
 assert.notDeepEqual(raw,m.bytes);assert.equal(load.revision,'stored:'+hash(raw));assert.deepEqual(doc.graph,expected);assert.deepEqual(load.graph,expected);assert.deepEqual(doc.layout,m.doc.layout);assert.deepEqual(doc.executables,m.doc.executables);assert.deepEqual(doc.pending,m.doc.pending);assert.notEqual(doc.generation,m.doc.generation);assert.deepEqual(doc.undo,[...m.doc.undo,{graph:m.doc.graph,layout:m.doc.layout}]);assert.deepEqual(doc.redo,[])
 assert.equal(doc.receipts.length,(m.doc.receipts||[]).length+1);assert.equal(doc.receipts.at(-1).id,req.gestureId);assert.deepEqual(await writes(),[...m.writes,'workspace.json'])
 await redraw();assert.deepEqual(await matrix(),m.camera);const projected=await positions();for(const [id,prior] of Object.entries(m.positions)){near(projected[id].x,prior.x+(ids.includes(id)?expectedCSS[0]:0),.5,label+' actual node x '+id);near(projected[id].y,prior.y+(ids.includes(id)?expectedCSS[1]:0),.5,label+' actual node y '+id)}
 assert.deepEqual(await selected(),[...ids].sort());assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
 return {raw,doc,operation:req.operation,gestureId:req.gestureId,revision:load.revision}
}
async function undoConfirmed(m,witness,label){
 await expect(button('撤销')).toBeEnabled();const i=calls.length,prior=await writes(),waiter=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='undo');await button('撤销').click();const r=await waiter;assert.equal(r.status(),200);const response=await r.json();await ready();await redraw();const raw=await disk(),doc=JSON.parse(raw)
 assert.equal(r.request().postDataJSON().revision,witness.revision);assert.equal(response.revision,'stored:'+hash(raw));assert.deepEqual(response.graph,m.doc.graph);assert.deepEqual(doc.graph,m.doc.graph);assert.deepEqual(doc.layout,m.doc.layout);assert.deepEqual(doc.undo,m.doc.undo);assert.deepEqual(doc.redo,[{graph:witness.doc.graph,layout:witness.doc.layout}]);assert.deepEqual(await writes(),[...prior,'workspace.json']);assert.deepEqual(calls.slice(i).map(x=>x.action),['undo'],label+' exactly one independent undo')
}
async function nativeSameHeaderClick(id,priorSelection){
 assert.deepEqual(await selected(),priorSelection.slice().sort());const p=await headerHit(id,[[0,0]]),m=await mark();await stage(p);await mouse('mouseReleased',p);await redraw();const evidence=verifyEvents(await native(),id,p,[],p);assert.equal(evidence.clicks.length,1,'new actual native click must reach same header');await settledNoWrite(m,'new same-header click');assert.deepEqual(await selected(),[id])
}
async function redoConfirmed(original,witness,label){
 const markRedo=await mark();await expect(button('重做')).toBeEnabled();const waiting=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='redo');await button('重做').click();const r=await waiting;assert.equal(r.status(),200);const result=await r.json();await redraw();const raw=await disk(),doc=JSON.parse(raw);assert.equal(result.revision,'stored:'+hash(raw));assert.deepEqual(doc.graph,witness.doc.graph);assert.deepEqual(doc.layout,original.doc.layout);assert.deepEqual(doc.undo,[...original.doc.undo,{graph:original.doc.graph,layout:original.doc.layout}]);assert.deepEqual(doc.redo,[]);assert.deepEqual(actions(markRedo),['redo']);assert.deepEqual(await writes(),[...markRedo.writes,'workspace.json'])
 await undoConfirmed(original,{...witness,revision:result.revision,doc},label+' redo reversal')
}
async function setSnap(on){const control=page.getByTestId('grid-snap-toggle');await expect(control).toBeEnabled();if(on)await control.check();else await control.uncheck();await redraw();assert.equal(await control.isChecked(),on)}
async function runCase(label,mode,{members=['source'],target='source',middle=[],terminal=[12,7],expectation='commit',snap=false,world=null,redo=false,freshClick=false,pointerType='mouse',clickCount=1}={}){
 await scale(mode);await chooseMembers(members);await setSnap(snap)
 const actualZoom=await matrix();if(typeof terminal==='function')terminal=terminal(actualZoom.z)
 const p=await headerHit(target,[[0,0],...middle,terminal]),m=await mark(),moves=middle.map(v=>movePoint(p,v)),up=movePoint(p,terminal)
 await stage(p,pointerType,clickCount);for(const t of moves)await mouse('mouseMoved',t,1,pointerType);await mouse('mouseReleased',up,0,pointerType,clickCount);await redraw()
 const evidence=verifyEvents(await native(),target,p,moves,up,{pointerType});if(pointerType==='mouse'&&(expectation==='commit'||expectation==='noop')&&middle.every(v=>Math.abs(v[0])+Math.abs(v[1])<2))assert.equal(evidence.clicks.length,1,'real terminal-only native tail click was observed before application suppression');if(expectation==='commit')assert(up.x!==(moves.at(-1)||p).x||up.y!==(moves.at(-1)||p).y)
 if(expectation==='commit'){
  await wait(()=>actions(m).includes('gesture-commit'),label+' real terminal commit')
  const witness=await actualCommit(m,label,members,terminal,world);observations.push({label,mode,dpr,result:'COMMITTED',operation:witness.operation,evidence});console.log('STRICT HEADER COMMIT '+JSON.stringify(observations.at(-1)))
  if(freshClick)await nativeSameHeaderClick(target,members)
  await undoConfirmed(m,witness,label);if(redo)await redoConfirmed(m,witness,label)
 }else{
  await settledNoWrite(m,label)
  if(expectation==='click'){assert.equal(evidence.clicks.length,1);assert.deepEqual(await selected(),[target])}
  else if(expectation==='noop')assert.deepEqual(await selected(),[...members].sort(),'classified drag/noop must preserve selection despite final native click')
  observations.push({label,mode,dpr,result:'NO_WRITE',evidence,selected:await selected()});console.log('STRICT HEADER NO WRITE '+JSON.stringify(observations.at(-1)))
 }
 await setSnap(false);assert.equal(await page.locator('[data-node-picker],[data-wire-picker],.node-context-menu').count(),0);assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
}
async function realResizeRetiresPending(){
 await scale('fit');await chooseMembers(['source','frames']);const p=await headerHit('source',[[0,0],[14,7]]),m=await mark(),beforeViewport=await area().boundingBox();await stage(p);const down=(await native()).find(r=>r.type==='pointerdown'&&r.trusted);assert(down?.header==='source');assert.equal(await header('source').evaluate((el,id)=>el.hasPointerCapture(id),down.id),true)
 // Actual Chromium viewport resize while native header pointer is held. No
 // event injection and no extra pointermove; compare real post-resize view.
 await page.setViewportSize({width:1760,height:1010});await redraw();const resizedViewport=await area().boundingBox();assert.notDeepEqual(resizedViewport,beforeViewport);const resizedCamera=await matrix(),resizedPositions=await positions(),capture=await header('source').evaluate((el,id)=>el.hasPointerCapture(id),down.id)
 const terminal=movePoint(p,[14,7]);await mouse('mouseReleased',terminal);await redraw();const rows=await native(),events=rows.filter(r=>['pointerdown','pointermove','pointerup'].includes(r.type));assert.deepEqual(events.map(r=>r.type),['pointerdown','pointerup']);assert(events.every(r=>r.trusted&&r.id===down.id));near(events.at(-1).x,terminal.x,.01);near(events.at(-1).y,terminal.y,.01)
 if(capture)verifyEvents(rows,'source',p,[],terminal);else assert(rows.some(r=>r.type==='lostpointercapture'&&r.trusted&&r.id===down.id),'real resize retired capture evidence')
 await page.waitForTimeout(350);await redraw();assert.deepEqual(actions(m),[]);assert.deepEqual(await disk(),m.bytes);assert.deepEqual(await writes(),m.writes);assert.deepEqual(await matrix(),resizedCamera);assert.deepEqual(await positions(),resizedPositions);console.log('REAL HEADER RESIZE RETIRED '+JSON.stringify({dpr,beforeViewport,resizedViewport,capture,rows,selected:await selected()}))
 await page.setViewportSize({width:1900,height:1080});await redraw();await runCase('fresh exact terminal after actual resize','fit',{members:['source','frames'],terminal:[12,7]})
}
async function faultsAndOtherPointers(){
 // Native header capture loss, not a synthesized lost event. Pending-only
 // mouse press must retire; physical later release cannot invent a drag.
 await scale('fit');await chooseMembers(['source','frames']);const p=await headerHit('source',[[0,0],[1,0],[14,7]]),m=await mark();await stage(p);const mid=movePoint(p,[1,0]);await mouse('mouseMoved',mid);await redraw();const down=(await native()).find(r=>r.type==='pointerdown');assert(down?.trusted)
 await header('source').evaluate((el,id)=>{if(!el.hasPointerCapture(id))throw Error('real header capture required');el.releasePointerCapture(id)},down.id);await mouse('mouseMoved',movePoint(p,[2,0]));await redraw();assert((await native()).some(r=>r.type==='lostpointercapture'&&r.trusted&&r.id===down.id));await mouse('mouseReleased',movePoint(p,[14,7]));await settledNoWrite(m,'native capture loss before threshold')
 // Matching explicitly untrusted cancel/up retires or is rejected; never
 // claim these injected faults are actual native events. Actual later input
 // does not gain terminal-only admission from a synthetic release.
 for(const type of ['pointercancel','pointerup']){
  await scale('fit');await chooseMembers(['source','frames']);const q=await headerHit('source',[[0,0],[14,7]]),scope=await mark();await stage(q);const active=(await native()).find(r=>r.type==='pointerdown');assert(active?.trusted)
  await header('source').evaluate((el,a)=>el.dispatchEvent(new PointerEvent(a.type,{pointerId:a.id,clientX:a.x,clientY:a.y,button:0,buttons:0,isPrimary:true,pointerType:'mouse',bubbles:true})),{type,id:active.id,x:q.x+14,y:q.y+7});assert((await native()).some(r=>r.type===type&&!r.trusted&&r.id===active.id));await mouse('mouseReleased',movePoint(q,[14,7]));await settledNoWrite(scope,'explicit untrusted '+type+' fault')
 }
 // Wrong pointer cannot consume the real pending actor, while the genuine
 // matching native endpoint still produces exactly one committed move.
 await scale('fit');await chooseMembers(['source','frames']);const q=await headerHit('source',[[0,0],[14,7]]),scope=await mark();await stage(q);const active=(await native()).find(r=>r.type==='pointerdown')
 await header('source').evaluate((el,id)=>el.dispatchEvent(new PointerEvent('pointerup',{pointerId:id+987,clientX:1,clientY:1,button:0,buttons:0,isPrimary:true,pointerType:'mouse',bubbles:true})),active.id);assert((await native()).some(r=>r.type==='pointerup'&&!r.trusted&&r.id!==active.id));assert.deepEqual(actions(scope),[]);await mouse('mouseReleased',movePoint(q,[14,7]));await redraw();verifyEvents(await native(),'source',q,[],movePoint(q,[14,7]));const witness=await actualCommit(scope,'wrong pointer followed by true matching release',['source','frames'],[14,7]);await undoConfirmed(scope,witness,'wrong pointer')
 // Actual plain-mouse-only admission: a native Ctrl modified press/up
 // with no Kit-started move retains ordinary modifier-click behavior.
 await scale('fit');await chooseMembers(['source','frames']);const mod=await headerHit('source',[[0,0],[12,7]]),modified=await mark();await page.keyboard.down('Control');await stage(mod,'mouse',1,2);await mouse('mouseReleased',movePoint(mod,[12,7]),0,'mouse',1,2);await page.keyboard.up('Control');await redraw();const modRows=await native();const modEvidence=verifyEvents(modRows,'source',mod,[],movePoint(mod,[12,7]));assert(modEvidence.events.every(r=>r.ctrlKey)&&modEvidence.clicks.every(r=>r.ctrlKey));await settledNoWrite(modified,'native Ctrl-modified terminal remains click');assert.deepEqual(await selected(),['frames'])
 // Touch cancellation is native CDP input, not a dispatched DOM event.
 await scale('fit');await chooseMembers(['source']);const t=await headerHit('source',[[0,0],[10,5]]),touch=await mark();await reset();await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:t.x,y:t.y,id:71}]});await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:t.x+10,y:t.y+5,id:71}]});await redraw();await cdp.send('Input.dispatchTouchEvent',{type:'touchCancel',touchPoints:[]});await redraw();const rows=await native(),touchDown=rows.find(r=>r.type==='pointerdown'&&r.pointerType==='touch');assert(touchDown?.trusted&&touchDown.header==='source');assert(rows.some(r=>r.type==='pointercancel'&&r.id===touchDown.id&&r.trusted&&r.pointerType==='touch'));await settledNoWrite(touch,'actual touch cancellation')
 // Pen terminal-only remains the historical no-write branch; normal Kit
 // pen drag still commits once through the original path (not fallback).
 await runCase('pen direct terminal unchanged','fit',{pointerType:'pen',expectation:'legacyNoop',terminal:[12,7]});await runCase('normal pen Kit drag','fit',{pointerType:'pen',middle:[[12,7]],terminal:[20,9]})
 // Space over header retains camera ownership and cannot claim node edit.
 await scale('fit');await chooseMembers(['source','frames']);const v=await headerHit('source',[[0,0],[15,9]]),space=await mark();await area().focus();await page.keyboard.down('Space');await expect(area()).toHaveClass(/space-pan-ready/);await stage(v);await mouse('mouseReleased',movePoint(v,[15,9]));await page.keyboard.up('Space');await redraw();const spatial=await native();assert(spatial.some(r=>r.type==='gotpointercapture'&&r.trusted&&r.viewportCapture));const real=spatial.filter(r=>['pointerdown','pointermove','pointerup'].includes(r.type));assert.deepEqual(real.map(r=>r.type),['pointerdown','pointerup']);assert(real.every(r=>r.trusted));near(real.at(-1).x,v.x+15,.01);near(real.at(-1).y,v.y+9,.01);const shifted=await matrix();near(shifted.x,space.camera.x+15);near(shifted.y,space.camera.y+9);near(shifted.z,space.camera.z,1e-5);assert.deepEqual(await selected(),space.selected);assert.deepEqual(actions(space),[]);assert.deepEqual(await writes(),space.writes);assert.deepEqual(await disk(),space.bytes)
 // Legitimate keyboard selection is a separate native action, not consumed
 // by a previous terminal click guard.
 await chooseMembers(['source','frames']);const keyboard=await mark(),article=page.locator('article[data-node-id="source"]');await article.focus();await page.keyboard.press('Space');await redraw();assert.deepEqual(await selected(),['source']);await settledNoWrite(keyboard,'native keyboard node selection')
}
async function compositeClicks(){
 assert(compositeId,'actual fixture composite required');await scale('fit');await chooseMembers([compositeId]);const p=await headerHit(compositeId,[[0,0],[12,7]]),first=await mark();await stage(p);await mouse('mouseReleased',p);await redraw();const priorClick=verifyEvents(await native(),compositeId,p,[],p);assert.equal(priorClick.clicks.length,1);assert.deepEqual(actions(first),[]);assert.deepEqual(await disk(),first.bytes);assert.deepEqual(await writes(),first.writes)
 // Actual CDP clickCount2 is delivered as native detail=2 on the second
 // press/up. No JS dblclick injection. The terminal drag must not enter the
 // composite even if Chromium also emits a trusted trailing dblclick.
 const m=await mark();await stage(p,'mouse',2);await mouse('mouseReleased',movePoint(p,[12,7]),0,'mouse',2);await redraw();const evidence=verifyEvents(await native(),compositeId,p,[],movePoint(p,[12,7]),{allowDouble:true});assert(evidence.clicks.some(r=>r.detail===2),'actual native tail click detail=2');assert(evidence.doubleClicks.some(r=>r.trusted&&r.detail===2),'actual native trailing double-click witnessed');const moved=await actualCommit(m,'detail2 terminal composite never enters subgraph',[compositeId],[12,7]);assert.equal(await page.getByText(/复合节点内部/).count(),0)
 await undoConfirmed(m,moved,'detail2 composite first click plus terminal drag')
 // Opposite mixed sequence: terminal drag detail1 followed by a fresh true
 // same-header stationary detail2 click. The legitimate click selects the
 // composite (collapses multi), but its mixed dblclick must not enter it.
 await scale('fit');await chooseMembers([compositeId,'source']);const firstDrag=await headerHit(compositeId,[[0,0],[11,6]]),mixed=await mark();await stage(firstDrag);await mouse('mouseReleased',movePoint(firstDrag,[11,6]));await redraw();const tail=verifyEvents(await native(),compositeId,firstDrag,[],movePoint(firstDrag,[11,6]));assert.equal(tail.clicks.length,1);const mixedCommit=await actualCommit(mixed,'terminal drag before fresh mixed tap',[compositeId,'source'],[11,6]);const fresh=await headerHit(compositeId,[[0,0]]),freshBefore=await mark();await stage(fresh,'mouse',2);await mouse('mouseReleased',fresh,0,'mouse',2);await redraw();const tap=verifyEvents(await native(),compositeId,fresh,[],fresh,{allowDouble:true});assert(tap.clicks.some(r=>r.detail===2));assert(tap.doubleClicks.some(r=>r.trusted&&r.detail===2));await settledNoWrite(freshBefore,'new actual click accepted, only mixed dblclick suppressed');assert.deepEqual(await selected(),[compositeId]);assert.equal(await page.getByText(/复合节点内部/).count(),0)
 await undoConfirmed(mixed,mixedCommit,'actual mixed terminal tap')
 // A new actual terminal-only drag, then Playwright's real native double
 // click immediately on the same moved header, with no manual clickCount
 // reset in our driver and no intervening undo/fit/page change. Observe the
 // actual delivered clicks/detail values; do not invent a dblclick if the
 // browser chose a mixed 2/3 sequence without one.
 await scale('fit');await chooseMembers([compositeId]);const again=await headerHit(compositeId,[[0,0],[11,6]]),previous=await mark();await stage(again);await mouse('mouseReleased',movePoint(again,[11,6]));await redraw();const beforeDouble=verifyEvents(await native(),compositeId,again,[],movePoint(again,[11,6]));assert.equal(beforeDouble.clicks.length,1);const terminalCommit=await actualCommit(previous,'terminal immediately before two fresh native taps',[compositeId],[11,6]);const hit=await headerHit(compositeId,[[0,0]]),before=await mark();await reset();await page.mouse.dblclick(hit.x,hit.y);await redraw();const physical=await native(),two=physical.filter(r=>r.type==='click');assert.equal(two.length,2);assert(two.every(r=>r.trusted&&r.header===compositeId));const delivered=physical.filter(r=>r.type==='dblclick'&&r.trusted);console.log('TWO FRESH NATIVE COMPOSITE CLICKS '+JSON.stringify({dpr,afterTail:beforeDouble.clicks.map(r=>r.detail),newDetails:two.map(r=>r.detail),dblclicks:delivered,physical}))
 if(delivered.length===1&&two[0].detail===1&&two[1].detail===2){await wait(()=>actions(before).includes('inspect'),'real fresh doubleclick expected inspect');await expect(page.getByText(/复合节点内部/)).toBeVisible();const result=calls[before.at];assert.deepEqual(result.payload.path,[compositeId]);assert.deepEqual(actions(before),['inspect']);assert.deepEqual(await disk(),before.bytes);assert.deepEqual(await writes(),before.writes);await button('返回上一级').click();await ready();await redraw()}
 else{assert(two[0].detail>=2,'unexpected actual click detail pattern');assert(delivered.length<=1);await settledNoWrite(before,'mixed actual browser count 2/3 is not an invented genuine dblclick');assert.equal(await page.getByText(/复合节点内部/).count(),0);console.log('ACTUAL BROWSER MIXED COUNT TRADEOFF: two fresh taps not delivered as new detail1/2 dblclick; no artificial inspect claimed.')}
 await undoConfirmed(previous,terminalCommit,'actual terminal followed by two fresh taps')
}
async function latePreviousAck(){
 await scale('fit');await chooseMembers(['source','frames']);await setSnap(false);const before=await mark(),p=await headerHit('source',[[0,0],[12,7]])
 let release,arrive,fail,real,held=false;const gate=new Promise(r=>release=r),got=new Promise((yes,no)=>{arrive=yes;fail=no})
 const delayed=async route=>{if(route.request().postDataJSON()?.action!=='gesture-commit'||held)return route.continue();held=true;try{const res=await route.fetch();assert.equal(res.status(),200);real=await res.json();arrive();await gate;return route.fulfill({response:res})}catch(error){fail(error);await route.abort().catch(()=>{})}}
 await page.route('**/api/authoring',delayed);let timer
 try{
  await stage(p);await mouse('mouseReleased',movePoint(p,[12,7]));await redraw();verifyEvents(await native(),'source',p,[],movePoint(p,[12,7]));await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('actual prior commit not arrived')),20000))]);assert.deepEqual(actions(before),['gesture-commit']);const diskFirst=JSON.parse(await disk());const first= calls[before.at].payload;assert.deepEqual(await selected(),['frames','source'])
  // Fresh same header while the earlier real commit ACK is still held. Then
  // release that ACK during the new pending native press, not after up.
  const q=await headerHit('source',[[0,0],[9,6]]);await stage(q);release();await wait(()=>calls.slice(before.at).some(r=>r.action==='load'&&r.done),'previous authoritative proof while second down');await redraw();const secondDown=(await native()).find(r=>r.type==='pointerdown'&&r.trusted);assert(secondDown);assert.equal(await header('source').evaluate((el,id)=>el.hasPointerCapture(id),secondDown.id),true)
  await mouse('mouseReleased',movePoint(q,[9,6]));await redraw();verifyEvents(await native(),'source',q,[],movePoint(q,[9,6]));await wait(()=>calls.slice(before.at).filter(r=>r.action==='load'&&r.done).length===2,'second complete CAS proof')
  const actual=calls.slice(before.at);assert.deepEqual(actual.map(r=>r.action),['gesture-commit','gesture-receipt','load','gesture-commit','gesture-receipt','load']);assert(actual.every(r=>r.status===200&&r.done));const second=actual[3].payload;assert.notEqual(second.gestureId,first.gestureId);assert.equal(second.revision,real.revision);for(const op of [first.operation,second.operation])assert.deepEqual([...op.ids].sort(),['frames','source']);near(first.operation.dx*before.camera.z,12,.1);near(first.operation.dy*before.camera.z,7,.1);near(second.operation.dx*before.camera.z,9,.1);near(second.operation.dy*before.camera.z,6,.1)
  const final=JSON.parse(await disk()),expected=structuredClone(before.doc.graph);for(const n of expected.nodes)if(['source','frames'].includes(n.id)){n.x+=first.operation.dx;n.y+=first.operation.dy;n.x+=second.operation.dx;n.y+=second.operation.dy}assert.deepEqual(final.graph,expected);assert.deepEqual(final.layout,before.doc.layout);assert.deepEqual(final.undo,[...before.doc.undo,{graph:before.doc.graph,layout:before.doc.layout},{graph:diskFirst.graph,layout:diskFirst.layout}]);assert.deepEqual(await writes(),[...before.writes,'workspace.json','workspace.json']);await redraw();assert.deepEqual(await selected(),['frames','source']);const screen=await positions();for(const [id,prior] of Object.entries(before.positions)){near(screen[id].x,prior.x+(['source','frames'].includes(id)?21:0));near(screen[id].y,prior.y+(['source','frames'].includes(id)?13:0))}assert.deepEqual(await matrix(),before.camera)
  // Two independent real Undo operations, never replay or merge gestures.
  for(const expectedGraph of [diskFirst.graph,before.doc.graph]){const count=await writes(),i=calls.length,w=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='undo');await button('撤销').click();const result=await w;assert.equal(result.status(),200);await redraw();assert.deepEqual(JSON.parse(await disk()).graph,expectedGraph);assert.deepEqual(await writes(),[...count,'workspace.json']);assert.deepEqual(calls.slice(i).map(x=>x.action),['undo'])}
 }finally{clearTimeout(timer);release();await page.unroute('**/api/authoring',delayed)}
}

try{
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8')),pos={source:[0,0],output:[560,0],frames:[560,320],result:[1500,170]}
 for(const n of graph.nodes)[n.x,n.y]=pos[n.id]
 await mkdir(join(drafts,'maya-fbx'),{recursive:true});await writeFile(file,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[{id:'qa_group',title:'QA stored group',nodeIds:['source','frames']}],notes:[{id:'qa_note',text:'QA untouched note',x:850,y:520}]}}))
 const setup=spawnSync(py,['-B','-c',`import sys
from workflow_studio.authoring import GraphAuthoring
api=GraphAuthoring(sys.argv[1]);w='maya-fbx'
def call(action,state=None,**extra):
 if state:extra['revision']=state['revision']
 return api.dispatch(dict(api=1,action=action,workspace=w,**extra))
s=call('load');s=call('edit',s,operations=[dict(kind='add',id='qa_compose_leaf',ref='builtin.maya.context.frames@1.0.0',params={'frames':None},x=0,y=340)]);s=call('compose',s,ids=['qa_compose_leaf'],name='QA composite header');s=call('edit',s,operations=[dict(kind='rename',name='Header fixture history A')]);s=call('edit',s,operations=[dict(kind='rename',name='Header fixture history B')]);call('undo',s)`,drafts],{cwd:root,encoding:'utf8'});assert.equal(setup.status,0,setup.stderr);const doc=JSON.parse(await disk());assert(doc.undo.length>0&&doc.redo.length>0);compositeId=doc.graph.nodes.find(n=>n.ref.startsWith('local.graph.'))?.id;assert(compositeId)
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
 await page.addInitScript(k=>{const rows=[];Object.defineProperty(window,k,{value:rows});for(const type of ['pointerdown','pointermove','pointerup','pointercancel','gotpointercapture','lostpointercapture','click','dblclick','wheel'])window.addEventListener(type,e=>{const h=e.target?.closest?.('.zgy-gnode__header'),article=h?.closest('article[data-node-id]'),view=document.querySelector('.viewport');rows.push({type:e.type,trusted:e.isTrusted,id:e.pointerId,primary:e.isPrimary,pointerType:e.pointerType,x:e.clientX,y:e.clientY,button:e.button,buttons:e.buttons,header:article?.dataset.nodeId||null,headerCapture:Number.isInteger(e.pointerId)&&Boolean(h?.hasPointerCapture(e.pointerId)),viewportCapture:Number.isInteger(e.pointerId)&&Boolean(view?.hasPointerCapture(e.pointerId)),detail:e.detail,ctrlKey:e.ctrlKey,deltaY:e.deltaY,deltaMode:e.deltaMode})},{capture:true,passive:true})},key)
 page.on('request',r=>{const path=new URL(r.url()).pathname;if(path.startsWith('/api/')){const payload=path==='/api/authoring'&&r.method()==='POST'?r.postDataJSON():null,record={method:r.method(),path,action:payload?.action,payload,done:false};calls.push(record);requestRecords.set(r,record)}if(path.startsWith('/api/execution'))unexpected.push(path)})
 page.on('response',async r=>{const record=requestRecords.get(r.request());if(record){record.status=r.status();try{record.body=await r.json()}catch(e){record.error=String(e)}record.done=true}})
 page.on('pageerror',e=>errors.push(e.message));page.on('download',d=>unexpected.push(d.suggestedFilename()))
 cdp=await page.context().newCDPSession(page);await page.goto(url);await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelectorAll('article[data-node-id]').length===5);await ready();await redraw();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 for(const mode of ['fit','one']){
  await runCase('stationary native click',mode,{members:['frames'],terminal:[0,0],expectation:'click'})
  await runCase('direct under 3px remains legitimate click',mode,{members:['source','frames'],terminal:[2,2],expectation:'click'})
  await runCase('exact 3 CSS px terminal only',mode,{terminal:[3,0],redo:true})
  await runCase('large terminal only multi selected',mode,{members:['source','frames'],terminal:[15,9],redo:true,freshClick:true})
  await runCase('tiny 1px real intermediate then terminal',mode,{members:['source','frames'],middle:[[1,0]],terminal:[12,7]})
  await runCase('Kit-started 2px real intermediate',mode,{middle:[[2,0]],terminal:[12,7]})
  await runCase('ordinary Kit multi drag exactly once',mode,{members:['source','frames'],middle:[[14,8]],terminal:[26,15]})
  await runCase('snap terminal-only classified but effective zero',mode,{members:['source','frames'],terminal:[3,0],snap:true,expectation:'noop'})
  await runCase('snap direct nearest grid step',mode,{members:['source','frames'],terminal:z=>[Math.ceil(12*z),0],snap:true,world:[20,0]})
  await runCase('snap started real motion returns to original zero',mode,{members:['source','frames'],middle:[[16,0]],terminal:[0,0],snap:true,expectation:'noop'})
 }
 for(const mode of ['min','max']){
  await runCase('zoom extreme exact terminal threshold',mode,{terminal:[3,0]})
  await runCase('zoom extreme under-threshold click',mode,{terminal:[2,0],expectation:'click'})
  await runCase('zoom extreme snap nearest grid step',mode,{terminal:z=>[Math.max(3,Math.ceil(12*z)),0],snap:true,world:[20,0]})
  await runCase('zoom extreme snap return zero',mode,{middle:[[8,0]],terminal:[0,0],snap:true,expectation:'noop'})
 }
 await realResizeRetiresPending();await faultsAndOtherPointers();await compositeClicks();await latePreviousAck();assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[])
 console.log('PASS STRICT actual header terminal candidate DPR'+dpr+'; '+observations.length+' click/drag/snap controls, exact graph+CAS/history, actual capture/fault/Space/pen/touch, composite native detail2/legit doubleclick, late prior ACK and two exact commits.')
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
