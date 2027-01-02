// Production normal dist, real typed controls and Python-authoring receipts.
// Synthetic draft only, never run/preflight a DCC task.
import assert from 'node:assert/strict'
import {spawn,execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,rm,mkdir} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-typed-frames-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),id='maya-fbx',draft=join(drafts,id,'workspace.json'),audit=join(tmp,'audit.log')
const dist=resolve(process.env.STUDIO_FRAME_DIST||join(root,'desktop/web/dist')),py=process.env.STUDIO_PYTHON||'python'
let server,browser,page,url
const requests=[],executionRequests=[],downloads=[],errors=[]
const trustedBlender=process.env.STUDIO_FRAME_BLENDER||''
const raw=()=>readFile(draft,'utf8'),disk=async()=>JSON.parse(await raw()),writes=async()=>(await readFile(audit,'utf8')).length
const mutate=()=>requests.filter(r=>['edit','layout','undo','redo','gesture-commit'].includes(r.action))
const mark=async()=>({bytes:await raw(),writes:await writes(),mutations:mutate().length,requests:requests.length})
const state=x=>({graph:x.graph,layout:x.layout})
const editor=()=>page.getByTestId('frame-range-editor'),mode=()=>editor().getByLabel('时间范围来源'),start=()=>editor().getByLabel('起始帧'),end=()=>editor().getByLabel('结束帧')
const header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const outside=()=>page.getByPlaceholder('搜索节点'),footer=()=>page.locator('.canvas-footer')
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
const wait=async(fn,name)=>{const at=Date.now();while(Date.now()-at<20000){if(await fn())return;await new Promise(r=>setTimeout(r,15))}throw Error('timeout '+name)}
async function node(n){await header(n).click();await settle()}
async function unchanged(m){await settle();assert.equal(await raw(),m.bytes);assert.equal(await writes(),m.writes);assert.equal(mutate().length,m.mutations)}
// Native selectOption() can synthesize untrusted change; use physical keys.
async function chooseMode(value){await mode().focus();if(await mode().inputValue()!==value)await mode().press(value==='scene'?'Home':'End');await expect(mode()).toHaveValue(value)}
async function form(a,b){await chooseMode('custom');await start().fill(String(a));await end().fill(String(b))}
async function rawCommit(nodeId,value,how='enter'){
 const before=await mark(),old=await disk(),r=response('edit')
 if(how==='enter')await end().press('Enter')
 else await outside().focus()
 const res=await r;assert.equal(res.status(),200,await res.text());await ready();await settle()
 assert.deepEqual(res.request().postDataJSON().operations,[{kind:'params',id:nodeId,values:{frames:value}}])
 assert.equal(await writes(),before.writes+1);assert.equal(mutate().length,before.mutations+1)
 const saved=await disk(),want=structuredClone(old);want.graph.nodes.find(n=>n.id===nodeId).params.frames=value
 assert.deepEqual(state(saved),state(want));assert.deepEqual(state(saved),state(await res.json()))
 await expect(footer()).toContainText('草稿已保存')
 return saved
}
const framesOf=async n=>(await disk()).graph.nodes.find(x=>x.id===n).params.frames
async function expectForm(a,b){await expect(mode()).toHaveValue('custom');await expect(start()).toHaveValue(String(a));await expect(end()).toHaveValue(String(b))}
async function explicitReadback(){
 const r=response('load');await page.getByRole('button',{name:'重新读取',exact:true}).click();assert.equal((await r).status(),200);await ready();await settle()
}
async function updatePage(){await page.getByRole('button',{name:'更新管理',exact:true}).click();await expect(page.getByRole('button',{name:'关闭',exact:true})).toBeVisible()}
async function returnPage(){await page.getByRole('button',{name:'关闭',exact:true}).click();await expect(page.locator('.workbench')).toBeVisible();await settle()}
try{
 execFileSync(py,['-B','tests/web_composite_fixture.py',drafts,modules],{cwd:root})
 await mkdir(join(drafts,id),{recursive:true})
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const locations={source:[0,0],output:[340,0],frames:[340,270],result:[720,130]}
 for(const n of graph.nodes)[n.x,n.y]=locations[n.id]
 graph.nodes.push({...structuredClone(graph.nodes.find(n=>n.id==='frames')),id:'legacy_frames',params:{frames:[15,-2]},x:0,y:560})
 // Reuse the exact pin established by the real synthetic authoring fixture.
 // A Composite ref alone is not a valid stored graph, even for a bundled sample.
 const pinned=JSON.parse(await readFile(join(drafts,'maya-abc','workspace.json'),'utf8')).graph.composites
 const composite=pinned.find(m=>m.module_id==='zgy.sample.maya.animation-delivery'&&m.version==='1.0.0')
 assert.ok(composite&&/^[a-f0-9]{64}$/.test(composite.sha256),'fixture sample composite pin missing')
 graph.composites.push(structuredClone(composite))
 graph.nodes.push({id:'demo_comp',ref:'zgy.sample.maya.animation-delivery@1.0.0',params:{...Object.fromEntries(composite.parameters.map(p=>[p.key,p.default])),frames:[12,27]},x:720,y:560})
 await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))
 await writeFile(audit,'')
 await mkdir(join(tmp,'execution-source'));await mkdir(join(tmp,'execution-output'))
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
target=os.path.abspath(os.path.join(sys.argv[2],'maya-fbx','workspace.json'))
def audit(event,args):
    if event=='os.rename' and isinstance(args[1],(str,bytes)) and os.path.abspath(os.fsdecode(args[1]))==target:
        with open(sys.argv[4],'ab') as out:out.write(b'1')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3], **({"execution": True, "execution_source_root": sys.argv[5], "execution_output_root": sys.argv[6], "executables": {"blender": sys.argv[7]}} if sys.argv[7] else {}))
