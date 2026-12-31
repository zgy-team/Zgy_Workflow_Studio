// Real browser Space+left camera gestures against loopback CAS + disk audit.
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
const root=fileURLToPath(new URL('../../../',import.meta.url)),web=fileURLToPath(new URL('../',import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'studio-space-pan-')),drafts=join(tmp,'drafts'),modules=join(tmp,'modules')
const py=process.env.STUDIO_PYTHON||'python',audit=join(tmp,'replacements.log'),dist=join(tmp,'test-dist'),marker='__STUDIO_TEST_ONLY_SPACE_CLOSE__'
const testPlugin={name:'space-close-test-only',enforce:'pre',transform(code,id){if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){const needle='function warnClose(e){';assert(code.includes(needle));return code.replace(needle,'window.'+marker+'=Object.freeze(trustedCloseContext)\n'+needle)}}}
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
const actionOf=r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action
async function receipt(action,id,fn){
 const n=mutations().length,at=(await writes()).length,prior=await disk(id)
 const waiting=page.waitForResponse(r=>actionOf(r)===action)
 const loaded=action==='gesture-commit'?page.waitForResponse(r=>actionOf(r)==='load'):null
 await fn()
 const response=await waiting
 assert.equal(response.status(),200,await response.text())
 const receipt=await response.json()
 const state=loaded?await (await loaded).json():receipt
 if(loaded){assert.equal(receipt.status,'current');assert.equal(state.revision,receipt.revision);await expect(page.getByTestId('delete-selection')).toBeEnabled()}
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
const matrix=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrixReadOnly(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
const fit=async()=>{await page.getByRole('button',{name:'适应画布',exact:true}).click();await redraw()}
async function exactPoint(selector){
 const loc=page.locator(selector)
 return loc.evaluateAll(elements=>{for(const el of elements){const r=el.getBoundingClientRect();for(let y=1;y<5;y++)for(let x=1;x<5;x++){const p={x:r.left+r.width*x/5,y:r.top+r.height*y/5};if(el.contains(document.elementFromPoint(p.x,p.y)))return p}}throw Error('No visible hit '+elements.map(el=>el.outerHTML.slice(0,100)).join(' | '))})
}
async function edgeHit(){
 return page.locator('[data-insert-edge] .zgy-gedge__hit').first().evaluate(p=>{
  const owner=p.closest('[data-insert-edge]')
  for(let i=1;i<20;i++){const q=p.getPointAtLength(p.getTotalLength()*i/20),v=new DOMPoint(q.x,q.y).matrixTransform(p.getScreenCTM());if(document.elementFromPoint(v.x,v.y)?.closest('[data-insert-edge]')===owner)return v.toJSON()}
  throw Error('No exact visible wire hit')
 })
}
async function assertMatrix(before,dx,dy){const after=await matrix();assert(Math.abs(after.x-before.x-dx)<.75&&Math.abs(after.y-before.y-dy)<.75&&Math.abs(after.z-before.z)<1e-8,JSON.stringify({before,after,dx,dy}))}
async function noOverlay(){assert.equal(await page.locator('[data-node-picker],[data-insert-picker],[data-wire-picker],[data-wire-replace],[data-wire-preview],.annotation-editor,.node-context-menu').count(),0)}
async function panPoint(p,dx=32,dy=20,{releaseEarly=false,keepKey=false}={}){
 const before=await matrix(),selected=await selection()
 await area().focus();await page.keyboard.down('Space');await expect(area()).toHaveClass(/space-pan-ready/)
 await page.mouse.move(p.x,p.y);await page.mouse.down();await expect(area()).toHaveClass(/space-pan-dragging/)
 const mid={x:p.x+dx/2,y:p.y+dy/2};await page.mouse.move(mid.x,mid.y,{steps:4})
 if(releaseEarly)await page.keyboard.up('Space')
 await page.mouse.move(p.x+dx,p.y+dy,{steps:4});await page.mouse.up()
 if(!releaseEarly&&!keepKey)await page.keyboard.up('Space')
 await redraw();await assertMatrix(before,dx,dy);await expectSelected(selected);await noOverlay()
}
async function cancelBy(which){
 await fit();const p=await exactPoint('article[data-node-id="source"] .zgy-gnode__header')
 await area().focus();await page.keyboard.down('Space');await page.mouse.move(p.x,p.y);await page.mouse.down()
 await page.mouse.move(p.x+30,p.y+12,{steps:4});await redraw()
 if(which==='escape')await page.keyboard.press('Escape')
 if(which==='blur')await page.evaluate(()=>window.dispatchEvent(new Event('blur')))
 if(which==='freeze')await page.evaluate(k=>window[k].freeze(true),marker)
 if(which==='visibility')await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'));delete document.hidden})
 if(which==='capture')await area().evaluate(el=>{for(let id=1;id<32;id++)if(el.hasPointerCapture(id)){el.releasePointerCapture(id);return}throw Error('capture not held')})
 await page.mouse.move(p.x+31,p.y+13);await redraw();await expect(area()).not.toHaveClass(/space-pan-dragging/)
 const settled=await matrix();await page.mouse.move(p.x+70,p.y+45);await page.mouse.up();await page.keyboard.up('Space');await redraw();assert.deepEqual(await matrix(),settled)
 if(which==='freeze')await page.evaluate(k=>window[k].freeze(false),marker)
 await noOverlay()
}
try{
 assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker),'test-only marker not production')
 await build({...config,configFile:false,root:web,plugins:[testPlugin,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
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
   dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error('server startup timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);resolve(m[0])}});server.once('error',reject);server.once('exit',()=>{clearTimeout(t);reject(Error('server exited'))})})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1680,height:980}});page.setDefaultTimeout(12000)
 page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 await page.goto(url)
 await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelectorAll('article[data-node-id]').length===4)
 await ready();await redraw()
 let prior=await beforeState('maya-fbx')
 await clickSelect(['source','frames'])
 // Pan from every actual hit surface; capture prevents target gestures.
 const surfaces=[()=>exactPoint('article[data-node-id="output"] .zgy-gnode__header'),()=>exactPoint('article[data-node-id="source"] [data-port-id] button'),()=>edgeHit(),()=>exactPoint('[data-testid="note-label"]'),()=>exactPoint('[data-testid="group-label"]'),()=>blankHit()]
 for(let i=0;i<surfaces.length;i++){await fit();await panPoint(await surfaces[i](),32,20,{releaseEarly:i===1});await untouched('maya-fbx',prior)}
 // Space held across independent drags, including no-motion click.
 await fit();await panPoint(await blankHit(),25,15,{keepKey:true});await panPoint(await exactPoint('article[data-node-id="source"] .zgy-gnode__header'),-19,12);await untouched('maya-fbx',prior)
 await fit();const p=await exactPoint('article[data-node-id="output"] .zgy-gnode__header')
 await area().focus();await page.keyboard.down('Space');await page.mouse.click(p.x,p.y);await page.keyboard.up('Space');await expectSelected(['source','frames']);await noOverlay();await untouched('maya-fbx',prior)
 // Article's native Space selection, and input text/IME must not arm camera.
 const article=page.locator('article[data-node-id="output"]');await article.focus();await page.keyboard.press('Space');await expectSelected(['output']);await expect(area()).not.toHaveClass(/space-pan-ready/)
 const search=page.getByPlaceholder('搜索节点');await search.fill('abc');await search.press('End');await search.press('Space');assert.equal(await search.inputValue(),'abc ');await expect(area()).not.toHaveClass(/space-pan-ready/);await search.fill('')
 await area().focus();await area().evaluate(el=>el.dispatchEvent(new KeyboardEvent('keydown',{key:' ',code:'Space',bubbles:true,isComposing:true})));await expect(area()).not.toHaveClass(/space-pan-ready/)
 await untouched('maya-fbx',prior)
 for(const which of ['escape','blur','visibility','capture','freeze']){await cancelBy(which);await untouched('maya-fbx',prior);await fit();await panPoint(await blankHit(),12,8)}
 // Actual node drag remains one real actor gesture after Space/cancel.
 await fit();await clickSelect(['source'])
 const pt=await exactPoint('article[data-node-id="source"] .zgy-gnode__header')
 const moved=await receipt('gesture-commit','maya-fbx',async()=>{await page.mouse.move(pt.x,pt.y);await page.mouse.down();await page.mouse.move(pt.x+30,pt.y+18,{steps:9});await page.mouse.up()})
 assert.equal(moved.after.graph.nodes.find(n=>n.id==='source').id,'source');assert.notEqual(moved.after.graph.nodes.find(n=>n.id==='source').x,small.nodes.find(n=>n.id==='source').x)
 prior=await beforeState('maya-fbx')
 // Middle button is unchanged; selecting and no/held Space never writes.
 await fit();const middle=await blankHit(),m=await matrix();await page.mouse.move(middle.x,middle.y);await page.mouse.down({button:'middle'});await page.mouse.move(middle.x+25,middle.y+15,{steps:6});await page.mouse.up({button:'middle'});await redraw();await assertMatrix(m,25,15);await untouched('maya-fbx',prior)
 // Theme/quality selectors maintain temporary pan path without graph changes.
 for(const [themeLabel,theme] of [['黛青 · 扁平','daiqing-dark'],['国风 · 扁平','heritage'],['液态玻璃','liquid-dark']]){
  await page.getByRole('combobox',{name:'界面主题'}).click();await page.getByRole('option',{name:themeLabel,exact:true}).click();await expect(page.locator('.zgy-root')).toHaveAttribute('data-zgy-theme',theme)
  for(const [qualityLabel,quality]of [['流畅优先','minimal'],['完整效果','full']]){await page.getByRole('combobox',{name:'界面画质'}).click();await page.getByRole('option',{name:qualityLabel,exact:true}).click();await expect(page.locator('.zgy-root')).toHaveAttribute('data-zgy-quality',quality);await fit();await panPoint(await blankHit(),8,5);await untouched('maya-fbx',prior)}
 }
 await page.setViewportSize({width:900,height:480});await fit();await panPoint(await blankHit(),9,7);await untouched('maya-fbx',prior)
 await page.setViewportSize({width:1680,height:980})
 await open(/精确模型导出 ABC/);const abc=await beforeState('maya-abc')
 const composite=await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').evaluate(el=>{const r=el.getBoundingClientRect();return {x:r.left+r.width*.4,y:r.top+r.height*.4}})
 // Space double click over actual node never opens subgraph or blank search.
 await area().focus();await page.keyboard.down('Space');await page.mouse.dblclick(composite.x,composite.y);await page.keyboard.up('Space');await noOverlay();await expect(page.getByText(/复合节点内部/)).toHaveCount(0);await untouched('maya-abc',abc)
 assert.deepEqual(errors,[])
 console.log('Space pan actual targets, capture cancellation, native inputs, middle, six visual modes and exact graph preservation passed')
}finally{try{await browser?.close()}finally{if(server&&server.exitCode===null&&server.signalCode===null){const done=once(server,'exit');server.kill();await done.catch(()=>{})}await rm(tmp,{recursive:true,force:true})}}
