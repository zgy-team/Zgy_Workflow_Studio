// Production dist, actual mouse/keyboard, real loopback Python CAS.
// Run with STUDIO_GROUP_TITLE_DPR=1/2. No source instrumentation.
import assert from 'node:assert/strict'
import {spawn,execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-group-title-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),audit=join(tmp,'audit.log'),id='maya-fbx',draft=join(drafts,id,'workspace.json')
const dist=resolve(process.env.STUDIO_GROUP_TITLE_DIST||join(root,'desktop/web/dist')),py=process.env.STUDIO_PYTHON||'python'
const dpr=Number(process.env.STUDIO_GROUP_TITLE_DPR||1);assert.ok([1,2].includes(dpr))
const requests=[],errors=[]
let server,browser,page
const file=()=>readFile(draft,'utf8'),disk=async()=>JSON.parse(await file())
const writes=async()=>(await readFile(audit,'utf8')).length
const mutations=()=>requests.filter(r=>['edit','layout','gesture-commit','undo','redo'].includes(r.action))
const mark=async()=>({bytes:await file(),writes:await writes(),mutations:mutations().length})
const snap=x=>({graph:x.graph,layout:x.layout})
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
const header=n=>page.locator('article[data-node-id="'+n+'"] .zgy-gnode__header')
const label=n=>page.locator('.visual-group[data-annotation-id="'+n+'"]').getByTestId('group-label')
const area=()=>page.locator('.viewport')
const selected=()=>page.locator('article[data-node-id][aria-selected="true"]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform)
const exactIds=list=>[...new Set(list)].sort()
const groupA='group-a',groupB='group-b',a='source',b='frames',c='output',d='result'
const members={[groupA]:[a,b],[groupB]:[b,c]}
const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
const xy={[a]:[0,0],[b]:[520,420],[c]:[1000,0],[d]:[1000,430]}
for(const n of graph.nodes)[n.x,n.y]=xy[n.id]
const layout={groups:[{id:groupA,title:'组 A',nodeIds:members[groupA]},{id:groupB,title:'组 B',nodeIds:members[groupB]},{id:'group-unrelated',title:'无关组',nodeIds:[d]}],notes:[{id:'inside-a',text:'组A内的注释不随组拖动',x:260,y:250}]}
const wait=async(fn,label)=>{const start=Date.now();while(Date.now()-start<20000){if(await fn())return;await new Promise(r=>setTimeout(r,15))}throw Error('wait '+label)}
async function noChange(m){await settle();assert.equal(await file(),m.bytes);assert.equal(await writes(),m.writes);assert.equal(mutations().length,m.mutations)}
async function chooseC(){await header(c).click();await settle();assert.deepEqual(await selected(),[c])}
async function focusFit(){await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()}
async function open(name){await page.getByRole('button',{name}).click();await expect(page.locator('.templates button.active')).toContainText(name);await ready();await settle()}
async function point(loc){const r=await loc.boundingBox();assert.ok(r);const p={x:Math.round(r.x+r.width*.5),y:Math.round(r.y+r.height*.5)};const hit=await loc.evaluate((e,p)=>{const top=document.elementFromPoint(p.x,p.y),v=document.querySelector('.viewport').getBoundingClientRect();return {ok:e.contains(top),target:e.outerHTML.slice(0,300),hit:top?.outerHTML?.slice(0,300),viewport:[v.x,v.y,v.width,v.height],camera:document.querySelector('.workspace').style.transform,p}},p);assert.ok(hit.ok,'real title pointer occluded '+JSON.stringify(hit));return p}
async function begin(group,dx,dy){
 const p=await point(label(group));await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(p.x+dx,p.y+dy,{steps:10});await settle();return {p,dx,dy}
}
async function closeDialog(){await expect(page.getByTestId('annotation-input')).toBeVisible();await page.getByTestId('annotation-cancel').click();await expect(page.getByTestId('annotation-input')).toHaveCount(0);await settle()}
const noDialog=()=>expect(page.getByTestId('annotation-input')).toHaveCount(0)
async function geometry(){
 const result=await page.evaluate(layout=>{
   const root=document.querySelector('.workspace'),rect=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]}
   const nodes=Object.fromEntries([...root.querySelectorAll('article[data-node-id]')].map(n=>{const m=new DOMMatrix(getComputedStyle(n).transform);return[n.dataset.nodeId,{x:m.e,y:m.f,h:n.offsetHeight,rect:rect(n)}]}))
   const groups=Object.fromEntries([...root.querySelectorAll('.visual-group')].map(e=>{const m=new DOMMatrix(getComputedStyle(e).transform),row=layout.groups.find(g=>g.id===e.dataset.annotationId),ns=row.nodeIds.map(n=>nodes[n])
     const x=Math.min(...ns.map(n=>n.x))-14,y=Math.min(...ns.map(n=>n.y))-38,expected=[x,y,Math.max(...ns.map(n=>n.x))+248+14-x,Math.max(...ns.map(n=>n.y+(n.h||130)))+14-y]
     return [row.id,{rect:rect(e),geometry:[m.e,m.f,parseFloat(e.style.width),parseFloat(e.style.height)],expected}]
   }))
   const wires=[...root.querySelectorAll('[data-insert-edge]')].map(e=>{const curve=e.querySelector('.zgy-gedge__hit'),m=curve.getScreenCTM(),errors=[]
     for(const [name,dir,port,len] of [[e.dataset.edgeSource,'output',e.dataset.edgeOutput,0],[e.dataset.edgeTarget,'input',e.dataset.edgeInput,curve.getTotalLength()]]){
       const socket=root.querySelector('[data-node-id="'+name+'"] [data-port-direction="'+dir+'"][data-port-id="'+port+'"] button');if(!socket)throw Error('missing actual socket')
       const r=socket.getBoundingClientRect(),p=curve.getPointAtLength(len).matrixTransform(m);errors.push(Math.hypot(r.x+r.width/2-p.x,r.y+r.height/2-p.y))
     }
     return {id:e.getAttribute('data-insert-edge'),source:e.dataset.edgeSource,target:e.dataset.edgeTarget,path:curve.getAttribute('d'),errors}
   })
   return {nodes,groups,wires,notes:[...root.querySelectorAll('.canvas-note')].map(n=>({id:n.dataset.annotationId,rect:rect(n),style:n.getAttribute('style')}))}
 },layout)
 for(const g of Object.values(result.groups))for(let i=0;i<4;i++)assert.ok(Math.abs(g.geometry[i]-g.expected[i])<.15,JSON.stringify(g))
 assert.equal(result.wires.length,graph.edges.length)
 for(const w of result.wires)assert.ok(Math.max(...w.errors)<1.5,JSON.stringify(w))
 return result
}
function movedCorrect(before,after,ids,dx,dy){
 for(const [name,g] of Object.entries(before.nodes)){
   const next=after.nodes[name]
   if(ids.includes(name)){assert.ok(Math.abs(next.rect[0]-g.rect[0]-dx)<1.5&&Math.abs(next.rect[1]-g.rect[1]-dy)<1.5,JSON.stringify({name,dx,dy,before:g,after:next}))}
   else assert.deepEqual(next,g)
 }
 assert.deepEqual(after.notes,before.notes)
 for(const g of layout.groups)if(!g.nodeIds.some(id=>ids.includes(id)))assert.deepEqual(after.groups[g.id],before.groups[g.id])
 const old=new Map(before.wires.map(w=>[w.id,w.path]))
 for(const w of after.wires)if(!ids.includes(w.source)&&!ids.includes(w.target))assert.equal(w.path,old.get(w.id))
}
function applyTranslate(doc,op){
 const result=structuredClone(doc)
 for(const n of result.graph.nodes)if(op.ids.includes(n.id)){n.x+=op.dx;n.y+=op.dy}
 return result
}
function pendingReceipt(){return {commit:response('gesture-commit'),proof:response('gesture-receipt'),load:response('load')}}
async function receipt(waits,ids){
 const [c,p,l]=await Promise.all([waits.commit,waits.proof,waits.load]);for(const r of [c,p,l])assert.equal(r.status(),200,await r.text())
 const sent=c.request().postDataJSON(),accepted=await c.json(),check=await p.json(),state=await l.json()
 assert.deepEqual({...p.request().postDataJSON(),action:'gesture-commit'},sent);assert.equal(sent.operation.kind,'translate')
 assert.deepEqual(exactIds(sent.operation.ids),exactIds(ids));assert.equal(sent.operation.ids.length,ids.length,'shared member duplicated')
 assert.deepEqual(accepted,check);assert.equal(accepted.status,'current');assert.equal(state.revision,accepted.revision)
 await settle();return {op:sent.operation,state}
}
async function history(action,wanted){
 const m=await mark(),r=response(action);await page.getByRole('button',{name:action==='undo'?'撤销':'重做',exact:true}).click();assert.equal((await r).status(),200)
 await ready();await settle();assert.equal(await writes(),m.writes+1);assert.equal(mutations().length,m.mutations+1);const final=await disk();assert.deepEqual(snap(final),snap(wanted));await geometry()
}
async function dragCommit(group,{outside=false,dx=34,dy=21,alreadySelected=false}={}){
 if(!alreadySelected)await chooseC();else assert.deepEqual(await selected(),[c]);const old=await disk(),m=await mark(),before=await geometry(),oldCamera=await camera()
 if(outside){const p=await point(label(group)),v=await area().boundingBox();dx=Math.round(v.x-16-p.x);dy=18;assert.ok(p.x+dx<v.x)}
 await begin(group,dx,dy)
 await noDialog();assert.deepEqual(await selected(),exactIds(members[group]));movedCorrect(before,await geometry(),members[group],dx,dy)
 // Captured real pointer may leave the viewport like ordinary node drag;
 // a genuine held pointerup still commits exactly the intended translate.
 await noChange(m);const waiting=pendingReceipt();await page.mouse.up();const {op,state}=await receipt(waiting,members[group])
 await noDialog();assert.equal(await writes(),m.writes+1);assert.equal(mutations().length,m.mutations+1)
 assert.equal(await area().evaluate(v=>document.activeElement===v),true,'title drag should return keyboard focus to canvas')
 const saved=await disk();assert.deepEqual(snap(saved),snap(state))
 const want=applyTranslate(old,op)
 for(const n of saved.graph.nodes){const e=want.graph.nodes.find(x=>x.id===n.id);assert.ok(Math.abs(n.x-e.x)<1.01&&Math.abs(n.y-e.y)<1.01)}
 assert.deepEqual(saved.graph.edges,old.graph.edges);assert.deepEqual(saved.layout,old.layout);assert.equal(await camera(),oldCamera)
 await geometry();await history('undo',old);await history('redo',saved);await history('undo',old)
}
async function cancelMode(mode){
 await chooseC();const oldCamera=await camera(),m=await mark(),before=await geometry(),{p}=await begin(groupA,30,19)
 movedCorrect(before,await geometry(),members[groupA],30,19)
 if(mode==='escape')await page.keyboard.press('Escape')
 if(mode==='escape-input'){await page.getByPlaceholder('搜索节点').focus();await page.keyboard.press('Escape')}
 if(mode==='blur')await page.evaluate(()=>window.dispatchEvent(new Event('blur')))
 if(mode==='capturelost'||mode==='lost-outside'){
   await label(groupA).evaluate(e=>{e.dataset.realLost='0';e.addEventListener('lostpointercapture',ev=>{if(ev.isTrusted)e.dataset.realLost='1'},{once:true});if(!e.hasPointerCapture(1))throw Error('real title capture missing');e.releasePointerCapture(1)})
   const v=await area().boundingBox();await page.mouse.move(mode==='lost-outside'?Math.round(v.x-10):p.x+31,p.y+20)
   await expect(label(groupA)).toHaveAttribute('data-real-lost','1')
 }
 await page.mouse.up();await settle();await noDialog();assert.deepEqual(await selected(),[c]);assert.equal(await camera(),oldCamera)
 await noChange(m);const restored=await geometry();assert.deepEqual(restored.nodes,before.nodes);assert.deepEqual(restored.groups,before.groups);assert.deepEqual(restored.notes,before.notes)
}
try{
 execFileSync(py,['-B','tests/web_library_wire_fixture.py',drafts,modules],{cwd:root})
 await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))
 await writeFile(audit,'')
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
target=os.path.abspath(os.path.join(sys.argv[2],'maya-fbx','workspace.json'))
def audit(event,args):
    if event=='os.rename' and isinstance(args[1],(str,bytes)) and os.path.abspath(os.fsdecode(args[1]))==target:
        with open(sys.argv[4],'ab') as log: log.write(b'1')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print('http://127.0.0.1:%d/'%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 await page.goto(url);await expect(label(groupA)).toBeVisible();await ready();await settle()
 assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 for(const theme of ['黛青 · 扁平','国风 · 扁平','液态玻璃']){
   await page.getByRole('combobox',{name:'界面主题'}).click();const option=page.getByRole('option',{name:theme,exact:true})
   if(await option.getAttribute('aria-selected')==='true')await page.keyboard.press('Escape')
   else {const r=response('appearance-set');await option.click();assert.equal((await r).status(),200)}
   await focusFit()
   // Native plain click, subthreshold movement, keyboard Enter retained.
   for(const action of ['click','tiny','keyboard']){
     await chooseC();const m=await mark()
     if(action==='click')await label(groupA).click()
     if(action==='tiny'){const p=await point(label(groupA));await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(p.x+1,p.y);await page.mouse.up()}
     if(action==='keyboard'){await label(groupA).focus();await page.keyboard.press('Enter')}
     await expect(page.getByTestId('annotation-input')).toHaveValue('组 A');await closeDialog();await noChange(m)
   }
   await dragCommit(groupA);await dragCommit(groupB)
   // Genuine non-viewport release retains the same layout-drag contract.
   await dragCommit(groupA,{outside:true})
   for(const mode of ['escape','escape-input','capturelost','lost-outside','blur'])await cancelMode(mode)
   // Ctrl/Shift-held long drag must never admit a group translate. Release
   // over a different physical element (not a fabricated click).
   for(const modifier of ['Control','Shift']){
     await chooseC();const m=await mark(),before=await geometry(),p=await point(label(groupA))
     await page.keyboard.down(modifier);await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(p.x+90,p.y+75,{steps:6});await page.mouse.up();await page.keyboard.up(modifier);await settle()
     await noDialog();await noChange(m);assert.deepEqual(await selected(),[c]);assert.deepEqual((await geometry()).nodes,before.nodes)
   }
   // Armed Space over title must pan rather than move nodes/open edit.
   await focusFit();await chooseC();const m=await mark(),before=await geometry(),oldCamera=await camera()
   await area().focus();await page.keyboard.down('Space');await expect(area()).toHaveClass(/space-pan-ready/)
   const p=await point(label(groupA));await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(p.x+42,p.y+25,{steps:8});await page.mouse.up();await page.keyboard.up('Space');await settle()
   assert.notEqual(await camera(),oldCamera);await noDialog();await noChange(m);assert.deepEqual(await selected(),[c])
   const now=await geometry();for(const name of Object.keys(before.nodes))assert.deepEqual([now.nodes[name].x,now.nodes[name].y],[before.nodes[name].x,before.nodes[name].y])
   // Non-unit zoom, physical delta uses captured scale and endpoint geometry.
   await focusFit();await chooseC();const zoomAnchor=await point(label(groupA)),scroll=()=>area().evaluate(v=>[v.scrollLeft,v.scrollTop]),beforeScroll=await scroll(),beforeZoom=await camera();await page.mouse.move(zoomAnchor.x,zoomAnchor.y);await page.mouse.wheel(0,-180);await settle();assert.notEqual(await camera(),beforeZoom);assert.deepEqual(await scroll(),beforeScroll);await dragCommit(groupA,{dx:22,dy:18,alreadySelected:true})
   console.log('PASS group title native click/drag/cancel/modifiers/Space/zoom:',theme,'DPR',dpr)
 }
 // Real backend writes first title move; withhold only its transport ACK.
 // While a second physical group title drag is held, release old ACK and
 // await proof+load; revision-only advance must not cancel the next gesture.
 await focusFit();await chooseC();const old=await disk(),m=await mark(),startVisual=await geometry()
 let held=false,unlock
 const delay=async route=>{if(route.request().postDataJSON()?.action!=='gesture-commit'||held)return route.continue()
   const actual=await route.fetch();assert.equal(actual.status(),200);held=true;await new Promise(r=>unlock=r);return route.fulfill({response:actual})
 }
 await page.route('**/api/authoring',delay)
 try{
   const first=pendingReceipt();await begin(groupA,24,16);await page.mouse.up()
   await wait(()=>Boolean(unlock),'first genuine backend ACK delayed')
   assert.equal(await writes(),m.writes+1)
   const firstProjected=await geometry();movedCorrect(startVisual,firstProjected,members[groupA],24,16)
   const secondStart=await begin(groupB,17,10)
   assert.deepEqual(await selected(),exactIds(members[groupB]));movedCorrect(firstProjected,await geometry(),members[groupB],17,10)
   unlock();const firstResult=await receipt(first,members[groupA])
   // The second gesture is still physically held and still projects.
   assert.deepEqual(await selected(),exactIds(members[groupB]));movedCorrect(firstProjected,await geometry(),members[groupB],17,10)
   await page.mouse.move(secondStart.p.x+36,secondStart.p.y+24,{steps:8});await settle()
   movedCorrect(firstProjected,await geometry(),members[groupB],36,24)
   assert.equal(await writes(),m.writes+1);await noDialog()
   const second=pendingReceipt();await page.mouse.up();const result=await receipt(second,members[groupB])
   assert.equal(await writes(),m.writes+2);assert.equal(mutations().length,m.mutations+2)
   const actual=await disk(),firstExpected=applyTranslate(old,firstResult.op),expected=applyTranslate(firstExpected,result.op)
   for(const n of actual.graph.nodes){const e=expected.graph.nodes.find(x=>x.id===n.id);assert.ok(Math.abs(n.x-e.x)<1.01&&Math.abs(n.y-e.y)<1.01)}
   assert.deepEqual(actual.graph.edges,old.graph.edges);assert.deepEqual(actual.layout,old.layout)
   await history('undo',firstResult.state);await history('undo',old)
 }finally{unlock?.();await page.unroute('**/api/authoring',delay)}
 // Structural workspace switch while title is in flight cancels exact old
 // identity. Actual pointer capture release cannot edit the other workspace.
 await chooseC();const before=await mark();await begin(groupA,30,20)
 const switchButton=page.getByRole('button',{name:/精确模型导出 ABC/});await switchButton.focus();await page.keyboard.press('Enter')
 await expect(page.locator('.templates button.active')).toContainText(/精确模型导出 ABC/);await page.mouse.up();await settle();await noChange(before)
 // Readonly nested view intentionally renders no draggable annotation titles.
 await focusFit();await header('keep_embedded').click();await page.getByRole('button',{name:'进入复合节点',exact:true}).click()
 await expect(page.getByRole('button',{name:'返回上一级',exact:true})).toBeVisible();assert.equal(await page.getByTestId('group-label').count(),0)
 await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settle();assert.deepEqual(errors,[])
 console.log('PASS: delayed actual previous ACK during continuous next title drag, exact two CAS/undo, structural switch, readonly; DPR',dpr)
}finally{
 await browser?.close()
 if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(tmp,{recursive:true,force:true})
}
