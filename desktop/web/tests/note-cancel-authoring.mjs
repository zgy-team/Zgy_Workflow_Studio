// Independent strict cancellation regression, real authoring service + Chromium.
// STUDIO_NOTE_CANCEL_DPR=1|2 and STUDIO_NOTE_CANCEL_DIST=preserved build.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const dir=await mkdtemp(join(tmpdir(),'studio-note-cancel-')),drafts=join(dir,'drafts'),draft=join(drafts,'maya-fbx','workspace.json'),audit=join(dir,'audit')
const dist=resolve(process.env.STUDIO_NOTE_CANCEL_DIST||join(root,'desktop/web/dist'))
const dpr=Number(process.env.STUDIO_NOTE_CANCEL_DPR||1);assert.ok([1,2].includes(dpr))
const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
const positions={source:[0,0],output:[560,0],frames:[0,400],result:[560,400]}
for(const n of graph.nodes)[n.x,n.y]=positions[n.id]
const layout={groups:[{id:'group-a',title:'左边组',nodeIds:['source','frames']}],notes:[
 {id:'note-a',x:300,y:230,text:'A · 原文\n<b>非富文本</b>'},{id:'note-b',x:600,y:230,text:'B · 第二条'},{id:'note-c',x:900,y:230,text:'C · 第三条'}]}
