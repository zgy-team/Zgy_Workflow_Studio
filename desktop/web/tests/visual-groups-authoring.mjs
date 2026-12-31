// Production normal dist, real Chromium/Edge and Python authoring.
// Supplement group-rich 100/150 benchmark with a small interaction fixture.
// Run STUDIO_GROUPS_DPR=1 and 2; each covers all actual three themes.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-visual-groups-'))
const drafts=join(tmp,'drafts'),workspace='maya-fbx',draft=join(drafts,workspace,'workspace.json'),audit=join(tmp,'audit.log')
const dist=resolve(process.env.STUDIO_GROUPS_DIST||join(root,'desktop/web/dist'))
const dpr=Number(process.env.STUDIO_GROUPS_DPR||1);assert.ok([1,2].includes(dpr))
let browser,page,server,url
const requests=[],errors=[]
const file=()=>readFile(draft,'utf8'),disk=async()=>JSON.parse(await file())
const countWrites=async()=>(await readFile(audit,'utf8')).length
const mutate=()=>requests.filter(r=>['edit','layout','gesture-commit','undo','redo'].includes(r.action))
const checkpoint=async()=>({text:await file(),writes:await countWrites(),mutations:mutate().length})
const header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const group=id=>page.locator('.visual-group[data-annotation-id="'+id+'"]')
const label=id=>group(id).getByTestId('group-label')
const selected=()=>page.locator('article[data-node-id][aria-selected="true"]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
const area=()=>page.locator('.viewport')
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform)
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const snapshot=x=>({graph:x.graph,layout:x.layout})
const beforeGraph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
const positions={source:[0,0],frames:[0,430],output:[620,0],result:[620,430]}
for(const n of beforeGraph.nodes)[n.x,n.y]=positions[n.id]
const initial={groups:[
 {id:'left-group',title:'左侧组',nodeIds:['source','frames']},
 {id:'right-group',title:'右侧组',nodeIds:['output','result']},
 {id:'single-group',title:'单独帧组',nodeIds:['frames']}
],notes:[{id:'note-safe',text:'独立注释',x:420,y:810}]}
const expectedIds=ids=>[...new Set(ids)].sort()