print('http://127.0.0.1:%d/'%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,modules,audit,join(tmp,'execution-source'),join(tmp,'execution-output'),trustedBlender],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:Number(process.env.STUDIO_FRAME_DPR||1)});page.setDefaultTimeout(20000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON());if(r.url().endsWith('/api/execution'))executionRequests.push(r.postDataJSON())});page.on('download',d=>downloads.push(d.suggestedFilename()))
 await page.goto(url);await expect(header('legacy_frames')).toBeVisible();await ready();await settle()
 // Null is source-scene playback, selecting custom does not invent defaults.
 await node('frames');await expect(mode()).toHaveValue('scene');await expect(start()).toHaveCount(0)
 await expect(editor()).toContainText('后台读取源场景');let m=await mark()
 await chooseMode('custom');await expectForm('','');await expect(editor()).toContainText('请填写起始帧和结束帧')
 await outside().focus();await unchanged(m);assert.equal(await framesOf('frames'),null)
 await start().fill('-12');await end().focus();await unchanged(m)
 await end().fill('0');await expect(editor()).toContainText('共 13 帧')
 await start().focus();await end().focus();await unchanged(m) // moving focus inside the compound field does not commit
 await rawCommit('frames',[-12,0]);await expectForm(-12,0)
 // A genuine post-Enter blur is not a second write.
 m=await mark();await outside().focus();await unchanged(m)
 await form(0,0);await expect(editor()).toContainText('共 1 帧');await rawCommit('frames',[0,0],'blur')
 await form(-1000000,1000000);await expect(editor()).toContainText('2,000,001');await rawCommit('frames',[-1000000,1000000])
 // Invalid ordering, integer syntax, bounds and empty fields each stay local.
 for(const [a,b,message] of [['10','-1','结束帧不能小于起始帧'],['1.5','8','整数帧'],['-1000001','0','整数帧'],['','1','请填写起始帧和结束帧']]){
   m=await mark();await form(a,b);await expect(editor()).toContainText(message);await end().press('Enter');await outside().focus();await unchanged(m)
   await expectForm(a,b);await end().focus();await end().press('Escape');await expectForm(-1000000,1000000);await unchanged(m)
 }
 // A different ordinary invalid JSON field stays buffered, not erased by
 // typed frame commit or Escape.
 await node('result')
 const generic=page.getByRole('textbox',{name:'宿主参数',exact:true})
 await expect(generic).toHaveCount(1)
 async function seedGeneric(){
   await node('result');const before=await mark()
   await generic.click();await page.keyboard.press('Control+A');await page.keyboard.type('[invalid-json')
   await outside().focus();await expect(generic).toHaveValue('[invalid-json')
   await expect(page.getByTestId('ordinary-field-status')).toContainText('未保存')
   await unchanged(before);assert.equal(requests.length,before.requests)
 }
 async function discardGeneric(){
   await node('result');await expect(generic).toHaveValue('[invalid-json');const before=await mark()
   // Explicit local discard affects only this field, not frame drafts or
   // their separate uncertainty. Never reload to silently lose text.
   await generic.click();await page.keyboard.press('Escape');await settle()
   await expect(generic).toHaveValue('{}');await expect(page.getByTestId('ordinary-draft-status')).toHaveCount(0)
   await outside().focus();await unchanged(before);assert.equal(requests.length,before.requests)
 }
 await seedGeneric()
 await node('frames');m=await mark();await form(15,10);await end().press('Escape');await expectForm(-1000000,1000000);await unchanged(m)
 await node('result');await expect(generic).toHaveValue('[invalid-json')
 await node('frames');await chooseMode('scene');await rawCommit('frames',null,'blur');await expect(start()).toHaveCount(0)
 await node('result');await expect(generic).toHaveValue('[invalid-json')
 // Actual legacy reversed pair is displayed (not silently normalized) and
 // repair applies a normal one-field receipt, preserving generic draft.
 await node('legacy_frames');await expectForm(15,-2);await expect(editor()).toContainText('结束帧不能小于起始帧')
 await form(-2,-2);await rawCommit('legacy_frames',[-2,-2]);await node('result');await expect(generic).toHaveValue('[invalid-json')
 // The previous mixed-field checks prove ordinary text retention. Now
 // explicitly clear only that text to isolate frame-only admission/notice.
 await discardGeneric()
 // Invalid frame draft survives node switch and passive page; actual graph
 // write or workspace replacement is blocked until explicit local Escape.
 await node('frames');await form(99,1);m=await mark();await node('source')
 await page.getByRole('button',{name:/镜头拍屏/}).click();await settle();await expect(page.locator('.templates button.active')).toContainText(/场景导出 FBX/)
 await expect(footer()).toContainText('未保存的时间范围');await unchanged(m)
 // Invalid local time-range must never silently preflight/export the old graph.
 await page.getByRole('button',{name:'执行预检',exact:true}).click();await expect(footer()).toContainText('未预检')
 await page.getByRole('button',{name:'导出 JSON',exact:true}).click();await expect(footer()).toContainText('未导出')
 assert.equal(requests.length,m.requests);assert.deepEqual(downloads,[]);await unchanged(m)
 // In a real opt-in execution server, the run panel remains reachable for
 // observation/cancellation, but new prepare/start/enqueue are unavailable.
 if(trustedBlender){
   const before=executionRequests.filter(r=>['prepare','start','enqueue'].includes(r?.action)).length
   await page.getByRole('button',{name:'后台运行',exact:true}).click();await expect(page.getByTestId('run-prepare')).toBeDisabled()
   await expect(page.getByText('请返回画布完成或重新读取核对时间范围，再开始新的后台任务。')).toBeVisible()
   await expect(page.getByRole('button',{name:'刷新队列',exact:true})).toBeEnabled();await page.getByRole('button',{name:'返回画布',exact:true}).click()
   assert.equal(executionRequests.filter(r=>['prepare','start','enqueue'].includes(r?.action)).length,before);await unchanged(m)
 }
 // Read-only browse is permitted without losing parent draft.
 await node('demo_comp');await page.getByRole('button',{name:'进入复合节点',exact:true}).click();await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible()
 await page.locator('.zgy-gnode').filter({hasText:'时间范围'}).locator('.zgy-gnode__header').click();await expect(editor()).toContainText('自定义 12 至 27');await expect(mode()).toHaveCount(0)
 await page.getByRole('button',{name:'返回上一级',exact:true}).click();await node('frames');await expectForm(99,1);await unchanged(m)
 await updatePage();await returnPage();await node('frames');await expectForm(99,1)
 await end().press('Escape');await expect(mode()).toHaveValue('scene');await unchanged(m)
 if(trustedBlender){await page.getByRole('button',{name:'后台运行',exact:true}).click();await expect(page.getByTestId('run-prepare')).toBeEnabled();await page.getByRole('button',{name:'返回画布',exact:true}).click();await node('frames');await unchanged(m)}
 // True external revision conflict: real HTTP 409 and no auto-load/retry.
 // The same scoped generic input remains buffered through explicit readback.
 const token=await page.locator('meta[name="studio-session"]').getAttribute('content'),origin=new URL(url).origin
 const external=async(action,extra={})=>{const r=await page.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:{api:1,action,workspace:id,...extra}});assert.equal(r.status(),200,await r.text());return r.json()}
 await seedGeneric();await node('frames');await form(1,2);const actual=await external('load')
 await external('edit',{revision:actual.revision,operations:[{kind:'params',id:'frames',values:{frames:[30,40]}}]})
 m=await mark();const conflict=response('edit');await end().press('Enter');const c=await conflict;assert.equal(c.status(),409)
 await ready();await settle();await expect(editor()).toContainText('上次保存未确认');await expectForm(1,2)
 assert.equal(await raw(),m.bytes);assert.equal(await writes(),m.writes);assert.equal(mutate().length,m.mutations+1)
 assert.deepEqual(requests.slice(m.requests).map(r=>r.action),['edit'])
 await end().press('Enter');await outside().focus();await settle();assert.equal(mutate().length,m.mutations+1)
 await explicitReadback();await node('frames');await expectForm(1,2);await expect(editor()).toContainText('上次保存未确认');assert.deepEqual(await framesOf('frames'),[30,40])
 await node('result');await expect(generic).toHaveValue('[invalid-json');await node('frames')
 await form(31,40);await rawCommit('frames',[31,40])
 // True server success with lost response. No automatic replay; explicit
 // reload observes equal field, clears only confirmed frame draft.
 const lost=async route=>{if(route.request().postDataJSON()?.action!=='edit')return route.continue()
   const r=await route.fetch();assert.equal(r.status(),200);return route.abort('failed')}
 await page.route('**/api/authoring',lost);await form(8,9);m=await mark();await end().press('Enter')
 await expect(editor()).toContainText('上次保存未确认');await ready();await settle();await page.unroute('**/api/authoring',lost)
 assert.equal(await writes(),m.writes+1);assert.equal(mutate().length,m.mutations+1);assert.deepEqual(await framesOf('frames'),[8,9])
 assert.deepEqual(requests.slice(m.requests).map(r=>r.action),['edit'])
 await expectForm(8,9);await explicitReadback();await node('frames');await expectForm(8,9);await expect(editor()).not.toContainText('上次保存未确认')
 // Separate true success with lost ACK, where the user opts to discard the local draft.
 await page.route('**/api/authoring',lost);await form(10,12);m=await mark();await end().press('Enter')
 await expect(editor()).toContainText('上次保存未确认');await ready();await settle();await page.unroute('**/api/authoring',lost)
 assert.equal(await writes(),m.writes+1);assert.equal(mutate().length,m.mutations+1);assert.deepEqual(await framesOf('frames'),[10,12])
 // Escape removes the local draft, but it cannot prove the last acknowledgement.
 await end().press('Escape');await settle()
 // Keep the original unknown-frame output guard test independent of the
 // additional ordinary text guard, while proving this local discard does
 // not confirm or alter frame history.
 await discardGeneric();await node('frames')
 const unknownMark=await mark()
 await page.getByRole('button',{name:'执行预检',exact:true}).click();await expect(footer()).toContainText('未预检')
 await page.getByRole('button',{name:'导出 JSON',exact:true}).click();await expect(footer()).toContainText('未导出')
 await unchanged(unknownMark);assert.equal(requests.length,unknownMark.requests);assert.deepEqual(downloads,[])
 if(trustedBlender){await page.getByRole('button',{name:'后台运行',exact:true}).click();await expect(page.getByTestId('run-prepare')).toBeDisabled();await page.getByRole('button',{name:'返回画布',exact:true}).click();await node('frames')}
 // Recreate the ordinary invalid input after the isolated frame-only guard,
 // and still exercise preservation through this second explicit frame readback.
 await seedGeneric();await node('frames')
 await explicitReadback();await node('frames');await expectForm(10,12);await expect(editor()).not.toContainText('上次保存未确认')
 await node('result');await expect(generic).toHaveValue('[invalid-json');await node('frames')
 // Real admitted write ACK delayed while switching to PASSIVE updates page.
 // Valid exact ACK is still adopted, not reclassified as unknown or replayed.
 let release,arrive
 const arrived=new Promise(r=>arrive=r),held=new Promise(r=>release=r)
 const delay=async route=>{if(route.request().postDataJSON()?.action!=='edit')return route.continue()
   const actual=await route.fetch();assert.equal(actual.status(),200);arrive();await held;return route.fulfill({response:actual})}
 await page.route('**/api/authoring',delay)
 try{
   await form(-3,6);m=await mark();const saved=response('edit');await end().press('Enter');await arrived
   assert.equal(await writes(),m.writes+1);await updatePage();release()
   assert.equal((await saved).status(),200);await returnPage();await ready();await node('frames');await expectForm(-3,6)
   await expect(editor()).not.toContainText('上次保存未确认');assert.equal(mutate().length,m.mutations+1);assert.deepEqual(await framesOf('frames'),[-3,6])
   await node('result');await expect(generic).toHaveValue('[invalid-json')
 }finally{release();await page.unroute('**/api/authoring',delay)}
 // Explicitly discard the deliberately invalid ordinary fixture input only
 // after all preservation checks, before switching to another workspace.
 const beforeDiscard=await mark();await discardGeneric();await unchanged(beforeDiscard);assert.equal(requests.length,beforeDiscard.requests)
 // Real controls remain legible and fit the inspector under each supported theme.
 await node('frames');assert.equal(await page.evaluate(()=>devicePixelRatio),Number(process.env.STUDIO_FRAME_DPR||1))
 for(const theme of ['黛青 · 扁平','国风 · 扁平','液态玻璃']){
   const themeControl=page.getByRole('combobox',{name:'界面主题'});await themeControl.click()
   const option=page.getByRole('option',{name:theme,exact:true})
   if(await option.getAttribute('aria-selected')==='true')await page.keyboard.press('Escape')
   else {const r=response('appearance-set');await option.click();assert.equal((await r).status(),200)}
   await settle();await expect(editor()).toBeVisible();await expectForm(-3,6);const beforeThemeEdit=await mark()
   const bounds=await editor().evaluate(el=>{const parent=el.getBoundingClientRect(),select=el.querySelector('select').getBoundingClientRect(),inputs=[...el.querySelectorAll('input')].map(n=>n.getBoundingClientRect())
     return {fit:[select,...inputs].every(b=>b.width>0&&b.height>0&&b.left>=parent.left-1&&b.right<=parent.right+1),pair:inputs[0].right<=inputs[1].left,visible:[...el.querySelectorAll('select,input')].every(n=>getComputedStyle(n).visibility==='visible'&&getComputedStyle(n).color!=='rgba(0, 0, 0, 0)')}})
   assert.deepEqual(bounds,{fit:true,pair:true,visible:true});await end().fill('-4');await expect(editor()).toContainText('结束帧不能小于起始帧');await end().press('Escape');await expectForm(-3,6);await unchanged(beforeThemeEdit)
   console.log('PASS typed frames inspector bounds and native input cancel:',theme,'DPR',Number(process.env.STUDIO_FRAME_DPR||1))
 }
 // Read-only actual nested frame leaf displays typed range but no editable inputs.
 await page.getByRole('button',{name:/精确模型导出 ABC/}).click();await ready()
 const roFile=join(drafts,'maya-abc','workspace.json'),ro=await readFile(roFile,'utf8')
 await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').dblclick()
 await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible()
 await page.getByRole('button',{name:'进入复合节点',exact:true}).click();await expect(page.getByText(/复合节点内部 · 第 2 层 · 只读/)).toBeVisible()
 await page.locator('.zgy-gnode').filter({hasText:'时间范围'}).locator('.zgy-gnode__header').click()
 await expect(editor()).toBeVisible();await expect(editor()).toContainText('自定义 12 至 27');await expect(mode()).toHaveCount(0);await expect(start()).toHaveCount(0)
 assert.equal(await readFile(roFile,'utf8'),ro);assert.deepEqual(errors,[])
 console.log('PASS typed frames range, focus, exact CAS, invalid/legacy, draft scope, 409/lost ACK explicit readback, passive page ACK, readonly.')
}finally{
 await browser?.close()
 if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(tmp,{recursive:true,force:true})
}
