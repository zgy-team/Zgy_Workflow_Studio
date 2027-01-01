// Real browser/loopback authority, disk-write audit. Test-only Vite close hook;
// never system clipboard, never production IPC, never DCC execution.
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
const root=fileURLToPath(new URL('../../../',import.meta.url)),web=fileURLToPath(new URL('../',import.meta.url)),temp=await mkdtemp(join(tmpdir(),'studio-clipboard-'))
const drafts=join(temp,'drafts'),modules=join(temp,'modules'),dist=join(temp,'test-dist'),audit=join(temp,'writes.log')
const marker='__STUDIO_TEST_ONLY_CLIPBOARD_CLOSE__'
const testPlugin={name:'clipboard-close-test-only',enforce:'pre',transform(code,id){if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){const needle='function warnClose(e){';assert(code.includes(needle));return code.replace(needle,'window.'+marker+'=Object.freeze(trustedCloseContext)\n'+needle)}}}
let server,browser,page,requests=[],errors=[]
const file=id=>join(drafts,id,'workspace.json'),bytes=id=>readFile(file(id),'utf8'),disk=async id=>JSON.parse(await bytes(id))
const writes=async()=> (await readFile(audit,'utf8')).trim().split('\n').filter(Boolean)
const mutations=()=>requests.filter(r=>['edit','layout','undo','redo','gesture-commit','clipboard-paste'].includes(r.action))
const copies=()=>requests.filter(r=>r.action==='clipboard-copy'),pastes=()=>requests.filter(r=>r.action==='clipboard-paste')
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
async function copied({repeatHeld=false}={}){const r=response('clipboard-copy');if(repeatHeld){await area().focus();await page.keyboard.down('Control');await page.keyboard.down('c');await page.keyboard.down('c');await page.keyboard.up('c');await page.keyboard.up('Control')}else await keyboard('Control+c');const x=await r;assert.equal(x.status(),200);const value=await x.json();await expect(page.locator('.canvas-footer')).toContainText('已复制 '+value.count);return value}
async function copyWithMenu(id,{keyboardKey=null}={}){
 if(keyboardKey){await area().focus();await page.keyboard.press('Shift+F10');await expect(menu()).toBeVisible();await page.keyboard.press('Home');await page.keyboard.press('ArrowDown');assert.equal(await copyRow().evaluate(el=>el===document.activeElement),true)}
 else {await header(id).click({button:'right'});await expect(menu()).toBeVisible()}
 await expect(copyRow()).toBeEnabled();await expect(copyRow()).toHaveAttribute('aria-keyshortcuts','Control+C');await expect(page.getByTestId('node-menu-duplicate')).toHaveAttribute('aria-keyshortcuts','Control+D');await expect(page.getByTestId('node-menu-duplicate')).toContainText('克隆选区')
 const n=copies().length,m=mutations().length,w=(await writes()).length,wait=response('clipboard-copy')
 if(keyboardKey==='Control+c-held'){await page.keyboard.down('Control');await page.keyboard.down('c');await page.keyboard.down('c');await page.keyboard.up('c');await page.keyboard.up('Control')}
 else if(keyboardKey)await page.keyboard.press(keyboardKey);else await copyRow().click()
 const r=await wait;assert.equal(r.status(),200,await r.text());const receipt=await r.json();await expect(page.locator('.canvas-footer')).toContainText('已复制 '+receipt.count);await expect(menu()).toBeHidden();assert.equal(await area().evaluate(el=>el===document.activeElement),true)
 assert.equal(copies().length,n+1);assert.equal(mutations().length,m);assert.equal((await writes()).length,w)
 return {receipt,request:r.request().postDataJSON()}
}
const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrixReadOnly(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
function world(v,m,p){return {x:Math.round((p.x-v.x-m.x)/m.z),y:Math.round((p.y-v.y-m.y)/m.z)}}
async function pasteAt(id,point,{fallback=false,repeatHeld=false}={}){
 const prior=await disk(id),n=mutations().length,at=(await writes()).length,m=await camera(),v=await area().boundingBox()
 if(fallback)await page.mouse.move(1,1);else await page.mouse.move(point.x,point.y)
 const expected=world(v,m,fallback?{x:v.x+v.width/2,y:v.y+v.height/2}:point)
 const wait=response('clipboard-paste');if(repeatHeld){await area().focus();await page.keyboard.down('Control');await page.keyboard.down('v');await page.keyboard.down('v');await page.keyboard.up('v');await page.keyboard.up('Control')}else await keyboard('Control+v');const r=await wait;assert.equal(r.status(),200,await r.text())
 const req=r.request().postDataJSON(),state=await r.json();await ready();await selected(req.newIds)
 assert.deepEqual({x:req.x,y:req.y},expected);assert.deepEqual(state.pastedIds,req.newIds);assert.equal(state.workspace,id);assert.equal(state.clipboardToken,req.clipboardToken);assert.equal(new Set(req.newIds).size,req.newIds.length)
 assert.equal(mutations().length,n+1);assert.deepEqual((await writes()).slice(at),[id]);assert.deepEqual(await camera(),m)
 const after=await disk(id);assert.equal(after.undo.length,prior.undo.length+1);assert.equal(after.redo.length,0);assert.deepEqual(after.graph,state.graph)
 return {req,state,after,prior}
}
async function seed(id,graph){await mkdir(join(drafts,id),{recursive:true});await writeFile(file(id),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))}
try{
 assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker))
 await build({...config,configFile:false,root:web,plugins:[testPlugin,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 await seed('maya-fbx',graph);await seed('maya-blank',{schema:2,name:'空白工作流',nodes:[],edges:[],composites:[]});const fixture=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/web_composite_fixture.py',drafts,modules],{cwd:root,encoding:'utf8'});assert.equal(fixture.status,0,fixture.stderr);await writeFile(audit,'')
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
 await page.goto(url);await ready();await page.waitForSelector('article[data-node-id="source"]')
 const initial=await bytes('maya-fbx');await choose(['source','output']);const heldCopy=await copied({repeatHeld:true});assert.equal(heldCopy.count,2)
 // Actual right-click on an unselected node changes selection only, then
 // keyboard menu activation copies that single node without touching disk.
 await header('frames').click({button:'right'});await expect(menu()).toBeVisible();await selected(['frames']);await page.keyboard.press('Escape')
 const single=await copyWithMenu(null,{keyboardKey:'Space'});assert.equal(single.receipt.count,1);assert.deepEqual(single.request.ids,['frames']);await selected(['frames'])
 const keyboardEnter=await copyWithMenu(null,{keyboardKey:'Enter'});assert.equal(keyboardEnter.receipt.count,1);assert.deepEqual(keyboardEnter.request.ids,['frames'])
 const keyboardShortcut=await copyWithMenu(null,{keyboardKey:'Control+c-held'});assert.equal(keyboardShortcut.receipt.count,1);assert.deepEqual(keyboardShortcut.request.ids,['frames'])
 // Real right-click on an already selected node preserves the entire set.
 await choose(['source','output']);const {receipt:first,request:firstRequest}=await copyWithMenu('source');assert.deepEqual(firstRequest.ids,['source','output']);await selected(['source','output'])
 assert.equal(first.count,2);assert.match(first.clipboardToken,/^[a-f0-9]{64}$/);assert.equal(await bytes('maya-fbx'),initial);assert.deepEqual(await writes(),[])
 // Ctrl+D stays independent: new selection doesn't replace copied snapshot.
 const dup=response('edit');await keyboard('Control+d');assert.equal((await dup).status(),200);await ready()
 assert.equal(copies().length,5);assert.equal((await disk('maya-fbx')).graph.nodes.length,6)
 const originalSource=graph.nodes.find(n=>n.id==='source'),originalOutput=graph.nodes.find(n=>n.id==='output')
 // Move original source after snapshot; actual undo stack should change but
 // the clipboard retains copy-time relative positions and params.
 await choose(['source']);const gc=response('gesture-commit'),gl=response('load');await keyboard('ArrowRight');assert.equal((await gc).status(),200);assert.equal((await gl).status(),200);await ready()
 const afterCopySource=await bytes('maya-fbx')
 // Invalid typed frame range survives both canvas shortcuts, with no requests
 // or writes, even while an older valid clipboard token exists.
 await choose(['frames']);const field=await invalidFrames(page)
 await expect(field).toBeVisible()
 const fieldCopies=copies().length,fieldPastes=pastes().length,fieldWrites=(await writes()).length
 await keyboard('Control+c');await expect(page.locator('.canvas-footer')).toContainText('未应用的节点参数')
 await keyboard('Control+v');await expect(page.locator('.canvas-footer')).toContainText('未应用的节点参数')
 assert.equal(copies().length,fieldCopies);assert.equal(pastes().length,fieldPastes);assert.equal((await writes()).length,fieldWrites);assert.equal(await bytes('maya-fbx'),afterCopySource)
 await header('frames').click({button:'right'});await expect(menu()).toBeVisible();await expect(copyRow()).toBeDisabled();const disabled=await copyRow().boundingBox();await page.mouse.click(disabled.x+disabled.width/2,disabled.y+disabled.height/2);assert.equal(copies().length,fieldCopies);assert.equal((await writes()).length,fieldWrites);if(!await menu().isVisible())await header('frames').click({button:'right'});await expect(copyRow()).toBeDisabled();await page.getByTestId('node-menu-focus').focus();await page.keyboard.press('Control+c');await settled();assert.equal(copies().length,fieldCopies);assert.equal((await writes()).length,fieldWrites);await page.keyboard.press('Escape');await expect(menu()).toBeHidden()
 await field.focus();await expect(field).toHaveValue('2');await expect(page.getByLabel('结束帧')).toHaveValue('1');await clearInvalidFrames(field)
 await page.getByRole('button',{name:'重新读取',exact:true}).click();await ready()
 // Delayed copy from a different node must not overwrite old token when user
 // changes workspaces before its late real response.
 await choose(['frames']);let release,seen;const held=new Promise(r=>release=r),arrived=new Promise(r=>seen=r)
 const delay=async route=>{if(route.request().postDataJSON()?.action==='clipboard-copy'){const real=await route.fetch();assert.equal(real.status(),200);seen();await held;return route.fulfill({response:real})}await route.continue()}
 await page.route('**/api/authoring',delay);const late=response('clipboard-copy');await header('frames').click({button:'right'});await expect(copyRow()).toBeEnabled();await copyRow().click();await expect(menu()).toBeHidden();await arrived;await open(/空白工作流/);release();const lateResponse=await late;assert.equal(lateResponse.status(),200);assert.notEqual((await lateResponse.json()).clipboardToken,first.clipboardToken);await page.unroute('**/api/authoring',delay);await settled()
 assert.equal(await bytes('maya-fbx'),afterCopySource)
 const vp=await area().boundingBox(),point={x:vp.x+vp.width*.43,y:vp.y+vp.height*.35}
 const pasted=await pasteAt('maya-blank',point);assert.equal(pasted.req.clipboardToken,first.clipboardToken);assert.equal(pasted.after.graph.nodes.length,2);assert.equal(pasted.after.graph.edges.length,1)
 const [a,b]=pasted.req.newIds.map(id=>pasted.after.graph.nodes.find(n=>n.id===id))
 assert.equal(b.x-a.x,originalOutput.x-originalSource.x);assert.equal(b.y-a.y,originalOutput.y-originalSource.y)
 assert.deepEqual(a.params,originalSource.params);assert.deepEqual(b.params,originalOutput.params)
 assert.equal(Math.min(a.x,b.x),pasted.req.x);assert.equal(Math.min(a.y,b.y),pasted.req.y)
 const second=await pasteAt('maya-blank',null,{fallback:true,repeatHeld:true});assert.equal(second.req.clipboardToken,first.clipboardToken)
 assert(second.req.newIds.every(id=>!pasted.req.newIds.includes(id)));assert.equal(second.after.graph.edges.length,2)
 let r=response('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await r).status(),200);await ready();assert.deepEqual((await disk('maya-blank')).graph,pasted.after.graph)
 r=response('redo');await page.getByRole('button',{name:'重做',exact:true}).click();assert.equal((await r).status(),200);await ready();assert.deepEqual((await disk('maya-blank')).graph,second.after.graph)
 const beforeOther=pastes().length;await page.getByRole('combobox',{name:'制作软件'}).click();await page.getByRole('option',{name:'Blender',exact:true}).click();await ready();await keyboard('Control+v');await expect(page.locator('.canvas-footer')).toContainText('同一 DCC');assert.equal(pastes().length,beforeOther)
 await page.getByRole('combobox',{name:'制作软件'}).click();await page.getByRole('option',{name:'Maya',exact:true}).click();await ready();await open(/空白工作流/)
 // Native text Ctrl+C/V and IME/Space don't invoke workflow clipboard.
 const search=page.getByPlaceholder('搜索节点');await search.fill('native');await search.focus();await search.press('Control+a');let cc=copies().length,pc=pastes().length
 await search.evaluate(el=>{el.dataset.copyEvents='0';el.dataset.pasteEvents='0';el.addEventListener('copy',()=>el.dataset.copyEvents=String(+el.dataset.copyEvents+1));el.addEventListener('paste',()=>el.dataset.pasteEvents=String(+el.dataset.pasteEvents+1))});await search.press('Control+c');await search.press('Control+v');assert.equal(await search.evaluate(el=>el.dataset.copyEvents),'1');assert.equal(await search.evaluate(el=>el.dataset.pasteEvents),'1');assert.equal(copies().length,cc);assert.equal(pastes().length,pc);assert.equal(await search.evaluate(e=>e===document.activeElement),true);await search.fill('')
 await area().focus();await area().evaluate(e=>e.dispatchEvent(new KeyboardEvent('keydown',{key:'v',ctrlKey:true,isComposing:true,bubbles:true})));assert.equal(pastes().length,pc)
 await page.keyboard.down('Space');await page.keyboard.press('Control+v');await page.keyboard.up('Space');assert.equal(pastes().length,pc)
 await area().focus();await page.keyboard.press('Shift+F10');await expect(menu()).toBeVisible();await page.evaluate(k=>window[k].freeze(true),marker);await expect(menu()).toBeHidden();await keyboard('Control+v');await page.keyboard.press('Shift+F10');await expect(menu()).toBeHidden();assert.equal(pastes().length,pc);assert.equal(copies().length,cc);await page.evaluate(k=>window[k].freeze(false),marker)
 // A proxy 400 after actual atomic write is still uncertain, never replayed.
 const targetBefore=await disk('maya-blank'),beforeFail=(await writes()).length,priorSelection=await selection()
 let sent
 const bad=async route=>{if(route.request().postDataJSON()?.action==='clipboard-paste'){sent=route.request().postDataJSON();const real=await route.fetch();assert.equal(real.status(),200);await real.json();return route.fulfill({status:400,json:{api:1,message:'fixture false 400 after actual commit'}})}await route.continue()}
 await page.route('**/api/authoring',bad);await keyboard('Control+v');await expect(page.locator('.canvas-footer')).toContainText('粘贴结果未确认');await selected(priorSelection)
 assert.equal((await writes()).length,beforeFail+1);assert.equal((await disk('maya-blank')).graph.nodes.length,targetBefore.graph.nodes.length+2)
 await page.unroute('**/api/authoring',bad);pc=pastes().length;await keyboard('Control+v');await expect(page.locator('.canvas-footer')).toContainText('上次粘贴结果未确认');assert.equal(pastes().length,pc)
 // Unknown clipboard admission must block actual direct-node navigation.
 await page.getByRole('button',{name:'适应画布',exact:true}).click();await settled();const linked=await page.locator('.zgy-gedge').first().getAttribute('data-edge-source');assert(linked);await header(linked).click();await selected([linked]);const toggle=page.getByTestId('connection-overview-toggle');if(await toggle.getAttribute('aria-expanded')==='false')await toggle.click();const nav=page.getByTestId('connection-overview').getByTestId('connection-locate').first();await expect(nav).toBeDisabled();const navCamera=await area().locator('.workspace').evaluate(el=>el.style.transform),navCount=requests.length,navWrites=(await writes()).length
 await nav.scrollIntoViewIfNeeded();const navBox=await nav.boundingBox();await page.mouse.click(navBox.x+navBox.width/2,navBox.y+navBox.height/2);await settled();await selected([linked]);assert.equal(requests.length,navCount);assert.equal((await writes()).length,navWrites);assert.equal(await area().locator('.workspace').evaluate(el=>el.style.transform),navCamera)

 await page.getByRole('button',{name:'重新读取',exact:true}).click();await ready();await page.waitForFunction(ids=>ids.every(id=>document.querySelector('article[data-node-id="'+id+'"]')),sent.newIds)
 assert.equal(await page.evaluate(k=>window[k].readState().unknown,marker),true)
 // Real read-only composite keeps keyboard clipboard shortcuts inert.
 await open(/精确模型导出 ABC/);const abcBefore=await bytes('maya-abc'),abcWrites=(await writes()).length;cc=copies().length;pc=pastes().length
 await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').dblclick()
 await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible()
 await page.locator('article .zgy-gnode__header').first().click({button:'right'});await expect(menu()).toBeHidden();await area().focus();await page.keyboard.press('Shift+F10');await expect(menu()).toBeHidden();await keyboard('Control+c');await keyboard('Control+v');assert.equal(copies().length,cc);assert.equal(pastes().length,pc);assert.equal((await writes()).length,abcWrites);assert.equal(await bytes('maya-abc'),abcBefore)
 assert.deepEqual(errors,[]);console.log('clipboard copy-time token, stale copy, cross workflow/DCC, mouse/center anchor, redo/undo, native controls/freeze and uncertain write recovery pass')
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done.catch(()=>{})}await rm(temp,{recursive:true,force:true})}