async function unchanged(mark){await settle();assert.equal(await file(),mark.text);assert.equal(await countWrites(),mark.writes);assert.equal(mutate().length,mark.mutations)}
async function choose(ids){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']});await settle();assert.deepEqual(await selected(),expectedIds(ids))}
async function history(action,expected){
 const before=await checkpoint(),r=response(action);await page.getByRole('button',{name:action==='undo'?'撤销':'重做',exact:true}).click();const res=await r
 assert.equal(res.status(),200,await res.text());await ready();await settle()
 assert.equal(await countWrites(),before.writes+1);assert.equal(mutate().length,before.mutations+1)
 const result=await disk();assert.deepEqual(snapshot(result),expected);return result
}
async function normalMutation(action,fn){
 const before=await checkpoint(),r=response(action);await fn();const res=await r;assert.equal(res.status(),200,await res.text())
 await ready();await settle();assert.equal(await countWrites(),before.writes+1);assert.equal(mutate().length,before.mutations+1)
 const after=await disk();assert.deepEqual(snapshot(after),snapshot(await res.json()))
 return {request:res.request().postDataJSON(),after}
}
// Actual rendered group geometry compared independently to legacy formula:
// live transformed node x/y plus offsetHeight at the current theme.
async function geometry(layout){
 const sample=await page.evaluate(layout=>{
   const w=document.querySelector('.workspace'),nodes=new Map([...w.querySelectorAll('article[data-node-id]')].map(e=>{const m=new DOMMatrix(getComputedStyle(e).transform),r=e.getBoundingClientRect();return[e.dataset.nodeId,{x:m.e,y:m.f,h:e.offsetHeight,rect:[r.x,r.y,r.width,r.height]}]}))
   const groups=[...w.querySelectorAll('.visual-group')].map(e=>{
     const m=new DOMMatrix(getComputedStyle(e).transform),r=e.getBoundingClientRect()
     const row=layout.groups.find(g=>g.id===e.dataset.annotationId),members=row?.nodeIds.map(id=>nodes.get(id))
     if(!members?.length||members.some(x=>!x))throw Error('group/member DOM mismatch')
     const x=Math.min(...members.map(n=>n.x))-14,y=Math.min(...members.map(n=>n.y))-38
     const right=Math.max(...members.map(n=>n.x))+248+14,bottom=Math.max(...members.map(n=>n.y+(n.h||130)))+14
     return {id:e.dataset.annotationId,observed:[m.e,m.f,parseFloat(e.style.width),parseFloat(e.style.height)],expected:[x,y,right-x,bottom-y],rect:[r.x,r.y,r.width,r.height],label:e.querySelector('button').textContent}
   })
   const notes=[...w.querySelectorAll('.canvas-note')].map(e=>({id:e.dataset.annotationId,style:e.getAttribute('style'),text:e.textContent}))
   const endpointErrors=[]
   for(const e of w.querySelectorAll('[data-insert-edge]')){
     const curve=e.querySelector('.zgy-gedge__hit'),m=curve.getScreenCTM()
     for(const [id,dir,port,len] of [[e.dataset.edgeSource,'output',e.dataset.edgeOutput,0],[e.dataset.edgeTarget,'input',e.dataset.edgeInput,curve.getTotalLength()]]){
       const button=w.querySelector('[data-node-id="'+id+'"] [data-port-direction="'+dir+'"][data-port-id="'+port+'"] button')
       if(!button)throw Error('missing actual visible socket '+id+':'+port)
       const r=button.getBoundingClientRect(),p=curve.getPointAtLength(len).matrixTransform(m)
       endpointErrors.push(Math.hypot(p.x-r.x-r.width/2,p.y-r.y-r.height/2))
     }
   }
   return {groups,notes,nodes:Object.fromEntries(nodes),endpointErrors}
 },layout)
 assert.equal(sample.groups.length,layout.groups.length)
 for(const g of sample.groups)for(let i=0;i<4;i++)assert.ok(Math.abs(g.observed[i]-g.expected[i])<.1,JSON.stringify(g))
 if(sample.endpointErrors.length)assert.ok(Math.max(...sample.endpointErrors)<1.5,JSON.stringify(sample.endpointErrors))
 return sample
}
async function physicalStart(id,dx,dy){
 const h=header(id),r=await h.boundingBox();assert.ok(r)
 const q={x:Math.round(r.x+r.width*.38),y:Math.round(r.y+r.height*.5)}
 assert.equal(await h.evaluate((e,p)=>e.contains(document.elementFromPoint(p.x,p.y)),q),true)
 await page.mouse.move(q.x,q.y);await page.mouse.down();await page.mouse.move(q.x+dx,q.y+dy,{steps:10});await settle()
 return {q,dx,dy}
}
async function translate(ids,{cancel=false}={}){
 const old=await disk(),mark=await checkpoint(),oldCamera=await camera(),dx=30,dy=22
 await choose(ids);const before=await geometry(old.layout)
 const {q}=await physicalStart(ids[0],dx,dy)
 const live=await geometry(old.layout)
 const affected=new Set(old.layout.groups.filter(g=>g.nodeIds.some(id=>ids.includes(id))).map(g=>g.id))
 assert.deepEqual(live.groups.filter(g=>!affected.has(g.id)),before.groups.filter(g=>!affected.has(g.id)))
 assert.deepEqual(live.notes,before.notes)
 for(const id of Object.keys(before.nodes)){
   const a=before.nodes[id],b=live.nodes[id]
   if(ids.includes(id))assert.ok(Math.abs(b.rect[0]-a.rect[0]-dx)<1.5&&Math.abs(b.rect[1]-a.rect[1]-dy)<1.5)
   else assert.deepEqual(b,a)
 }
 assert.ok(live.groups.some(g=>affected.has(g.id)&&!Object.is(g.observed[0],before.groups.find(x=>x.id===g.id).observed[0])||affected.has(g.id)&&g.observed[2]!==before.groups.find(x=>x.id===g.id).observed[2]))
 await unchanged(mark)
 if(cancel){
   // Genuine UA capture loss while active; no mouse-up conversion to save.
   await header(ids[0]).evaluate(el=>{el.dataset.realLost='0';el.addEventListener('lostpointercapture',e=>{if(e.isTrusted)el.dataset.realLost='1'},{once:true});if(!el.hasPointerCapture(1))throw Error('expected real Kit capture');el.releasePointerCapture(1)})
   await page.mouse.move(q.x+dx+1,q.y+dy);await expect(header(ids[0])).toHaveAttribute('data-real-lost','1');await settle()
   await page.mouse.up();await settle();await unchanged(mark)
   assert.deepEqual((await geometry(old.layout)).groups,before.groups)
   assert.deepEqual(await selected(),expectedIds(ids));assert.equal(await camera(),oldCamera);return
 }
 const commit=response('gesture-commit'),proof=response('gesture-receipt'),load=response('load')
 await page.mouse.up();const [c,p,l]=await Promise.all([commit,proof,load])
 for(const r of [c,p,l])assert.equal(r.status(),200,await r.text())
 const request=c.request().postDataJSON(),accepted=await c.json(),checked=await p.json(),state=await l.json()
 assert.deepEqual({...p.request().postDataJSON(),action:'gesture-commit'},request);assert.equal(request.operation.kind,'translate')
 assert.deepEqual(expectedIds(request.operation.ids),expectedIds(ids));assert.deepEqual(accepted,checked);assert.equal(state.revision,accepted.revision)
 await ready();await settle();assert.equal(await countWrites(),mark.writes+1);assert.equal(mutate().length,mark.mutations+1)
 const moved=await disk();assert.deepEqual(snapshot(moved),snapshot(state));assert.deepEqual(moved.layout,old.layout);assert.deepEqual(moved.graph.edges,old.graph.edges)
 for(const node of moved.graph.nodes){const prior=old.graph.nodes.find(n=>n.id===node.id);if(ids.includes(node.id)){
   assert.ok(Math.abs(node.x-prior.x-request.operation.dx)<1.01&&Math.abs(node.y-prior.y-request.operation.dy)<1.01)
 }else assert.deepEqual(node,prior)}
 await geometry(moved.layout);assert.equal(await camera(),oldCamera);assert.deepEqual(await selected(),expectedIds(ids))
 await history('undo',snapshot(old));await geometry(old.layout)
 await history('redo',snapshot(moved));await geometry(moved.layout)
 await history('undo',snapshot(old));await geometry(old.layout)
}
try{
 await mkdir(join(drafts,workspace),{recursive:true})
 await writeFile(draft,JSON.stringify({schema:3,graph:beforeGraph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:initial}))
 await writeFile(audit,'')
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
target=os.path.abspath(os.path.join(sys.argv[2],'maya-fbx','workspace.json'))
def audit(event,args):
    if event=='os.rename' and isinstance(args[1],(str,bytes)) and os.path.abspath(os.fsdecode(args[1]))==target:
        with open(sys.argv[4],'ab') as log: log.write(b'1')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print('http://127.0.0.1:%d/'%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,join(tmp,'modules'),audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 await page.goto(url);await expect(group('left-group')).toBeVisible();await ready();await settle();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 const heights={}
 for(const theme of ['黛青 · 扁平','国风 · 扁平','液态玻璃']){
   await page.getByRole('combobox',{name:'界面主题'}).click();const option=page.getByRole('option',{name:theme,exact:true})
   if(await option.getAttribute('aria-selected')==='true')await page.keyboard.press('Escape')
   else {const r=response('appearance-set');await option.click();assert.equal((await r).status(),200)}
   await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()
   const current=await disk(),g=await geometry(current.layout);heights[theme]=Object.fromEntries(Object.entries(g.nodes).map(([k,v])=>[k,v.h]))
   // Correct group label routes original ID and cancel has no mutation.
   const mark=await checkpoint();await label('left-group').click()
   await expect(page.getByTestId('annotation-input')).toHaveValue('左侧组')
   await page.getByTestId('annotation-input').fill('不应保存')
   await page.getByTestId('annotation-cancel').click();await unchanged(mark)
   const renamed=await normalMutation('layout',async()=>{await label('right-group').click();await expect(page.getByTestId('annotation-input')).toHaveValue('右侧组');await page.getByTestId('annotation-input').fill('另一个名字');await page.getByTestId('annotation-save').click()})
   assert.deepEqual(renamed.request.operation,{kind:'rename-group',id:'right-group',title:'另一个名字'})
   assert.equal(renamed.after.layout.groups.find(x=>x.id==='right-group').title,'另一个名字')
   await history('undo',snapshot(current))
   // Single-group, cross-group, overlapping member and capture cancellation.
   await translate(['source']);await translate(['source','output']);await translate(['frames'],{cancel:true})
   // Delete last member of singleton: group removed, shared group pruned,
   // note stays, undo returns exact IDs and geometry.
   const old=await disk();await choose(['frames'])
   const gone=await normalMutation('edit',()=>page.keyboard.press('Delete'))
   assert.deepEqual(gone.request.operations,[{kind:'remove-many',ids:['frames']}])
   assert.equal(await group('single-group').count(),0);assert.deepEqual(gone.after.layout.notes,old.layout.notes)
   assert.deepEqual(gone.after.layout.groups.find(x=>x.id==='left-group').nodeIds,['source'])
   await geometry(gone.after.layout);await history('undo',snapshot(old));assert.equal(await group('single-group').count(),1);await geometry(old.layout)
   console.log('PASS production groups real interactions + geometry:',theme,'DPR',dpr)
 }
 // Same group ID with different members/objects via a second real local
 // HTTP client. Explicit reload must replace membership and subscriptions.
 // No internal Vue hooks, no route mocking.
 const token=await page.locator('meta[name="studio-session"]').getAttribute('content'),origin=new URL(url).origin
 const external=async(action,extra={})=>{
   const res=await page.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:{api:1,action,workspace,...extra}})
   assert.equal(res.status(),200,await res.text());return res.json()
 }
 let current=await external('load')
 current=await external('layout',{revision:current.revision,operation:{kind:'remove-group',id:'single-group'}})
 current=await external('layout',{revision:current.revision,operation:{kind:'add-group',id:'single-group',title:'重新加载同ID',nodeIds:['result']}})
 const waiting=response('load');await page.getByRole('button',{name:'重新读取',exact:true}).click();assert.equal((await waiting).status(),200);await ready();await settle()
 await expect(label('single-group')).toContainText('重新加载同ID')
 const reloaded=await disk();assert.deepEqual(reloaded.layout,current.layout);await geometry(reloaded.layout)
 // Former member no longer changes same-ID group; new member now does.
 await translate(['frames']);await translate(['result'])
 assert.deepEqual(errors,[])
 console.log(JSON.stringify({dpr,actualThemeNodeHeights:heights,note:'heights measured from real DOM; no claim of a difference if equal',result:'PASS same-ID structural reload'}))
}finally{
 await browser?.close()
 if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(tmp,{recursive:true,force:true})
}
