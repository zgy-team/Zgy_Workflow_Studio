// Real native SVG stroke hit, pointer capture, server compatibility and exact
// loopback CAS authoring. All workspaces/modules are temporary synthetic data.
import {invalidFrames,clearInvalidFrames} from './frame-range-ui-fixture.mjs'
import assert from 'node:assert/strict'
import {spawn,execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,rm,stat} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url)),python=process.env.STUDIO_PYTHON||'python'
const temp=await mkdtemp(join(tmpdir(),'studio-library-wire-drop-')),drafts=join(temp,'drafts'),modules=join(temp,'modules')
const builtin='builtin.maya.scene.reference-swap@1.1.0',installed='zgy.test.receipt.scene-parent@1.0.0'
const incompatible='builtin.context.output@1.0.0',wire={source:'src',output:'scene',target:'dst',input:'scene'}
const largeWire={source:'source1',output:'scene',target:'output1',input:'scene'}
const overlapWire={source:'source2',output:'scene',target:'output2',input:'scene'}
const keys=['source','output','target','input'],selector=edge=>keys.map(k=>'[data-edge-'+k+'="'+edge[k]+'"]').join('')
const matches=(a,b)=>keys.every(k=>a[k]===b[k])
const raw=id=>readFile(join(drafts,id,'workspace.json'),'utf8'),disk=async id=>JSON.parse(await raw(id))
const requests=[],errors=[],wireBudgetWaits=[]
// Match the production rolling *issuance* budget, not completions or workspace.
// A browser-side tap records the monotonic instant of each real fetch call;
// aborted transport attempts count too, even if no response or request event.
// No app clock, limiter, transport response or controller state is modified.
const WINDOW_MS=12000,WINDOW_READS=16
async function wireReadWindow(){
 return page.evaluate(({windowMs})=>{
   const now=performance.now(),all=window.__studioWireReadTimes.slice()
   return {now,all,live:all.filter(row=>row.at>now-windowMs)}
 },{windowMs:WINDOW_MS})
}
async function waitForWireReadSlot(label){
 // Before the pointerdown/dwell expected to issue a fresh read. A conservative
 // +50ms is measured from actual fetch invocation (just after issuance).
 while(true){
   const state=await wireReadWindow()
   if(state.live.length<WINDOW_READS)return
   assert.equal(state.live.length,WINDOW_READS,'unexpected read budget overrun')
   const ms=Math.max(1,Math.ceil(state.live[0].at+WINDOW_MS+50-state.now))
   wireBudgetWaits.push({label,at:state.now,oldest:state.live[0].at,ms,live:state.live.length})
   await page.waitForTimeout(ms)
 }
}
let page,browser,server,url
const canvas=()=>page.locator('.viewport'),preview=()=>page.getByTestId('library-drag-preview'),highlight=()=>page.locator('.zgy-gedge--highlighted')
const row=(source,ref)=>page.locator('.module-row[data-library-source="'+source+'"][data-library-ref="'+ref+'"]')
const node=id=>page.locator('article[data-node-id="'+id+'"]')
const edit=()=>requests.filter(r=>r.action==='edit'),choices=()=>requests.filter(r=>r.action==='insert-choices'),previews=()=>requests.filter(r=>r.action==='insert-preview')
const mutations=()=>requests.filter(r=>['edit','layout','undo','redo','gesture-commit'].includes(r.action))
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrix(getComputedStyle(e).transform);return{x:m.e,y:m.f,z:m.a}})
async function ready(){await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled();await settle()}
async function open(name){await page.getByRole('button',{name}).click();await expect(page.locator('.templates button.active')).toContainText(name);await ready()}
async function action(name,fn,status=200){const wait=response(name);await fn();const r=await wait;assert.equal(r.status(),status,await r.text());await ready();return r}
async function center(loc){await loc.scrollIntoViewIfNeeded();const b=await loc.boundingBox();assert.ok(b);return{x:b.x+b.width/2,y:b.y+b.height/2}}
// True native overlap is inferred from the complete browser hit stack,
// never an approximate curve coordinate. Positive candidate also has a
// conservative non-overlapping node/note/group footprint in world space.
async function point(edge,{overlap=false,collision=false}={}){
 return await (await page.waitForFunction(({sel,overlap,collision})=>{
   const el=document.querySelector(sel+' .zgy-gedge__hit'),vp=document.querySelector('.viewport'),m=el?.getScreenCTM(),len=el?.getTotalLength()
   if(!m||!len||!vp)return false
   const zoom=new DOMMatrix(getComputedStyle(vp.querySelector('.workspace')).transform).a
   const blocked=[...vp.querySelectorAll('article[data-node-id],.canvas-note,[data-testid="group-label"]')].map(n=>n.getBoundingClientRect())
   for(let i=15;i<90;i+=2){
     const p=el.getPointAtLength(len*i/100).matrixTransform(m),x=Math.round(p.x),y=Math.round(p.y)
     const candidate={x,y},list=document.elementsFromPoint(x,y),hits=list.filter(n=>n.matches('.zgy-gedge__hit'))
     if(!hits.includes(el)||!list[0]?.matches('.zgy-gedge__hit')||(overlap?hits.length<2:hits.length!==1||list[0]!==el))continue
     if(!overlap&&![[-1,0],[1,0],[0,-1],[0,1]].every(([a,b])=>document.elementFromPoint(x+a,y+b)===el))continue
     const collides=blocked.some(n=>x<n.right&&x+248*zoom>n.left&&y<n.bottom&&y+210*zoom>n.top)
     if(collides!==collision&&!overlap)continue
     return candidate
   }
   return false
 },{sel:selector(edge),overlap,collision})).jsonValue()
}

