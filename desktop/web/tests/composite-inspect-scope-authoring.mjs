// Actual pinned composite inspect, real HTTP read and passive/navigation
// lifecycle. No synthetic success or mutation. Busy keeps the pre-existing
// workspace/return/concurrent inspect lock; only actual mutable views race.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
import {invalidFrames,clearInvalidFrames} from './frame-range-ui-fixture.mjs'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-composite-inspect-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),audit=join(tmp,'writes'),id='maya-fbx',draft=join(drafts,id,'workspace.json')
const dist=resolve(process.env.STUDIO_INSPECT_SCOPE_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_INSPECT_SCOPE_DPR||1);assert.ok([1,2].includes(dpr))
const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
const positions={source:[0,0],output:[340,0],frames:[340,280],result:[720,0]}
for(const n of graph.nodes)[n.x,n.y]=positions[n.id]
graph.nodes.push({...structuredClone(graph.nodes.find(n=>n.id==='frames')),id:'frames2',x:0,y:400})
const requests=[],errors=[]
let page,browser,server,url,routeActor=null,original,abcOriginal
const raw=()=>readFile(draft,'utf8'),abcRaw=()=>readFile(join(drafts,'maya-abc','workspace.json'),'utf8')
const disk=async()=>JSON.parse(await raw()),writes=async()=>(await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const mutations=()=>requests.filter(p=>['edit','layout','gesture-commit','undo','redo','compose','expand'].includes(p.action))
const inspections=()=>requests.filter(p=>p.action==='inspect')
const action=r=>r.url().endsWith('/api/authoring')?r.request().postDataJSON()?.action:''
const response=a=>page.waitForResponse(r=>action(r)===a)
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const node=n=>page.locator('article[data-node-id="'+n+'"]')
const header=n=>node(n).locator('.zgy-gnode__header'),area=()=>page.locator('.viewport'),footer=()=>page.locator('.canvas-footer')
const button=name=>page.getByRole('button',{name,exact:true}),enter=()=>button('进入复合节点'),back=()=>button('返回上一级')
const layer=n=>page.getByText(new RegExp('复合节点内部 · 第 '+n+' 层 · 只读'))
const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform)
const ids=()=>page.locator('article[data-node-id]').evaluateAll(a=>a.map(e=>e.dataset.nodeId).sort())
const selected=()=>page.locator('article[data-node-id][aria-selected=true]').evaluateAll(a=>a.map(e=>e.dataset.nodeId).sort())
const template=()=>page.locator('.templates button.active').innerText()
const mark=async()=>({raw:await raw(),abc:await abcRaw(),writes:await writes(),mutations:mutations().length})
async function zero(m){await settle();assert.equal(await raw(),m.raw);assert.equal(await abcRaw(),m.abc);assert.deepEqual(await writes(),m.writes);assert.equal(mutations().length,m.mutations)}
const view=async()=>({ids:await ids(),selected:await selected(),camera:await camera(),template:await template(),layer1:await layer(1).count(),layer2:await layer(2).count()})
async function openTemplate(name){await page.getByRole('button',{name}).click();await ready();await settle()}
async function choose(id){await header(id).click();await settle();assert.deepEqual(await selected(),[id])}
async function expectRoot(){await expect(layer(1)).toHaveCount(0);await expect(layer(2)).toHaveCount(0)}
async function enterActual(path){
 const wait=response('inspect');await enter().click();const r=await wait;assert.equal(r.status(),200,await r.text())
 assert.deepEqual(r.request().postDataJSON().path,path)
 const body=await r.json();assert.deepEqual(body.path,path);assert.equal(body.revision,r.request().postDataJSON().revision)
 await expect(layer(path.length)).toBeVisible();await settle();assert.deepEqual(await ids(),body.graph.nodes.map(n=>n.id).sort())
 return body
}
async function returnLayer(){await back().click();await settle()}
async function childFrames(value){
 await page.locator('.zgy-gnode').filter({hasText:'时间范围'}).locator('.zgy-gnode__header').click()
 await expect(page.getByTestId('frame-range-editor')).toContainText('自定义 '+value[0]+' 至 '+value[1]);await expect(page.getByLabel('起始帧')).toHaveCount(0)
}
async function openFresh(){
 if(page)await page.close()
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(String(e)))
 await page.route('**/api/authoring',route=>routeActor?routeActor(route):route.continue())
 await page.goto(url);await ready();await settle();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr);await expect(node('demo_a')).toBeVisible()
}
async function holdInspect({path,onHeld,after,abort=false,corrupt=false}){
 let release,resolve,reject,hit=0
 const gate=new Promise(r=>release=r),arrived=new Promise((r,j)=>{resolve=r;reject=j})
 routeActor=async route=>{
   const p=route.request().postDataJSON();if(p?.action!=='inspect')return route.continue()
   try{
     hit++;assert.equal(hit,1,'one physical intent admitted')
     assert.deepEqual(p.path,path)
     const real=await route.fetch(),body=await real.json();assert.equal(real.status(),200);assert.deepEqual(body.path,path);assert.equal(body.revision,p.revision)
     resolve({p,body});await gate
     if(abort)return route.abort('failed')
     if(corrupt)return route.fulfill({status:200,json:{...body,path:['demo_b']}})
     return route.fulfill({response:real})
   }catch(e){reject(e);await route.abort().catch(()=>{})}
 }
 try{
   const n=inspections().length,m=await mark()
   const completion=abort?page.waitForEvent('requestfailed',{predicate:r=>r.url().endsWith('/api/authoring')&&r.postDataJSON()?.action==='inspect'}):response('inspect')
   await enter().click();const received=await Promise.race([arrived,new Promise((_,j)=>setTimeout(()=>j(Error('real inspect did not reach server')),10000))])
   assert.equal(inspections().length,n+1)
   const expected=await onHeld(received)
   assert.equal(inspections().length,n+1,'repeat or passive change must not create another inspect')
   await zero(m)
   release();const result=await completion
   if(!abort){assert.equal(result.status(),200);const delivered=await result.json();assert.deepEqual(delivered,corrupt?{...received.body,path:['demo_b']}:received.body)}
   // Let the actual async continuation and render settle before proving it
   // ignored the old result. No timeout masquerading as a completed request.
   for(let i=0;i<3;i++)await settle()
   routeActor=null;await after(expected,received)
   await zero(m);assert.equal(inspections().length,n+1);assert.equal(hit,1)
 }finally{release();routeActor=null}
}
async function physicalDisabled(loc){
 // Disabled native controls should not accept user activation; a physical
 // mouse click tests this rather than force-clicking a disabled widget.
 await expect(loc).toBeDisabled();const r=await loc.boundingBox();assert.ok(r);await page.mouse.click(r.x+r.width/2,r.y+r.height/2);await settle()
}
try{
 const fixture=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/web_composite_fixture.py',drafts,modules],{cwd:root,encoding:'utf8'})
 assert.equal(fixture.status,0,fixture.stderr)
 const abc=JSON.parse(await abcRaw()),sample=abc.graph.composites.find(m=>m.module_id==='zgy.sample.maya.animation-delivery'&&m.version==='1.0.0')
 assert.ok(sample&&/^[a-f0-9]{64}$/.test(sample.sha256))
 graph.composites.push(structuredClone(sample))
 for(const [n,frames,basename,x,y] of [['demo_a',[12,27],'inspect_alpha',720,400],['demo_b',[33,45],'inspect_beta',1050,400]]){
   graph.nodes.push({id:n,ref:'zgy.sample.maya.animation-delivery@1.0.0',params:{...Object.fromEntries(sample.parameters.map(p=>[p.key,p.default])),frames,basename},x,y})
 }
 await mkdir(join(drafts,id),{recursive:true});await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}));await writeFile(audit,'')
 original=await raw();abcOriginal=await abcRaw()
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.normcase(os.path.realpath(sys.argv[2]))
def audit(event,args):
    if event=="os.rename" and isinstance(args[1],(str,bytes)):
        target=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
        if os.path.basename(target)=="workspace.json" and os.path.dirname(os.path.dirname(target))==base:
            with open(sys.argv[4],"a",encoding="utf8") as f:f.write(os.path.basename(os.path.dirname(target))+"\\n")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 await openFresh()
 const begin=await mark()
 // Normal read-only enter/return retains exact camera and selected IDs.
 await choose('source');await header('demo_a').click({modifiers:['Control']});await settle();assert.deepEqual(await selected(),['demo_a','source'])
 const normal=await view(),a=await enterActual(['demo_a']);assert.equal(a.ref,'zgy.sample.maya.animation-delivery@1.0.0')
 await childFrames([12,27]);await expect(button('执行预检')).toBeDisabled();await expect(button('撤销')).toBeDisabled()
 await returnLayer();assert.deepEqual(await view(),normal);await zero(begin)
 // While actual HTTP read held, pre-existing busy gate retains physical
 // workspace/duplicate request lock. Passive page remains changeable.
 await choose('demo_a')
 await holdInspect({path:['demo_a'],onHeld:async()=>{
   const parent=await view();await physicalDisabled(enter());await physicalDisabled(page.getByRole('button',{name:/精确模型导出 ABC/}))
   assert.deepEqual(await view(),parent);await button('更新管理').click();await expect(page.locator('.update-panel')).toBeVisible();return parent
 },after:async parent=>{
   await expect(page.locator('.update-panel')).toBeVisible();await expect(area()).toBeHidden()
   await button('关闭').click();await expect(area()).toBeVisible();await expectRoot();await ready();assert.deepEqual(await view(),parent)
 }})
 // Away AND back before old success: a same-looking page is not the same intent.
 await holdInspect({path:['demo_a'],onHeld:async()=>{
   const parent=await view();await button('更新管理').click();await expect(page.locator('.update-panel')).toBeVisible();await button('关闭').click();await expect(area()).toBeVisible();return parent
 },after:async parent=>{await ready();await expectRoot();assert.deepEqual(await view(),parent)}})
 // A different current instance can be selected while the old read is held;
 // the old response cannot clear current selection or show A's projection.
 await holdInspect({path:['demo_a'],onHeld:async()=>{await choose('demo_b');return view()},after:async b=>{await ready();await expectRoot();assert.deepEqual(await view(),b)}})
 await enterActual(['demo_b']);await childFrames([33,45]);await returnLayer();await choose('demo_a')
 // Camera-only change is an actual distinct user intent, even with same graph.
 await holdInspect({path:['demo_a'],onHeld:async()=>{
   const old=await camera(),r=await area().boundingBox();await page.mouse.move(r.x+r.width*.5,r.y+r.height*.3);await page.mouse.wheel(0,-90);await settle();assert.notEqual(await camera(),old);return view()
 },after:async b=>{await ready();await expectRoot();assert.deepEqual(await view(),b)}})
 // Genuine response body with a deliberately corrupted path cannot be adopted.
 await holdInspect({path:['demo_a'],corrupt:true,onHeld:()=>view(),after:async b=>{await ready();await expectRoot();assert.deepEqual(await view(),b);await expect(footer()).toContainText(/未确认|不一致|无效|读取|复合/)}})
 // Transport drops a real successful READ, not an edit. Still current scope
 // may show error; an old failed scope must not overwrite the newer view.
 await holdInspect({path:['demo_a'],abort:true,onHeld:()=>view(),after:async b=>{await ready();assert.deepEqual(await view(),b);await expectRoot()}})
 await holdInspect({path:['demo_a'],abort:true,onHeld:async()=>{await choose('demo_b');return view()},after:async b=>{await ready();assert.deepEqual(await view(),b);await expectRoot()}})
 // Real nested read/blocked return. After previous request settles, actual
 // return is permitted and old path can never appear in the root.
 await openTemplate(/精确模型导出 ABC/);const outer=page.locator('article[data-node-id]').filter({hasText:'Nested delivery'})
 await outer.locator('.zgy-gnode__header').click();await settle();const outerId=await outer.getAttribute('data-node-id'),one=await enterActual([outerId]),inner=one.graph.nodes[0].id
 await holdInspect({path:[outerId,inner],onHeld:async()=>{
   const parent=await view();await physicalDisabled(back());assert.deepEqual(await view(),parent)
   await button('更新管理').click();await button('关闭').click();return parent
 },after:async parent=>{await expect(layer(1)).toBeVisible();assert.deepEqual(await view(),parent)}})
 await enterActual([outerId,inner]);await childFrames([12,27]);await returnLayer();await returnLayer();await expectRoot();await zero(begin)
 // Existing read-only browse contract: invalid parent typed and ordinary JSON
 // drafts remain intact, actual child values are projected from saved params.
 await openTemplate(/场景导出 FBX/);await choose('result');const generic=page.getByRole('textbox',{name:'宿主参数',exact:true});await generic.fill('[invalid-json')
 await choose('frames');const invalid=await invalidFrames(page);await choose('demo_a')
 const dirty=await mark();await enterActual(['demo_a']);await childFrames([12,27]);await returnLayer()
 await choose('frames');await expect(page.getByLabel('起始帧')).toHaveValue('2');await expect(page.getByLabel('结束帧')).toHaveValue('1');await clearInvalidFrames(page.getByLabel('起始帧'))
 await choose('result');await expect(generic).toHaveValue('[invalid-json');await zero(dirty)
 // Restore only the deliberately invalid ordinary field by a real scoped Esc.
 // A fresh browser page is still used for subsequent scope cases, but is not
 // a way to silently lose unsaved text under the new beforeunload protection.
 const ordinaryDiscard=await mark(),discardRequestCount=requests.length
 await generic.click();await page.keyboard.press('Escape');await page.getByPlaceholder('搜索节点').click()
 await expect(generic).toHaveValue('{}');await expect(page.getByTestId('ordinary-draft-status')).toHaveCount(0)
 await zero(ordinaryDiscard);assert.equal(requests.length,discardRequestCount)
 // Selection change retires an explicit batch proposal without apply.
 await openFresh();await choose('frames');await header('frames2').click({modifiers:['Control']});await page.getByTestId('frame-batch-open').click()
 await expect(page.getByTestId('frame-batch-editor')).toBeVisible()
 const batchMode=page.getByLabel('批量时间范围来源');await batchMode.focus();await batchMode.press('End');await expect(batchMode).toHaveValue('custom')
 await page.getByLabel('批量起始帧').fill('8');await page.getByLabel('批量结束帧').fill('19')
 const batch=await mark();await choose('demo_a');await expect(page.getByTestId('frame-batch-editor')).toHaveCount(0)
 await enterActual(['demo_a']);await childFrames([12,27]);await returnLayer();await zero(batch)
 // A true request whose revision is already stale receives 409 from the
 // actual server. No inspect graph adoption, no mutation from inspect itself.
 await choose('demo_a');const beforeConflict=await mark(),parent=await view()
 let actualStatus
 routeActor=async route=>{
   const req=route.request().postDataJSON();if(req?.action!=='inspect')return route.continue()
   const token=await page.locator('meta[name=studio-session]').getAttribute('content')
   const winner=await page.request.post(route.request().url(),{headers:{Origin:new URL(url).origin,'X-Studio-Session':token},data:{api:1,action:'edit',workspace:id,revision:req.revision,operations:[{kind:'rename',name:'外部真实修订'}]}})
   assert.equal(winner.status(),200);const real=await route.fetch();actualStatus=real.status();return route.fulfill({response:real})
 }
 const stale=response('inspect');await enter().click();assert.equal((await stale).status(),409);assert.equal(actualStatus,409);routeActor=null;await ready();await settle()
 await expectRoot();assert.deepEqual(await view(),parent);await expect(footer()).toContainText(/冲突|更改|重新读取|未确认|修改/);assert.equal((await disk()).graph.name,'外部真实修订')
 assert.equal(mutations().length,beforeConflict.mutations);assert.deepEqual((await writes()).slice(beforeConflict.writes.length),[id])
 const reload=response('load');await button('重新读取').click();assert.equal((await reload).status(),200);await ready();await settle();await choose('demo_a');await enterActual(['demo_a']);await returnLayer()
 const undo=response('undo');await button('撤销').click();assert.equal((await undo).status(),200);await ready();assert.deepEqual((await disk()).graph,graph)
 // A *known* unresolved frame WRITE is distinct from merely invalid local
 // draft text. True 409 leaves the typed intent blocked; neither an inspect
 // button nor actual node double-click may borrow it to change layers.
 await openFresh();await choose('frames')
 const frameMode=page.getByLabel('时间范围来源');await frameMode.focus();await frameMode.press('End');await expect(frameMode).toHaveValue('custom')
 await page.getByLabel('起始帧').fill('8');await page.getByLabel('结束帧').fill('19')
 let editHits=0
 routeActor=async route=>{
   const req=route.request().postDataJSON();if(req?.action!=='edit')return route.continue()
   editHits++
   const token=await page.locator('meta[name=studio-session]').getAttribute('content')
   const winner=await page.request.post(route.request().url(),{headers:{Origin:new URL(url).origin,'X-Studio-Session':token},data:{api:1,action:'edit',workspace:id,revision:req.revision,operations:[{kind:'rename',name:'帧保存竞争者'}]}})
   assert.equal(winner.status(),200);const real=await route.fetch();assert.equal(real.status(),409);return route.fulfill({response:real})
 }
 const edit=response('edit');await page.getByLabel('结束帧').press('Enter');assert.equal((await edit).status(),409);routeActor=null;await ready();await settle();assert.equal(editHits,1)
 await expect(page.getByTestId('frame-range-editor')).toContainText('上次保存未确认')
 await choose('demo_a');const unknown=await mark(),readCount=inspections().length
 if(await enter().isEnabled())await enter().click();else await physicalDisabled(enter())
 await header('demo_a').dblclick();await settle();await expectRoot();assert.equal(inspections().length,readCount);await zero(unknown)
 await choose('frames');await expect(page.getByLabel('起始帧')).toHaveValue('8');await expect(page.getByLabel('结束帧')).toHaveValue('19')
 const frameReload=response('load');await button('重新读取').click();assert.equal((await frameReload).status(),200);await ready();await choose('frames')
 await expect(page.getByLabel('起始帧')).toHaveValue('8');await page.getByLabel('结束帧').press('Escape');await expect(page.getByLabel('时间范围来源')).toHaveValue('scene')
 const frameUndo=response('undo');await button('撤销').click();assert.equal((await frameUndo).status(),200);await ready();assert.deepEqual((await disk()).graph,graph)
 assert.equal(await abcRaw(),abcOriginal);assert.deepEqual(errors,[])
 console.log('PASS real inspect scope DPR'+dpr+': passive away/back, selection/camera, actual busy gates, nested read/return, preserved invalid drafts, batch cancellation, failed/altered/read-conflict response, no inspect writes.')
}finally{if(browser)await browser.close();if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}await rm(tmp,{recursive:true,force:true})}
