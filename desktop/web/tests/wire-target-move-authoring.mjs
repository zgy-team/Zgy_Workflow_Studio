// Native physical Alt+mouse target move, real loopback authoring and disk.
// No synthetic successful business response. Corrupt ACK/409 are explicit
// transport fault cases using real successful write or real competing CAS.
// STUDIO_WIRE_TARGET_DPR=1|2 STUDIO_WIRE_TARGET_DIST=prebuilt
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-wire-target-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),id='maya-fbx',draft=join(drafts,id,'workspace.json'),audit=join(tmp,'writes')
const dist=resolve(process.env.STUDIO_WIRE_TARGET_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_WIRE_TARGET_DPR||1);assert.ok([1,2].includes(dpr))
const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
const coords={source:[120,-200],output:[-260,160],frames:[520,-200],result:[520,160]}
for(const n of graph.nodes)[n.x,n.y]=coords[n.id]
const manifest=JSON.parse(await readFile(join(root,'workflow_studio/modules/maya/builtin.maya.scene.reference-swap/1.1.0/manifest.json'),'utf8'))
graph.nodes.push({id:'rig',ref:'builtin.maya.scene.reference-swap@1.1.0',params:Object.fromEntries(manifest.spec.parameters.map(p=>[p.key,p.default])),x:-260,y:-200})
graph.nodes.push({...structuredClone(graph.nodes.find(n=>n.id==='frames')),id:'free',x:120,y:160})
const old={source:'rig',output:'scene',target:'frames',input:'scene'},occupied={source:'source',output:'scene',target:'output',input:'scene'},next={...old,target:'free'}
graph.edges=[old,occupied,{source:'source',output:'scene',target:'result',input:'scene'},{source:'output',output:'destination',target:'result',input:'destination'}]
const layout={groups:[{id:'keep-group',title:'保持布局',nodeIds:['rig','source']}],notes:[{id:'keep-note',text:'保留文字',x:-280,y:480}]}
const initial={graph,layout},requests=[],errors=[]
let page,browser,server,url,routeActor=null,knownRevision=null
const tuple=['source','output','target','input'],key=e=>JSON.stringify(tuple.map(k=>e[k])),selector=e=>tuple.map(k=>'[data-edge-'+k+'="'+e[k]+'"]').join('')
const edge=e=>page.locator('svg.wires '+selector(e)),node=id=>page.locator('article[data-node-id="'+id+'"]')
const header=id=>node(id).locator('.zgy-gnode__header')
const port=(id,d,name)=>node(id).locator('[data-port-direction="'+d+'"][data-port-id="'+name+'"] button')
const input=(id,name='scene')=>port(id,'input',name),output=(id,name='scene')=>port(id,'output',name)
const oldInput=()=>input('frames'),preview=()=>page.locator('[data-wire-preview]'),panel=()=>page.locator('.wire-panel')
const area=()=>page.locator('.viewport'),footer=()=>page.locator('.canvas-footer'),button=name=>page.getByRole('button',{name,exact:true})
const action=r=>r.url().endsWith('/api/authoring')?r.request().postDataJSON()?.action:''
const response=a=>page.waitForResponse(r=>action(r)===a)
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const raw=()=>readFile(draft,'utf8'),disk=async()=>JSON.parse(await raw()),state=d=>({graph:d.graph,layout:d.layout})
const writes=async()=>(await readFile(audit,'utf8')).length
const mutations=()=>requests.filter(p=>['layout','edit','gesture-commit','undo','redo'].includes(p.action))
const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform)
const mark=async()=>({bytes:await raw(),writes:await writes(),mutations:mutations().length,requests:requests.length,camera:await camera()})
const wanted=doc=>({graph:{...doc.graph,edges:[...doc.graph.edges.filter(e=>key(e)!==key(old)),next]},layout:doc.layout})
const ops=[{kind:'disconnect',...old},{kind:'connect',...next,replace:false}]
async function unchanged(m,{view=true,reads=false}={}){
 await settle();assert.equal(await raw(),m.bytes);assert.equal(await writes(),m.writes);assert.equal(mutations().length,m.mutations)
 if(!reads)assert.equal(requests.length,m.requests)
 if(view)assert.equal(await camera(),m.camera)
 await expect(preview()).toHaveCount(0);await expect(panel()).toHaveCount(0)
}
async function edgeVisible(e){await expect(edge(e)).toHaveCount(1);const p=edge(e).locator('.zgy-gedge__hit');assert.ok(await p.evaluate(el=>el.getTotalLength()>0&&getComputedStyle(el).visibility==='visible'))}
async function point(loc){
 const r=await loc.boundingBox();assert.ok(r)
 const q={x:Math.round(r.x+r.width/2),y:Math.round(r.y+r.height/2)}
 assert.ok(await loc.evaluate((el,p)=>el.contains(document.elementFromPoint(p.x,p.y)),q),'socket native hit')
 return q
}
async function blank(){return area().evaluate(v=>{const r=v.getBoundingClientRect();for(let y=r.top+30;y<r.bottom-30;y+=23)for(let x=r.left+30;x<r.right-30;x+=19)if(document.elementFromPoint(x,y)===v)return{x,y};throw Error('no real blank')})}
async function begin(target,{alt=true,source=oldInput(),expectPreview=true}={}){
 const q=await point(source),p=target instanceof Object&&typeof target.boundingBox!=='function'?target:await point(target)
 if(alt)await page.keyboard.down('Alt')
 await page.mouse.move(q.x,q.y);await page.mouse.down();await page.mouse.move(p.x,p.y,{steps:10});await settle()
 if(expectPreview)await expect(preview()).toBeVisible()
 return {q,p}
}
async function end({alt=true}={}){await page.mouse.up();if(alt)await page.keyboard.up('Alt');await settle()}
async function cancelNegative(target,{escape=false,wheel=false,lost=false,returnOrigin=false,alt=true}={}){
 const m=await mark(),oldPath=await edge(old).locator('.zgy-gedge__hit').getAttribute('d')
 const {q,p}=await begin(target,{alt})
 await edgeVisible(old);assert.equal(await edge(old).locator('.zgy-gedge__hit').getAttribute('d'),oldPath)
 assert.equal(await raw(),m.bytes);assert.equal(mutations().length,m.mutations)
 if(escape)await page.keyboard.press('Escape')
 if(wheel){await page.mouse.wheel(0,-70);await settle()}
 if(lost){
   await oldInput().evaluate(el=>{el.dataset.qaLost='0';el.addEventListener('lostpointercapture',e=>{if(e.isTrusted)el.dataset.qaLost='1'},{once:true});if(!el.hasPointerCapture(1))throw Error('expected genuine capture');el.releasePointerCapture(1)})
   await page.mouse.move(p.x+1,p.y);await expect(oldInput()).toHaveAttribute('data-qa-lost','1')
 }
 if(returnOrigin)await page.mouse.move(q.x,q.y,{steps:6})
 await end({alt});await edgeVisible(old);await expect(edge(next)).toHaveCount(0);await unchanged(m,{view:!wheel})
 if(wheel){await button('适应画布').click();await settle()}
}
async function history(a,expected){
 const at=await writes(),w=response(a);await button(a==='undo'?'撤销':'重做').click();assert.equal((await w).status(),200);await ready();await settle()
 assert.deepEqual(state(await disk()),expected);assert.equal(await writes(),at+1)
}
function expectExact(request,base){assert.equal(request.workspace,id);assert.deepEqual(request.operations,ops);assert.equal(typeof request.revision,'string');if(base)assert.equal(request.revision,base)}
async function openFresh(){
 if(page)await page.close()
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(String(e)))
 await page.route('**/api/authoring',route=>routeActor?routeActor(route):route.continue())
 const load=response('load');await page.goto(url);const r=await load;assert.equal(r.status(),200);knownRevision=(await r.json()).revision;await ready();await button('适应画布').click();await settle();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr);await edgeVisible(old)
}
async function held(kind){
 const m=await mark(),basis=await disk(),baseRevision=knownRevision
 let release,seen,fail,actual=null,hit=0
 const gate=new Promise(r=>release=r),entered=new Promise((r,j)=>{seen=r;fail=j})
 routeActor=async route=>{
   const p=route.request().postDataJSON();if(p?.action!=='edit')return route.continue()
   try{
     hit++;assert.equal(hit,1);expectExact(p,baseRevision)
     if(kind==='conflict'){
       const token=await page.locator('meta[name=studio-session]').getAttribute('content')
       const winner=await page.request.post(route.request().url(),{headers:{Origin:new URL(url).origin,'X-Studio-Session':token},data:{api:1,action:'edit',workspace:id,revision:p.revision,operations:[{kind:'rename',name:'真实竞争者'}]}})
       assert.equal(winner.status(),200)
     }
     const real=await route.fetch(),body=await real.json();actual={status:real.status(),body,p}
     seen(actual);await gate
     if(kind==='wrong-ack')return route.fulfill({status:200,json:{...body,graph:basis.graph}})
     return route.fulfill({response:real})
   }catch(e){fail(e);await route.abort().catch(()=>{})}
 }
 try{
   const r=response('edit'),{p}=await begin(input('free'))
   // Actual preview begins at the old upstream output, not the pressed input.
   const anchor=await point(output('rig')),start=await preview().locator('path').evaluate(el=>{const q=el.getPointAtLength(0).matrixTransform(el.getScreenCTM());return{x:q.x,y:q.y}})
   assert.ok(Math.hypot(start.x-anchor.x,start.y-anchor.y)<1.5,'old source anchor')
   await edgeVisible(old);assert.equal(await raw(),m.bytes)
   // Alt intent is captured on press; releasing modifier before mouseup does
   // not turn the operation into a normal wire or lose the exact old edge.
   await page.keyboard.up('Alt');await page.mouse.up();await settle()
   const result=await Promise.race([entered,new Promise((_,j)=>setTimeout(()=>j(Error('expected real edit not intercepted')),12000))])
   assert.equal(result.status,kind==='conflict'?409:200);assert.equal(hit,1);assert.equal(mutations().length,m.mutations+1)
   assert.equal(await writes(),m.writes+1)
   // No optimistic disconnect while the genuine ACK remains held.
   await edgeVisible(old);await expect(edge(next)).toHaveCount(0)
   if(kind==='passive'){
     await button('更新管理').click();await expect(page.locator('.update-panel')).toBeVisible();await expect(area()).toBeHidden()
   }
   release();const ack=await r;assert.equal(ack.status(),result.status);const observed=await ack.json();await settle();routeActor=null
   if(kind==='conflict'){
     assert.equal((await disk()).graph.name,'真实竞争者');assert.deepEqual((await disk()).graph.edges,basis.graph.edges)
     await edgeVisible(old);await expect(edge(next)).toHaveCount(0)
     await expect(footer()).toContainText(/未确认|冲突|更改|重新读取/)
   }else{
     assert.deepEqual(state(await disk()),wanted(basis));assert.notEqual(actual.body.revision,actual.p.revision)
     if(kind==='wrong-ack'){
       assert.deepEqual(observed.graph,basis.graph);assert.notDeepEqual(observed.graph,actual.body.graph)
       await expect(footer()).toContainText(/未确认|重新读取/);await edgeVisible(old);await expect(edge(next)).toHaveCount(0)
     }else if(kind==='passive'){
       // Exact old ACK may mark its old workspace needing readback, but must
       // not navigate away from the user's new page or silently replay.
       await expect(page.locator('.update-panel')).toBeVisible();await expect(area()).toBeHidden()
       await button('更新管理').click();await expect(area()).toBeVisible();await settle();await edgeVisible(old);await expect(edge(next)).toHaveCount(0);await expect(footer()).toContainText(/视图已改变|重新读取/)
     }else{
       await expect(edge(old)).toHaveCount(0);await edgeVisible(next)
       assert.deepEqual(observed.graph,actual.body.graph);assert.equal(await camera(),m.camera)
       await history('undo',state(basis));await history('redo',wanted(basis));await history('undo',state(basis));return
     }
   }
   const fault=mutations().length
   if(kind==='wrong-ack'||kind==='conflict'){
     // Another genuine Alt attempt on the visibly old edge cannot replay a
     // previous unresolved edit. A new explicit read is the recovery route.
     const q=await point(oldInput()),to=await point(input('free'));await page.keyboard.down('Alt');await page.mouse.move(q.x,q.y);await page.mouse.down();await page.mouse.move(to.x,to.y,{steps:8});await end()
     assert.equal(mutations().length,fault)
   }
   const load=response('load');await button('重新读取').click();assert.equal((await load).status(),200);await ready();await settle()
   if(kind==='conflict')await edgeVisible(old);else {await expect(edge(old)).toHaveCount(0);await edgeVisible(next)}
   assert.equal(mutations().length,fault);assert.equal(await writes(),m.writes+1)
   await history('undo',state(basis))
 }finally{release();routeActor=null}
}
try{
 await mkdir(join(drafts,id),{recursive:true});await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))
 const fixture=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/web_composite_fixture.py',drafts,modules],{cwd:root,encoding:'utf8'});assert.equal(fixture.status,0,fixture.stderr)
 await writeFile(audit,'')
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
target=os.path.normcase(os.path.realpath(os.path.join(sys.argv[2],"maya-fbx","workspace.json")))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)) and os.path.normcase(os.path.realpath(os.fsdecode(args[1])))==target:
        with open(sys.argv[4],"ab") as f: f.write(b"1")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 await openFresh();assert.deepEqual(state(await disk()),initial)
 // Normal click/drag not changed by Alt feature. Input->input remains invalid.
 await cancelNegative(input('free'),{alt:false})
 const click=await mark(),q=await point(oldInput());await page.keyboard.down('Alt');await page.mouse.click(q.x,q.y);await page.keyboard.up('Alt');await unchanged(click)
 for(const target of [input('output'),input('rig'),input('result','timeline'),await blank()])await cancelNegative(target)
 // An original socket after actual motion never becomes a second connect.
 await cancelNegative(input('free'),{returnOrigin:true})
 // Hidden occupied input is still occupied in the raw graph; no replacement.
 await header('frames').click();const toggle=page.getByTestId('wire-visibility-toggle');await toggle.click();await expect(toggle).toHaveAttribute('aria-pressed','true')
 await edgeVisible(old);await expect(edge(occupied)).toHaveCount(0)
 await cancelNegative(input('output'));await expect(edge(occupied)).toHaveCount(0)
 await toggle.click();await expect(toggle).toHaveAttribute('aria-pressed','false');await edgeVisible(occupied)
 for(const options of [{escape:true},{lost:true},{wheel:true}])await cancelNegative(input('free'),options)
 for(const kind of ['success','conflict','wrong-ack','passive']){
   await openFresh();await held(kind)
 }
 // The installed/core nested fixture is real; actual readonly child sockets
 // cannot start a target-moving gesture even with physical Alt and movement.
 await openFresh();await page.getByRole('button',{name:/精确模型导出 ABC/}).click()
 await expect(page.locator('.templates button.active')).toContainText(/精确模型导出 ABC/);await ready()
 await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').dblclick()
 await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible();await page.locator('article[data-node-id] .zgy-gnode__header').first().dblclick()
 await expect(page.getByText(/复合节点内部 · 第 2 层 · 只读/)).toBeVisible();await settle()
 const leaf=await page.locator('svg.wires .zgy-gedge').first().evaluate(g=>({target:g.dataset.edgeTarget,input:g.dataset.edgeInput}))
 const leafPort=input(leaf.target,leaf.input),leafBox=await leafPort.boundingBox();assert.ok(leafBox);const leafStart={x:Math.round(leafBox.x+leafBox.width/2),y:Math.round(leafBox.y+leafBox.height/2)},leafBefore=mutations().length,leafRaw=await readFile(join(drafts,'maya-abc','workspace.json'),'utf8')
 await expect(leafPort).toBeDisabled();await page.keyboard.down('Alt');await page.mouse.move(leafStart.x,leafStart.y);await page.mouse.down();await page.mouse.move(leafStart.x+20,leafStart.y+15,{steps:5});await end()
 assert.equal(mutations().length,leafBefore);assert.equal(await readFile(join(drafts,'maya-abc','workspace.json'),'utf8'),leafRaw);await expect(preview()).toHaveCount(0);await expect(panel()).toHaveCount(0)
 assert.deepEqual(errors,[]);console.log('PASS Alt target move DPR'+dpr+': typed occupied/hidden/self/wrong/blank/original socket/cancel/readonly, native anchor, exact one CAS+undo/redo, held true/409/false ACK/passive scope.')
}finally{if(browser)await browser.close();if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}await rm(tmp,{recursive:true,force:true})}
