// Real current-graph find against 100 nodes/150 edges, loopback and disk audit.
// Test-only close hook; no production IPC or DCC execution.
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
const root=fileURLToPath(new URL('../../../',import.meta.url)),web=fileURLToPath(new URL('../',import.meta.url)),temp=await mkdtemp(join(tmpdir(),'studio-find-'))
const drafts=join(temp,'drafts'),modules=join(temp,'modules'),dist=join(temp,'test-dist'),audit=join(temp,'writes.log')
const marker='__STUDIO_TEST_ONLY_FIND_CLOSE__'
const testPlugin={name:'find-close-test-only',enforce:'pre',transform(code,id){if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){const needle='function warnClose(e){';assert(code.includes(needle));return code.replace(needle,'window.'+marker+'=Object.freeze(trustedCloseContext)\n'+needle)}}}
let server,previewServer,browser,page,requests=[],errors=[]
const file=id=>join(drafts,id,'workspace.json'),bytes=id=>readFile(file(id),'utf8'),disk=async id=>JSON.parse(await bytes(id))
const writes=async()=> (await readFile(audit,'utf8')).trim().split('\n').filter(Boolean)
const mutations=()=>requests.filter(r=>['edit','layout','undo','redo','gesture-commit','clipboard-paste'].includes(r.action))
const actionOf=r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action
const response=action=>page.waitForResponse(r=>actionOf(r)===action)
const settled=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const area=()=>page.locator('.viewport'),header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const menu=()=>page.getByRole('menu',{name:'节点操作'}),copyRow=()=>page.getByTestId('node-menu-copy')
const selection=()=>page.locator('article[aria-selected=true]').evaluateAll(es=>es.map(e=>e.dataset.nodeId).sort())
async function selected(ids){await page.waitForFunction(x=>JSON.stringify([...document.querySelectorAll('article[aria-selected=true]')].map(e=>e.dataset.nodeId).sort())===JSON.stringify(x),[...ids].sort());assert.deepEqual(await selection(),[...ids].sort())}
async function ready(){await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled();await settled()}
async function open(name){await page.getByRole('button',{name}).click();await expect(page.locator('.templates button.active')).toContainText(name);await ready()}
async function choose(ids){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']});await selected(ids)}
async function keyboard(key){await area().focus();await page.keyboard.press(key)}
const find=()=>page.getByRole('search',{name:'查找当前画布节点'}),search=()=>page.getByRole('combobox',{name:'查找已有节点'}),result=id=>page.locator('[data-find-node="'+id+'"]')
const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrixReadOnly(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
async function openFind(){await keyboard('Control+f');await expect(find()).toBeVisible();await expect(search()).toBeFocused()}
async function focusResult(id){await selected([id]);await expect(find()).toBeHidden();await expect(area()).toBeFocused();await settled();const r=await page.locator('article[data-node-id="'+id+'"]').boundingBox(),v=await area().boundingBox();assert(Math.abs(r.x+r.width/2-v.x-v.width/2)<1,'node center x');assert(Math.abs(r.y+r.height/2-v.y-v.height/2)<1,'node center y')}
async function checkpoint(id){return {raw:await bytes(id),requestCount:requests.length,writeCount:(await writes()).length,selection:await selection(),camera:await camera()}}
async function unchanged(id,b,{view=true}={}){await settled();assert.equal(await bytes(id),b.raw);assert.equal(requests.length,b.requestCount);assert.equal((await writes()).length,b.writeCount);if(view){assert.deepEqual(await selection(),b.selection);assert.deepEqual(await camera(),b.camera)}}
async function seed(id,graph,layout={groups:[],notes:[]}){await mkdir(join(drafts,id),{recursive:true});await writeFile(file(id),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))}
try{
 assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker))
 await build({...config,configFile:false,root:web,plugins:[testPlugin,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
 const example=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8')),graph={schema:2,name:'百节点查找基准',nodes:[],edges:[],composites:[]},counts={source:11,output:29,frames:29,result:31}
 for(const model of example.nodes)for(let i=0;i<counts[model.id];i++){const id=model.id+i,idx=graph.nodes.length,[x,y]=id==='source0'?[0,0]:id==='output0'?[400,0]:[idx%10*350,310+Math.floor(idx/10)*220];graph.nodes.push({...model,id,x,y})}
 const bind=(source,output,target,input)=>graph.edges.push({source,output,target,input})
 for(let i=0;i<29;i++){if(i)bind('source'+i%11,'scene','output'+i,'scene');bind('source'+i%11,'scene','frames'+i,'scene')}
 for(let i=0;i<31;i++){bind('source'+i%11,'scene','result'+i,'scene');bind('output'+i%29,'destination','result'+i,'destination');bind('frames'+i%29,'timeline','result'+i,'timeline')}
 assert.equal(graph.nodes.length,100);assert.equal(graph.edges.length,150)
 await seed('maya-fbx',graph,{groups:[{id:'delivery',title:'动画交付',nodeIds:['frames28','result30']}],notes:[]});await seed('maya-blank',{schema:2,name:'空白工作流',nodes:[],edges:[],composites:[]});const fixture=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/web_composite_fixture.py',drafts,modules],{cwd:root,encoding:'utf8'});assert.equal(fixture.status,0,fixture.stderr);await writeFile(audit,'')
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
 page=await browser.newPage({viewport:{width:1680,height:980}});page.setDefaultTimeout(20000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(e.message))
 await page.addInitScript(()=>{
   const rect=Element.prototype.getBoundingClientRect;let count=0,enabled=false
   Element.prototype.getBoundingClientRect=function(...args){if(enabled&&this.closest?.('.workspace')&&(this.matches?.('article[data-node-id]')||this.closest?.('[data-port-id]')))count++;return rect.apply(this,args)}
   window.__findMeasure={start(){count=0;enabled=true},stop(){enabled=false;return count}}
 })
 await page.goto(url);await ready();await page.waitForSelector('article[data-node-id="source0"]');assert.equal(await page.locator('article[data-node-id]').count(),100);await expect(page.locator('.zgy-gedge')).toHaveCount(150)
 // Give the live workspace real durable history, then inspect exact bytes.
 await choose(['source0']);const commit=response('gesture-commit'),loaded=response('load');await keyboard('ArrowRight');assert.equal((await commit).status(),200);assert.equal((await loaded).status(),200);await ready()
 const undo=response('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await undo).status(),200);await ready();assert((await disk('maya-fbx')).redo.length>0)
 const before=await checkpoint('maya-fbx');await openFind();await expect(find().getByRole('option')).toHaveCount(100)
 await page.evaluate(()=>window.__findMeasure.start())
 await search().fill('打开源场景');await expect(find().getByRole('option')).toHaveCount(11)
 await search().fill('ＳＯＵＲＣＥ１');await expect(find().getByRole('option')).toHaveCount(2);await expect(result('source1')).toHaveAttribute('aria-selected','true')
 const queryValue=await search().inputValue();await search().press('End');await page.keyboard.press('Control+f');assert.deepEqual(await search().evaluate(e=>[e.selectionStart,e.selectionEnd]),[0,queryValue.length]);await expect(search()).toHaveValue(queryValue);await expect(find()).toBeVisible();await page.keyboard.press('Meta+f');assert.deepEqual(await search().evaluate(e=>[e.selectionStart,e.selectionEnd]),[0,queryValue.length])
 await page.keyboard.press('ArrowDown');await expect(result('source10')).toHaveAttribute('aria-selected','true');await page.keyboard.press('ArrowUp');await expect(result('source1')).toHaveAttribute('aria-selected','true')
 await search().fill('时间 动画交付');await expect(find().getByRole('option')).toHaveCount(1);await expect(result('frames28')).toBeVisible()
 await search().fill('no_match');await expect(page.getByText('没有匹配的节点')).toBeVisible();await page.keyboard.press('Enter');await expect(find()).toBeVisible()
 await search().fill('场景 FBX 导出');await expect(find().getByRole('option')).toHaveCount(31)
 await search().fill('result30');await expect(result('result30')).toBeVisible();await page.keyboard.press('Escape');await expect(find()).toBeHidden();await expect(area()).toBeFocused();assert.equal(await page.evaluate(()=>window.__findMeasure.stop()),0,'query must not read every graph rectangle');await unchanged('maya-fbx',before)
 // Keyboard focus uses the exact real off-screen node geometry, no authoring.
 await openFind();await search().fill('result30');await page.keyboard.press('Enter');await focusResult('result30');await unchanged('maya-fbx',before,{view:false})
 const priorCamera=await camera();await openFind();await search().fill('source10');await result('source10').click();await focusResult('source10');assert.notDeepEqual(await camera(),priorCamera);await unchanged('maya-fbx',before,{view:false})
 // The real article is a valid Ctrl/Meta+F origin. Escape restores precisely
 // that article, not a generic viewport; selection and camera remain intact.
 const article=page.locator('article[data-node-id="source10"]'),articleBefore=await checkpoint('maya-fbx');await article.focus();await expect(article).toBeFocused();await page.keyboard.press('Meta+f');await expect(search()).toBeFocused();await search().fill('result1');await page.keyboard.press('Escape');await expect(find()).toBeHidden();await expect(article).toBeFocused();await unchanged('maya-fbx',articleBefore)
 // Resize closes the previous view; a fresh find can reopen, with no hidden
 // stale selection and no writes.
 await openFind();await search().fill('result30');await page.setViewportSize({width:1520,height:920});await expect(find()).toBeHidden();await page.setViewportSize({width:1680,height:980});await settled();await unchanged('maya-fbx',articleBefore,{view:false})
 // Native input / IME retain ordinary focus and cannot activate the find.
 const library=page.getByPlaceholder('搜索节点');await library.fill('native');await library.focus();await library.press('Control+f');await expect(find()).toBeHidden();await expect(library).toBeFocused();await library.fill('')
 await area().focus();await area().evaluate(e=>e.dispatchEvent(new KeyboardEvent('keydown',{key:'f',ctrlKey:true,isComposing:true,bubbles:true})));await expect(find()).toBeHidden()
 await openFind();await search().fill('source0');await search().evaluate(e=>e.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true})));await page.keyboard.press('Enter');await expect(find()).toBeVisible();await search().evaluate(e=>e.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true})));await page.keyboard.press('Escape');await expect(find()).toBeHidden()
 // Held Space remains armed, find never cancels it. Held nudge preview is
 // not committed/cancelled by Ctrl+F; release ArrowRight commits exactly once.
 await area().focus();await page.keyboard.down('Space');await expect(area()).toHaveClass(/space-pan-ready/);await page.keyboard.press('Control+f');await expect(find()).toBeHidden();await expect(area()).toHaveClass(/space-pan-ready/);await page.keyboard.up('Space')
 // A real captured middle-button pan cannot open find or be cancelled by
 // it; the camera continues through the full mouse offset.
 const panBefore=await checkpoint('maya-fbx'),v=await area().boundingBox(),point={x:v.x+v.width/2,y:v.y+v.height/2};await page.mouse.move(point.x,point.y);await page.mouse.down({button:'middle'});await page.keyboard.press('Control+f');await expect(find()).toBeHidden();await page.mouse.move(point.x+43,point.y+19);await page.mouse.up({button:'middle'});await settled();const panAfter=await camera();assert(Math.abs(panAfter.x-panBefore.camera.x-43)<1);assert(Math.abs(panAfter.y-panBefore.camera.y-19)<1);await unchanged('maya-fbx',panBefore,{view:false});assert.deepEqual(await selection(),panBefore.selection)
 // A real output click begins a pending connection. Canvas-focused Ctrl+F
 // must not open search or clear that pending connection; Esc cancels only it.
 await openFind();await search().fill('source10');await page.keyboard.press('Enter');await focusResult('source10');const pendingBefore=await checkpoint('maya-fbx');await page.locator('article[data-node-id="source10"] [data-port-direction="output"][data-port-id="scene"] button').click();await expect(page.locator('.canvas-footer')).toContainText('点选另一方向');await area().focus();await page.keyboard.press('Control+f');await expect(find()).toBeHidden();await expect(page.locator('.canvas-footer')).toContainText('点选另一方向');await page.keyboard.press('Escape');await expect(page.locator('.canvas-footer')).not.toContainText('点选另一方向');await unchanged('maya-fbx',pendingBefore)
 await area().focus()
 const nudgeCount=mutations().length,dx0=(await disk('maya-fbx')).graph.nodes.find(n=>n.id==='source10').x
 await page.keyboard.down('ArrowRight');await expect(page.locator('.canvas-footer')).toContainText('微移');await page.keyboard.press('Control+f');await expect(find()).toBeHidden();await expect(page.locator('.canvas-footer')).toContainText('微移')
 const nudge=response('gesture-commit'),nudgeLoad=response('load');await page.keyboard.up('ArrowRight');assert.equal((await nudge).status(),200);assert.equal((await nudgeLoad).status(),200);await ready();assert.equal(mutations().length,nudgeCount+1);assert.equal((await disk('maya-fbx')).graph.nodes.find(n=>n.id==='source10').x,dx0+1)
 // Invalid draft must not be hidden/discarded by selecting another node.
 await openFind();await search().fill('frames28');await page.keyboard.press('Enter');await focusResult('frames28');const invalid=await invalidFrames(page);const dirty=await checkpoint('maya-fbx');await keyboard('Control+f');await expect(find()).toBeHidden();await expect(page.locator('.canvas-footer')).toContainText('先处理未应用参数');await invalid.focus();await expect(invalid).toHaveValue('2');await expect(page.getByLabel('结束帧')).toHaveValue('1');await unchanged('maya-fbx',dirty);await clearInvalidFrames(invalid)
 await page.getByRole('button',{name:'重新读取',exact:true}).click();await ready()
 // Close/freeze invalidates the actual overlay; ordinary page reads are not
 // triggered by search and a held modifier cannot reopen a frozen overlay.
 await openFind();await page.evaluate(k=>window[k].freeze(true),marker);await expect(find()).toBeHidden();await keyboard('Control+f');await expect(find()).toBeHidden();await page.evaluate(k=>window[k].freeze(false),marker)
 await openFind();await library.click();await expect(find()).toBeHidden();await expect(library).toBeFocused()
 // Narrow window and all three actual Kit themes. Scrolling search results
 // cannot zoom the canvas; native Esc closes with no graph/history write.
 await page.setViewportSize({width:640,height:820})
 for(const theme of ['黛青 · 扁平','国风 · 扁平','液态玻璃']){
   const t=response('appearance-set');await page.getByRole('combobox',{name:'界面主题'}).click();await page.getByRole('option',{name:theme,exact:true}).click();assert.equal((await t).status(),200);await expect(page.getByRole('combobox',{name:'界面主题'})).toBeEnabled();await settled();const state=await checkpoint('maya-fbx');await openFind();const panel=await find().boundingBox(),v=await area().boundingBox();assert(panel.x>=v.x&&panel.x+panel.width<=v.x+v.width+1&&panel.y>=v.y&&panel.y+panel.height<=v.y+v.height+1);await page.locator('.find-results').hover();await page.mouse.wheel(0,500);await settled();assert.deepEqual(await camera(),state.camera);await page.keyboard.press('Escape');await expect(find()).toBeHidden();await unchanged('maya-fbx',state)
 }
 await page.setViewportSize({width:1680,height:980});await ready()
 // Switching templates with a live query must close it; the only network
 // requests are the explicit workspace/catalog reads of that switch.
 const switched=await checkpoint('maya-fbx');await openFind();await search().fill('source10');await open(/精确模型导出 ABC/);await expect(find()).toBeHidden();assert.equal(await bytes('maya-fbx'),switched.raw);assert.equal((await writes()).length,switched.writeCount);assert(requests.slice(switched.requestCount).every(r=>['load','catalog'].includes(r.action)))
 // Actual nested composite layer find, then return to exact parent view.
