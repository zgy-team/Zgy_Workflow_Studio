// Real native mouse input on the pinned Kit node socket, actual local graph
// authoring, and immutable graph bytes. Old reproduction is explicit; no JS
// dispatched event is claimed as real native input.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-socket-pan-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),draft=join(drafts,'maya-fbx','workspace.json'),audit=join(tmp,'replacements.log')
const dist=resolve(process.env.STUDIO_SOCKET_PAN_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_SOCKET_PAN_DPR||1),old=process.env.STUDIO_SOCKET_PAN_EXPECT_OLD==='1',py=process.env.STUDIO_PYTHON||'python'
assert.ok([1,2].includes(dpr))
let browser,page,server,cdp,graphBytes
const requests=[],errors=[],forbidden=[],witnesses=[],key='__STUDIO_TEST_ONLY_SOCKET_PAN_EVENTS__'
const area=()=>page.locator('.viewport'),button=name=>page.getByRole('button',{name,exact:true}),header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const port=(id,dir,name='scene')=>page.locator('article[data-node-id="'+id+'"] [data-port-direction="'+dir+'"][data-port-id="'+name+'"] button.zgy-gport__socket')
const source=()=>port('source','output'),input=()=>port('output','input'),portRow=loc=>loc.locator('xpath=ancestor::*[@data-port-id][@data-port-direction][1]')
const frames=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const camera=()=>page.locator('.workspace').evaluate(el=>{const m=new DOMMatrixReadOnly(getComputedStyle(el).transform);return {x:m.e,y:m.f,z:m.a}})
const selected=()=>page.locator('article[data-node-id][aria-selected=true]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
// The insert hit-test attribute is deliberately removed while composing.
// Witness every actual visual path by its invariant graph endpoint identity,
// including readonly/disabled lines, rather than waiting for an enabled hit.
const edges=()=>page.locator('.workspace [data-edge-source][data-edge-output][data-edge-target][data-edge-input]').evaluateAll(owners=>owners.map(owner=>{const el=owner.querySelector('path.zgy-gedge__line');if(!el)throw Error('visible logical wire missing path');const point=el.getPointAtLength(el.getTotalLength()*.45),screen=new DOMPoint(point.x,point.y).matrixTransform(el.getScreenCTM());return {source:owner.dataset.edgeSource,output:owner.dataset.edgeOutput,target:owner.dataset.edgeTarget,input:owner.dataset.edgeInput,enabled:owner.hasAttribute('data-insert-edge'),d:el.getAttribute('d'),x:screen.x,y:screen.y}}))
const edgeIdentity=({source,output,target,input})=>({source,output,target,input})
const logicalEdges=rows=>rows.map(e=>({...edgeIdentity(e),enabled:e.enabled,d:e.d}))
// Kit1.19.1 socket hover intentionally scales around its center (1.22,
// diamonds rotate/scale). The stable port anchor is the actual center, not
// the animated bounding-left edge. Record the real transform and size too.
const box=loc=>loc.evaluate(el=>{const r=el.getBoundingClientRect(),css=getComputedStyle(el),t=css.transform==='none'?new DOMMatrixReadOnly():new DOMMatrixReadOnly(css.transform),origin=css.transformOrigin.split(' ').map(parseFloat);return {x:r.left,y:r.top,width:r.width,height:r.height,cx:r.left+r.width/2,cy:r.top+r.height/2,baseWidth:el.offsetWidth,baseHeight:el.offsetHeight,origin,transform:css.transform,matrix:{a:t.a,b:t.b,c:t.c,d:t.d},hover:el.matches(':hover')}})
function checkSocketGeometry(socket,zoom,label){
 assert(socket.baseWidth>0&&socket.baseHeight>0&&socket.width>0&&socket.height>0,label+' actual socket box')
 near(socket.origin[0],socket.baseWidth/2,.5,label+' centered transform origin x');near(socket.origin[1],socket.baseHeight/2,.5,label+' centered transform origin y')
 const {a,b,c,d}=socket.matrix
 near(socket.width,zoom*(Math.abs(a)*socket.baseWidth+Math.abs(c)*socket.baseHeight),.5,label+' actual transformed width')
 near(socket.height,zoom*(Math.abs(b)*socket.baseWidth+Math.abs(d)*socket.baseHeight),.5,label+' actual transformed height')
}
const writes=async()=> (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const mark=async()=>{const bytes=await readFile(draft),rows=await edges();assert.deepEqual(rows.map(edgeIdentity),JSON.parse(bytes).graph.edges,'all actual visual wire identities, including disabled or truly empty');return {i:requests.length,writes:await writes(),bytes,edges:rows}}
const native=()=>page.evaluate(k=>window[k].slice(),key),reset=()=>page.evaluate(k=>window[k].length=0,key)
const near=(a,b,t=.5,n='')=>assert.ok(Math.abs(a-b)<t,`${n}: actual ${a}, expected ${b}`)
const shift=(p,dx,dy)=>({x:p.x+dx,y:p.y+dy})
const mask={left:1,middle:4,right:2}
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
const mutationActions=new Set(['edit','undo','redo','layout','gesture-commit','journal-commit'])
const noOverlays=()=>expect(page.locator('[data-node-picker],[data-insert-picker],[data-wire-picker],[data-wire-replace],[data-wire-preview],.node-context-menu')).toHaveCount(0)
const ready=()=>expect(button('刷新模块库')).toBeEnabled()
async function noWrites(m,label,{edgeSame=true,network=true}={}){
 await frames();if(network)assert.deepEqual(requests.slice(m.i),[],label+' scoped GET/POST traffic')
 else assert.deepEqual(requests.slice(m.i).filter(r=>mutationActions.has(r.action)),[],label+' mutation request')
 assert.deepEqual(await writes(),m.writes,label+' disk replacement');assert.deepEqual(await readFile(draft),m.bytes,label+' graph/history bytes changed')
 if(edgeSame)assert.deepEqual(logicalEdges(await edges()),logicalEdges(m.edges),label+' full logical wire set changed')
 assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[])
}
async function hit(loc,{enabled=true,disabled=false}={}){
 assert.equal(await loc.count(),1);await expect(loc).toBeVisible();if(enabled)await expect(loc).toBeEnabled();if(disabled)await expect(loc).toBeDisabled()
 return loc.evaluate(el=>{const r=el.getBoundingClientRect();for(const fy of [.5,.33,.7])for(const fx of [.5,.33,.7]){const x=Math.round(r.left+r.width*fx),y=Math.round(r.top+r.height*fy),a=document.elementFromPoint(x,y);if(a&&el.contains(a))return {x,y}}throw Error('actual pointer cannot hit requested element')})
}
async function blank(){return area().evaluate(el=>{const r=el.getBoundingClientRect();for(let y=Math.ceil(r.top+60);y<r.bottom-80;y+=31)for(let x=Math.ceil(r.left+60);x<r.right-80;x+=31)if(document.elementFromPoint(x,y)===el)return {x,y};throw Error('blank viewport hit not found')})}
async function fit(){await button('适应画布').click();await frames()}
async function choose(label,theme){if(await page.locator('.zgy-root').getAttribute('data-zgy-theme')===theme)return;const pending=response('appearance-set');await page.getByRole('combobox',{name:'界面主题'}).click();await page.getByRole('option',{name:label,exact:true}).click();assert.equal((await pending).status(),200);await expect(page.locator('.zgy-root')).toHaveAttribute('data-zgy-theme',theme);await expect(page.getByRole('combobox',{name:'界面主题'})).toBeEnabled();await frames()}
async function select(){await header('source').click();await header('frames').click({modifiers:['Control']});await frames();assert.deepEqual(await selected(),['frames','source'])}
async function scale(mode){
 await fit();let m=await camera();if(mode==='fit'){assert(m.z<.95&&m.z>=.25);return}
 // Real trusted wheel setup, measured CSS delta and bounded DPR correction.
 // It precedes the scoped mouse gesture, never injects camera state.
 const r=await area().boundingBox(),p={x:Math.round(r.x+80),y:Math.round(r.y+90)},anchor={x:p.x-r.x,y:p.y-r.y};let multiplier=dpr
 for(let i=0;i<3&&Math.abs(m.z-1)>=.004;i++){
  const prior=m,dy=Math.log(prior.z)/.0015*multiplier;await reset();await cdp.send('Input.dispatchMouseEvent',{type:'mouseWheel',x:p.x,y:p.y,deltaX:0,deltaY:dy,modifiers:0});await frames()
  const rows=(await native()).filter(e=>e.type==='wheel');assert.equal(rows.length,1);const w=rows[0];assert(w.trusted&&w.deltaMode===0&&Number.isFinite(w.deltaY)&&w.deltaY!==0);near(w.x,p.x,.01);near(w.y,p.y,.01)
  const ratio=w.deltaY/dy;assert(ratio>0&&Number.isFinite(ratio));m=await camera();near(m.z,Math.max(.25,Math.min(2.5,prior.z*Math.exp(-w.deltaY*.0015))),.0002)
  near((anchor.x-prior.x)/prior.z,(anchor.x-m.x)/m.z,.5);near((anchor.y-prior.y)/prior.z,(anchor.y-m.y)/m.z,.5);multiplier=1/ratio
 }
 assert(Math.abs(m.z-1)<.004,`actual local 1x setup ${m.z}`)
}
async function mouse(type,p,b='middle',buttons=type==='mouseReleased'?0:mask[b],pointerType='mouse'){
 // Exact pinned Playwright-like protocol prevents Chromium itself releasing
 // held-middle capture from inconsistent button:none/buttons:4. Distinct up
 // deliberately carries a different real position without an extra move.
 const value={type,x:p.x,y:p.y,button:type==='mouseMoved'?(buttons?b:'none'):b,buttons,modifiers:0,pointerType}
 if(type==='mouseMoved'||type==='mousePressed')value.force=buttons ? .5 : 0
 if(type!=='mouseMoved')value.clickCount=1
 await cdp.send('Input.dispatchMouseEvent',value)
}
async function stage(p,b='middle',pointerType='mouse'){await mouse('mouseMoved',p,b,0,pointerType);await reset();await mouse('mousePressed',p,b,mask[b],pointerType)}
function sequence(rows,p,moves,end,b='middle',wanted=null,captured=null,{pointerType='mouse',distinct=true}={}){
 const ordered=rows.filter(e=>['pointerdown','pointermove','pointerup'].includes(e.type)),down=ordered.find(e=>e.type==='pointerdown')
 assert(down?.trusted&&down.primary&&down.pointerType===pointerType,'actual primary native pointerdown')
 const exact=ordered.filter(e=>e.id===down.id);assert.deepEqual(exact.map(e=>e.type),['pointerdown',...moves.map(()=> 'pointermove'),'pointerup'],'no extra terminal/artificial move')
 assert(exact.every(e=>e.trusted&&e.primary&&e.pointerType===pointerType));assert.equal(down.button,{left:0,middle:1,right:2}[b]);assert.equal(down.buttons,mask[b]);assert.equal(exact.at(-1).button,down.button);assert.equal(exact.at(-1).buttons,0)
 const coords=[p,...moves,end];for(let i=0;i<coords.length;i++){near(exact[i].x,coords[i].x,.01,'native exact x');near(exact[i].y,coords[i].y,.01,'native exact y')}
 if(wanted)assert.deepEqual(down.socket,wanted,'trusted pointerdown targets exact Kit socket')
 if(distinct){const prev=moves.at(-1)||p;assert(end.x!==prev.x||end.y!==prev.y,'native terminal must differ')}
 if(captured!==null){
  if(captured){assert(rows.some(e=>e.type==='gotpointercapture'&&e.id===down.id&&e.trusted&&e.viewport&&e.capture),'real viewport capture event');assert(exact.slice(1).every(e=>e.viewport&&e.capture),'moves/up genuinely routed to captured viewport')}
  else{assert(!rows.some(e=>e.type==='gotpointercapture'&&e.id===down.id&&e.viewport),'old/disabled must not capture viewport');assert(exact.slice(1).every(e=>!e.capture))}
 }
 assert(!rows.some(e=>e.type==='pointercancel'&&e.id===down.id));return {id:down.id,down:p,moves,terminal:end,captured:rows.some(e=>e.type==='gotpointercapture'&&e.id===down.id&&e.viewport),target:down.socket,events:exact.map(e=>({type:e.type,x:e.x,y:e.y,viewport:e.viewport,capture:e.capture,trusted:e.trusted}))}
}
async function assertCamera(before,dx,dy,marks,label,loc){
 const after=await camera();near(after.x,before.x+dx,.5,label+' camera x');near(after.y,before.y+dy,.5,label+' camera y');near(after.z,before.z,1e-5,label+' zoom')
 const x=await box(loc);assert(x);checkSocketGeometry(marks.socket,before.z,label+' before');checkSocketGeometry(x,after.z,label+' after')
 if(Math.abs(x.x-marks.socket.x-dx)>=.5||Math.abs(x.y-marks.socket.y-dy)>=.5)console.log('SOCKET CENTER GEOMETRY WITNESS '+JSON.stringify({label,before:marks.socket,after:x,expectedDelta:{x:dx,y:dy},actualCenterDelta:{x:x.cx-marks.socket.cx,y:x.cy-marks.socket.cy}}))
 near(x.cx,marks.socket.cx+dx,.5,label+' socket center x');near(x.cy,marks.socket.cy+dy,.5,label+' socket center y')
 const afterEdges=await edges();assert(marks.edges.length>0,label+' requires actual existing edge geometry');assert.deepEqual(logicalEdges(afterEdges),logicalEdges(marks.edges));for(let i=0;i<afterEdges.length;i++){near(afterEdges[i].x,marks.edges[i].x+dx,.5,label+' edge x '+i);near(afterEdges[i].y,marks.edges[i].y+dy,.5,label+' edge y '+i)}
 await frames();assert.deepEqual(await camera(),after,label+' stale RAF');assert.deepEqual(await selected(),['frames','source'])
}
const info=(node,direction,port='scene')=>({node,direction,port})
async function panSocket(label,loc,wanted,mode='fit',{space=false,terminal=[34,17],mid=[17,8]}={}){
 await scale(mode);await select();if(space){await area().focus();await page.keyboard.down('Space');await expect(area()).toHaveClass(/space-pan-ready/)}
 const p=await hit(loc),before=await camera(),m=await mark();m.socket=await box(loc);const b=space?'left':'middle'
 await stage(p,b);if(space)await expect(area()).toHaveClass(/space-pan-dragging/)
 const move=shift(p,...mid),end=shift(p,...terminal);await mouse('mouseMoved',move,b);await mouse('mouseReleased',end,b);if(space)await page.keyboard.up('Space');await frames()
 const after=await camera(),rows=await native(),actual={x:after.x-before.x,y:after.y-before.y,selected:await selected()}
 // Print actual before asserting; old counterexample must demonstrate native
 // input and zero capture/movement rather than assume Kit stop propagation.
 const result={label,mode,dpr,actual,expected:{x:terminal[0],y:terminal[1]},rows}
 if(old||Math.abs(actual.x-terminal[0])>=.5||Math.abs(actual.y-terminal[1])>=.5)console.log('SOCKET NATIVE PAN WITNESS '+JSON.stringify(result))
 const observed=sequence(rows,p,[move],end,b,wanted,!old);witnesses.push(observed)
 if(old){near(actual.x,0,.5);near(actual.y,0,.5);assert.deepEqual(actual.selected,['frames','source']);assert(!rows.some(e=>e.type==='pointerdown-bubble'),'Kit stops native middle down on old socket')}
 else await assertCamera(before,...terminal,m,label,loc)
 await noOverlays();await noWrites(m,label)
}
async function captureLoss(){
 await fit();await select();const s=source(),p=await hit(s),m=await mark(),before=await camera();m.socket=await box(s)
 await stage(p);const mid=shift(p,14,8);await mouse('mouseMoved',mid);await frames();await assertCamera(before,14,8,m,'pre loss',s)
 const down=(await native()).find(e=>e.type==='pointerdown');assert(down?.trusted)
 await area().evaluate((el,id)=>{if(!el.hasPointerCapture(id))throw Error('actual captured viewport required');el.releasePointerCapture(id)},down.id)
 await mouse('mouseMoved',shift(p,38,19));await frames();const settled=await camera();assert((await native()).some(e=>e.type==='lostpointercapture'&&e.id===down.id&&e.trusted&&e.viewport))
 near(settled.x,before.x+14);near(settled.y,before.y+8);await mouse('mouseReleased',shift(p,45,28));await frames();assert.deepEqual(await camera(),settled);await noWrites(m,'native capture loss');await noOverlays()
 // Immediate independent gesture with no fit/reload/reselection.
 const q=await hit(input()),prior=await camera(),next=await mark();next.socket=await box(input());await stage(q);await mouse('mouseReleased',shift(q,9,7));await frames();sequence(await native(),q,[],shift(q,9,7),'middle',info('output','input'),true);await assertCamera(prior,9,7,next,'immediate after loss',input());await noWrites(next,'immediate after loss')
}
async function wrongAndFailCapture(){
 await fit();await select();const s=source(),p=await hit(s),m=await mark(),before=await camera();m.socket=await box(s)
 await stage(p);const mid=shift(p,11,7);await mouse('mouseMoved',mid);await frames();const saved=await camera(),down=(await native()).find(e=>e.type==='pointerdown')
 // Explicitly synthetic wrong-pointer tear-down fault injection. Actual
 // matching native up remains valid; do not call this synthetic event native.
 await area().evaluate((el,id)=>el.dispatchEvent(new PointerEvent('pointerup',{pointerId:id+987,button:1,buttons:0,clientX:1,clientY:1,pointerType:'mouse',isPrimary:true,bubbles:true})),down.id);await frames();assert.deepEqual(await camera(),saved);assert((await native()).some(e=>e.type==='pointerup'&&!e.trusted&&e.id!==down.id))
 const end=shift(p,23,13);await mouse('mouseReleased',end);await frames();sequence(await native(),p,[mid],end,'middle',info('source','output'),true);await assertCamera(before,23,13,m,'wrong pointer must not retire',s);await noWrites(m,'wrong pointer')
 // An explicitly injected capture API failure during real native input:
 // candidate must roll back its own admission and leave subsequent gestures.
 await fit();await select();const q=await hit(input()),prior=await camera(),fail=await mark();let restored=false
 await area().evaluate(el=>{Object.defineProperty(el,'setPointerCapture',{configurable:true,value(){throw new DOMException('QA injected capture failure','NotFoundError')}})})
 try{await stage(q);const mv=shift(q,20,11),up=shift(q,30,16);await mouse('mouseMoved',mv);await mouse('mouseReleased',up);await frames();sequence(await native(),q,[mv],up,'middle',info('output','input'),false);assert.deepEqual(await camera(),prior);assert.deepEqual(await selected(),['frames','source']);await noWrites(fail,'injected capture refusal')}
 finally{await area().evaluate(el=>delete el.setPointerCapture);restored=true}assert(restored)
 await panSocket('next actor after capture refusal',input(),info('output','input'))
}
async function openActualPicker(){
 await fit();await select();const openFrom=await hit(source()),pickerAt=await area().evaluate(el=>{const r=el.getBoundingClientRect();for(let y=Math.floor(r.bottom-85);y>r.top+r.height*.55;y-=27)for(let x=Math.floor(r.right-75);x>r.left+r.width*.68;x-=27)if(document.elementFromPoint(x,y)===el)return {x,y};throw Error('far-right blank picker hit not found')}),openMark=await mark(),choices=response('choices')
 const mid={x:Math.round((openFrom.x+pickerAt.x)/2),y:Math.round((openFrom.y+pickerAt.y)/2)}
 await stage(openFrom,'left');await mouse('mouseMoved',mid,'left');await mouse('mouseMoved',pickerAt,'left');await mouse('mouseReleased',pickerAt,'left');const chosen=await choices;assert.equal(chosen.status(),200)
 sequence(await native(),openFrom,[mid,pickerAt],pickerAt,'left',info('source','output'),null,{distinct:false})
 assert.equal(chosen.request().postDataJSON().id,'source');await expect(page.locator('[data-wire-picker]')).toBeVisible();await expect(page.getByRole('textbox',{name:'搜索兼容节点'})).toBeFocused();await noWrites(openMark,'actual left wire picker read only',{network:false});assert.deepEqual(requests.slice(openMark.i).map(r=>r.action),['choices'])
}
async function actualPickerOutside(){
 // A real old/candidate left wire drag opens one actual choices query. A
 // separate trusted middle press outside the popup closes it in both builds
 // before any movement. Candidate capture does not alter this old behavior;
 // it only permits subsequent movement when the user actually pans.
 await openActualPicker();const p=await hit(input()),before=await camera(),m=await mark()
 await stage(p);await expect(page.locator('[data-wire-picker]')).toHaveCount(0);assert.deepEqual(await camera(),before);assert.deepEqual(await selected(),['frames','source'])
 await mouse('mouseReleased',p);await frames();const evidence=sequence(await native(),p,[],p,'middle',info('output','input'),!old,{distinct:false})
 assert.deepEqual(await camera(),before);assert.deepEqual(await selected(),['frames','source']);await noOverlays();await noWrites(m,'stationary outside press dismissal (old/candidate)')
 console.log('ACTUAL WIRE PICKER OUTSIDE PRESS '+JSON.stringify({dpr,old,closedBeforeMove:true,cameraUnchanged:true,evidence}))
 if(!old){
  // Reopen the actual picker, then its usual outside dismissal happens on
  // the press before the genuine middle move/up; no new read or write.
  await openActualPicker();const q=await hit(input()),move=shift(q,9,6),end=shift(q,20,14),start=await camera(),scope=await mark();scope.socket=await box(input())
  await stage(q);await expect(page.locator('[data-wire-picker]')).toHaveCount(0);assert.deepEqual(await camera(),start)
  await mouse('mouseMoved',move);await mouse('mouseReleased',end);await frames();sequence(await native(),q,[move],end,'middle',info('output','input'),true);await assertCamera(start,20,14,scope,'middle pan after usual outside picker dismissal',input());await noWrites(scope,'picker dismissal and actual pan without query/write')
 }
}
async function pendingAndPicker(){
 await fit();await select();const pre=await mark();await source().click();await expect(page.locator('.canvas-footer')).toContainText('点选另一方向');await expect(page.getByTestId('canvas-focus-toggle')).toBeDisabled();await expect(portRow(source())).toHaveClass(/zgy-gport--compatible/);await noWrites(pre,'left port tap pending')
 const p=await hit(input()),before=await camera(),m=await mark();m.socket=await box(input());await stage(p);await mouse('mouseReleased',p);await frames();sequence(await native(),p,[],p,'middle',info('output','input'),true,{distinct:false});assert.deepEqual(await camera(),before);await expect(page.getByTestId('canvas-focus-toggle')).toBeDisabled();await expect(portRow(source())).toHaveClass(/zgy-gport--compatible/);await noWrites(m,'middle stationary socket preserves pending')
 const t=await hit(input()),mid=shift(t,7,5),end=shift(t,18,11),previous=await camera(),moving=await mark();moving.socket=await box(input());await stage(t);await expect(portRow(source())).toHaveClass(/zgy-gport--compatible/);await mouse('mouseMoved',mid);await expect(portRow(source())).not.toHaveClass(/zgy-gport--compatible/);await mouse('mouseReleased',end);await frames();await expect(page.getByTestId('canvas-focus-toggle')).toBeEnabled();sequence(await native(),t,[mid],end,'middle',info('output','input'),true);await assertCamera(previous,18,11,moving,'middle movement invalidates pending',input());await noWrites(moving,'pending invalidation without request')
 // Unlike a bare pending port, the actual wire picker has a long-standing
 // outside-pointerdown dismiss handler that runs at window capture before
 // the viewport. Compare the real old and candidate behavior separately.
 await actualPickerOutside()
 // Actual existing blank right-click picker retains its one read-only query.
 await fit();const q=await blank(),scope=await mark(),pending=response('palette');await stage(q,'right');await mouse('mouseReleased',q,'right');const r=await pending;assert.equal(r.status(),200);await expect(page.locator('[data-node-picker]')).toBeVisible();assert.deepEqual(requests.slice(scope.i).map(x=>x.action),['palette']);await noWrites(scope,'right picker read only',{network:false});await page.keyboard.press('Escape');await noOverlays()
 // Right click on actual socket must remain neither pan nor picker.
 await select();const p2=await hit(source()),c=await camera(),rmark=await mark();await stage(p2,'right');await mouse('mouseReleased',p2,'right');await frames();sequence(await native(),p2,[],p2,'right',info('source','output'),false,{distinct:false});assert.deepEqual(await camera(),c);await noOverlays();await noWrites(rmark,'right socket unchanged')
}
async function disabledAndFurniture(){
 await fit();await select();await button('封装节点').click();await expect(button('取消')).toBeVisible();await frames();const loc=input(),p=await hit(loc,{enabled:false,disabled:true}),m=await mark(),prior=await camera(),up=shift(p,24,13),move=shift(p,12,6)
 assert(m.edges.length>0&&m.edges.every(e=>!e.enabled),'compose fixture retains its rendered noninteractive wires');await stage(p);await mouse('mouseMoved',move);await mouse('mouseReleased',up);await frames();const rows=await native(),delta=await camera();console.log('DISABLED SOCKET NATIVE WITNESS '+JSON.stringify({dpr,old,before:prior,after:delta,rows}));if(rows.some(e=>e.type==='pointerdown'))sequence(rows,p,[move],up,'middle',info('output','input'),false);else{assert(rows.some(e=>e.type==='pointermove'||e.type==='pointerup'),'native disabled input still observed a physical move or release');assert(!rows.some(e=>e.type==='gotpointercapture'&&e.viewport||e.capture));assert(rows.every(e=>e.trusted))}assert.deepEqual(delta,prior);await noWrites(m,'disabled socket unchanged');await button('取消').click();await frames()
 const toolbar=button('适应画布'),q=await hit(toolbar),before=await camera(),scope=await mark();await stage(q);await mouse('mouseMoved',shift(q,9,2));await mouse('mouseReleased',shift(q,15,4));await frames();sequence(await native(),q,[shift(q,9,2)],shift(q,15,4),'middle',null,false);assert.deepEqual(await camera(),before);await noWrites(scope,'non-node toolbar unchanged');await noOverlays()
}
async function ordinaryControls(){
 for(const [label,loc] of [['header',header('source')],['blank',null]]){
  await fit();await select();const p=loc?await hit(loc):await blank(),m=await mark(),before=await camera();m.socket=await box(source());const mid=shift(p,13,8),end=shift(p,29,16)
  await stage(p);await mouse('mouseMoved',mid);await mouse('mouseReleased',end);await frames();sequence(await native(),p,[mid],end,'middle',null,true);await assertCamera(before,29,16,m,'ordinary '+label,source());await noWrites(m,'ordinary '+label)
 }
 // Other pointer types remain excluded from the new socket admission.
 await fit();await select();const p=await hit(source()),m=await mark(),before=await camera(),mid=shift(p,13,8),end=shift(p,29,16)
 await stage(p,'middle','pen');await mouse('mouseMoved',mid,'middle',4,'pen');await mouse('mouseReleased',end,'middle',0,'pen');await frames();sequence(await native(),p,[mid],end,'middle',info('source','output'),false,{pointerType:'pen'});assert.deepEqual(await camera(),before);await noWrites(m,'pen middle on socket unchanged')
}
async function directWireAndUndo(){
 // Call immediately after last actual socket pan with no camera reset. The
 // free input is preseeded without its source edge, all other edges intact.
 const m=await mark(),graph=JSON.parse(m.bytes),a=await hit(source()),b=await hit(input()),waiting=response('edit')
 await stage(a,'left');const moves=[.25,.5,.75,1].map(t=>({x:Math.round(a.x+(b.x-a.x)*t),y:Math.round(a.y+(b.y-a.y)*t)}));for(const p of moves)await mouse('mouseMoved',p,'left');await mouse('mouseReleased',b,'left')
 const r=await waiting;assert.equal(r.status(),200);const res=await r.json();const expected={source:'source',output:'scene',target:'output',input:'scene'}
 assert.deepEqual(r.request().postDataJSON().operations,[{kind:'connect',...expected,replace:false}]);await ready();await frames()
 const ordered=(await native()).filter(x=>['pointerdown','pointermove','pointerup'].includes(x.type));assert(ordered[0]?.trusted&&ordered[0].socket?.node==='source');assert(ordered.at(-1)?.trusted&&ordered.at(-1).type==='pointerup');near(ordered.at(-1).x,b.x,.01);near(ordered.at(-1).y,b.y,.01)
 const saved=JSON.parse(await readFile(draft));assert.deepEqual(saved.graph,res.graph);assert.deepEqual(saved.graph.edges,[...graph.graph.edges,expected]);assert.deepEqual(saved.layout,graph.layout);assert.deepEqual(saved.graph.nodes,graph.graph.nodes);assert.deepEqual(requests.slice(m.i).filter(x=>mutationActions.has(x.action)).map(x=>x.action),['edit']);assert.deepEqual(await writes(),[...m.writes,'workspace.json'])
 const priorWrites=await writes(),i=requests.length,undo=response('undo');await button('撤销').click();const undoRes=await undo;assert.equal(undoRes.status(),200);const und=await undoRes.json();await ready();await frames();assert.deepEqual(und.graph,graph.graph);assert.deepEqual(und.layout,graph.layout);assert.deepEqual(JSON.parse(await readFile(draft)).graph,graph.graph);assert.deepEqual(requests.slice(i).filter(x=>mutationActions.has(x.action)).map(x=>x.action),['undo']);assert.deepEqual(await writes(),[...priorWrites,'workspace.json']);await noOverlays()
}
try{
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8')),pos={source:[0,0],output:[560,0],frames:[560,320],result:[1500,170]}
 for(const n of graph.nodes)[n.x,n.y]=pos[n.id]
 graph.edges=graph.edges.filter(e=>!(e.source==='source'&&e.target==='output'&&e.input==='scene'))
 await mkdir(join(drafts,'maya-fbx'),{recursive:true});await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))
 const setup=spawnSync(py,['-B','-c',`import sys
from workflow_studio.authoring import GraphAuthoring
api=GraphAuthoring(sys.argv[1]);w='maya-fbx'
def call(action,state=None,**extra):
 if state:extra['revision']=state['revision']
 return api.dispatch(dict(api=1,action=action,workspace=w,**extra))
s=call('load');s=call('edit',s,operations=[dict(kind='rename',name='Socket fixture history A')]);s=call('edit',s,operations=[dict(kind='rename',name='Socket fixture history B')]);call('undo',s)`,drafts],{cwd:root,encoding:'utf8'});assert.equal(setup.status,0,setup.stderr)
 graphBytes=await readFile(draft);const history=JSON.parse(graphBytes);assert(history.undo.length>0&&history.redo.length>0);assert(history.graph.edges.length>0)
 await writeFile(audit,'')
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.normcase(os.path.realpath(sys.argv[2]))
def audit(event,args):
 if event=='os.rename' and isinstance(args[1],(str,bytes)):
  path=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
  if path.startswith(base+os.sep):
   with open(sys.argv[4],'a',encoding='utf8',newline='\\r\\n') as f:f.write(os.path.basename(path)+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3]);print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('server startup')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('exit',c=>no(Error('server exit '+c)))})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})});page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 // Pre-app passive observers see even events consumed by Kit's propagation
 // guard. They never dispatch events or change actual canvas behavior.
 await page.addInitScript(k=>{const log=[];Object.defineProperty(window,k,{value:log});function rec(e,type=e.type){const v=document.querySelector('.viewport'),b=e.target?.closest?.('button.zgy-gport__socket'),row=b?.closest('[data-port-direction][data-port-id]'),node=row?.closest('article[data-node-id]');log.push({type,trusted:e.isTrusted,id:e.pointerId,primary:e.isPrimary,pointerType:e.pointerType,x:e.clientX,y:e.clientY,button:e.button,buttons:e.buttons,viewport:e.target===v,capture:Number.isInteger(e.pointerId)&&Boolean(v?.hasPointerCapture(e.pointerId)),socket:node?{node:node.dataset.nodeId,direction:row.dataset.portDirection,port:row.dataset.portId}:null,deltaY:e.deltaY,deltaMode:e.deltaMode})}for(const name of ['pointerdown','pointermove','pointerup','pointercancel','gotpointercapture','lostpointercapture','wheel'])window.addEventListener(name,rec,{capture:true,passive:true});window.addEventListener('pointerdown',e=>rec(e,'pointerdown-bubble'),{passive:true})},key)
 page.on('request',r=>{const p=new URL(r.url()).pathname;if(p.startsWith('/api/'))requests.push({method:r.method(),path:p,action:r.method()==='POST'&&p==='/api/authoring'?r.postDataJSON()?.action:undefined});if(p.startsWith('/api/execution'))forbidden.push(p)});page.on('pageerror',e=>errors.push(e.message));page.on('download',e=>forbidden.push(e.suggestedFilename()))
 cdp=await page.context().newCDPSession(page);await page.goto(url);await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelectorAll('article[data-node-id]').length===4);await ready();await expect(page.getByRole('combobox',{name:'界面主题'})).toBeEnabled();await frames();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 if(old){
  await panSocket('OLD output socket actual native middle is not routed',source(),info('source','output'));await panSocket('OLD input socket actual native middle is not routed',input(),info('output','input'));await actualPickerOutside();await disabledAndFurniture();assert.deepEqual(await readFile(draft),graphBytes);console.log('REPRODUCED old input/output socket trusted middle press stopped by Kit, no viewport capture or movement; graph bytes unchanged DPR'+dpr)
 }else{
  for(const [label,theme] of [['液态玻璃','liquid-dark'],['黛青 · 扁平','daiqing-dark'],['国风 · 扁平','heritage']]){await choose(label,theme);for(const mode of ['fit','one']){
   await panSocket(theme+' '+mode+' output',source(),info('source','output'),mode);await panSocket(theme+' '+mode+' input',input(),info('output','input'),mode)
  }}
  await panSocket('Space left from socket unchanged',source(),info('source','output'),'fit',{space:true});await ordinaryControls();await captureLoss();await wrongAndFailCapture();await pendingAndPicker();await disabledAndFurniture()
  await panSocket('final socket pan immediately before left wire',source(),info('source','output'));assert.deepEqual(await readFile(draft),graphBytes);await directWireAndUndo();assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[])
  console.log('PASS actual native socket middle pan DPR'+dpr+'; 3 themes fit/local1x, in/out, real captured terminal and exact camera/socket/edge, loss/fault/Space/right/pending and disabled behavior, zero scoped pan writes, separate actual left wire + undo.')
 }
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