const original={graph,layout}
const requests=[],errors=[],native=[]
let server,browser,page,url
const note=id=>page.locator('[data-testid=note-label][data-annotation-id="'+id+'"]')
const input=()=>page.getByTestId('annotation-input')
const closeDialog=()=>page.getByTestId('annotation-cancel').click()
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const action=r=>r.url().endsWith('/api/authoring')?r.request().postDataJSON()?.action:''
const response=a=>page.waitForResponse(r=>action(r)===a)
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const file=()=>readFile(draft,'utf8'),disk=async()=>JSON.parse(await file()),snapshot=x=>({graph:x.graph,layout:x.layout})
const writes=async()=>(await readFile(audit,'utf8')).length
const mutations=()=>requests.filter(p=>['gesture-commit','edit','layout','undo','redo'].includes(p.action))
const mark=async()=>({file:await file(),writes:await writes(),mutations:mutations().length})
async function unchanged(before){await settle();assert.deepEqual(await mark(),before);assert.equal(await input().count(),0,'取消手势后不得打开注释编辑器')}
const button=name=>page.getByRole('button',{name,exact:true})
const style=()=>page.locator('.canvas-note').evaluateAll(els=>els.map(el=>({id:el.dataset.annotationId,transform:el.style.transform,title:el.title,text:el.textContent,aria:el.getAttribute('aria-label')})))
const camera=()=>page.locator('.workspace').evaluate(el=>el.style.transform)
const near=(a,b)=>assert.ok(Math.abs(a-b)<1.5,a+' ≠ '+b)
async function point(id){
 const r=await note(id).boundingBox();assert.ok(r)
 const q={x:Math.round(r.x+r.width*.35),y:Math.round(r.y+r.height*.4)}
 assert.ok(await note(id).evaluate((el,p)=>el.contains(document.elementFromPoint(p.x,p.y)),q),'native note hit target')
 return q
}
async function begin(id,{dx=9,dy=6,move=true}={}){
 const q=await point(id);await page.mouse.move(q.x,q.y);await page.mouse.down()
 assert.equal(await note(id).evaluate(el=>el.hasPointerCapture(1)),true,'genuine pointerdown captured')
 if(move){const before=await note(id).boundingBox();await page.mouse.move(q.x+dx,q.y+dy,{steps:5});await settle();const after=await note(id).boundingBox();near(after.x-before.x,dx);near(after.y-before.y,dy)}
 return q
}
async function editClick(id,kind='mouse'){
 if(kind==='mouse')await note(id).click()
 else {await note(id).focus();await page.keyboard.press(kind)}
 await expect(input()).toHaveValue(layout.notes.find(n=>n.id===id).text);await closeDialog();await settle()
}
async function trustedEvents(){return page.evaluate(()=>window.__noteLifecycleEvents.slice())}
function clicks(rows,id){return rows.filter(r=>r.id===id&&r.type==='click'&&r.trusted&&r.detail>0)}
async function releaseInside(id,q){
 // Return over the original native note after the projection was restored;
 // a real pointerup/click can otherwise hit empty canvas and miss the bug.
 await page.mouse.move(q.x+1,q.y+1);await page.mouse.up();await settle()
}
async function nativeLost(id,q){
 await note(id).evaluate(el=>{el.dataset.realLost='0';el.addEventListener('lostpointercapture',e=>{if(e.isTrusted)el.dataset.realLost='1'},{once:true});el.releasePointerCapture(1)})
 await page.mouse.move(q.x+1,q.y+1);await expect(note(id)).toHaveAttribute('data-real-lost','1')
}
async function cancellation(kind,{pressOnly=false}={}){
 const start=await mark(),beforeStyle=await style(),oldCamera=await camera(),n=(await trustedEvents()).length
 const q=await begin('note-a',{move:!pressOnly})
 if(kind==='resize'){
   await page.evaluate(()=>{window.__noteResized=false;window.addEventListener('resize',e=>{window.__noteResized=e.isTrusted},{once:true})})
   await page.setViewportSize({width:1640,height:960});await page.waitForFunction(()=>window.__noteResized===true);await settle()
 }else if(kind==='escape')await page.keyboard.press('Escape')
 else if(kind==='lost')await nativeLost('note-a',q)
 else if(kind==='blur-handler')await page.evaluate(()=>window.dispatchEvent(new Event('blur')))
 else throw Error('unknown cancellation mode')
 await releaseInside('note-a',q)
 await unchanged(start)
 if(kind==='resize'){await page.setViewportSize({width:1680,height:980});await settle()}
 assert.deepEqual(await style(),beforeStyle);assert.equal(await camera(),oldCamera)
 const observed=(await trustedEvents()).slice(n)
 native.push({kind,pressOnly,realClicks:clicks(observed,'note-a').length,events:observed})
 // The keyboard path is explicitly independent of stale mouse cancellation.
 await editClick('note-a','Enter');await editClick('note-a','Space');await editClick('note-a','mouse');await editClick('note-b','mouse')
 await unchanged(start)
}
async function commitNote(id,fn,dx,dy){
 const start=await mark(),prev=await disk(),scale=await page.locator('.workspace').evaluate(el=>new DOMMatrix(getComputedStyle(el).transform).a)
 const c=response('gesture-commit'),p=response('gesture-receipt'),l=response('load');await fn()
 const [cr,pr,lr]=await Promise.all([c,p,l]);for(const r of [cr,pr,lr])assert.equal(r.status(),200,await r.text())
 const req=cr.request().postDataJSON(),receipt=await cr.json(),proof=await pr.json(),loaded=await lr.json()
 const row=prev.layout.notes.find(n=>n.id===id),expected={kind:'move-note',id,x:Math.round(row.x+dx/scale),y:Math.round(row.y+dy/scale)}
 assert.deepEqual(req.operation,expected);assert.deepEqual({...pr.request().postDataJSON(),action:'gesture-commit'},req);assert.deepEqual(receipt,proof);assert.equal(loaded.revision,receipt.revision)
 const wanted=snapshot(structuredClone(prev));Object.assign(wanted.layout.notes.find(n=>n.id===id),{x:expected.x,y:expected.y})
 await ready();await settle();assert.deepEqual(snapshot(await disk()),wanted);assert.deepEqual(snapshot(loaded),wanted);assert.equal(await writes(),start.writes+1);assert.equal(mutations().length,start.mutations+1);assert.equal(await input().count(),0)
 const undo=response('undo');await button('撤销').click();assert.equal((await undo).status(),200);await ready();await settle();assert.deepEqual(snapshot(await disk()),snapshot(prev));assert.equal(await writes(),start.writes+2)
}
try {
 await mkdir(join(drafts,'maya-fbx'),{recursive:true});await writeFile(audit,'');await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
target=os.path.abspath(os.path.join(sys.argv[2],"maya-fbx","workspace.json"))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)) and os.path.abspath(os.fsdecode(args[1]))==target:
        with open(sys.argv[4],"ab") as f: f.write(b"1")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,join(dir,'modules'),audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1680,height:980},deviceScaleFactor:dpr});page.setDefaultTimeout(15000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 await page.addInitScript(()=>{
  window.__noteLifecycleEvents=[]
  for(const type of ['pointerdown','pointerup','pointercancel','lostpointercapture','click'])window.addEventListener(type,e=>{
   const el=e.target?.closest?.('.canvas-note');if(el)window.__noteLifecycleEvents.push({type,id:el.dataset.annotationId,trusted:e.isTrusted,detail:e.detail,pointerId:e.pointerId})
  },true)
 })
 await page.goto(url);await ready();await button('适应画布').click();await settle();assert.equal(await page.locator('.canvas-note').count(),3)
 assert.equal(await page.evaluate(()=>devicePixelRatio),dpr);assert.deepEqual(snapshot(await disk()),original)
 const initial=await mark();await editClick('note-a');await note('note-a').focus();await page.keyboard.press('Tab');assert.equal(await note('note-b').evaluate(el=>el===document.activeElement),true);await page.keyboard.press('Enter');await expect(input()).toHaveValue(layout.notes[1].text);await closeDialog();await unchanged(initial)
 // Resize with actual captured motion and with only a press. Both must zero-write.
 await cancellation('resize');await cancellation('resize',{pressOnly:true})
 await cancellation('escape');await cancellation('lost');await cancellation('blur-handler')
 // Keep explicit evidence of whether this browser dispatched a real click;
 // at least resize press-only should produce one, or the guard path is unproven.
 assert.ok(native.some(x=>x.realClicks>0),'no trusted post-cancel native click observed')
 // Stale old-target/wrong-pointer events are synthetic fault injection only;
 // the second gesture itself, capture, final pointerup, and CAS are real.
 const q=await begin('note-b',{dx:13,dy:8}),during=await style(),m=await mark()
 await page.evaluate(()=>{
   const a=document.querySelector('[data-annotation-id=note-a]'),b=document.querySelector('[data-annotation-id=note-b]')
   for(const type of ['lostpointercapture','pointercancel','pointerup','pointermove']){
    a.dispatchEvent(new PointerEvent(type,{bubbles:true,pointerId:1,isPrimary:true,pointerType:'mouse',buttons:1,clientX:12,clientY:16}))
    b.dispatchEvent(new PointerEvent(type,{bubbles:true,pointerId:818,isPrimary:true,pointerType:'mouse',buttons:1,clientX:19,clientY:21}))
   }
 })
 await settle();assert.deepEqual(await style(),during);assert.equal(await note('note-b').evaluate(el=>el.hasPointerCapture(1)),true);await unchanged(m)
 await page.mouse.move(q.x+30,q.y+18,{steps:7});await settle()
 await commitNote('note-b',()=>page.mouse.up(),30,18)
 // Fresh genuine click after a completed drag must not be swallowed.
 const final=await mark();await editClick('note-b','mouse');await editClick('note-b','Enter');await unchanged(final)
 assert.deepEqual(errors,[]);console.log(JSON.stringify({dpr,native,passed:'resize/press-only/Esc/real capture loss/blur handler/stale injected events/real fresh pointer+keyboard/one CAS undo'}))
}finally{if(browser)await browser.close();if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}await rm(dir,{recursive:true,force:true})}