await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').click();const parent=await checkpoint('maya-abc');await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').dblclick();await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible();await settled();const child=await checkpoint('maya-abc');const childIds=await page.locator('article[data-node-id]').evaluateAll(es=>es.map(e=>e.dataset.nodeId));await openFind();await expect(find().getByRole('option')).toHaveCount(childIds.length);await search().fill(childIds.at(-1));await result(childIds.at(-1)).click();await focusResult(childIds.at(-1));await unchanged('maya-abc',child,{view:false});await page.getByRole('button',{name:'返回上一级'}).click();await settled();assert.deepEqual(await camera(),parent.camera);assert.deepEqual(await selection(),parent.selection);assert.equal(await bytes('maya-abc'),parent.raw)
 // Independent preview server uses the same actual Web dist without any
 // authoring directory. Find and local camera/selection work there too.
 previewServer=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import sys
from launch_web_studio import server_for
s=server_for(sys.argv[1],None)
print("http://127.0.0.1:%d/"%s.server_port,flush=True);s.serve_forever()`,dist],{cwd:root,stdio:['ignore','pipe','inherit']})
 const previewUrl=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('preview startup timeout')),20000);previewServer.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});previewServer.once('exit',no);previewServer.once('error',no)})
 page=await browser.newPage({viewport:{width:1680,height:980}});page.on('pageerror',e=>errors.push(e.message));let previewRequests=0;page.on('request',r=>{if(r.url().endsWith('/api/authoring'))previewRequests++})
 await page.goto(previewUrl);await page.waitForSelector('article[data-node-id="source"]');await settled();await openFind();await search().fill('output');await result('output').click();await focusResult('output');assert.equal(previewRequests,0)
 assert.deepEqual(errors,[]);console.log('current-layer find: 100 nodes/150 edges, actual geometry, no requests/writes, history, input/IME, Space/nudge, freeze, themes and composite return passed')
}finally{await browser?.close();for(const child of [server,previewServer])if(child&&child.exitCode===null&&!child.signalCode){const done=once(child,'exit');child.kill();await done.catch(()=>{})}await rm(temp,{recursive:true,force:true})}
