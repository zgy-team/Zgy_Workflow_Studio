// Real physical Shift selection on the normal production bundle. All files
// are isolated synthetic fixtures. No Vite transform, no mock HTTP/DCC.
// Run twice with STUDIO_MARQUEE_DPR=1/2; each covers three actual themes.
import assert from 'node:assert/strict'
import {spawn,execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),temp=await mkdtemp(join(tmpdir(),'studio-marquee-functional-'))
const drafts=join(temp,'drafts'),modules=join(temp,'modules'),audit=join(temp,'atomic.log')
const dist=resolve(process.env.STUDIO_MARQUEE_DIST||join(root,'desktop/web/dist'))
const py=process.env.STUDIO_PYTHON||'python'
const dpr=Number(process.env.STUDIO_MARQUEE_DPR||1);assert.ok([1,2].includes(dpr))
let server,browser,page
const requests=[],errors=[]
const ws='maya-fbx',file=id=>join(drafts,id,'workspace.json'),raw=(id=ws)=>readFile(file(id),'utf8'),doc=async(id=ws)=>JSON.parse(await raw(id))
const snapshot=d=>({graph:d.graph,layout:d.layout}),sorted=ids=>[...new Set(ids)].sort()
const writes=async()=> (await readFile(audit,'utf8')).trim().split('\n').filter(Boolean)
const mutate=()=>requests.filter(r=>['edit','layout','undo','redo','gesture-commit','journal-commit'].includes(r.action))
const state=async(id=ws)=>({raw:await raw(id),mutations:mutate().length,writes:(await writes()).length})
const selected=()=>page.locator('article[data-node-id][aria-selected="true"]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const area=()=>page.locator('.viewport'),marquee=()=>page.locator('.selection-marquee')
const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform)
const header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
async function same(before,id=ws){
 await settle();assert.equal(await raw(id),before.raw);assert.equal(mutate().length,before.mutations);assert.equal((await writes()).length,before.writes)
}
async function selectIs(ids){
 const expected=sorted(ids)
 await page.waitForFunction(expected=>JSON.stringify([...document.querySelectorAll('article[data-node-id][aria-selected="true"]')].map(n=>n.dataset.nodeId).sort())===JSON.stringify(expected),expected)
 assert.deepEqual(await selected(),expected)
}
async function refocus(){await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()}
async function clickBase(id,modifiers=[]){await header(id).click({modifiers});await settle()}
async function open(name){await page.getByRole('button',{name}).click();await expect(page.locator('.templates button.active')).toContainText(name);await ready();await settle()}
async function receipt(action,id,fn){
 const before=await state(id),waiting=response(action);await fn();const r=await waiting
 assert.equal(r.status(),200,await r.text());await ready();await settle()
 assert.equal(mutate().length,before.mutations+1);assert.deepEqual((await writes()).slice(before.writes),[id])
 const after=await doc(id),result=await r.json();assert.deepEqual(snapshot(after),snapshot(result))
 return {before,after,request:r.request().postDataJSON()}
}
// Independent physical hit/intersection oracle. Every start is the real
// viewport itself; no DOM hacks or simulated coordinate selection.
async function geometry(direction,empty=false){
 return area().evaluate((v,{direction,empty})=>{
   const r=v.getBoundingClientRect(),nodes=[...v.querySelectorAll('article[data-node-id]')].map(n=>({id:n.dataset.nodeId,r:n.getBoundingClientRect(),h:n.querySelector('.zgy-gnode__header')?.getBoundingClientRect()}))
   const inside=(x,y)=>x>=r.left+8&&x<=r.right-8&&y>=r.top+8&&y<=r.bottom-8
   const point=n=>({x:n.h.x+n.h.width*.38,y:n.h.y+n.h.height*.5})
   const visible=n=>{if(!n.h)return false;const q=point(n),el=document.elementFromPoint(q.x,q.y);return inside(q.x,q.y)&&el?.closest('article[data-node-id]')?.dataset.nodeId===n.id&&!el.closest('button,input,label')}
   const hit=(a,b,n)=>n.r.right>=Math.min(a.x,b.x)&&n.r.left<=Math.max(a.x,b.x)&&n.r.bottom>=Math.min(a.y,b.y)&&n.r.top<=Math.max(a.y,b.y)
   const [sx,sy]=direction,steps=empty?[[30,25],[15,10],[8,6]]:[[420,300],[330,240],[260,180],[190,130],[100,80],[60,40]]
   let best=null
   for(let y=Math.ceil(r.top)+12;y<r.bottom-12;y+=24)for(let x=Math.ceil(r.left)+12;x<r.right-12;x+=24){
     if(document.elementFromPoint(x,y)!==v)continue
     const a={x,y}
     for(const [dx,dy] of steps){
       const b={x:x+dx*sx,y:y+dy*sy};if(!inside(b.x,b.y))continue
       const hits=nodes.filter(n=>hit(a,b,n)).map(n=>n.id)
       if(empty?hits.length!==0:hits.length<1||hits.length>=nodes.length)continue
       const base=nodes.find(n=>!hits.includes(n.id)&&visible(n));if(!base)continue
       const score=empty?dx*dy:hits.length*100000+dx*dy
       if(!best||score>best.score)best={a,b,hits,base:base.id,basePoint:point(base),score}
     }
   }
   if(!best)throw Error('No real rectangle for '+JSON.stringify({direction,empty}))
   return best
 },{direction,empty})
}
async function begin(g){
 assert.equal(await area().evaluate((v,p)=>document.elementFromPoint(p.x,p.y)===v,g.a),true)
 await page.keyboard.down('Shift');await page.mouse.move(g.a.x,g.a.y);await page.mouse.down()
 await page.mouse.move(g.b.x,g.b.y,{steps:10});await expect(marquee()).toBeVisible()
 assert.equal(await marquee().evaluate(e=>getComputedStyle(e).pointerEvents),'none')
 const r=await marquee().boundingBox()
 for(const [actual,wanted] of [[r.width,Math.abs(g.b.x-g.a.x)],[r.height,Math.abs(g.b.y-g.a.y)],[r.x,Math.min(g.a.x,g.b.x)],[r.y,Math.min(g.a.y,g.b.y)]])assert.ok(Math.abs(actual-wanted)<1.5,JSON.stringify({actual,wanted,g}))
}
async function finish(){await page.mouse.up();await page.keyboard.up('Shift');await expect(marquee()).toHaveCount(0);await settle()}
async function useBase(g){await page.mouse.click(g.basePoint.x,g.basePoint.y);await selectIs([g.base])}
async function selectRect(g){
 await useBase(g);const old=await camera(),before=await state()
 await begin(g);await selectIs([g.base]);await finish()
 const ids=sorted([g.base,...g.hits]);await selectIs(ids);assert.equal(await camera(),old);await same(before);return ids
}
try{
 execFileSync(py,['-B','tests/web_library_wire_fixture.py',drafts,modules],{cwd:root})
 // Small, explicit 4 node scene; wide spacing allows all four physical
 // orientations, exact no-overlap empty boxes, and meaningful Del/undo.
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const loc={source:[0,0],output:[520,0],frames:[0,460],result:[520,460]}
 for(const n of graph.nodes)[n.x,n.y]=loc[n.id]
 const layout={groups:[{id:'group_ab',title:'保留分类',nodeIds:['source','frames']}],notes:[{id:'note_safe',text:'独立标注',x:360,y:870}]}
 await writeFile(file(ws),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))
 await writeFile(audit,'')
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.abspath(sys.argv[2])
def audit(event,args):
    if event=='os.rename' and isinstance(args[1],(str,bytes)):
        target=os.path.abspath(os.fsdecode(args[1]))
        if os.path.basename(target)=='workspace.json' and os.path.dirname(os.path.dirname(target))==base:
            with open(sys.argv[4],'a',encoding='utf8') as log: log.write(os.path.basename(os.path.dirname(target))+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print('http://127.0.0.1:%d/'%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('loopback fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 await page.goto(url);await expect(page.locator('.templates button.active')).toContainText(/场景导出 FBX/);await ready();await settle()
 assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 for(const theme of ['黛青 · 扁平','国风 · 扁平','液态玻璃']){
   await page.getByRole('combobox',{name:'界面主题'}).click();const option=page.getByRole('option',{name:theme,exact:true})
   if(await option.getAttribute('aria-selected')==='true')await page.keyboard.press('Escape')
   else {const waiting=response('appearance-set');await option.click();assert.equal((await waiting).status(),200)}
   await refocus()
   // Both Ctrl/Shift point toggles before actual additive rectangle release.
   await clickBase('source');await clickBase('frames',['Control']);await selectIs(['source','frames'])
   await clickBase('frames',['Shift']);await selectIs(['source'])
   for(const direction of [[1,1],[-1,1],[1,-1],[-1,-1]])await selectRect(await geometry(direction))
   const empty=await geometry([1,1],true);assert.deepEqual(await selectRect(empty),[empty.base])
   // Capture loss is a genuine UA lostpointercapture, not a synthetic event.
   // Window blur is dispatched explicitly to exercise the real listener; in
   // headless Chromium no OS focus transition is assumed or claimed.
   for(const mode of ['escape','capturelost','blur']){
     const g=await geometry([1,1]);await useBase(g);const before=await state(),old=await camera()
     await begin(g)
     if(mode==='escape')await page.keyboard.press('Escape')
     if(mode==='blur')await page.evaluate(()=>window.dispatchEvent(new Event('blur')))
     if(mode==='capturelost'){
       await area().evaluate(el=>{el.dataset.realLost='0';el.addEventListener('lostpointercapture',e=>{if(e.isTrusted)el.dataset.realLost='1'},{once:true});if(!el.hasPointerCapture(1))throw Error('real capture missing');el.releasePointerCapture(1)})
       await page.mouse.move(g.b.x+1,g.b.y)
       await expect(area()).toHaveAttribute('data-real-lost','1')
     }
     await expect(marquee()).toHaveCount(0);await finish();await selectIs([g.base]);assert.equal(await camera(),old);await same(before)
   }
   // Ordinary left, middle and Space+left are pan, not marquee.
   for(const kind of ['left','middle','space']){
     await refocus();const g=await geometry([1,1],true);await useBase(g);const before=await state(),old=await camera()
     const button=kind==='middle'?'middle':'left'
     if(kind==='space'){await area().focus();await page.keyboard.down('Space');await expect(area()).toHaveClass(/space-pan-ready/)}
     await page.mouse.move(g.a.x,g.a.y);await page.mouse.down({button});await page.mouse.move(g.a.x+33,g.a.y+24,{steps:6});await settle()
     assert.equal(await marquee().count(),0);assert.notEqual(await camera(),old)
     await page.mouse.up({button});if(kind==='space')await page.keyboard.up('Space');await settle()
     await selectIs([g.base]);await same(before)
   }
   // Real Shift release has a selected parity set. Subsequent Del is exactly
   // one validated remove-many CAS; undo restores graph and furniture.
   await refocus();const ids=await selectRect(await geometry([1,1])),prior=await doc()
   const removed=await receipt('edit',ws,()=>page.keyboard.press('Delete'))
   assert.equal(removed.request.operations.length,1);assert.equal(removed.request.operations[0].kind,'remove-many');assert.deepEqual(sorted(removed.request.operations[0].ids),ids)
   const set=new Set(ids),want={graph:{...prior.graph,nodes:prior.graph.nodes.filter(n=>!set.has(n.id)),edges:prior.graph.edges.filter(e=>!set.has(e.source)&&!set.has(e.target))},
     layout:{...prior.layout,groups:prior.layout.groups.map(g=>({...g,nodeIds:g.nodeIds.filter(id=>!set.has(id))})).filter(g=>g.nodeIds.length)}}
   assert.deepEqual(snapshot(removed.after),want);await selectIs([])
   const undone=await receipt('undo',ws,()=>page.getByRole('button',{name:'撤销',exact:true}).click());assert.deepEqual(snapshot(undone.after),snapshot(prior))
   console.log('PASS marquee orientations, empty, cancel, pan, real Del one CAS+undo:',theme,'DPR',dpr)
 }
 // Read-only embedded composite node: the ordinary production App must not
 // enter Shift marquee or write its readonly inner graph.
 await open(/精确模型导出 ABC/);await refocus();await header('keep_embedded').click()
 await page.getByRole('button',{name:'进入复合节点',exact:true}).click()
 await expect(page.getByRole('button',{name:'返回上一级',exact:true})).toBeVisible();await settle()
 const prior=await state('maya-abc')
 const p=await area().evaluate(v=>{const r=v.getBoundingClientRect();for(let y=r.top+20;y<r.bottom-60;y+=20)for(let x=r.left+20;x<r.right-60;x+=20)if(document.elementFromPoint(x,y)===v)return {x,y};throw Error('readonly canvas has no blank point')})
 await page.keyboard.down('Shift');await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(p.x+36,p.y+22,{steps:6});await settle();assert.equal(await marquee().count(),0);await page.mouse.up();await page.keyboard.up('Shift')
 await same(prior,'maya-abc');await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settle();assert.deepEqual(errors,[])
}finally{
 await browser?.close()
 if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(temp,{recursive:true,force:true})
}
