// Exercise the pinned definition/current-instance view in real Chromium with
// the real loopback Python authoring service. No DCC, execution, or library write.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'studio-definition-qa-')),drafts=join(tmp,'drafts'),audit=join(tmp,'writes')
const draft=join(drafts,'maya-fbx','workspace.json'),dist=resolve(process.env.STUDIO_DEFINITION_DIST||join(root,'desktop/web/dist'))
const dpr=Number(process.env.STUDIO_DEFINITION_DPR||1)
assert.ok([1,2].includes(dpr))
let browser,server,page,url,routeActor
const requests=[],forbidden=[],errors=[]
const raw=()=>readFile(draft,'utf8'),writes=()=>readFile(audit,'utf8')
const mark=async()=>({bytes:await raw(),writes:await writes(),count:requests.length})
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const button=name=>page.getByRole('button',{name,exact:true}),ready=()=>expect(button('刷新模块库')).toBeEnabled()
const enter=()=>button('进入复合节点'),back=()=>button('返回上一级'),toggle=()=>page.getByTestId('composite-definition-toggle')
const inspector=()=>page.getByTestId('composite-definition-inspector'),rows=()=>inspector().getByTestId('composite-formal-row')
const bindings=()=>inspector().getByTestId('composite-formal-binding'),header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const layer=n=>page.getByText(new RegExp('复合节点内部 · 第 '+n+' 层 · 只读'))
const selected=()=>page.locator('article[data-node-id][aria-selected=true]').evaluateAll(a=>a.map(e=>e.dataset.nodeId).sort())
const view=async()=>({nodes:await page.locator('article[data-node-id]').evaluateAll(a=>a.map(e=>e.dataset.nodeId).sort()),selected:await selected(),camera:await page.locator('.workspace').evaluate(e=>e.style.transform)})
const response=()=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='inspect')
async function zero(m,actions=[]){
 await settle();assert.equal(await raw(),m.bytes);assert.equal(await writes(),m.writes)
 assert.deepEqual(requests.slice(m.count).map(p=>p.action),actions);assert.deepEqual(forbidden,[])
}
async function choose(id){await header(id).click();await settle();assert.deepEqual(await selected(),[id])}
async function enterActual(path,manifest){
 const m=await mark(),wait=response()
 await enter().click();const r=await wait;assert.equal(r.status(),200,await r.text())
 const data=await r.json();assert.deepEqual(r.request().postDataJSON().path,path);assert.deepEqual(data.path,path)
 assert.equal(data.revision,r.request().postDataJSON().revision);assert.equal(data.sha256,manifest.sha256)
 assert.equal(data.ref,manifest.module_id+'@'+manifest.version);assert.deepEqual(data.inputs,manifest.inputs)
 assert.deepEqual(data.outputs,manifest.outputs);assert.deepEqual(data.bindings,manifest.bindings)
 await expect(layer(path.length)).toBeVisible();await settle();await zero(m,['inspect'])
 return data
}
async function fold(){await expect(toggle()).toHaveAttribute('aria-expanded','false');await expect(inspector()).toHaveCount(0)}
async function open(){
 await fold();await toggle().focus();await toggle().press('Enter');await expect(toggle()).toHaveAttribute('aria-expanded','true')
 await expect(inspector()).toBeVisible();await settle()
}
async function next(id){const b=inspector().getByTestId(id);await expect(b).toBeVisible();await b.focus();await b.press('Enter');await settle()}
async function longValue(row,target,serialized){
 const el=row.getByTestId(target)
 // Long values must not be eagerly expanded or silently truncated on explicit reveal.
 if(serialized.length>240){
   await expect(el).toHaveCount(0)
   const wrapper=row.locator('.formal-value').nth(target==='composite-formal-default'?0:1)
   const reveal=wrapper.getByRole('button',{name:/^展开完整值/})
   await reveal.focus();await reveal.press('Enter')
 }
 await expect(el).toHaveText(serialized,{useInnerText:false})
 assert.equal(await el.textContent(),serialized,'value must retain JSON bytes, including leading/trailing internal spaces')
}
async function compare(manifest,params,copy=false){
 const before=await view(),m=await mark();await open()
 assert.equal(await inspector().getByTestId('composite-definition-ref').textContent(),manifest.module_id+'@'+manifest.version)
 assert.equal(await inspector().getByTestId('composite-definition-sha').textContent(),manifest.sha256)
 const formal=[]
 for(let offset=0;offset<manifest.parameters.length;offset+=16){
   const slice=manifest.parameters.slice(offset,offset+16)
   await expect(rows()).toHaveCount(slice.length)
   assert.deepEqual(await rows().evaluateAll(a=>a.map(e=>e.dataset.formalKey)),slice.map(p=>p.key))
   for(const p of slice){
     // The row itself owns data-formal-key, not any descendant.
     const exact=inspector().locator('[data-testid=composite-formal-row][data-formal-key="'+p.key+'"]')
     await expect(exact).toContainText(p.key);await expect(exact).toContainText(p.label);await expect(exact).toContainText(p.kind)
     await longValue(exact,'composite-formal-default',JSON.stringify(p.default))
     await longValue(exact,'composite-formal-current',JSON.stringify(params[p.key]))
     formal.push(p.key)
     if(copy&&p.key==='zip'){
       const code=exact.getByTestId('composite-formal-current')
       assert.equal(await code.evaluate(e=>getComputedStyle(e).userSelect),'text')
       await code.scrollIntoViewIfNeeded();await code.focus()
       const word=await code.evaluate(e=>{const r=document.createRange();r.selectNodeContents(e);const b=r.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})
       await page.mouse.dblclick(word.x,word.y);assert.equal(await page.evaluate(()=>getSelection().toString()),'true')
       await page.keyboard.press('Control+c')
       await expect.poll(()=>page.evaluate(()=>navigator.clipboard.readText())).toBe('true')
       await page.keyboard.press('Control+z');await page.keyboard.press('Control+y')
       // Native text shortcuts cannot borrow the root's actual stored undo history.
       await page.evaluate(()=>getSelection().removeAllRanges())
     }
   }
   if(offset+16<manifest.parameters.length)await next('composite-formal-next')
   else if(formal.length>16)await expect(inspector().getByTestId('composite-formal-next')).toBeDisabled()
 }
 assert.deepEqual(formal,manifest.parameters.map(p=>p.key))
 if(formal.length>16){await next('composite-formal-prev');await expect(rows().first()).toHaveAttribute('data-formal-key',manifest.parameters[Math.floor((formal.length-1)/16-1)*16].key)}
 const seen=[]
 for(let offset=0;offset<manifest.bindings.length;offset+=16){
   const slice=manifest.bindings.slice(offset,offset+16);await expect(bindings()).toHaveCount(slice.length)
   const actual=await bindings().evaluateAll(a=>a.map(e=>({parameter:e.dataset.formalKey,step_id:e.dataset.stepId,field:e.dataset.field})))
   assert.deepEqual(actual,slice);seen.push(...actual)
   for(const [i,b] of slice.entries()){await expect(bindings().nth(i)).toContainText(b.parameter);await expect(bindings().nth(i)).toContainText(b.step_id+'.'+b.field)}
   if(offset+16<manifest.bindings.length)await next('composite-binding-next')
   else if(seen.length>16)await expect(inspector().getByTestId('composite-binding-next')).toBeDisabled()
 }
 assert.deepEqual(seen,manifest.bindings)
 if(seen.length>16)await next('composite-binding-prev')
 assert.deepEqual(await view(),before);await zero(m)
}
async function assertPorts(manifest){
 // Existing interface is preserved with exact externally declared fanout.
 for(const p of manifest.inputs){
   await expect(page.getByText('输入 '+p.name+' · '+p.artifact,{exact:true})).toBeVisible()
   await expect(page.getByText(p.targets.map(t=>t.join('.')).join('、'),{exact:true})).toBeVisible()
 }
 for(const p of manifest.outputs){
   await expect(page.getByText('输出 '+p.name+' · '+p.artifact,{exact:true})).toBeVisible()
   await expect(page.getByText(p.source.join('.'),{exact:true})).toBeVisible()
 }
}
async function returnLayer(){
 const m=await mark();await back().click();await settle();await zero(m)
}
async function staleHeld(){
 const m=await mark(),before=await view(),wait=response();let release,arrive,fail,hit=0
 const gate=new Promise(r=>release=r),got=new Promise((yes,no)=>{arrive=yes;fail=no})
 routeActor=async route=>{
   if(route.request().postDataJSON()?.action!=='inspect')return route.continue()
   try{
     hit++;const real=await route.fetch();assert.equal(real.status(),200);arrive();await gate
     await route.fulfill({response:real})
   }catch(e){fail(e);await route.abort().catch(()=>{})}
 }
 let timer
 try{
   await enter().click();await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('real held inspect did not arrive')),15000))])
   await button('更新管理').click();await expect(page.locator('.update-panel')).toBeVisible();await button('关闭').click();await expect(layer(1)).toHaveCount(0)
   release();assert.equal((await wait).status(),200);await ready();await settle();assert.equal(hit,1)
   await expect(layer(1)).toHaveCount(0);await expect(toggle()).toHaveCount(0);assert.deepEqual(await view(),before);await zero(m,['inspect'])
 }finally{clearTimeout(timer);release();routeActor=null}
}
async function corrupt(label,mutate){
 const m=await mark(),before=await view(),wait=response();let real,delivered,hit=0
 routeActor=async route=>{
   if(route.request().postDataJSON()?.action!=='inspect')return route.continue()
   hit++;const result=await route.fetch();assert.equal(result.status(),200)
   real=await result.json();delivered=mutate(structuredClone(real));await route.fulfill({response:result,json:delivered})
 }
 try{
  await enter().click();const r=await wait;assert.equal(r.status(),200);assert.deepEqual(await r.json(),delivered);assert.notDeepEqual(real,delivered)
  await ready();await settle();assert.equal(hit,1,label)
  await expect(layer(1)).toHaveCount(0);await expect(toggle()).toHaveCount(0)
  assert.deepEqual(await view(),before);await zero(m,['inspect'])
 } finally{routeActor=null}
}
try{
 const fixture=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/web_composite_definition_fixture.py',drafts],{cwd:root,encoding:'utf8'})
 assert.equal(fixture.status,0,fixture.stderr)
 await writeFile(audit,'');const doc=JSON.parse(await raw())
 const graph=doc.graph,manifest=graph.composites[0],outer=graph.composites[1],a=graph.nodes.find(n=>n.id==='instance_a'),b=graph.nodes.find(n=>n.id==='instance_b'),parent=graph.nodes.find(n=>n.id==='outer')
 assert.equal(manifest.bindings.filter(x=>x.parameter==='directory').length,18);assert.ok(manifest.inputs[0].targets.length>16);assert.ok(manifest.parameters.length>16)
 assert.equal(a.params.targets[0],'\ufeff');assert.equal(a.params.targets[0].trim(),'');assert.deepEqual(b.params.targets,[])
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
s.serve_forever()`,dist,drafts,join(tmp,'modules'),audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',x=>{const m=String(x).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 await page.context().grantPermissions(['clipboard-read','clipboard-write'],{origin:new URL(url).origin})
 page.on('request',r=>{const p=new URL(r.url()).pathname;if(p==='/api/authoring')requests.push(r.postDataJSON());if(p==='/api/execution')forbidden.push(r.method()+' '+p)})
 page.on('download',d=>forbidden.push(d.suggestedFilename()));page.on('pageerror',e=>errors.push(String(e)))
 await page.route('**/api/authoring',r=>routeActor?routeActor(r):r.continue())
 await page.goto(url);await ready();await button('适应画布').click();await settle();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 const begin=await mark();await expect(toggle()).toHaveCount(0)
 await choose(a.id);const rootA=await view();await enterActual([a.id],manifest)
 if(process.env.STUDIO_DEFINITION_BASELINE==='1'){
  await expect(toggle()).toHaveCount(0);await zero(begin,['inspect']);console.log('BASELINE actual read-only interface lacks formal default/current view.')
 }else{
  await fold();await assertPorts(manifest);await compare(manifest,a.params,true)
  const childPick=await mark();await choose('n2')
  await expect(inspector().getByTestId('composite-definition-sha')).toHaveText(manifest.sha256)
  await expect(inspector().getByTestId('composite-formal-row').filter({hasText:'输出目录'}).getByTestId('composite-formal-current')).toHaveText(JSON.stringify(a.params.directory))
  await zero(childPick)
  // A passive page traversal cannot fetch another inspect or switch the definition.
  let m=await mark(),before=await view();await button('更新管理').click();await expect(page.locator('.update-panel')).toBeVisible();await button('关闭').click();await expect(layer(1)).toBeVisible();await settle()
  await fold();await open()
  assert.equal(await inspector().getByTestId('composite-definition-sha').textContent(),manifest.sha256)
  await expect(rows().first()).toHaveAttribute('data-formal-key',manifest.parameters[0].key)
  await expect(bindings().first()).toHaveAttribute('data-step-id',manifest.bindings[0].step_id)
  await zero(m);assert.deepEqual(await view(),before);await returnLayer();assert.deepEqual(await view(),rootA);await expect(toggle()).toHaveCount(0)
  // Same pinned template, different instance with empty/null/false, clean pager reset.
  await choose(b.id);before=await view();await enterActual([b.id],manifest);await compare(manifest,b.params)
  await returnLayer();assert.deepEqual(await view(),before)
  // Stored instance context vs invalid local JSON input (not written, not shown).
  await choose(a.id);const field=page.getByRole('textbox',{name:'FBX · 高级宿主参数',exact:true})
  m=await mark();await field.fill('{未保存草稿');await enterActual([a.id],manifest);await compare(manifest,a.params)
  await expect(inspector()).not.toContainText('未保存草稿');await returnLayer();await expect(field).toHaveValue('{未保存草稿');await zero(m,['inspect'])
  // Explicitly restore only the deliberate local invalid field before the
  // original fresh-page scope checks. No unload bypass or source mutation.
  const ordinaryDiscard=await mark()
  await field.click();await page.keyboard.press('Escape');await page.getByPlaceholder('搜索节点').click()
  await expect(field).toHaveValue(JSON.stringify(a.params.fbx_options))
  await expect(page.getByTestId('ordinary-draft-status')).toHaveCount(0);await zero(ordinaryDiscard)
  await page.reload();await ready();await button('适应画布').click();await settle()
  await choose(parent.id);const rootOuter=await view(),out=await enterActual([parent.id],outer)
  await compare(outer,parent.params);const child=out.graph.nodes[0]
  assert.notEqual(child.params.directory,manifest.parameters.find(p=>p.key==='directory').default);assert.equal(child.params.directory,'../上级投影 路径')
  await choose(child.id);const outerView=await view();await enterActual([parent.id,child.id],manifest);await compare(manifest,child.params)
  await returnLayer();assert.deepEqual(await view(),outerView);await fold();await compare(outer,parent.params)
  await returnLayer();assert.deepEqual(await view(),rootOuter)
  // Same path and revision but forged pin, interface or projection: no definition on root.
  await choose(a.id);await staleHeld()
  await corrupt('SHA',v=>({...v,sha256:'0'.repeat(64)}))
  await corrupt('wrong binding',v=>{v.bindings[0].step_id='extra_00';return v})
  await corrupt('wrong inputs',v=>{v.inputs[0].targets.pop();return v})
  await corrupt('wrong outputs',v=>{v.outputs.pop();return v})
  await corrupt('other instance projected params',v=>{v.graph.nodes.find(n=>n.id==='n2').params.directory=b.params.directory;return v})
  await enterActual([a.id],manifest);await compare(manifest,a.params);await returnLayer()
  assert.equal(await raw(),begin.bytes);assert.equal(await writes(),'');assert.deepEqual(errors,[]);assert.deepEqual(forbidden,[])
  console.log('PASS composite definition DPR'+dpr+': real A/B and nested pinned values, actual full shared bindings/ports, paging/native copy, parent drafts, passive return, forged responses, no extra authoring/read/exec/write.')
 }
}finally{
 await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(tmp,{recursive:true,force:true})
}
