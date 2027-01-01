// Real Kit edge hit/selection against the actual loopback CAS store;
// isolated test-only Vite close hook, no DCC execution.
import {invalidFrames,clearInvalidFrames} from './frame-range-ui-fixture.mjs'
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
import {build} from 'vite'
import config from '../vite.config.js'
const root=fileURLToPath(new URL('../../../',import.meta.url)),web=fileURLToPath(new URL('../',import.meta.url)),temp=await mkdtemp(join(tmpdir(),'studio-edge-select-'))
const drafts=join(temp,'drafts'),modules=join(temp,'modules'),dist=join(temp,'test-dist'),audit=join(temp,'writes.log'),marker='__STUDIO_TEST_ONLY_EDGE_CLOSE__'
const testPlugin={name:'edge-close-test-only',enforce:'pre',transform(code,id){if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){const needle='function warnClose(e){';assert(code.includes(needle));return code.replace(needle,'window.'+marker+'=Object.freeze(trustedCloseContext)\n'+needle)}}}
let server,browser,page,requests=[],errors=[],routeActor=null
const f=id=>join(drafts,id,'workspace.json'),bytes=id=>readFile(f(id),'utf8'),disk=async id=>JSON.parse(await bytes(id))
const writes=async()=> (await readFile(audit,'utf8')).trim().split('\n').filter(Boolean)
const mutations=()=>requests.filter(r=>['edit','layout','undo','redo','gesture-commit'].includes(r.action))
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const area=()=>page.locator('.viewport'),node=id=>page.locator('article[data-node-id="'+id+'"]'),header=id=>node(id).locator('.zgy-gnode__header'),picked=()=>page.locator('.zgy-gedge--selected'),footer=()=>page.locator('.canvas-footer')
const tuple=['source','output','target','input'],selector=edge=>tuple.map(k=>'[data-edge-'+k+'="'+edge[k]+'"]').join('')
const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrixReadOnly(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
const selectedNodes=()=>page.locator('article[aria-selected=true]').evaluateAll(es=>es.map(e=>e.dataset.nodeId).sort())
async function expectNodes(ids){await page.waitForFunction(x=>JSON.stringify([...document.querySelectorAll('article[aria-selected=true]')].map(e=>e.dataset.nodeId).sort())===JSON.stringify(x),[...ids].sort());assert.deepEqual(await selectedNodes(),[...ids].sort())}
async function ready(){await expect(page.getByRole('button',{name:'刷新模块库',includeHidden:true})).toBeEnabled();await settle()}
async function open(name){await page.getByRole('button',{name}).click();await expect(page.locator('.templates button.active')).toContainText(name);await ready()}
async function choose(ids){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']});await expectNodes(ids)}
async function edgePoint(edge){return await (await page.waitForFunction(sel=>{const el=document.querySelector(sel+' .zgy-gedge__hit');if(!el)return false;const m=el.getScreenCTM(),len=el.getTotalLength();if(!m||!len)return false;for(let i=20;i<81;i+=3){const p=el.getPointAtLength(len*i/100).matrixTransform(m),x=Math.round(p.x),y=Math.round(p.y);if([[0,0],[-1,0],[1,0],[0,-1],[0,1]].every(([dx,dy])=>document.elementFromPoint(x+dx,y+dy)===el))return {x,y}}return false},selector(edge))).jsonValue()}
async function pick(edge){const p=await edgePoint(edge);await page.mouse.click(p.x,p.y);await expect(page.locator(selector(edge))).toHaveClass(/zgy-gedge--selected/);await expect(picked()).toHaveCount(1);await expectNodes([]);await expect(area()).toBeFocused();await expect(footer()).toContainText('Del 断开');return p}
async function snapshot(id){return {raw:await bytes(id),n:mutations().length,w:(await writes()).length,q:requests.length,camera:await camera()}}
async function unchanged(id,prior,{view=true,reads=false}={}){await settle();assert.equal(await bytes(id),prior.raw);assert.equal(mutations().length,prior.n);assert.equal((await writes()).length,prior.w);if(!reads)assert.equal(requests.length,prior.q);if(view)assert.deepEqual(await camera(),prior.camera)}
async function undo(id,prior){const r=response('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await r).status(),200);await ready();const actual=await disk(id);assert.deepEqual(actual.graph,prior.graph);assert.deepEqual(actual.layout,prior.layout)}
async function seed(id,graph,layout={groups:[],notes:[]}){await mkdir(join(drafts,id),{recursive:true});await writeFile(f(id),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))}
try{
 assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker))
 await build({...config,configFile:false,root:web,plugins:[testPlugin,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
 const example=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const positions={source:[650,20],output:[0,20],frames:[650,300],result:[1300,170]};for(const n of example.nodes)[n.x,n.y]=positions[n.id]
 const layout={groups:[{id:'keep_group',title:'保留成员',nodeIds:['frames','result']}],notes:[{id:'keep_note',text:'独立注释必须保留',x:40,y:490}]}
 await seed('maya-fbx',example,layout)
 const graph={schema:2,name:'百节点连线选择基准',nodes:[],edges:[],composites:[]},counts={source:11,output:29,frames:29,result:31}
 for(const model of example.nodes)for(let i=0;i<counts[model.id];i++){const id=model.id+i,idx=graph.nodes.length,[x,y]=id==='source0'?[0,0]:id==='output0'?[400,0]:[idx%10*350,310+Math.floor(idx/10)*220];graph.nodes.push({...model,id,x,y})}
 const bind=(source,output,target,input)=>graph.edges.push({source,output,target,input})
 for(let i=0;i<29;i++){if(i)bind('source'+i%11,'scene','output'+i,'scene');bind('source'+i%11,'scene','frames'+i,'scene')}
 for(let i=0;i<31;i++){bind('source'+i%11,'scene','result'+i,'scene');bind('output'+i%29,'destination','result'+i,'destination');bind('frames'+i%29,'timeline','result'+i,'timeline')}
 assert.equal(graph.nodes.length,100);assert.equal(graph.edges.length,150);await seed('maya-blank',graph)
 const fixture=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/web_composite_fixture.py',drafts,modules],{cwd:root,encoding:'utf8'});assert.equal(fixture.status,0,fixture.stderr);await writeFile(audit,'')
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
 const url=await new Promise((res,rej)=>{const timer=setTimeout(()=>rej(Error('server timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);res(m[0])}});server.once('exit',rej);server.once('error',rej)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const dpr=Number(process.env.STUDIO_EDGE_DPR||2);assert([1,2].includes(dpr));page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(e.message))
 // One interception route exists before the first navigation. Per-case
 // actors are swapped without racing Edge/Chromium network route setup.
 await page.route('**/api/authoring',route=>{const actor=routeActor;return actor?actor(route):route.continue()})
 await page.goto(url);assert.equal(await page.evaluate(()=>devicePixelRatio),dpr);await ready();await page.waitForSelector('article[data-node-id="source"]');await expect(page.locator('.zgy-gedge')).toHaveCount(5)
 const reversed=example.edges.find(e=>e.source==='source'&&e.target==='output'),forward=example.edges.find(e=>e.source==='output'&&e.target==='result')
 const initial=await snapshot('maya-fbx'),initialDoc=await disk('maya-fbx')
 // Single true SVG hit, not nearest node: prior multiselect clears, exactly
 // one connection is highlighted and no request or disk write occurs.
 await choose(['source','frames']);await pick(reversed);await unchanged('maya-fbx',initial)
 await page.keyboard.press('Escape');await expect(picked()).toHaveCount(0);await expectNodes([]);await unchanged('maya-fbx',initial)
 // Right/double-click still open original insertion; double-click restores
 // the pre-click node selection instead of leaving a selected edge behind.
 await choose(['source','frames']);let p=await edgePoint(reversed),r=response('insert-choices');await page.mouse.dblclick(p.x,p.y);assert.equal((await r).status(),200);await expect(page.locator('[data-insert-picker]')).toBeVisible();await expectNodes(['source','frames']);await expect(picked()).toHaveCount(0);await page.keyboard.press('Escape');await expect(page.locator('[data-insert-picker]')).toBeHidden()
 p=await edgePoint(forward);r=response('insert-choices');await page.mouse.click(p.x,p.y,{button:'right'});assert.equal((await r).status(),200);await expect(page.locator('[data-insert-picker]')).toBeVisible();await expectNodes(['source','frames']);await page.keyboard.press('Escape');await expect(page.locator('[data-insert-picker]')).toBeHidden();await unchanged('maya-fbx',initial,{reads:true})
 // Selecting a different edge replaces only edge selection. A subsequent
 // node pointer press clears selected edge and restores ordinary node UX.
 await pick(reversed);await pick(forward);await header('frames').click();await expect(picked()).toHaveCount(0);await expectNodes(['frames']);await unchanged('maya-fbx',initial,{reads:true})
 // Invalid parameter text remains visible and prevents edge selection.
 const field=await invalidFrames(page);p=await edgePoint(reversed);await page.mouse.click(p.x,p.y);await expect(picked()).toHaveCount(0);await expectNodes(['frames']);await expect(field).toHaveValue('2');await expect(page.getByLabel('结束帧')).toHaveValue('1');await unchanged('maya-fbx',initial,{reads:true});await clearInvalidFrames(field);await page.getByRole('button',{name:'重新读取',exact:true}).click();await ready()
 // Actual pending output port is not mistaken for a line or interrupted by
 // a line click; Escape cancels the original pending wire, without writes.
 const pending=await snapshot('maya-fbx');await node('source').locator('[data-port-direction="output"][data-port-id="scene"] button').click();await expect(footer()).toContainText('点选另一方向');p=await edgePoint(reversed);await page.mouse.click(p.x,p.y);await expect(picked()).toHaveCount(0);await expect(footer()).toContainText('点选另一方向');await page.keyboard.press('Escape');await expect(footer()).not.toContainText('点选另一方向');await unchanged('maya-fbx',pending)
 // Held Space panning and modifier/IME Delete never become a disconnect.
 await pick(reversed);await page.keyboard.down('Space');await expect(area()).toHaveClass(/space-pan-ready/);await page.keyboard.press('Delete');await expect(picked()).toHaveCount(1);await page.keyboard.up('Space');await page.keyboard.press('Control+Delete');await area().evaluate(el=>el.dispatchEvent(new KeyboardEvent('keydown',{key:'Delete',bubbles:true,isComposing:true})));await unchanged('maya-fbx',pending)
 await page.evaluate(k=>window[k].freeze(true),marker);await expect(picked()).toHaveCount(0);const frozenToggle=page.getByTestId('wire-visibility-toggle');await expect(frozenToggle).toBeDisabled();await frozenToggle.focus();await page.keyboard.press('Enter');await expect(frozenToggle).toHaveAttribute('aria-pressed','false');await page.keyboard.press('Delete');await unchanged('maya-fbx',pending);await page.evaluate(k=>window[k].freeze(false),marker)
 // Actual synthetic and native text/IME control shortcuts do not touch graph.
 await pick(reversed);const library=page.getByPlaceholder('搜索节点');await library.fill('abc');await library.focus();await expect(picked()).toHaveCount(0);await library.press('Home');await library.press('Delete');await expect(library).toHaveValue('bc');await library.fill('');await unchanged('maya-fbx',pending)
 // Held Delete and delayed true response: one exact disconnect/CAS/undo,
 // with unrelated nodes/edges/layout intact and unchanged camera.
 await choose(['source','frames']);await pick(reversed);const before=await snapshot('maya-fbx'),beforeDoc=await disk('maya-fbx');let release,seen;const held=new Promise(x=>release=x),arrived=new Promise(x=>seen=x)
 let delayHits=0
 const delay=async route=>{const req=route.request().postDataJSON();if(req?.action==='edit'){
   delayHits++;assert.equal(delayHits,1);assert.equal(req.workspace,'maya-fbx');assert.deepEqual(req.operations,[{kind:'disconnect',...reversed}])
   const real=await route.fetch();assert.equal(real.status(),200);seen();await held;return route.fulfill({response:real})
 }await route.continue()}
 routeActor=delay;r=response('edit');await page.keyboard.down('Delete');await arrived;await page.keyboard.down('Delete');await expect(picked()).toHaveCount(0);await page.keyboard.up('Delete');assert.equal(mutations().length,before.n+1);release();const saved=await r;assert.equal(saved.status(),200);routeActor=null;assert.equal(delayHits,1);await ready();const state=await saved.json(),after=await disk('maya-fbx');assert.deepEqual(saved.request().postDataJSON().operations,[{kind:'disconnect',...reversed}]);assert.deepEqual(after.graph,{...beforeDoc.graph,edges:beforeDoc.graph.edges.filter(e=>!tuple.every(k=>e[k]===reversed[k]))});assert.deepEqual(after.layout,beforeDoc.layout);assert.equal(after.undo.length,beforeDoc.undo.length+1);assert.deepEqual((await writes()).slice(before.w),['maya-fbx']);assert.deepEqual(await camera(),before.camera);assert.deepEqual(state.graph,after.graph);await expectNodes([])
 await undo('maya-fbx',initialDoc);r=response('redo');await page.getByRole('button',{name:'重做',exact:true}).click();assert.equal((await r).status(),200);await ready();assert.deepEqual((await disk('maya-fbx')).graph,after.graph);await undo('maya-fbx',initialDoc)
 // A proxy can conceal an actual atomic commit behind an HTTP 400 or a
 // shape-valid HTTP 200 carrying stale/wrong graph or old revision. None
 // may apply to UI, clear the unknown evidence or replay a disconnect.
 for(const mode of ['false400','old-graph','wrong-graph','old-revision']){
   // Capture an actual successful compatible-choice read before the ambiguous
   // write. Later deliver this genuine old scoped read to the real picker
   // so its confirm actor is exercised despite the live CAS having advanced.
   let pt=await edgePoint(reversed),choicesWait=response('insert-choices');await page.mouse.click(pt.x,pt.y,{button:'right'});const choices=await choicesWait;assert.equal(choices.status(),200);const oldChoices=await choices.json();await expect(page.locator('[data-insert-picker]')).toBeVisible();await page.keyboard.press('Escape');await expect(page.locator('[data-insert-picker]')).toBeHidden()
   const focusView=page.getByTestId('canvas-focus-toggle')
   if(mode==='false400'){await focusView.click();await expect(focusView).toHaveAttribute('aria-pressed','true');await expect(page.locator('.workbench>.inspector')).toBeHidden();await settle()}
   await pick(forward);const faultBefore=await snapshot('maya-fbx'),faultDoc=await disk('maya-fbx')
   const exactBefore=faultDoc.graph.edges
   assert.ok(exactBefore.some(e=>tuple.every(k=>e[k]===forward[k]))&&exactBefore.some(e=>tuple.every(k=>e[k]===reversed[k])),mode+' fixture must contain both wires')
   const expectedGraph={...faultDoc.graph,edges:exactBefore.filter(e=>!tuple.every(k=>e[k]===forward[k]))}
   let badHits=0,intended=null,actualReceipt=null
   const bad=async route=>{const req=route.request().postDataJSON();if(req?.action==='edit'){
     badHits++;assert.equal(badHits,1,mode+' intercepted edit count')
     assert.equal(req.workspace,'maya-fbx');assert.equal(req.revision,oldChoices.revision)
     assert.deepEqual(req.operations,[{kind:'disconnect',...forward}])
     const real=await route.fetch();assert.equal(real.status(),200);const actual=await real.json()
     actualReceipt=actual;assert.notEqual(actual.revision,req.revision);assert.deepEqual(actual.graph,expectedGraph)
     if(mode==='false400')intended={status:400,json:{api:1,message:'fixture false400 after commit'}}
     else{
       const fake=structuredClone(actual)
       if(mode==='old-graph')fake.graph=faultDoc.graph
       else if(mode==='wrong-graph')fake.graph={...faultDoc.graph,edges:faultDoc.graph.edges.filter(e=>!tuple.every(k=>e[k]===reversed[k]))}
       else fake.revision=req.revision
       assert.notDeepEqual(fake,actual,mode+' injection must differ from authoritative commit')
       intended={status:200,json:fake}
     }
     console.log('edge negative receipt route',JSON.stringify({mode,baseRev:req.revision,actualRev:actual.revision,actualStatus:real.status(),fakeRev:intended.json.revision||null,fakeStatus:intended.status}))
     return route.fulfill(intended)
   }await route.continue()}
   console.log('edge negative receipt start',mode)
   routeActor=bad;const observedWait=response('edit');await page.keyboard.press('Delete');const observed=await observedWait
   const observedBody=await observed.json()
   console.log('edge negative receipt observed',JSON.stringify({mode,hits:badHits,actualRev:actualReceipt?.revision||null,fakeRev:intended?.json?.revision||null,observedRev:observedBody.revision||null,observedStatus:observed.status()}))
   assert.equal(badHits,1,mode+' route must intercept exactly once');assert.ok(intended,mode+' route did not prepare injection')
   assert.equal(observed.status(),intended.status,mode+' actual observed HTTP status')
   assert.deepEqual(observedBody,intended.json,mode+' actual observed HTTP body')
   await ready();await expect(footer(),mode+' malformed response must not be adopted').toContainText('断线结果未确认')
   assert.equal((await writes()).length,faultBefore.w+1);const committed=await disk('maya-fbx');assert.deepEqual(committed.graph,expectedGraph);assert.deepEqual(committed.layout,faultDoc.layout);assert.equal(await page.evaluate(k=>window[k].readState().unknown,marker),true)
   routeActor=null;await expect(page.locator(selector(forward))).toHaveCount(1);await expect(page.locator(selector(reversed))).toHaveCount(1);const faultN=mutations().length
   const unknownToggle=page.getByTestId('wire-visibility-toggle');await expect(unknownToggle).toBeDisabled();await unknownToggle.focus();await page.keyboard.press('Enter');await expect(unknownToggle).toHaveAttribute('aria-pressed','false');assert.equal(mutations().length,faultN);assert.equal(await page.evaluate(k=>window[k].readState().unknown,marker),true)
   if(mode==='false400'){
     const recovery=await snapshot('maya-fbx')
     await expect(focusView).toBeEnabled();await focusView.click();await expect(focusView).toHaveAttribute('aria-pressed','false');await expect(page.locator('.workbench>.inspector')).toBeVisible()
     await unchanged('maya-fbx',recovery,{view:false});assert.equal(await page.evaluate(k=>window[k].readState().unknown,marker),true,'visual recovery must not acknowledge unknown')
   }else{await expect(focusView).toBeDisabled()}
   // Direct repeated edge Delete and the inspector path must both be blocked.
   await pick(forward);await page.keyboard.press('Delete');await expect(footer()).toContainText('上次断线结果未确认');assert.equal(mutations().length,faultN)
   await header('result').click();await page.getByRole('button',{name:'断开 destination',exact:true}).click();await expect(footer()).toContainText('上次断线结果未确认');assert.equal(mutations().length,faultN)
   // The actual picker is allowed to display the old read, but selecting a
   // candidate cannot bypass the workspace-wide disconnect operation guard.
   let staleHits=0
   const stale=async route=>{const req=route.request().postDataJSON();if(req?.action!=='insert-choices')return route.continue()
     staleHits++;assert.equal(staleHits,1,mode+' old choices hit');assert.equal(req.workspace,'maya-fbx');assert.equal(req.revision,oldChoices.revision);assert.deepEqual(req.edge,reversed)
     return route.fulfill({status:200,json:oldChoices})
   }
   routeActor=stale;pt=await edgePoint(reversed);const staleWait=response('insert-choices');await page.mouse.click(pt.x,pt.y,{button:'right'});const staleRead=await staleWait
   assert.equal(staleHits,1);assert.equal(staleRead.status(),200);assert.deepEqual(await staleRead.json(),oldChoices)
   const option=page.locator('[data-insert-ref="builtin.maya.scene.reference-swap@1.1.0"][data-insert-input="scene"][data-insert-output="scene"]');await expect(option).toBeVisible();await option.click();await expect(footer()).toContainText('上次断线结果未确认');assert.equal(mutations().length,faultN);assert.equal((await writes()).length,faultBefore.w+1);routeActor=null
   await page.getByRole('button',{name:'重新读取',exact:true}).click();await ready();await expect(page.locator(selector(forward))).toHaveCount(0);await undo('maya-fbx',faultDoc)
   assert.equal(await page.evaluate(k=>window[k].readState().unknown,marker),true,'explicit readback must not erase ordinary close uncertainty')
 }
 // Actual themes + large graph, no per-frame geometry scan. A line-only
 // selection remains precise at fit and focus zoom, then Escape is no-op.
 for(const theme of ['黛青 · 扁平','国风 · 扁平','液态玻璃']){r=response('appearance-set');await page.getByRole('combobox',{name:'界面主题'}).click();await page.getByRole('option',{name:theme,exact:true}).click();assert.equal((await r).status(),200);await expect(page.getByRole('combobox',{name:'界面主题'})).toBeEnabled();await settle();const b=await snapshot('maya-fbx');await pick(reversed);await page.keyboard.press('Escape');await expect(picked()).toHaveCount(0);await unchanged('maya-fbx',b)}
 await open(/空白工作流/);await expect(page.locator('article[data-node-id]')).toHaveCount(100);await expect(page.locator('.zgy-gedge')).toHaveCount(150);const largeBefore=await snapshot('maya-blank')
 // Find an actual unoccluded current physical edge (not an assumed curve).
 const visible=await page.locator('.zgy-gedge').evaluateAll(els=>{for(const g of els){const p=g.querySelector('.zgy-gedge__hit'),m=p?.getScreenCTM(),len=p?.getTotalLength();if(!m||!len)continue;for(let i=20;i<81;i+=3){const q=p.getPointAtLength(len*i/100).matrixTransform(m),x=Math.round(q.x),y=Math.round(q.y);if([[0,0],[-1,0],[1,0],[0,-1],[0,1]].every(([a,b])=>document.elementFromPoint(x+a,y+b)===p))return Object.fromEntries(['source','output','target','input'].map(k=>[k,g.getAttribute('data-edge-'+k)]))}}return null});assert(visible,'no real visible edge in large fixture');await page.evaluate(()=>{const rect=Element.prototype.getBoundingClientRect;let count=0;Element.prototype.getBoundingClientRect=function(...args){if(this.matches?.('article[data-node-id]')||this.closest?.('[data-port-id]'))count++;return rect.apply(this,args)};window.__edgeRectCount=()=>count});await pick(visible);await page.keyboard.press('Escape');await expect(picked()).toHaveCount(0);await unchanged('maya-blank',largeBefore);assert.equal(await page.evaluate(()=>window.__edgeRectCount()),0,'choosing a wire must not remeasure graph nodes/ports')
 const zoomPoint=await edgePoint(visible);await page.mouse.move(zoomPoint.x,zoomPoint.y);await page.mouse.wheel(0,-180);await settle();const zoomBefore=await snapshot('maya-blank');await pick(visible);await page.keyboard.press('Escape');await expect(picked()).toHaveCount(0);await unchanged('maya-blank',zoomBefore)
 // Real readonly composite: visible SVG edge hit + Delete does not write.
 await open(/精确模型导出 ABC/);await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').dblclick();await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible();await settle();await page.locator('article[data-node-id] .zgy-gnode__header').first().dblclick();await expect(page.getByText(/复合节点内部 · 第 2 层 · 只读/)).toBeVisible();await settle();const child=await snapshot('maya-abc');const childEdge=await page.locator('.zgy-gedge').first().evaluate(g=>Object.fromEntries(['source','output','target','input'].map(k=>[k,g.getAttribute('data-edge-'+k)])));p=await edgePoint(childEdge);await page.mouse.click(p.x,p.y);await expect(picked()).toHaveCount(0);await area().focus();await page.keyboard.press('Delete');await unchanged('maya-abc',child)
 assert.deepEqual(errors,[]);console.log('real Kit edge selection, exact Delete/CAS/undo/redo, source bytes, ambiguous four receipts, native guards, three themes/DPR '+dpr+', 100/150, and readonly preserved')
}finally{await browser?.close();for(const child of [server])if(child&&child.exitCode===null&&!child.signalCode){const done=once(child,'exit');child.kill();await done.catch(()=>{})}await rm(temp,{recursive:true,force:true})}
