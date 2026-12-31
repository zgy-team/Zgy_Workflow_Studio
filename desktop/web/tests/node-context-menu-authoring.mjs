// Real context-menu interactions against loopback CAS and persistent history.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'studio-node-context-menu-')),drafts=join(tmp,'drafts'),modules=join(tmp,'modules')
const py=process.env.STUDIO_PYTHON||'python',audit=join(tmp,'replacements.log')
let server,browser,page
const requests=[],errors=[]
const mutations=()=>requests.filter(r=>['edit','layout','undo','redo','gesture-commit','journal-commit'].includes(r.action))
const file=id=>join(drafts,id,'workspace.json')
const bytes=id=>readFile(file(id),'utf8')
const disk=async id=>JSON.parse(await bytes(id))
const snapshot=doc=>({graph:doc.graph,layout:doc.layout||{groups:[],notes:[]}})
const writes=async()=> (await readFile(audit,'utf8')).trim().split('\n').filter(Boolean)
const redraw=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
const area=()=>page.locator('.viewport')
const header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const selection=()=>page.locator('article.zgy-gnode[aria-selected="true"]').evaluateAll(els=>els.map(el=>el.dataset.nodeId).sort())
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const expectSelected=async ids=>{await page.waitForFunction(expected=>JSON.stringify([...document.querySelectorAll('article.zgy-gnode[aria-selected="true"]')].map(n=>n.dataset.nodeId).sort())===JSON.stringify(expected),[...ids].sort());assert.deepEqual(await selection(),[...ids].sort())}
const beforeState=async id=>({text:await bytes(id),mutations:mutations().length,writes:(await writes()).length})
async function untouched(id,before){
 await redraw();await page.waitForTimeout(100)
 assert.equal(await bytes(id),before.text,'no-op replaced persisted workspace')
 assert.equal(mutations().length,before.mutations,'no-op sent mutation')
 assert.equal((await writes()).length,before.writes,'no-op atomic replacement')
}
async function seed(id,graph,layout){
 await mkdir(join(drafts,id),{recursive:true})
 await writeFile(file(id),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))
}
function expectedDelete(before,ids){
 const chosen=new Set(ids)
 return {
   graph:{...before.graph,nodes:before.graph.nodes.filter(n=>!chosen.has(n.id)),edges:before.graph.edges.filter(e=>!chosen.has(e.source)&&!chosen.has(e.target))},
   layout:{groups:before.layout.groups.map(g=>({...g,nodeIds:g.nodeIds.filter(n=>!chosen.has(n))})).filter(g=>g.nodeIds.length),notes:before.layout.notes}
 }
}
const actionOf=r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action
async function receipt(action,id,fn){
 const n=mutations().length,at=(await writes()).length,prior=await disk(id)
 const waiting=page.waitForResponse(r=>actionOf(r)===action)
 await fn()
 const response=await waiting
 assert.equal(response.status(),200,await response.text())
 const state=await response.json()
 await ready();await redraw()
 const after=await disk(id)
 assert.equal(mutations().length,n+1,'expected exactly one request')
 assert.deepEqual((await writes()).slice(at),[id],'expected exactly one real atomic workspace replacement')
 assert.notEqual(after.generation,prior.generation)
 assert.deepEqual(snapshot(after),snapshot(state))
 return {request:response.request().postDataJSON(),state,after}
}
async function clickSelect(ids){
 await header(ids[0]).click()
 for(const id of ids.slice(1))await header(id).click({modifiers:['Control']})
 await expectSelected(ids)
 assert.equal(await area().evaluate(el=>el===document.activeElement),true,'node selection should focus actual canvas')
}
async function history(id,action,expected){
 const result=await receipt(action,id,()=>page.getByRole('button',{name:action==='undo'?'撤销':'重做',exact:true}).click())
 assert.deepEqual(snapshot(result.after),snapshot(expected))
 return result.after
}
async function open(name){
 await page.getByRole('button',{name}).click()
 await expect(page.locator('.templates button.active')).toContainText(name)
 await ready();await redraw()
}
async function blankHit(){
 return area().evaluate(el=>{
   const b=el.getBoundingClientRect()
   for(let j=1;j<10;j++)for(let i=1;i<10;i++){
     const x=b.left+b.width*i/10,y=b.top+b.height*j/10
     if(document.elementFromPoint(x,y)===el)return {x,y}
   }
   throw Error('no actual blank canvas hit point')
 })
}
try{
 const small=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const pos={source:[0,0],output:[340,0],frames:[340,260],result:[690,130]}
 for(const n of small.nodes)[n.x,n.y]=pos[n.id]
 const layout={groups:[
   {id:'gone',title:'全部删完才清除',nodeIds:['source']},
   {id:'partial',title:'保留仍存在成员',nodeIds:['source','frames']},
   {id:'survivor',title:'独立分组',nodeIds:['output','result']}
 ],notes:[{id:'safe_note',text:'独立注释不能误删',x:30,y:500}]}
 await seed('maya-fbx',small,layout)
 const fixture=spawnSync(py,['-B','tests/web_composite_fixture.py',drafts,modules],{cwd:root,encoding:'utf8'})
 assert.equal(fixture.status,0,fixture.stderr)
 await writeFile(audit,'')
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.normcase(os.path.realpath(sys.argv[2]))
def audit(event,args):
    if event!="os.rename" or not isinstance(args[1],(str,bytes)):return
    target=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
    if os.path.basename(target)=="workspace.json" and os.path.dirname(os.path.dirname(target))==base:
        with open(sys.argv[4],"a",encoding="utf8") as out:out.write(os.path.basename(os.path.dirname(target))+"\\n")
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True);s.serve_forever()`,
   join(root,'desktop/web/dist'),drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error('server startup timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);resolve(m[0])}});server.once('error',reject);server.once('exit',()=>{clearTimeout(t);reject(Error('server exited'))})})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1680,height:980}});page.setDefaultTimeout(12000)
 page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 await page.goto(url)
 await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelectorAll('article[data-node-id]').length===4)
 await ready();await redraw()
 const start=await disk('maya-fbx')
 const menu=page.getByRole('menu',{name:'节点操作'})
 let prior=await beforeState('maya-fbx')
 await clickSelect(['source','frames'])
 await header('source').click({button:'right'})
 await expect(menu).toBeVisible();await expectSelected(['source','frames'])
 await page.keyboard.press('Escape');await expect(menu).toBeHidden();await untouched('maya-fbx',prior)
 assert.equal(await area().evaluate(el=>el===document.activeElement),true)
 // Right-click an unselected node replaces selection, no edit yet.
 await header('output').click({button:'right'});await expect(menu).toBeVisible();await expectSelected(['output'])
 await page.keyboard.press('End')
 assert.equal(await page.getByTestId('node-menu-delete').evaluate(el=>el===document.activeElement),true)
 await page.keyboard.press('Escape');await untouched('maya-fbx',prior)
 // Keyboard menu and native Enter invoke exactly one real duplicate transaction.
 await page.keyboard.press('Shift+F10');await expect(menu).toBeVisible()
 await page.keyboard.press('Home');await page.keyboard.press('ArrowDown');await page.keyboard.press('ArrowDown')
 assert.equal(await page.getByTestId('node-menu-duplicate').evaluate(e=>e===document.activeElement),true)
 let r=await receipt('edit','maya-fbx',()=>page.keyboard.press('Enter'))
 assert.equal(r.request.operations[0].kind,'duplicate');assert.deepEqual(r.request.operations[0].ids,['output'])
 await history('maya-fbx','undo',start)
 // Ctrl+D inside the focused menu uses the same clone actor. A held repeat
 // may continue on the restored viewport but must not clone a second time.
 await clickSelect(['output']);await page.keyboard.press('Shift+F10');await expect(menu).toBeVisible()
 const copyCount= requests.filter(r=>r.action==='clipboard-copy').length
 r=await receipt('edit','maya-fbx',async()=>{await page.keyboard.down('Control');await page.keyboard.down('d');await page.keyboard.down('d');await page.keyboard.up('d');await page.keyboard.up('Control')})
 assert.equal(r.request.operations[0].kind,'duplicate');assert.deepEqual(r.request.operations[0].ids,['output']);assert.equal(requests.filter(r=>r.action==='clipboard-copy').length,copyCount);await expect(menu).toBeHidden()
 await history('maya-fbx','undo',start)
 await clickSelect(['source','frames']);await header('frames').click({button:'right'})
 r=await receipt('edit','maya-fbx',()=>page.getByTestId('node-menu-delete').click())
 assert.deepEqual(r.request.operations,[{kind:'remove-many',ids:['source','frames']}])
 assert.deepEqual(snapshot(r.after),expectedDelete(snapshot(start),['source','frames']))
 await history('maya-fbx','undo',start)
 prior=await beforeState('maya-fbx')
 await clickSelect(['source']);await header('source').click({button:'right'})
 await page.getByPlaceholder('搜索节点').click();await expect(menu).toBeHidden();await untouched('maya-fbx',prior)
 // Real Tab reaches a different native Kit article. Its context key must
 // select that focused node, rather than act on the previously selected one.
 await clickSelect(['source'])
 await area().focus();let nodeFocus=false
 for(let i=0;i<40;i++){await page.keyboard.press('Tab');nodeFocus=await page.evaluate(()=>document.activeElement?.matches('article[data-node-id="output"]'));if(nodeFocus)break}
 assert.equal(nodeFocus,true,'native Tab did not reach output node')
 await page.keyboard.press('Shift+F10');await expect(menu).toBeVisible();await expectSelected(['output'])
 await page.keyboard.press('Escape');await expect(menu).toBeHidden()
 assert.equal(await page.evaluate(()=>document.activeElement?.matches('article[data-node-id="output"]')),true,'Escape should restore invoking native node')
 await untouched('maya-fbx',prior)
 // Native Tab exits menu, not forced back to canvas.
 await clickSelect(['source']);await header('source').click({button:'right'});await page.keyboard.press('Tab')
 await expect(menu).toBeHidden();assert.equal(await area().evaluate(el=>el===document.activeElement),false)
 // Focus aligns selected node and creates no mutation; group opens editor only.
 await header('source').click({button:'right'});await page.getByTestId('node-menu-focus').click()
 await expect(menu).toBeHidden();await redraw()
 const centered=await page.locator('article[data-node-id="source"]').evaluate(e=>{const a=e.getBoundingClientRect(),b=e.closest('.viewport').getBoundingClientRect();return Math.hypot(a.x+a.width/2-b.x-b.width/2,a.y+a.height/2-b.y-b.height/2)})
 assert.ok(centered<=2,'focus did not center target');await untouched('maya-fbx',prior)
 await header('source').click({button:'right'});await page.getByTestId('node-menu-group').click()
 await expect(page.getByTestId('annotation-input')).toBeVisible()
 await page.getByTestId('annotation-cancel').click();await untouched('maya-fbx',prior)
 assert.equal(await area().evaluate(el=>el===document.activeElement),true,'group cancel should return safe canvas focus')
 await header('source').click({button:'right'});await page.getByTestId('node-menu-group').click()
 await page.getByTestId('annotation-input').fill('右键分组验证')
 const grouped=await receipt('layout','maya-fbx',()=>page.getByTestId('annotation-save').click())
 assert.equal(grouped.request.operation.kind,'add-group');assert.deepEqual(grouped.request.operation.nodeIds,['source'])
 assert.deepEqual(grouped.after.layout.groups.find(g=>g.title==='右键分组验证').nodeIds,['source'])
 await history('maya-fbx','undo',start)
 prior=await beforeState('maya-fbx')
 // Port right-click must not select/edit or show a node menu.
 const port=page.locator('article[data-node-id="source"] [data-port-id] button').first()
 await port.click({button:'right'});await expect(menu).toBeHidden();await untouched('maya-fbx',prior)
 // Wire hit uses existing insertion panel rather than node context menu.
 await page.getByRole('button',{name:'适应画布',exact:true}).click();await redraw()
 const edge=await page.locator('[data-insert-edge] .zgy-gedge__hit').first().evaluate(p=>{
  const owner=p.closest('[data-insert-edge]')
  for(let i=1;i<20;i++){const q=p.getPointAtLength(p.getTotalLength()*i/20),v=new DOMPoint(q.x,q.y).matrixTransform(p.getScreenCTM())
    if(document.elementFromPoint(v.x,v.y)?.closest('[data-insert-edge]')===owner)return v.toJSON()}
  throw Error('no exact visible wire hit')
 })
 await page.mouse.click(edge.x,edge.y,{button:'right'});await expect(page.locator('[data-insert-picker]')).toBeVisible()
 await expect(menu).toBeHidden();await page.keyboard.press('Escape');await untouched('maya-fbx',prior)
 // Blur and viewport changes close without writes; focus stays in text input
 // for input-local Shift+F10 rather than opening a canvas command menu.
 await header('source').click({button:'right'});await page.evaluate(()=>window.dispatchEvent(new Event('blur')))
 await expect(menu).toBeHidden();await untouched('maya-fbx',prior)
 await header('source').click({button:'right'});await page.setViewportSize({width:1670,height:970})
 await expect(menu).toBeHidden();await untouched('maya-fbx',prior)
 const search=page.getByPlaceholder('搜索节点');await search.focus();await search.press('Shift+F10');await expect(menu).toBeHidden()
 assert.equal(await search.evaluate(el=>el===document.activeElement),true);await untouched('maya-fbx',prior)
 // Blank right-click remains node search, not context menu.
 const blank=await blankHit();await page.mouse.click(blank.x,blank.y,{button:'right'})
 await expect(menu).toBeHidden();await expect(page.locator('[data-node-picker]')).toBeVisible();await page.keyboard.press('Escape');await untouched('maya-fbx',prior)
 // Actual narrow/short viewport must keep wheel local to the menu, and
 // native Home/End must reveal the focused row without moving the graph.
 await clickSelect(['source'])
 await page.setViewportSize({width:900,height:480});await redraw()
 const v0=await area().boundingBox();await page.setViewportSize({width:900,height:Math.max(280,480+Math.round(105-v0.height))});await redraw()
 await area().focus();await page.keyboard.press('Shift+F10');await expect(menu).toBeVisible()
 const narrow=await menu.evaluate(e=>({scroll:e.scrollHeight,client:e.clientHeight,w:e.offsetWidth,area:e.offsetParent.clientWidth}))
 assert.ok(narrow.scroll>narrow.client,'fixture must force menu overflow: '+JSON.stringify(narrow))
 assert.ok(narrow.w<=narrow.area-4,'menu exceeds narrow viewport')
 const transform=await page.locator('.workspace').evaluate(e=>getComputedStyle(e).transform)
 const mb=await menu.boundingBox();await page.mouse.move(mb.x+mb.width/2,mb.y+Math.min(mb.height/2,25));await page.mouse.wheel(0,92)
 await page.waitForFunction(()=>document.querySelector('.node-context-menu')?.scrollTop>0)
 await expect(menu).toBeVisible();assert.equal(await page.locator('.workspace').evaluate(e=>getComputedStyle(e).transform),transform)
 await page.keyboard.press('End')
 assert.equal(await page.getByTestId('node-menu-delete').evaluate(e=>{const m=e.closest('.node-context-menu'),r=e.getBoundingClientRect(),b=m.getBoundingClientRect();return e===document.activeElement&&r.top>=b.top-1&&r.bottom<=b.bottom+1}),true,'focused delete row not revealed')
 await page.keyboard.press('Home')
 assert.equal(await page.getByTestId('node-menu-focus').evaluate(e=>{const m=e.closest('.node-context-menu'),r=e.getBoundingClientRect(),b=m.getBoundingClientRect();return e===document.activeElement&&r.top>=b.top-1&&r.bottom<=b.bottom+1}),true,'focused first row not revealed')
 await page.keyboard.press('Escape');await expect(menu).toBeHidden();await untouched('maya-fbx',prior)
 await page.setViewportSize({width:1680,height:980});await redraw()
 await page.getByRole('button',{name:'适应画布',exact:true}).click();await redraw()
 // Actual Kit theme switches preserve menu contrast and work in all themes.
 for(const [label,value] of [['黛青 · 扁平','daiqing-dark'],['国风 · 扁平','heritage'],['液态玻璃','liquid-dark']]){
  await page.locator('.topbar').getByRole('combobox').nth(1).click()
  await page.getByRole('option',{name:label,exact:true}).click()
  await page.waitForFunction(v=>document.querySelector('.zgy-root')?.getAttribute('data-zgy-theme')===v,value)
  await header('source').click({button:'right'});await expect(menu).toBeVisible()
  const colors=await menu.evaluate(e=>({background:getComputedStyle(e).backgroundColor,text:getComputedStyle(e).color}))
  assert.notEqual(colors.background,'rgba(0, 0, 0, 0)');assert.notEqual(colors.background,colors.text)
  if(process.env.STUDIO_MENU_SCREENSHOT_DIR)await menu.screenshot({path:join(process.env.STUDIO_MENU_SCREENSHOT_DIR,value+'.png')})
  await page.keyboard.press('Escape');await expect(menu).toBeHidden();await untouched('maya-fbx',prior)
 }
 // Read-only composite cannot open mutation menu.
 await open(/精确模型导出 ABC/);const readOnly=await beforeState('maya-abc')
 await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').click({button:'right'})
 await expect(menu).toBeVisible();await page.getByTestId('node-menu-open').click()
 await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible()
 await page.locator('article[data-node-id] .zgy-gnode__header').first().click({button:'right'})
 await expect(menu).toBeHidden();await untouched('maya-abc',readOnly)
 await page.getByRole('button',{name:'返回上一级'}).click()
 await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeHidden();await untouched('maya-abc',readOnly)
 assert.deepEqual(errors,[])
 console.log('node context menu real actor/selection/keyboard contracts pass')
}finally{try{await browser?.close()}finally{if(server&&server.exitCode===null&&server.signalCode===null){const done=once(server,'exit');server.kill();await done.catch(()=>{})}await rm(tmp,{recursive:true,force:true})}}
