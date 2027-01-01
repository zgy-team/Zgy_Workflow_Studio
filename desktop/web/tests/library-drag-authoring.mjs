// Real pointer events against an isolated loopback authoring service.
// The fixture uses pinned, validated installed manifests, not mocked catalog data.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'studio-library-drag-')),drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),py=process.env.STUDIO_PYTHON||'python'
let server,browser,page
const requests=[],errors=[]
const ref='zgy.test.maya.delivery@1.0.0',newer='zgy.test.maya.delivery@1.1.0',builtin='builtin.context.output@1.0.0'
const fixture=(args)=>{const p=spawnSync(py,['-B',...args],{cwd:root,encoding:'utf8'});assert.equal(p.status,0,p.stderr);return p.stdout.trim()}
const bytes=async(id)=>readFile(join(drafts,id,'workspace.json'),'utf8').catch(e=>{if(e.code==='ENOENT')return null;throw e})
const graph=async(id)=>JSON.parse(await bytes(id)).graph
const edits=()=>requests.filter(r=>r.action==='edit')
const mutation=()=>requests.filter(r=>!['load','catalog','inspect','palette','choices','insert-choices','insert-preview','favorites-list','favorite-set','appearance-get'].includes(r.action))
const wait=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const frames=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
const row=(source,identity)=>page.locator('.module-row[data-library-source="'+source+'"][data-library-ref="'+identity+'"]')
const preview=()=>page.getByTestId('library-drag-preview')
const canvas=()=>page.locator('.viewport')
const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrix(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
const center=async(loc)=>{await loc.scrollIntoViewIfNeeded();const b=await loc.boundingBox();assert.ok(b,'missing drag source');return{x:b.x+b.width/2,y:b.y+b.height/2}}
const point=async(x,y)=>{const b=await canvas().boundingBox();assert.ok(b);return{x:b.x+b.width*x,y:b.y+b.height*y}}
async function freePoint(x,y,footprint=false){
 const pos=await point(x,y)
 return canvas().evaluate((el,{p,footprint})=>{
   const r=el.getBoundingClientRect()
   const scale=new DOMMatrix(getComputedStyle(el.querySelector('.workspace')).transform).a
   const occupied=[...el.querySelectorAll('article[data-node-id]')].map(n=>n.getBoundingClientRect())
   const valid=q=>document.elementFromPoint(q.x,q.y)===el&&(!footprint||!occupied.some(n=>
     q.x<n.right+24*scale&&q.x+248*scale+24*scale>n.left&&q.y<n.bottom+24*scale&&q.y+400*scale+24*scale>n.top))
   if(valid(p))return p
   for(let j=1;j<10;j++)for(let i=1;i<10;i++){
     const q={x:r.left+r.width*i/10,y:r.top+r.height*j/10}
     if(valid(q))return q
   }
   throw Error('no blank hit target in viewport')
 },{p:pos,footprint})
}
const near=(a,b,t=1.25)=>assert.ok(Math.abs(a-b)<=t,`${a} != ${b} (±${t})`)
async function openTemplate(name){
 await page.getByRole('button',{name}).click()
 await expect(page.locator('.templates button.active')).toContainText(name)
 await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
 await frames()
}
async function startDrag(source,identity,target){
 const label=row(source,identity).locator('strong').first()
 await expect(label).toBeVisible()
 const p=await center(label)
 await page.mouse.move(p.x,p.y);await page.mouse.down()
 await page.mouse.move(target.x,target.y,{steps:12})
 await expect(preview()).toBeVisible()
 assert.equal(await preview().evaluate(el=>getComputedStyle(el).pointerEvents),'none')
 assert.equal(await page.evaluate(p=>document.elementFromPoint(p.x,p.y)?.classList.contains('viewport'),target),true,'preview intercepted pointer')
}
async function finishDrag(target,kind,identity,workspace,{exact=false}={}){
 const pre=await camera(),vp=await canvas().boundingBox(),count=edits().length
 const received=wait('edit')
 await page.mouse.move(target.x,target.y);await page.mouse.up()
 const response=await received
 assert.equal(response.status(),200,await response.text())
 const result=await response.json()
 await expect(preview()).toHaveCount(0)
 await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
 const operation=response.request().postDataJSON(),[op]=operation.operations
 assert.equal(operation.operations.length,1);assert.equal(operation.workspace,workspace)
 assert.equal(op.kind,kind);assert.equal(op.ref,identity)
 assert.equal(edits().length,count+1)
 assert.notEqual(result.revision,operation.revision)
 const persisted=await graph(workspace),node=persisted.nodes.find(n=>n.id===op.id)
 assert.ok(node);assert.deepEqual({ref:node.ref,x:node.x,y:node.y},{ref:identity,x:op.x,y:op.y})
 if(exact){near(node.x,(target.x-vp.x-pre.x)/pre.z);near(node.y,(target.y-vp.y-pre.y)/pre.z)}
 await frames();assert.deepEqual(await camera(),pre,'drop must not fit or reveal/reset camera')
 const box=page.locator('article[data-node-id="'+op.id+'"]')
 await expect(box).toHaveCount(1)
 assert.equal(await box.getAttribute('aria-selected'),'true')
 return {op,persisted,result,box}
}
async function noMutation(id,before,count){
 await expect(preview()).toHaveCount(0)
 await frames();await page.waitForTimeout(80)
 assert.equal(mutation().length,count,'canceled drop wrote a graph operation')
 assert.equal(await bytes(id),before,'canceled drop changed persisted graph')
}
try{
 fixture(['tests/web_composite_fixture.py',drafts,modules])
 const expectedSha=fixture(['-c',`from pathlib import Path
from copy import deepcopy
from workflow_studio.storage import ModuleLibrary
from workflow_studio.catalog import digest
import sys
lib=ModuleLibrary(Path(sys.argv[1])); rows=lib.load()
extra=deepcopy(next(m for m in rows if m["module_id"]=="zgy.test.maya.delivery"))
extra["version"]="1.1.0"; extra["sha256"]=digest({k:v for k,v in extra.items() if k!="sha256"})
lib.save(rows+[extra])
print(next(m["sha256"] for m in rows if m["module_id"]=="zgy.test.maya.delivery"))`,modules])
 const embeddedGraph=await graph('maya-abc'),embeddedNode=embeddedGraph.nodes.find(n=>n.id.startsWith('composite')||n.ref.includes('local.'))
 const embeddedManifest=embeddedGraph.composites.find(m=>m.label==='Nested delivery'||m.name==='Nested delivery')
 const embeddedRef=embeddedManifest?embeddedManifest.module_id+'@'+embeddedManifest.version:embeddedGraph.nodes.find(n=>n.ref.startsWith('zgy.local.')||n.ref.startsWith('local.'))?.ref||embeddedNode?.ref
 assert.ok(embeddedRef,'nested fixture identity')
 server=spawn(py,['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',drafts,'--module-directory',modules],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(Error('server startup timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timeout);resolve(m[0])}});server.once('error',reject);server.once('exit',()=>{clearTimeout(timeout);reject(Error('server exited'))})})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1680,height:980}});page.setDefaultTimeout(10000)
 page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 await page.goto(url)
 await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接'))
 await openTemplate(/空白工作流/)
 // Reuse this exact real placement suite in an optional grid-on run.
 if(process.env.STUDIO_LIBRARY_SNAP==='1'){const toggle=page.getByTestId('grid-snap-toggle');await expect(toggle).not.toBeChecked();await toggle.check();await expect(toggle).toBeChecked();await expect(page.getByTestId('canvas-snap-grid')).toHaveCount(0);await frames()}
 // Set a non-default real pan+zoom before the drop. Verify coordinates by
 // the DOM transform and the server's persisted exact CAS, not by screenshot.
 const origin=await point(.10,.10)
 await page.mouse.move(origin.x,origin.y);await page.mouse.down({button:'middle'})
 await page.mouse.move(origin.x+85,origin.y+60,{steps:8});await page.mouse.up({button:'middle'});await page.mouse.wheel(0,-170);await frames()
 const first=await freePoint(.27,.25),cameraBefore=await camera()
 assert.notEqual(cameraBefore.z,1)
 await startDrag('builtin',builtin,first)
 const one=await finishDrag(first,'add',builtin,'maya-blank',{exact:true})
 assert.equal(one.persisted.nodes.length,1)
 assert.equal(edits().length,1)
 // One undo and redo of the entire transaction, no extra placement edit.
 let r=wait('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await r).status(),200)
 await expect(one.box).toHaveCount(0);assert.equal((await graph('maya-blank')).nodes.length,0)
 r=wait('redo');await page.getByRole('button',{name:'重做',exact:true}).click();assert.equal((await r).status(),200)
 await expect(one.box).toHaveCount(1);assert.deepEqual(await graph('maya-blank'),one.persisted);assert.equal(edits().length,1)
 // Exact pinned installed old version, even with a newer version side by side.
 await expect(row('installed',newer)).toBeVisible()
 await one.box.locator('.zgy-gnode__header').click();const deleteSelection=page.getByTestId('delete-selection');await expect(deleteSelection).toBeEnabled()
 let second=await freePoint(.68,.68,true)
 await startDrag('installed',ref,second);await expect(deleteSelection).toBeDisabled()
 // In .80 a wheel gesture retires the held drag, changes the camera
 // normally and must never persist its old coordinate.
 const preWheel=await camera(),beforeWheel=edits().length
 await page.mouse.wheel(0,-75);await frames()
 const postWheel=await camera()
 assert.ok(postWheel.z>preWheel.z,'real wheel did not change the camera')
 await expect(preview()).toHaveCount(0)
 await page.mouse.up();assert.equal(edits().length,beforeWheel);await expect(deleteSelection).toBeEnabled()
 second=await freePoint(.68,.68,true);await startDrag('installed',ref,second)
 const two=await finishDrag(second,'add-installed',ref,'maya-blank',{exact:true})
 assert.match(two.op.sha256,/^[0-9a-f]{64}$/);assert.equal(two.op.sha256,expectedSha)
 const pinned=two.persisted.composites.find(m=>m.module_id+'@'+m.version===ref)
 assert.ok(pinned);assert.equal(pinned.sha256,two.op.sha256)
 assert.ok(!two.persisted.nodes.some(n=>n.ref===newer))
 assert.equal(two.persisted.nodes.length,2)
 // Add an actual note through the UI; it is a real hit target and obstacle.
 await page.getByTestId('create-canvas-note').click()
 await page.getByTestId('annotation-input').fill('不可落点：注释')
 r=wait('layout');await page.getByTestId('annotation-save').click();assert.equal((await r).status(),200)
 await expect(page.getByTestId('note-label')).toBeVisible()
 await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
 await one.box.locator('.zgy-gnode__header').click()
 await two.box.locator('.zgy-gnode__header').click({modifiers:['Control']})
 await page.getByTestId('create-visual-group').click()
 await page.getByTestId('annotation-input').fill('不可落点：组标签')
 r=wait('layout');await page.getByTestId('annotation-save').click();assert.equal((await r).status(),200)
 await expect(page.getByTestId('group-label')).toBeVisible()
 await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
 // No writes for click below drag threshold, Escape, external release,
 // existing article, or an attempted start from the favorite control.
 const unchanged=await bytes('maya-blank'),count=mutation().length,empty=await freePoint(.22,.78)
 let start=await center(row('builtin',builtin).locator('strong'))
 await page.mouse.move(start.x,start.y);await page.mouse.down();await page.mouse.move(start.x+2,start.y+1);await page.mouse.up()
 await noMutation('maya-blank',unchanged,count)
 await startDrag('builtin',builtin,empty);await page.keyboard.press('Escape');await page.mouse.up()
 await noMutation('maya-blank',unchanged,count)
 await startDrag('builtin',builtin,empty)
 await page.setViewportSize({width:1660,height:960});await expect(preview()).toHaveCount(0)
 await page.mouse.up();await page.setViewportSize({width:1680,height:980});await frames()
 await noMutation('maya-blank',unchanged,count)
 const existing=await one.box.boundingBox()
 const overlap={x:existing.x-15,y:existing.y+18}
 assert.equal(await page.evaluate(p=>document.elementFromPoint(p.x,p.y)?.classList.contains('viewport'),overlap),true,
   'fixture must hit blank while requested rectangle overlaps a node')
 for(const dest of [await center(page.locator('.canvas-toolbar').locator('strong')),await center(page.locator('.inspector .pane-heading')),await center(one.box.locator('.zgy-gnode__header')),await center(page.getByTestId('note-label')),await center(page.getByTestId('group-label')),overlap]){
   await startDrag('builtin',builtin,empty);await page.mouse.move(dest.x,dest.y,{steps:8});await page.mouse.up()
   await noMutation('maya-blank',unchanged,count)
 }
 // Returning two drags to their source must not accidentally synthesize a
 // follow-up row double-click add.
 for(let i=0;i<2;i++){
   const source=await center(row('builtin',builtin).locator('strong'))
   await startDrag('builtin',builtin,empty)
   await page.mouse.move(source.x,source.y,{steps:4});await page.mouse.up()
   await noMutation('maya-blank',unchanged,count)
 }
 // Click the favorite control (not a drag handle) and verify no graph write.
 const favorite=row('builtin',builtin).locator('button[data-favorite-ref]')
 await favorite.click()
 await noMutation('maya-blank',unchanged,count)
 // Workspace switch while dragging: keyboard activation exercises the real
 // template button without synthesizing a second mouse down.
 await startDrag('builtin',builtin,empty)
 const abc=page.getByRole('button',{name:/精确模型导出 ABC/})
 await abc.focus();await page.keyboard.press('Enter')
 await expect(page.locator('.templates button.active')).toContainText(/精确模型导出 ABC/)
 await page.mouse.up();await expect(preview()).toHaveCount(0)
 assert.equal(mutation().length,count)
 assert.equal(await bytes('maya-blank'),unchanged)
 assert.deepEqual(await graph('maya-abc'),embeddedGraph)
 await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
 // Real embedded nested composite (not the installed library).
 // Pan most of the existing graph away; use a truly free footprint.
 const from=await point(.86,.75),to=await point(.12,.16)
 await page.mouse.move(from.x,from.y);await page.mouse.down({button:'middle'})
 await page.mouse.move(to.x,to.y,{steps:8});await page.mouse.up({button:'middle'});await frames()
 const third=await freePoint(.65,.45,true)
 await startDrag('embedded',embeddedRef,third)
 const three=await finishDrag(third,'add',embeddedRef,'maya-abc',{exact:true})
 assert.ok(three.persisted.composites.some(m=>m.module_id+'@'+m.version===embeddedRef))
 assert.equal(three.persisted.nodes.length,embeddedGraph.nodes.length+1)
 // Existing plus and row double-click still dispatch exactly once apiece.
 let before=edits().length;r=wait('edit');await row('builtin',builtin).locator('.module-add').click()
 assert.equal((await r).status(),200);await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled();assert.equal(edits().length,before+1)
 before=edits().length;r=wait('edit');await row('builtin',builtin).locator('strong').dblclick()
 assert.equal((await r).status(),200);await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled();assert.equal(edits().length,before+1)
 assert.deepEqual(errors,[])
 console.log('PASS: real sidebar drag transformed placement; one CAS/undo/redo; fixed installed and embedded identity; Esc/external/article/switch/threshold cancellation; plus/double-click intact')
}finally{try{await browser?.close()}finally{if(server&&server.exitCode===null&&server.signalCode===null){const ended=once(server,'exit');server.kill();await ended.catch(()=>{})}await rm(tmp,{recursive:true,force:true})}}