// A minimum-zoom fit can symmetrically clip the specially laid-out top wire
// lane of this oversized fixture. Only when a designated curve is genuinely
// offscreen, use native empty-canvas middle pan before the unchanged hit
// oracle, NOT force-click or find a more convenient geometric overlap.
async function topWireGeometry(){
 return canvas().evaluate((_,sels)=>{
   const vp=document.querySelector('.viewport'),root=vp.querySelector('.workspace')
   const rect=e=>{const r=e.getBoundingClientRect();return{x:r.left,y:r.top,right:r.right,bottom:r.bottom,w:r.width,h:r.height}}
   const v=rect(vp),m=new DOMMatrixReadOnly(getComputedStyle(root).transform)
   const describe=e=>({tag:e.tagName,cls:typeof e.className==='string'?e.className:e.className.baseVal,edge:e.closest('[data-edge-source]')?.getAttribute('data-edge-source')+'→'+e.closest('[data-edge-target]')?.getAttribute('data-edge-target')})
   const wires=sels.map(sel=>{
     const el=document.querySelector(sel+' .zgy-gedge__hit'),mat=el.getScreenCTM(),len=el.getTotalLength(),b=rect(el),samples=[]
     for(let i=15;i<90;i+=2){
       const p=el.getPointAtLength(len*i/100).matrixTransform(mat),x=Math.round(p.x),y=Math.round(p.y),stack=document.elementsFromPoint(x,y)
       samples.push({fraction:i,x,y,inside:x>=v.x&&x<=v.right&&y>=v.y&&y<=v.bottom,selfHit:stack.includes(el),top:stack[0]===el,wireHits:stack.filter(n=>n.matches('.zgy-gedge__hit')).length,stack:stack.slice(0,6).map(describe)})
     }
     const offscreen=(b.right<v.x||b.x>v.right||b.bottom<v.y||b.y>v.bottom)&&samples.every(p=>!p.inside)
     return {sel,bounds:b,offscreen,len,sampleCount:samples.length,inside:samples.filter(p=>p.inside).length,selfHits:samples.filter(p=>p.selfHit).length,topHits:samples.filter(p=>p.top).length,representative:[samples[0],samples[Math.floor(samples.length/2)],samples.at(-1)]}
   })
   return {viewport:v,camera:{x:m.e,y:m.f,z:m.a},selected:[...root.querySelectorAll('article[aria-selected=true]')].map(e=>e.dataset.nodeId).sort(),wires}
 },[selector(largeWire),selector(overlapWire)])
}
async function prepareTopWireLane(){
 const id='maya-fbx',file=join(drafts,id,'workspace.json'),bytes=await raw(id),model=JSON.parse(bytes).graph
 const stamp=async()=>{const s=await stat(file,{bigint:true});return [s.ino,s.size,s.mtimeNs,s.ctimeNs].map(String)}
 const beforeStamp=await stamp(),n=requests.length,issued=(await wireReadWindow()).all,initial=await topWireGeometry()
 let g=initial;const moves=[]
 // The designated upper unique wire is the only conditional trigger.
 // If it is already visible, keep the initial Fit camera, including x/z.
 if(initial.wires[0].offscreen){
   const v=g.viewport,z=g.camera.z
   const minY=Math.min(...model.nodes.map(n=>n.y)),maxY=Math.max(...model.nodes.map(n=>n.y+210))
   assert.equal(minY,0);assert.equal(maxY,3750);assert.equal(z,.25);assert((maxY-minY)*z>v.h)
   // Restore only the previous top alignment, not a generic search for a
   // click point. Use an integer physical mouse displacement; preserve x/z.
   const previous=g.camera,desired=Math.max(32,(v.h-(maxY-minY)*z)/2)-minY*z
   const dx=0,dy=Math.round(desired-previous.y)
   assert(dy>0&&dy<=v.h*.55)
   const start=await canvas().evaluate((el,dy)=>{
     const r=el.getBoundingClientRect()
     for(const fx of [.80,.20,.60,.40,.50,.90,.10])for(const fy of [.50,.20,.80,.40,.60,.10,.90]){
       const x=Math.round(r.x+r.width*fx),y=Math.round(r.y+r.height*fy)
       if(y+dy>r.top+12&&y+dy<r.bottom-12&&document.elementFromPoint(x,y)===el)return{x,y}
     }
     return null
   },dy);assert(start,'middle pan must begin on actual blank viewport')
   await page.mouse.move(start.x,start.y);await page.mouse.down({button:'middle'});await page.mouse.move(start.x,start.y+dy,{steps:8});await page.mouse.up({button:'middle'});await settle()
   g=await topWireGeometry()
   assert(g.camera.x===previous.x&&Math.abs(g.camera.y-previous.y-dy)<1&&g.camera.z===previous.z&&Math.abs(g.camera.y-desired)<1,'middle pan must restore only exact top-lane alignment')
   moves.push({start,dx,dy,desired,camera:g.camera})
   assert(g.wires.every(w=>w.inside===w.sampleCount&&!w.offscreen),'both designated wire curves must be visibly inside after camera-only setup')
 }else assert.deepEqual(g.camera,initial.camera)
 assert.deepEqual(g.selected,initial.selected);assert.equal(await raw(id),bytes);assert.deepEqual(await stamp(),beforeStamp)
 assert.equal(requests.length,n);assert.deepEqual((await wireReadWindow()).all,issued)
 console.log(JSON.stringify({label:'large-top-wire-native-pan',model:model.nodes.filter(n=>[largeWire.source,largeWire.target,overlapWire.source,overlapWire.target,'output13'].includes(n.id)).map(n=>({id:n.id,x:n.x,y:n.y})),before:initial,after:g,moves,apiDelta:0,wireReadsDelta:0,workspaceBytesAndStatUnchanged:true,selectionUnchanged:true}))
}
async function blankPoint(){
 return await canvas().evaluate(vp=>{
   const rect=vp.getBoundingClientRect(),z=new DOMMatrix(getComputedStyle(vp.querySelector('.workspace')).transform).a
   const occupied=[...vp.querySelectorAll('article[data-node-id],.canvas-note,[data-testid="group-label"]')].map(n=>n.getBoundingClientRect())
   for(let j=1;j<9;j++)for(let i=1;i<9;i++){const x=Math.round(rect.left+rect.width*i/10),y=Math.round(rect.top+rect.height*j/10)
     if(document.elementFromPoint(x,y)===vp&&!occupied.some(n=>x<n.right&&x+248*z>n.left&&y<n.bottom&&y+210*z>n.top))return {x,y}}
   throw Error('fixture has no legal blank drop')
 })
}
async function start(source,ref,p,{expectsRead=false}={}){
 if(expectsRead)await waitForWireReadSlot(source+':'+ref)
 const label=row(source,ref).locator('strong').first(),origin=await center(label)
 await page.mouse.move(origin.x,origin.y);await page.mouse.down();await page.mouse.move(p.x,p.y)
 await expect(preview()).toBeVisible();assert.equal(await preview().evaluate(e=>getComputedStyle(e).pointerEvents),'none')
}
async function markReady(edge){
 await expect(preview()).toHaveAttribute('data-drop-mode','wire')
 await expect(preview()).toHaveAttribute('data-wire-phase','ready')
 await expect(preview()).toContainText('释放插入')
 await expect(highlight()).toHaveCount(1);await expect(page.locator(selector(edge))).toHaveClass(/zgy-gedge--highlighted/)
}
async function retire(){await expect(preview()).toHaveCount(0);await expect(highlight()).toHaveCount(0);await settle()}
async function unchanged(id,prior,count){await retire();assert.equal(await raw(id),prior);assert.equal(mutations().length,count)}
async function undo(id,before){await action('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click());const state=await disk(id)
 assert.deepEqual(state.graph,before.graph);assert.deepEqual(state.layout,before.layout)}
function assertSplice(before,after,edge,ops,source,ref,chosen){
 assert.equal(ops.length,4);const [disconnect,add,input,output]=ops,id=add.id
 assert.deepEqual(disconnect,{kind:'disconnect',...edge})
 assert.equal(add.ref,ref);assert.equal(add.kind,source==='installed'?'add-installed':'add')
 if(source==='installed')assert.equal(add.sha256,chosen.sha256)
 assert.deepEqual(input,{kind:'connect',replace:false,...edge,target:id,input:chosen.input})
 assert.deepEqual(output,{kind:'connect',replace:false,...edge,source:id,output:chosen.output})
 assert.deepEqual(after.graph.nodes.filter(n=>n.id!==id),before.graph.nodes)
 assert.deepEqual(after.graph.edges,[...before.graph.edges.filter(e=>!matches(e,edge)),...ops.slice(2).map(({kind,replace,...e})=>e)])
 assert.deepEqual(after.layout,before.layout);assert.equal(after.undo.length,before.undo.length+1)
 assert.equal(after.redo.length,0);return id
}
async function insert(id,edge,source,ref,{instrument=false}={}){
 const before=await disk(id),original=await raw(id),n=edit().length,rn=choices().length,pn=previews().length,view=await camera(),vp=await canvas().boundingBox()
 const p=await point(edge),r=response('insert-choices')
 await start(source,ref,p,{expectsRead:true});const choiceResponse=await r;assert.equal(choiceResponse.status(),200,await choiceResponse.text())
 assert.deepEqual(choiceResponse.request().postDataJSON().edge,edge)
 const rows=(await choiceResponse.json()).choices.filter(c=>c.source===source&&c.ref===ref);assert.equal(rows.length,1,'real authority pair must be unique')
 await markReady(edge)
 if(process.env.STUDIO_WIRE_SCREENSHOT&&source==='builtin'&&id==='maya-blank'&&choices().length===1)await page.screenshot({path:process.env.STUDIO_WIRE_SCREENSHOT})
 // Leave the wire for a true blank target, then return, waiting for the
 // new dwell. The authority result remains one per edge in this gesture.
 if(!instrument){
   const blank=await blankPoint()
   await page.mouse.move(blank.x,blank.y);await expect(highlight()).toHaveCount(0)
   await page.mouse.move(p.x,p.y);await markReady(edge)
   assert.equal(choices().length,rn+1)
 }
 // Native hit remains exact and the ghost cannot obscure the stroke.
 assert.equal(await page.evaluate(q=>document.elementFromPoint(q.x,q.y)?.matches('.zgy-gedge__hit'),p),true)
 if(instrument){
   await page.evaluate(()=>{const rect=Element.prototype.getBoundingClientRect,all=Element.prototype.querySelectorAll,hit=document.elementsFromPoint.bind(document);let reads=0,scans=0,hits=0
      Element.prototype.getBoundingClientRect=function(...args){if(this.matches?.('article[data-node-id]')||this.closest?.('[data-port-id]'))reads++;return rect.apply(this,args)}
      Element.prototype.querySelectorAll=function(sel){if(/article\[data-node-id\]|zgy-gedge__hit|data-port-id/.test(sel))scans++;return all.call(this,sel)}
      document.elementsFromPoint=(...args)=>{hits++;return hit(...args)}
      window.__wireProbe=()=>({reads,scans,hits});window.__wireProbeReset=()=>{Element.prototype.getBoundingClientRect=rect;Element.prototype.querySelectorAll=all;document.elementsFromPoint=hit;delete window.__wireProbe;delete window.__wireProbeReset}
   })
 }
 for(let i=0;i<6;i++){await page.mouse.move(p.x+(i%2),p.y);await settle()}
 await page.mouse.move(p.x,p.y);await settle();await markReady(edge)
 assert.equal(choices().length,rn+1,'repeated hover must reuse one compatible read')
 assert.equal(edit().length,n);assert.equal(previews().length,pn);assert.equal(await raw(id),original)
 if(instrument){
   const counts=await page.evaluate(()=>window.__wireProbe());await page.evaluate(()=>window.__wireProbeReset())
   assert.equal(counts.reads,0,'held drag must not remeasure nodes/ports');assert.equal(counts.scans,0,'held drag must not scan all graph DOM')
   assert.ok(counts.hits<=8,JSON.stringify(counts))
 }
 const save=response('edit'),proof=response('insert-preview')
 await page.mouse.up()
 const checked=await proof,stored=await save;assert.equal(checked.status(),200,await checked.text());assert.equal(stored.status(),200,await stored.text())
 await retire();await ready()
 assert.equal(edit().length,n+1);assert.equal(previews().length,pn+1);assert.equal(choices().length,rn+1)
 const request=stored.request().postDataJSON(),after=await disk(id),newId=assertSplice(before,after,edge,request.operations,source,ref,rows[0])
 assert.deepEqual(checked.request().postDataJSON().operations,request.operations)
 assert.deepEqual((await stored.json()).graph,after.graph);await expect(node(newId)).toHaveCount(1);assert.equal(await node(newId).getAttribute('aria-selected'),'true')
 assert.equal(request.operations[1].x,Math.round((p.x-vp.x-view.x)/view.z));assert.equal(request.operations[1].y,Math.round((p.y-vp.y-view.y)/view.z))
 assert.deepEqual(await camera(),view,'wire splice must not fit/reveal')
 await undo(id,before);await action('redo',()=>page.getByRole('button',{name:'重做',exact:true}).click());assert.deepEqual((await disk(id)).graph,after.graph)
 await undo(id,before)
}

async function verifyRealWindowBudget(){
 const base=await raw('maya-blank'),mut=mutations().length,pn=previews().length
 const p=await point(wire),firstN=choices().length
 const origin=await center(row('builtin',builtin).locator('strong').first())
 // A dedicated real Chromium input session sends ordered native commands
 // without waiting for a separate Playwright roundtrip per mouse/key event.
 // This changes only the test driver, not DOM events, dwell or app clocks.
 const cdp=await page.context().newCDPSession(page)
 // The observer is installed before the App's window capture handlers,
 // which legitimately stop propagation of held pointer/Escape events.
 await page.evaluate(()=>{window.__studioWireBudgetInputs.length=0})
 const mouse=(type,q,button='none',buttons=0,clickCount=0)=>cdp.send('Input.dispatchMouseEvent',{type,x:q.x,y:q.y,button,buttons,clickCount})
 const key=type=>cdp.send('Input.dispatchKeyEvent',{type,key:'Escape',code:'Escape',windowsVirtualKeyCode:27,nativeVirtualKeyCode:27})
 const begin=()=>Promise.all([mouse('mouseMoved',origin),mouse('mousePressed',origin,'left',1,1),mouse('mouseMoved',p,'left',1)])
 const cancel=()=>Promise.all([key('rawKeyDown'),key('keyUp'),mouse('mouseReleased',p,'left',0,1)])
 const release=()=>mouse('mouseReleased',p,'left',0,1)
 // The entire DOM phase and monotonic issuance/event snapshot is a single
 // in-page poll. No extra locator/JSHandle roundtrips between gestures.
 const phase=expected=>page.evaluate(({expected,sel,windowMs})=>new Promise((resolve,reject)=>{
   const deadline=performance.now()+20000
   const state=()=>{const now=performance.now(),all=window.__studioWireReadTimes.slice();return {now,all,live:all.filter(row=>row.at>now-windowMs),inputs:window.__studioWireBudgetInputs.slice()}}
   const poll=()=>{
     const ghost=document.querySelector('[data-testid=library-drag-preview]'),high=[...document.querySelectorAll('.zgy-gedge--highlighted')]
     const retired=!ghost&&high.length===0
     const visible=ghost&&ghost.getBoundingClientRect().width&&getComputedStyle(ghost).pointerEvents==='none'&&
        ghost.getAttribute('data-drop-mode')==='wire'&&ghost.getAttribute('data-wire-phase')===expected
     const ok=expected==='retired'?retired:visible&&(expected==='ready'?ghost.textContent.includes('释放插入')&&high.length===1&&high[0]===document.querySelector(sel):high.length===0)
     if(ok)return resolve(expected==='ready'?true:state())
     if(performance.now()>deadline)return reject(Error('native budget phase did not settle: '+expected))
     requestAnimationFrame(poll)
   };poll()
 }),{expected,sel:selector(wire),windowMs:WINDOW_MS})
 let inputOffset=0
 function nativeGesture(state,escape){
   const events=state.inputs.slice(inputOffset);inputOffset=state.inputs.length
   assert.ok(events.every(e=>e.trusted===true),'budget input must be native trusted')
   const downs=events.filter(e=>e.type==='pointerdown'),ups=events.filter(e=>e.type==='pointerup'),keys=events.filter(e=>e.type==='keydown')
   assert.equal(downs.length,1);assert.equal(ups.length,1)
   const near=(e,q)=>Math.abs(e.x-q.x)<=1&&Math.abs(e.y-q.y)<=1
   assert.ok(near(downs[0],origin)&&downs[0].button===0&&downs[0].buttons===1,'physical library pointerdown')
   const moved=events.findIndex(e=>e.type==='pointermove'&&e.buttons===1&&near(e,p))
   assert.ok(moved>events.indexOf(downs[0])&&moved<events.indexOf(ups[0]),'actual held pointer movement to exact wire: '+JSON.stringify({events,origin,p}))
   assert.ok(near(ups[0],p)&&ups[0].button===0&&ups[0].buttons===0,'physical pointer release')
   assert.equal(keys.length,escape?1:0)
   if(escape)assert.ok(keys[0].key==='Escape'&&events.indexOf(keys[0])>moved&&events.indexOf(keys[0])<events.indexOf(ups[0]),'trusted cancellation before release')
 }
 const readCancel=async prior=>{
   // An already observed free slot cannot become occupied spontaneously:
   // only this test's next trusted gesture issues another compatibility read.
   if(!prior||prior.live.length>=WINDOW_READS)await waitForWireReadSlot('builtin:'+builtin)
   const count=choices().length,wait=response('insert-choices')
   await begin()
   const [r]=await Promise.all([wait,phase('ready')])
   if(r.status()!==200)assert.equal(r.status(),200,await r.text())
   assert.equal(r.status(),200);assert.deepEqual(r.request().postDataJSON().edge,wire)
   assert.equal(choices().length,count+1)
   await cancel();const retired=await phase('retired');nativeGesture(retired,true)
   assert.equal(await raw('maya-blank'),base);assert.equal(mutations().length,mut)
   return retired
 }
 try{
   // Every actual HTTP success belongs to its own native trusted pointer
   // gesture, exact ready/highlight, Escape and pointer release. The real
   // rolling window and 10s boundary headroom are not relaxed.
   let issued=0,state
   do{
     state=await readCancel(state);issued++
     if(state.live.length===WINDOW_READS&&state.now-state.live[0].at<10000){
       // Recheck clock after the last filesystem assertion, before probing
       // exhaustion, rather than credit a window that already aged.
       const current=await wireReadWindow()
       if(current.live.length===WINDOW_READS&&current.now-current.live[0].at<10000){state=current;break}
       state=current
     }
   }while(issued<32)
   assert.equal(state.live.length,WINDOW_READS,'runner did not reach real capacity: '+JSON.stringify(state))
   assert.ok(state.now-state.live[0].at<10000,'insufficient real budget boundary headroom')
   assert.equal(state.all.length,issued);assert.equal(choices().length,firstN+issued)
   const capacityAge=state.now-state.live[0].at,prior=choices().length
   // No pacing: the exhausted window must reject a separate actual physical
   // gesture on a compatible wire, with no HTTP request or highlight.
   await begin()
   const limited=await phase('invalid')
   assert.equal(limited.live.length,WINDOW_READS,'window expired before rejection')
   assert.equal(limited.all.length,state.all.length)
   assert.equal(choices().length,prior);assert.equal(await highlight().count(),0)
   await release();nativeGesture(await phase('retired'),false);await unchanged('maya-blank',base,mut)
   assert.equal(previews().length,pn);assert.equal(choices().length,prior)
   // Real wall-clock aging (never a fake clock/reload) restores one physical
   // read slot; it again reaches true HTTP success and exact ready phase.
   await readCancel(limited)
   assert.equal(choices().length,prior+1);assert.equal(previews().length,pn);await unchanged('maya-blank',base,mut)
   console.log('PASS: actual 16/12s rolling library read budget, exhausted gesture zero transport/zero write, aged slot recovery; native gestures='+issued+', capacityAgeMs='+Math.round(capacityAge))
 }finally{await cdp.detach()}
}

try{
 execFileSync(python,['-B','tests/web_library_wire_fixture.py',drafts,modules],{cwd:root})
 server=spawn(python,['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',drafts,'--module-directory',modules],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(Error('server timeout')),20000)
   server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timeout);resolve(m[0])}})
   server.once('exit',reject);server.once('error',reject)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const dpr=Number(process.env.STUDIO_WIRE_DPR||1);page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(e.message))
 await page.addInitScript(({budgetOnly})=>{
   if(budgetOnly){
     window.__studioWireBudgetInputs=[]
     for(const type of ['pointerdown','pointermove','pointerup','keydown'])window.addEventListener(type,e=>{
       window.__studioWireBudgetInputs.push({type:e.type,trusted:e.isTrusted,x:e.clientX,y:e.clientY,button:e.button,buttons:e.buttons,key:e.key})
     },{capture:true})
   }
   const original=window.fetch
   window.__studioWireReadTimes=[]
   window.fetch=function(input,init){
     // Same-origin fixed authoring client uses string URL and JSON body.
     if(typeof input==='string'&&input==='/api/authoring'&&typeof init?.body==='string'){
       try{const p=JSON.parse(init.body);if(p.action==='insert-choices')window.__studioWireReadTimes.push({at:performance.now(),workspace:p.workspace,revision:p.revision,edge:p.edge})}catch{/* observer only */}
     }
     return original.apply(this,arguments)
   }
 },{budgetOnly:process.env.STUDIO_WIRE_BUDGET_ONLY==='1'})
 await page.goto(url);assert.equal(await page.evaluate(()=>devicePixelRatio),dpr);await open(/空白工作流/);await expect(node('dst')).toBeVisible()
 if(process.env.STUDIO_WIRE_BUDGET_ONLY==='1'){
   await verifyRealWindowBudget()
 }else{
 // Genuine physical drag, three named themes, exactly one retained wire
 // highlight and one CAS. Builtin/installed/embedded source identity covered.
 for(const theme of ['黛青 · 扁平','国风 · 扁平','液态玻璃']){
   await action('appearance-set',async()=>{await page.getByRole('combobox',{name:'界面主题'}).click();await page.getByRole('option',{name:theme,exact:true}).click()})
   await insert('maya-blank',wire,'builtin',builtin)
 }
 await insert('maya-blank',wire,'installed',installed)
 // Pointer release before any compatibility confirmation, genuine late read,
 // and escape after a real request never become a simple node add.
 for(const stop of ['early','escape','outside','switch','wheel','focused-switch']){
   const focusToggle=page.getByTestId('wire-visibility-toggle')
   if(stop==='focused-switch'){
     await node('src').locator('.zgy-gnode__header').click()
     await expect(node('src')).toHaveAttribute('aria-selected','true')
     await focusToggle.click();await expect(focusToggle).toHaveAttribute('aria-pressed','true');await settle()
   }
   const before=await raw('maya-blank'),n=mutations().length,p=await point(wire)
   let release,arrive,finished;const held=new Promise(r=>release=r),arrived=new Promise(r=>arrive=r),done=new Promise(r=>finished=r)
   let routeError=null,hit=0
   const delay=async route=>{if(route.request().postDataJSON()?.action!=='insert-choices')return route.continue()
     hit++;try{const real=await route.fetch();assert.equal(real.status(),200);arrive();await held;await route.fulfill({response:real})}
     catch(error){routeError=error}finally{finished()}}
   await page.route('**/api/authoring',delay)
   try{
     // For early release do not wait for a rendered ghost/120ms dwell.
     let observed=null
     if(stop==='early'){
       const origin=await center(row('builtin',builtin).locator('strong'));await page.mouse.move(origin.x,origin.y);await page.mouse.down();await page.mouse.move(p.x,p.y)
     }else{
       observed=page.waitForEvent('requestfailed',{predicate:r=>r.url().endsWith('/api/authoring')&&r.postDataJSON()?.action==='insert-choices'});await start('builtin',builtin,p,{expectsRead:true})
       await Promise.race([arrived,page.waitForTimeout(20000).then(()=>{throw Error('compatible read did not arrive: '+stop)})])
     }
     if(stop==='escape')await page.keyboard.press('Escape')
     if(stop==='outside'){const q=await center(page.locator('.inspector .pane-heading'));await page.mouse.move(q.x,q.y)}
     if(stop==='focused-switch'){
       await expect(focusToggle).toBeDisabled()
       await focusToggle.focus();await page.keyboard.press('Enter');await expect(focusToggle).toHaveAttribute('aria-pressed','true')
     }
     if(stop==='switch'||stop==='focused-switch'){const abc=page.getByRole('button',{name:/精确模型导出 ABC/});await abc.focus();await page.keyboard.press('Enter');await expect(page.locator('.templates button.active')).toContainText(/精确模型导出 ABC/)}
     if(stop==='wheel'){await page.mouse.wheel(0,-90);await settle()}
     await page.mouse.up();release()
     if(observed){const failed=await observed;assert.match(failed.failure()?.errorText||'',/ABORT|CANCEL/i);await done;assert.equal(hit,1);if(routeError)assert.match(String(routeError),/abort|cancel|interception|request.*handled|invalid|not found/i)}
     await unchanged('maya-blank',before,n)
   }finally{release();await page.unroute('**/api/authoring',delay)}
   if(stop==='switch'||stop==='focused-switch')await open(/空白工作流/)
   if(stop==='focused-switch'){await expect(focusToggle).toHaveAttribute('aria-pressed','true');await focusToggle.click();await expect(focusToggle).toHaveAttribute('aria-pressed','false');await settle()}
 }
 // Authority read failures/ambiguity/truncation never elide to blank add.
 for(const mode of ['wrong-revision','wrong-pin','wrong-source','multiple','truncated']){
   const before=await raw('maya-blank'),n=mutations().length,rn=choices().length,p=await point(wire)
   const corrupt=async route=>{const req=route.request().postDataJSON();if(req?.action!=='insert-choices')return route.continue()
     const real=await route.fetch();assert.equal(real.status(),200);const fake=await real.json(),chosen=fake.choices.find(c=>c.ref===builtin)
     assert.ok(chosen)
     if(mode==='wrong-revision')fake.revision='stored:'+'0'.repeat(64)
     if(mode==='wrong-pin')chosen.sha256='0'.repeat(64)
     if(mode==='wrong-source')chosen.source='embedded'
     if(mode==='multiple')fake.choices.push({...chosen,input:'other'})
     if(mode==='truncated')fake.message='候选已截断'
     return route.fulfill({status:200,json:fake})}
   await page.route('**/api/authoring',corrupt);await start('builtin',builtin,p,{expectsRead:true})
   await expect(preview()).toHaveAttribute('data-wire-phase','invalid');assert.equal(await highlight().count(),0)
   await page.mouse.up();await unchanged('maya-blank',before,n);assert.equal(choices().length,rn+1);await page.unroute('**/api/authoring',corrupt)
 }
 // The drag permit still passes through exact read-only preview and ordinary
 // receipt admission. Failure before edit writes nothing; ambiguous real
 // commit is never reapplied and only explicit readback adopts it.
 {
   const p=await point(wire),before=await raw('maya-blank'),n=mutations().length
   const failPreview=async route=>{
     if(route.request().postDataJSON()?.action!=='insert-preview')return route.continue()
     const real=await route.fetch();assert.equal(real.status(),200)
     const fake=await real.json();fake.graph.edges.push(wire)
     return route.fulfill({status:200,json:fake})
   }
   await page.route('**/api/authoring',failPreview);await start('builtin',builtin,p,{expectsRead:true});await markReady(wire)
   const checked=response('insert-preview');await page.mouse.up();assert.equal((await checked).status(),200)
   await expect(page.locator('.canvas-footer')).toContainText('插入节点预览未确认');await unchanged('maya-blank',before,n)
   await page.unroute('**/api/authoring',failPreview)
 }
 {
   const before=await disk('maya-blank'),p=await point(wire),n=edit().length
   let actual
   const uncertain=async route=>{
     if(route.request().postDataJSON()?.action!=='edit')return route.continue()
     const real=await route.fetch();assert.equal(real.status(),200)
     actual=await real.json();return route.fulfill({status:200,json:{...actual,graph:before.graph}})
   }
   await page.route('**/api/authoring',uncertain);await start('builtin',builtin,p,{expectsRead:true});await markReady(wire)
   const saved=response('edit');await page.mouse.up();assert.equal((await saved).status(),200);await retire();await ready()
   await expect(page.locator('.canvas-footer')).toContainText('断线结果未确认')
   assert.equal(edit().length,n+1);assert.deepEqual((await disk('maya-blank')).graph,actual.graph)
   const newId=edit().at(-1).operations[1].id;await expect(node(newId)).toHaveCount(0)
   await page.unroute('**/api/authoring',uncertain)
   // Existing stale displayed wire must not reapply even if the user attempts
   // another action. Explicit readback and undo restore the original graph.
   await node('dst').locator('.zgy-gnode__header').click()
   const button=page.getByRole('button',{name:'断开 scene',exact:true})
   if(await button.isEnabled())await button.click()
   assert.equal(edit().length,n+1)
   await action('load',()=>page.getByRole('button',{name:'重新读取',exact:true}).click())
   await expect(node(newId)).toHaveCount(1);await undo('maya-blank',before)
 }
 // A truly incompatible source and a legal stroke point whose proposed card
 // intersects an existing article never create a new node.
 for(const [ref,p] of [[incompatible,await point(wire)],[builtin,await point(wire,{collision:true})]]){
   const before=await raw('maya-blank'),n=mutations().length
   if(ref===incompatible)await page.evaluate(()=>{const hit=document.elementsFromPoint.bind(document),all=Element.prototype.querySelectorAll;let stacks=0,indexScans=0
     document.elementsFromPoint=(...args)=>{stacks++;return hit(...args)}
     Element.prototype.querySelectorAll=function(sel){if(sel==='[data-insert-edge] .zgy-gedge__hit')indexScans++;return all.call(this,sel)}
     window.__plainProbe=()=>({stacks,indexScans});window.__plainReset=()=>{document.elementsFromPoint=hit;Element.prototype.querySelectorAll=all;delete window.__plainProbe;delete window.__plainReset}
   })
   await start('builtin',ref,p);await page.waitForTimeout(300);await expect(highlight()).toHaveCount(0);await page.mouse.up();await unchanged('maya-blank',before,n)
   if(ref===incompatible){const counts=await page.evaluate(()=>window.__plainProbe());await page.evaluate(()=>window.__plainReset());assert.deepEqual(counts,{stacks:0,indexScans:0},'non-splice card must not enumerate or index wire paths')}
 }
 // Invalid typed range cannot be lost by replacing the selected node's edge.
 {
   const before=await raw('maya-blank'),n=mutations().length,p=await point(wire)
   await node('dst').locator('.zgy-gnode__header').click()
   const field=await invalidFrames(page)
   const origin=await center(row('builtin',builtin).locator('strong'));await page.mouse.move(origin.x,origin.y);await page.mouse.down();await page.mouse.move(p.x,p.y)
   await page.waitForTimeout(250);await page.mouse.up();await expect(field).toHaveValue('2');await expect(page.getByLabel('结束帧')).toHaveValue('1')
   await unchanged('maya-blank',before,n);await clearInvalidFrames(field);await action('load',()=>page.getByRole('button',{name:'重新读取',exact:true}).click())
 }
 // Truly blank target invokes old one-add code, never preview/compatible API.
 {
   const p=await blankPoint(),before=await disk('maya-blank'),n=edit().length,rn=choices().length,pn=previews().length
   await start('builtin',builtin,p);const r=response('edit');await page.mouse.up();assert.equal((await r).status(),200);await retire();await ready()
   assert.equal(edit().length,n+1);assert.equal(edit().at(-1).operations.length,1);assert.equal(edit().at(-1).operations[0].kind,'add')
   assert.equal(choices().length,rn);assert.equal(previews().length,pn);await undo('maya-blank',before)
 }
 // An existing embedded pin is not silently treated as installed; explicit
 // embedded source uses the exact pinned closure and normal splice receipt.
 await open(/精确模型导出 ABC/);await expect(row('embedded',installed)).toBeVisible()
 await insert('maya-abc',wire,'embedded',installed)
 // Large actual graph: 100 nodes, 150 SVG edges, zero held full-graph scans.
 await open(/场景导出 FBX/);await expect(page.locator('article[data-node-id]')).toHaveCount(100)
 await expect(page.locator('.zgy-gedge')).toHaveCount(150)
 await prepareTopWireLane()
 await insert('maya-fbx',largeWire,'builtin',builtin,{instrument:true})
 // Two overlapping genuine native SVG stroke hit targets cannot be resolved
 // by nearest curve or whichever is above. One pointerup commits nothing.
 {
   const p=await point(overlapWire,{overlap:true}),before=await raw('maya-fbx'),n=mutations().length,rn=choices().length
   assert.ok(await page.evaluate(q=>document.elementsFromPoint(q.x,q.y).filter(e=>e.matches('.zgy-gedge__hit')).length>=2,p))
   await start('builtin',builtin,p);await page.waitForTimeout(300);await expect(highlight()).toHaveCount(0)
   await page.mouse.up();await unchanged('maya-fbx',before,n);assert.equal(choices().length,rn)
 }
 console.log('PASS: actual library drag to native unique wires; three themes/DPR'+dpr+', installed/embedded/builtin exact splice/undo, late/invalid/ambiguous/collision/draft/camera safety, blank drop, large 100/150.')
 }
 const timing=await wireReadWindow()
 // A known transport attempt may be aborted before Playwright observes the
 // network event, but every observed browser request must match a real tap.
 // Distinguish aborted issuance from a real HTTP status and budget suppression.
 const observed=choices()
 let j=0
 for(const t of timing.all){
   const r=observed[j]
   if(r&&r.workspace===t.workspace&&r.revision===t.revision&&matches(r.edge,t.edge))j++
 }
 assert.equal(j,observed.length,'unaccounted native insert-choices request')
 assert.deepEqual(errors,[])
 console.log(JSON.stringify({wireBudget:{waits:wireBudgetWaits,issued:timing.all,networkRequests:observed.length}}))
}catch(error){
 if(page&&!page.isClosed())console.error('library-wire diagnostic',JSON.stringify({timing:await wireReadWindow().catch(()=>null),waits:wireBudgetWaits,choices:choices().length,preview:await preview().getAttribute('data-wire-phase',{timeout:1000}).catch(()=>null)}))
 throw error
}finally{
 await browser?.close();if(server&&server.exitCode===null&&server.signalCode===null){const done=once(server,'exit');server.kill();await done.catch(()=>{})}
 await rm(temp,{recursive:true,force:true})
}
