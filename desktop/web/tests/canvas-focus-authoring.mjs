// Native pointer/keyboard focus mode against actual loopback authoring state.
// No DCC execution, synthetic scene only. Responsive and geometry invariants.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
import {invalidFrames,clearInvalidFrames} from './frame-range-ui-fixture.mjs'
const root=resolve(fileURLToPath(new URL('../../../',import.meta.url))),dist=resolve(process.env.STUDIO_BENCH_DIST||join(root,'desktop/web/dist'))
const tmp=await mkdtemp(join(tmpdir(),'studio-canvas-focus-')),drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),audit=join(tmp,'writes.log')
const keys=['source','output','target','input'],selector=e=>keys.map(k=>'[data-edge-'+k+'="'+e[k]+'"]').join('')
let server,browser,page
const requests=[],errors=[]
const raw=id=>readFile(join(drafts,id,'workspace.json'),'utf8'),disk=async id=>JSON.parse(await raw(id)),writes=async()=> (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const area=()=>page.locator('.viewport'),toggle=()=>page.getByTestId('canvas-focus-toggle'),node=id=>page.locator('article[data-node-id="'+id+'"]'),header=id=>node(id).locator('.zgy-gnode__header'),line=e=>page.locator(selector(e)),port=(id,dir,name)=>node(id).locator('[data-port-direction="'+dir+'"][data-port-id="'+name+'"] button'),library=()=>page.locator('.workbench>.library'),inspector=()=>page.locator('.workbench>.inspector')
const selected=()=>page.locator('article[aria-selected=true]').evaluateAll(es=>es.map(e=>e.dataset.nodeId).sort())
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrix(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
const near=(a,b,t=1)=>assert.ok(Math.abs(a-b)<=t,JSON.stringify({a,b,t}))
async function view(){const [r,c]=await Promise.all([area().boundingBox(),camera()]);assert(r);return {r,c,world:{x:(r.width/2-c.x)/c.z,y:(r.height/2-c.y)/c.z}}}
async function sameCenter(a,b){near(a.c.z,b.c.z,.0001);near(a.world.x,b.world.x,1/a.c.z);near(a.world.y,b.world.y,1/a.c.z)}
async function ready(){await expect(page.getByRole('button',{name:'刷新模块库'})).toBeAttached();await page.waitForFunction(()=>!document.querySelector('.topbar [aria-label="制作软件"]')?.disabled);await settle()}
async function select(ids){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']});await settle();assert.deepEqual(await selected(),[...ids].sort())}
async function snap(id='maya-fbx'){return {id,raw:await raw(id),w:await writes(),q:requests.length,s:await selected(),edge:await page.locator('.zgy-gedge--selected').count()}}
async function unchanged(s,{reads=[],selection=true}={}){await settle();assert.equal(await raw(s.id),s.raw);assert.deepEqual(await writes(),s.w);assert.deepEqual(requests.slice(s.q).map(r=>r.action),reads);if(selection){assert.deepEqual(await selected(),s.s);assert.equal(await page.locator('.zgy-gedge--selected').count(),s.edge)}}
async function seed(id,graph,layout={groups:[],notes:[]}){await mkdir(join(drafts,id),{recursive:true});await writeFile(join(drafts,id,'workspace.json'),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))}
async function fit(){await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()}
async function zoomTo(z){const v=await area().boundingBox(),p={x:v.x+18,y:v.y+18};await page.mouse.move(p.x,p.y);if(z!==1){await page.mouse.wheel(0,z===.25?20000:-20000);await settle()}else{let sensitivity=.0015;for(let i=0;i<4;i++){const before=(await camera()).z;if(Math.abs(before-z)<=.002)break;const delta=-Math.log(z/before)/sensitivity;await page.mouse.wheel(0,delta);await settle();const after=(await camera()).z;if(after!==before)sensitivity=Math.abs(Math.log(after/before)/delta)}}near((await camera()).z,z,z===1?.002:.0001)}
async function mode(on,{keyboard=false,key='Enter',center=true}={}){
 const before=await view();if(keyboard){await expect(toggle()).toBeFocused();await page.keyboard.press(key)}else await toggle().click()
 await expect(toggle()).toHaveAttribute('aria-pressed',String(on));await settle()
 if(on){await expect(library()).toBeHidden();await expect(inspector()).toBeHidden();await expect(library()).toBeAttached();await expect(inspector()).toBeAttached()}
 else await expect(library()).toBeVisible()
 if(center)await sameCenter(before,await view())
}
async function sizes(){return page.evaluate(()=>Object.fromEntries(['.workbench','.workbench>.library','.workbench>.inspector','.canvas-pane','.viewport'].map(s=>{const e=document.querySelector(s),r=e.getBoundingClientRect();return [s,{x:r.x,y:r.y,w:r.width,h:r.height,display:getComputedStyle(e).display}]})))}
async function action(a,fn){const w=response(a);await fn();const r=await w;assert.equal(r.status(),200,await r.text());await ready();return r}
async function undo(id,prior){await action('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click());const state=await disk(id);assert.deepEqual(state.graph,prior.graph);assert.deepEqual(state.layout,prior.layout)}
async function edgePoint(e){return await (await page.waitForFunction(sel=>{const p=document.querySelector(sel+' .zgy-gedge__hit'),len=p?.getTotalLength(),mx=p?.getScreenCTM();if(!len||!mx)return false;for(let i=20;i<81;i+=3){const q=p.getPointAtLength(len*i/100).matrixTransform(mx),x=Math.round(q.x),y=Math.round(q.y);if([[0,0],[-1,0],[1,0],[0,-1],[0,1]].every(([a,b])=>document.elementFromPoint(x+a,y+b)===p))return{x,y}}return false},selector(e))).jsonValue()}
async function expectEndpoints(){const samples=await page.locator('svg.wires .zgy-gedge').evaluateAll(es=>es.map(e=>{const p=e.querySelector('.zgy-gedge__hit'),mx=p.getScreenCTM(),len=p.getTotalLength();return Math.max(...[['source','output',0],['target','input',len]].map(([node,dir,at])=>{const id=e.getAttribute('data-edge-'+node),name=e.getAttribute('data-edge-'+dir),button=document.querySelector('article[data-node-id="'+id+'"] [data-port-direction="'+dir+'"][data-port-id="'+name+'"] button'),r=button.getBoundingClientRect(),q=p.getPointAtLength(at).matrixTransform(mx);return Math.hypot(q.x-r.x-r.width/2,q.y-r.y-r.height/2)}))}));assert(samples.length>0);assert(Math.max(...samples)<2,JSON.stringify(samples))}
async function tabToToggle(){await area().focus();for(let i=0;i<250;i++){if(await toggle().evaluate(e=>document.activeElement===e))return;await page.keyboard.press('Tab')}throw Error('native tab sequence never reaches focus toggle')}
try{
 const model=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const coords={source:[-520,-200],output:[100,-200],frames:[100,120],result:[740,0]}
 for(const n of model.nodes)[n.x,n.y]=coords[n.id]
 model.nodes.push({...model.nodes.find(n=>n.id==='frames'),id:'frames2',x:-520,y:160})
 const layout={groups:[{id:'focus_group',title:'专注模式组',nodeIds:['frames','frames2']}],notes:[{id:'focus_note',text:'专注注释',x:640,y:410}]}
 await seed('maya-fbx',model,layout)
 const fixture=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/web_composite_fixture.py',drafts,modules],{cwd:root,encoding:'utf8'});assert.equal(fixture.status,0,fixture.stderr)
 await writeFile(audit,'')
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.normcase(os.path.realpath(sys.argv[2]))
def audit(event,args):
    if event!="os.rename" or not isinstance(args[1],(str,bytes)):return
    target=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
    if os.path.basename(target)=="workspace.json" and os.path.dirname(os.path.dirname(target))==base:
        with open(sys.argv[4],"a",encoding="utf8") as out:out.write(os.path.basename(os.path.dirname(target))+"\\n")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True);s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('server timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',()=>no(Error('early exit')))})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const dpr=Number(process.env.STUDIO_FOCUS_DPR||1);assert([1,2].includes(dpr));page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(e.message))
 await page.goto(url);await expect(node('frames2')).toBeVisible();await ready();await expect(page.locator('.zgy-gedge')).toHaveCount(5)
 await expect(toggle()).toHaveAttribute('aria-pressed','false');await expect(library()).toBeVisible();await expect(inspector()).toBeVisible()
 // Native DOM references, scroll position and library search input persist
 // across CSS hiding. No replacement, no reset and no draft or API write.
 const search=page.getByPlaceholder('搜索节点');await search.fill(' ');await header('frames').click()
 await page.evaluate(()=>{const l=document.querySelector('.workbench>.library'),i=document.querySelector('.workbench>.inspector');window.__focusPanels=[l,i,l.querySelector('input'),i.querySelector('button')];l.scrollTop=19;i.scrollTop=17})
 const oldScroll=await page.evaluate(()=>window.__focusPanels.slice(0,2).map(e=>e.scrollTop));assert(oldScroll[0]>0,'library must actually be scrolled');const start=await snap(),oldSizes=await sizes()
 await mode(true);await expectEndpoints();await mode(false);assert.deepEqual(await sizes(),oldSizes)
 assert.deepEqual(await page.evaluate(()=>[document.querySelector('.workbench>.library'),document.querySelector('.workbench>.inspector'),document.querySelector('.workbench>.library input'),document.querySelector('.workbench>.inspector button')].map((e,i)=>e===window.__focusPanels[i])),[true,true,true,true])
 assert.deepEqual(await page.evaluate(()=>window.__focusPanels.slice(0,2).map(e=>e.scrollTop)),oldScroll);assert.equal(await search.inputValue(),' ');await unchanged(start);await search.fill('')
 // True zoom/negative-coordinate centered world point, multi-selection,
 // native keyboard Tab/Enter/Space plus pointer leaving canvas focus intact.
 await select(['frames','frames2']);for(const z of [.25,1,2.5]){
   await zoomTo(z);const basis=await snap();await area().focus();await mode(true);await expect(area()).toBeFocused();await expectEndpoints();await mode(false);await expect(area()).toBeFocused();await expectEndpoints();await unchanged(basis)
 }
 await tabToToggle();const keyboardBasis=await snap();await mode(true,{keyboard:true});await expect(toggle()).toBeFocused();await mode(false,{keyboard:true,key:'Space'});await unchanged(keyboardBasis)
 // Actual responsive CSS exact restore at breakpoints, including narrow
 // where inspector was originally display:none; no fake width or scroll.
 for(const width of [1900,1000,740,320]){
   await page.setViewportSize({width,height:width===320?740:980});await settle()
   const baseline=await sizes(),s=await snap();assert.equal(baseline['.workbench>.inspector'].display==='none',width<=740)
   assert(baseline['.viewport'].h>0,'responsive toolbar must not consume all canvas height')
   if(width===320){
     const beforeNarrow=await page.locator('.selection-tools').evaluate(e=>({width:e.clientWidth,scroll:e.scrollWidth}));assert(beforeNarrow.scroll>beforeNarrow.width)
     const end=page.getByTestId('create-canvas-note');await end.focus();await settle()
     assert(await page.locator('.selection-tools').evaluate(e=>e.scrollLeft)>0,'narrow commands must remain reachable by focus')
   }
   await mode(true);const expanded=await sizes();assert(expanded['.viewport'].w>baseline['.viewport'].w,JSON.stringify({width,baseline,expanded}))
   await expectEndpoints();await mode(false);assert.deepEqual(await sizes(),baseline);await unchanged(s)
 }
 await page.setViewportSize({width:1900,height:1080});await settle();await fit()
 // Actual selected edge preserved across normal mouse toggles, Del afterwards
 // disconnects exactly the same tuple and only once.
 const edge=model.edges[0],pt=await edgePoint(edge);await page.mouse.click(pt.x,pt.y);await expect(line(edge)).toHaveClass(/zgy-gedge--selected/);await expect(area()).toBeFocused()
 const edgeBasis=await snap();await mode(true);await expect(line(edge)).toHaveClass(/zgy-gedge--selected/);await mode(false);await expect(line(edge)).toHaveClass(/zgy-gedge--selected/);await unchanged(edgeBasis)
 const oldDoc=await disk('maya-fbx'),del=await action('edit',()=>page.keyboard.press('Delete'));assert.deepEqual(del.request().postDataJSON().operations,[{kind:'disconnect',...edge}]);await undo('maya-fbx',oldDoc);await fit()
 // Actual invalid frame editor blocks entry (focus stays in editor, no blur
 // commit). Actual batch proposal blocks hiding its own controls.
 await select(['frames']);const field=await invalidFrames(page),draft=await snap();await expect(toggle()).toBeDisabled();await expect(toggle()).toHaveAttribute('aria-pressed','false');await toggle().focus();await page.keyboard.press('Enter');await expect(toggle()).toHaveAttribute('aria-pressed','false');await unchanged(draft);await clearInvalidFrames(field)
 await select(['frames','frames2']);const batch=page.getByTestId('frame-batch-editor');await page.getByTestId('frame-batch-open').click();await expect(batch).toBeVisible();await expect(toggle()).toBeDisabled();const batchBefore=await snap();await toggle().focus();await page.keyboard.press('Enter');await expect(toggle()).toHaveAttribute('aria-pressed','false');await unchanged(batchBefore);await batch.getByRole('button',{name:'取消批量设置'}).click()
 // Pending real wire and active pointer drag block both view transitions.
 await select(['frames']);const pending=await snap();await port('source','output','scene').click();await expect(toggle()).toBeDisabled();await expect(page.locator('.canvas-footer')).toContainText('点选另一方向');await page.keyboard.press('Escape');await unchanged(pending)
 const b=await header('frames').boundingBox();await page.mouse.move(b.x+b.width*.3,b.y+12);await page.mouse.down();await page.mouse.move(b.x+b.width*.3+24,b.y+32,{steps:8});await settle();await expect(toggle()).toBeDisabled();await page.keyboard.press('Escape');await page.mouse.up();await unchanged(pending)
 // Minimap / group/note still present in expanded workspace, map read-only
 // navigation and exact endpoint access remain operational.
 await mode(true);await expect(page.getByTestId('group-label')).toContainText('专注模式组');await expect(page.locator('.canvas-note')).toContainText('专注注释')
 const map=page.getByTestId('canvas-minimap-toggle');await map.click();await expect(page.getByTestId('canvas-minimap-map')).toBeVisible();await map.click();await expectEndpoints();await mode(false);await expectEndpoints();await unchanged(pending)
 // Library gesture after restore: actual pointer capture and cancellation.
 const row=page.locator('.module-row[data-library-source=builtin]').filter({has:page.getByRole('button',{name:'添加 输出位置',exact:true})}),label=row.locator('strong');await label.scrollIntoViewIfNeeded();const lb=await label.boundingBox(),vr=await area().boundingBox(),lib=await snap()
 await page.mouse.move(lb.x+lb.width/2,lb.y+lb.height/2);await page.mouse.down();await page.mouse.move(vr.x+vr.width*.6,vr.y+vr.height*.68,{steps:7});await expect(page.getByTestId('library-drag-preview')).toBeVisible();await expect(toggle()).toBeDisabled();await page.keyboard.press('Escape');await page.mouse.up();await expect(page.getByTestId('library-drag-preview')).toHaveCount(0);await unchanged(lib)
 // Actual composite preview in two levels: focus is session-only; no
 // execution enabled. Toggle works within current layer and parent restores.
 await page.getByRole('button',{name:/精确模型导出 ABC/}).click();await ready()
 const outer=page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header');await outer.dblclick();await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible();await settle()
 await page.locator('.workspace article[data-node-id] header').first().dblclick();await expect(page.getByText(/复合节点内部 · 第 2 层 · 只读/)).toBeVisible();await settle();const child=await snap('maya-abc')
 await mode(true);await expectEndpoints();await mode(false);await unchanged(child)
 await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settle();await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settle();assert.equal(await raw('maya-abc'),child.raw)
 assert.deepEqual(errors,[]);console.log('PASS canvas focus native responsive panels, center/zoom, selected edge, dirty/batch and native guards, history and readonly DPR '+dpr)
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped.catch(()=>{})}await rm(tmp,{recursive:true,force:true})}
