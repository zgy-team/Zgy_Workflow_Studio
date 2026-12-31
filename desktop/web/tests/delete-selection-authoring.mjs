// Real keyboard events, real loopback CAS and persistent history.
// ComfyUI's documented Delete gesture removes selected nodes; Studio only
// prunes incident links, never automatically wires unrelated typed artifacts.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'studio-delete-selection-')),drafts=join(tmp,'drafts'),modules=join(tmp,'modules')
const py=process.env.STUDIO_PYTHON||'python',audit=join(tmp,'replacements.log')
let server,browser,page
const requests=[],errors=[]
const edits=()=>requests.filter(r=>r.action==='edit')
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
async function del(id,ids,held=false){
 const before=await disk(id)
 const result=await receipt('edit',id,()=>held?page.keyboard.down('Delete'):page.keyboard.press('Delete'))
 assert.deepEqual(result.request.operations,[{kind:'remove-many',ids:[...ids]}])
 assert.deepEqual(snapshot(result.after),expectedDelete(snapshot(before),ids))
 assert.equal(result.after.undo.length,before.undo.length+1)
 assert.equal(result.after.redo.length,0)
 await expectSelected([])
 assert.equal(await page.locator('article[data-node-id]').count(),result.after.graph.nodes.length)
 return result.after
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
 const large={schema:2,name:'百节点删除',nodes:[],edges:[],composites:[]},counts={source:11,output:29,frames:29,result:31}
 for(const model of small.nodes)for(let i=0;i<counts[model.id];i++){
   const idx=large.nodes.length
   large.nodes.push({...model,id:model.id+i,x:idx%10*350,y:Math.floor(idx/10)*260})
 }
 const bind=(source,port,target)=>large.edges.push({source,output:port,target,input:port})
 for(let i=0;i<29;i++){if(i)bind('source'+i%11,'scene','output'+i);bind('source'+i%11,'scene','frames'+i)}
 for(let i=0;i<31;i++){bind('source'+i%11,'scene','result'+i);bind('output'+i%29,'destination','result'+i);bind('frames'+i%29,'timeline','result'+i)}
 assert.equal(large.nodes.length,100);assert.equal(large.edges.length,150)
 await seed('maya-blank',large,{groups:[{id:'large_group',title:'大组选区',nodeIds:large.nodes.map(n=>n.id)}],notes:[{id:'large_note',text:'全删也保留注释',x:120,y:90}]})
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
 // Single keyboard deletion is one exact remove-many transaction.
 await clickSelect(['source'])
 const one=await del('maya-fbx',['source'],true)
 assert.deepEqual(one.layout.groups.find(g=>g.id==='partial').nodeIds,['frames'])
 assert.ok(!one.layout.groups.some(g=>g.id==='gone'))
 assert.deepEqual(one.layout.notes,start.layout.notes)
 // A second physical keydown while Delete is held is a repeat. Test even
 // after the first request has completed and a new node is selected.
 await clickSelect(['output'])
 const held=await beforeState('maya-fbx')
 await page.keyboard.down('Delete');await page.keyboard.down('Delete');await page.keyboard.up('Delete')
 await untouched('maya-fbx',held)
 await expectSelected(['output'])
 await history('maya-fbx','undo',start)
 await history('maya-fbx','redo',one)
 await history('maya-fbx','undo',start)
 // Multi-selection removes both incident link sets, keeps all other exact
 // nodes/parameters, keeps groups with remaining members and notes.
 await clickSelect(['output','frames'])
 const multi=await del('maya-fbx',['output','frames'])
 assert.deepEqual(multi.graph.nodes.map(n=>n.id),['source','result'])
 assert.deepEqual(multi.graph.edges.map(e=>[e.source,e.target]),[['source','result']])
 assert.deepEqual(multi.layout.groups.map(g=>g.nodeIds),[['source'],['source'],['result']])
 await history('maya-fbx','undo',start)
 await history('maya-fbx','redo',multi)
 await history('maya-fbx','undo',start)
 // Empty selection: no HTTP mutation or actual atomic write.
 const blank=await blankHit()
 await page.mouse.click(blank.x,blank.y);await expectSelected([])
 let no=await beforeState('maya-fbx');await page.keyboard.press('Delete');await untouched('maya-fbx',no)
 // Text input and search receive the native editing command, not graph deletion.
 await clickSelect(['source'])
 const search=page.getByPlaceholder('搜索节点')
 await search.fill('abc');await search.press('Home');await search.press('Delete');assert.equal(await search.inputValue(),'bc')
 await untouched('maya-fbx',no);await search.fill('')
 const field=page.locator('.inspector input:not([type="checkbox"])').first()
 await expect(field).toBeVisible();await field.focus();await field.press('End');await field.press('Delete')
 await untouched('maya-fbx',no)
 await page.getByRole('button',{name:'刷新模块库'}).focus();await page.keyboard.press('Delete')
 await untouched('maya-fbx',no)
 await page.getByTestId('create-canvas-note').click()
 const input=page.getByTestId('annotation-input')
 await input.fill('abc');await input.press('Home');await input.press('Delete');assert.equal(await input.inputValue(),'bc')
 await page.getByTestId('annotation-cancel').click();await untouched('maya-fbx',no)
 // Modified delete isn't a destructive shortcut.
 await clickSelect(['source']);await page.keyboard.press('Shift+Delete');await page.keyboard.press('Backspace');await untouched('maya-fbx',no)
 // A real held node gesture must not delete. Escape cancels the movement.
 const box=await header('source').boundingBox(),p={x:box.x+box.width/2,y:box.y+box.height/2}
 await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(p.x+25,p.y+16,{steps:8});await redraw()
 const movedBox=await header('source').boundingBox()
 assert.ok(Math.abs(movedBox.x-box.x-25)<1.5&&Math.abs(movedBox.y-box.y-16)<1.5,'fixture must be actually dragging')
 assert.equal(await page.getByTestId('delete-selection').isDisabled(),true)
 await page.keyboard.press('Delete');await page.keyboard.press('Escape');await page.mouse.up();await untouched('maya-fbx',no)
 // A held middle pan likewise must not delete the remembered selection.
 await clickSelect(['source']);const q=await blankHit(),matrix=await page.locator('.workspace').evaluate(el=>el.style.transform)
 await page.mouse.move(q.x,q.y);await page.mouse.down({button:'middle'});await page.mouse.move(q.x+22,q.y+14,{steps:5});await redraw()
 assert.notEqual(await page.locator('.workspace').evaluate(el=>el.style.transform),matrix)
 assert.equal(await page.getByTestId('delete-selection').isDisabled(),true)
 await page.keyboard.press('Delete');await page.mouse.up({button:'middle'});await untouched('maya-fbx',no)
 // Read-only nested graph: real double-click then select inside, Delete no-op.
 await open(/精确模型导出 ABC/)
 const abcBefore=await beforeState('maya-abc')
 await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').dblclick()
 await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible()
 const inner=page.locator('article[data-node-id] .zgy-gnode__header').first()
 await inner.click();await area().focus()
 const innerCount=await page.locator('article[data-node-id]').count()
 assert.ok(innerCount>0);assert.equal((await selection()).length,1)
 await page.keyboard.press('Delete');await untouched('maya-abc',abcBefore)
 assert.equal(await page.locator('article[data-node-id]').count(),innerCount)
 await page.getByRole('button',{name:'返回上一级',exact:true}).click()
 // 100 selected nodes > 64-operation cap must NOT be split into a batch of
 // remove operations or multiple requests. A single remove-many CAS suffices.
 await open(/空白工作流/)
 const big=await disk('maya-blank'),ids=big.graph.nodes.map(n=>n.id)
 assert.equal(ids.length,100)
 await area().focus();await page.keyboard.press('Control+a');await expectSelected(ids)
 const after=await del('maya-blank',ids)
 assert.equal(after.graph.nodes.length,0);assert.equal(after.graph.edges.length,0);assert.equal(after.layout.groups.length,0)
 assert.deepEqual(after.layout.notes,big.layout.notes)
 await history('maya-blank','undo',big)
 await history('maya-blank','redo',after)
 // Explicit toolbar uses the same transaction contract; restore once and
 // exercise it on a real single node from the hundred-node graph.
 await history('maya-blank','undo',big)
 await area().focus();await page.keyboard.press('Control+a');await expectSelected(ids)
 const toolbar=page.getByTestId('delete-selection')
 await expect(toolbar).toBeEnabled()
 const fromButton=await receipt('edit','maya-blank',()=>toolbar.click())
 assert.deepEqual(fromButton.request.operations,[{kind:'remove-many',ids}])
 assert.deepEqual(snapshot(fromButton.after),snapshot(after))
 assert.deepEqual(errors,[])
 console.log('PASS: Delete single, multi, 100-node selection and one CAS each; incident links/groups pruned, notes/unselected preserved; exact undo/redo; repeats/empty/text/search/readonly/moving/modified keys blocked; toolbar same transaction')
}finally{try{await browser?.close()}finally{if(server&&server.exitCode===null&&server.signalCode===null){const done=once(server,'exit');server.kill();await done.catch(()=>{})}await rm(tmp,{recursive:true,force:true})}}
