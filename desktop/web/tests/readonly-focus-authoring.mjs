// Real native F framing / read-only nested view, isolated workspaces and API.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),temp=await mkdtemp(join(tmpdir(),'studio-focus-readonly-')),dpr=Number(process.env.STUDIO_READONLY_FOCUS_DPR||1)
assert.ok([1,2].includes(dpr))
const drafts=join(temp,'drafts'),modules=join(temp,'modules'),dist=resolve(process.env.STUDIO_READONLY_FOCUS_DIST||join(root,'desktop/web/dist')),audit=join(temp,'writes.log')
let server,browser,page,requests=[],errors=[]
const file=id=>join(drafts,id,'workspace.json'),bytes=id=>readFile(file(id),'utf8')
const writes=async()=> (await readFile(audit,'utf8')).trim().split('\n').filter(Boolean)
const settled=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const area=()=>page.locator('.viewport'),article=id=>page.locator('article[data-node-id="'+id+'"]'),header=id=>article(id).locator('.zgy-gnode__header')
const selection=()=>page.locator('article[aria-selected=true]').evaluateAll(es=>es.map(e=>e.dataset.nodeId).sort())
const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrixReadOnly(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
const focus=()=>page.evaluate(()=>{const e=document.activeElement;return {tag:e?.tagName??null,cls:e?.getAttribute('class')??null,node:e?.closest('article[data-node-id]')?.dataset.nodeId??null,viewport:e===document.querySelector('.viewport'),text:e?.matches('button')?e.textContent:null}})
const button=name=>page.getByRole('button',{name,exact:true})
const key='__STUDIO_READONLY_FOCUS_NATIVE_DIAGNOSTIC__',outcomes=[]
async function ready(){await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled();await settled()}
async function selected(ids){await page.waitForFunction(x=>JSON.stringify([...document.querySelectorAll('article[aria-selected=true]')].map(e=>e.dataset.nodeId).sort())===JSON.stringify(x),[...ids].sort());assert.deepEqual(await selection(),[...ids].sort())}
async function checkpoint(){return {abc:await bytes('maya-abc'),fbx:await bytes('maya-fbx'),requests:requests.length,writes:await writes(),camera:await camera(),selection:await selection()}}
async function unchanged(b,{view=true}={}){await settled();assert.equal(await bytes('maya-abc'),b.abc);assert.equal(await bytes('maya-fbx'),b.fbx);assert.equal(requests.length,b.requests);assert.deepEqual(await writes(),b.writes);if(view){assert.deepEqual(await camera(),b.camera);assert.deepEqual(await selection(),b.selection)}}
async function geometry(id){return {camera:await camera(),selection:await selection(),focus:await focus(),node:await article(id).boundingBox(),view:await area().boundingBox()}}
function centerDelta(g){assert.ok(g.node&&g.view);return {x:g.node.x+g.node.width/2-g.view.x-g.view.width/2,y:g.node.y+g.node.height/2-g.view.y-g.view.height/2}}
const centered=g=>{const d=centerDelta(g);return Math.abs(d.x)<1.5&&Math.abs(d.y)<1.5}
async function findNode(id){
 await area().focus();await page.keyboard.press('Control+f')
 const find=page.getByRole('search',{name:'查找当前画布节点'}),search=page.getByRole('combobox',{name:'查找已有节点'})
 await expect(find).toBeVisible();await expect(search).toBeFocused()
 await search.fill(id);await expect(page.locator('[data-find-node="'+id+'"]')).toBeVisible()
 await page.keyboard.press('Enter');await expect(find).toBeHidden();await selected([id]);await expect(area()).toBeFocused();await settled()
 assert(centered(await geometry(id)),'existing current-layer find centers real node')
}
async function pan(){
 const b=await checkpoint(),v=await area().boundingBox()
 const p={x:v.x+v.width/2,y:v.y+v.height/2}
 await page.mouse.move(p.x,p.y);await page.mouse.down({button:'middle'});await page.mouse.move(p.x+43,p.y+19,{steps:4});await page.mouse.up({button:'middle'});await settled()
 const a=await camera();assert(Math.abs(a.x-b.camera.x-43)<1);assert(Math.abs(a.y-b.camera.y-19)<1);assert.equal(a.z,b.camera.z)
 await unchanged(b,{view:false});assert.deepEqual(await selection(),b.selection)
}
async function frameCase(id,label,{main=false,direct=false}={}){
 await findNode(id);await pan()
 if(direct){
   // Focus a real toolbar button without activation, then click the
   // actual visible header; do not force canvas focus before native F.
   await button('适应画布').focus()
   await header(id).click();await selected([id]);await settled()
 }else await area().focus()
 const b=await checkpoint(),before=await geometry(id)
 assert(!centered(before),'real node must be offset before pressing F')
 await page.evaluate(k=>window[k].length=0,key)
 await page.keyboard.press('f');await settled()
 const after=await geometry(id),events=await page.evaluate(k=>window[k].slice(),key)
 const down=events.find(e=>e.type==='keydown'&&e.key==='f')
 assert(down?.trusted&&!down.ctrl&&!down.shift&&!down.alt&&!down.meta&&!down.repeat,'native unmodified F')
 assert.deepEqual(after.selection,[id]);await unchanged(b,{view:false})
 const result={label,id,dpr,main,direct,before,after,deltaBefore:centerDelta(before),deltaAfter:centerDelta(after),centered:centered(after),cameraChanged:JSON.stringify(before.camera)!==JSON.stringify(after.camera),events,zeroAPI:true,zeroWrites:true,rawWorkspaceHistoryEqual:true}
 console.log('READONLY_FOCUS_NATIVE '+JSON.stringify(result))
 if(main||process.env.STUDIO_READONLY_FOCUS_EXPECT_FRAME==='1')assert(result.centered&&result.cameraChanged,label+' F must center selected actual node')
 outcomes.push(result)
}
async function readonlyMutations(id,label){
 await area().focus();await selected([id]);const b=await checkpoint(),g=await geometry(id)
 await page.evaluate(k=>window[k].length=0,key)
 for(const k of ['Delete','ArrowRight','Control+d','Control+z','Control+y','Control+c','Control+v'])await page.keyboard.press(k)
 await page.waitForTimeout(350);await unchanged(b);assert.deepEqual(await geometry(id),g)
 const events=await page.evaluate(k=>window[k].slice(),key)
 assert(['Delete','ArrowRight','d','z','y','c','v'].every(k=>events.some(e=>e.type==='keydown'&&e.trusted&&e.key.toLowerCase()===k.toLowerCase())),'all mutating keys real')
 console.log('READONLY_FOCUS_MUTATION_CONTROL '+JSON.stringify({label,id,events,zeroAPI:true,zeroWrites:true,rawWorkspaceHistoryEqual:true}))
}
async function seed(id,graph){await mkdir(join(drafts,id),{recursive:true});await writeFile(file(id),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))}
try{
 const example=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 await seed('maya-fbx',example)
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
 const url=await new Promise((res,rej)=>{const timer=setTimeout(()=>rej(Error('server timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);res(m[0])}});server.once('exit',rej);server.once('error',rej)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1680,height:980},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 await page.addInitScript(k=>{const rows=window[k]=[];for(const type of ['keydown','keyup'])window.addEventListener(type,e=>{const t=e.target,a=document.activeElement;rows.push({type,trusted:e.isTrusted,key:e.key,ctrl:e.ctrlKey,shift:e.shiftKey,alt:e.altKey,meta:e.metaKey,repeat:e.repeat,target:t?.tagName??null,targetNode:t?.closest?.('article[data-node-id]')?.dataset.nodeId??null,targetViewport:t===document.querySelector('.viewport'),active:a?.tagName??null,activeNode:a?.closest?.('article[data-node-id]')?.dataset.nodeId??null,activeViewport:a===document.querySelector('.viewport')})},{capture:true,passive:true})},key)
 page.on('request',r=>{if(new URL(r.url()).pathname.startsWith('/api/')){const p=r.method()==='POST'?r.postDataJSON():null;requests.push({path:new URL(r.url()).pathname,action:p?.action??null,method:r.method()})}})
 page.on('pageerror',e=>errors.push(e.message))
 await page.goto(url);await ready();await article('source').waitFor({state:'visible'});assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 await frameCase('source','editable root F positive',{main:true})
 await page.getByRole('button',{name:/精确模型导出 ABC/}).click();await expect(page.locator('.templates button.active')).toContainText(/精确模型导出 ABC/);await ready()
 const outer=page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header')
 await outer.click();await settled();const parent=await checkpoint()
 await outer.dblclick();await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible();await settled()
 assert.equal(await bytes('maya-abc'),parent.abc);assert.equal(await bytes('maya-fbx'),parent.fbx);assert.deepEqual(await writes(),parent.writes)
 assert.deepEqual(requests.slice(parent.requests).map(r=>r.action),['inspect'])
 const ids=await page.locator('article[data-node-id]').evaluateAll(es=>es.map(e=>e.dataset.nodeId));assert(ids.length>0)
 const id=ids.at(-1)
 await frameCase(id,'read-only level 1 Ctrl+F Enter then native F')
 await frameCase(id,'read-only level 1 direct header click then native F',{direct:true})
 await readonlyMutations(id,'level1')
 const first=ids[0];await findNode(first);const childParent=await checkpoint()
 await header(first).dblclick();await expect(page.getByText(/复合节点内部 · 第 2 层 · 只读/)).toBeVisible();await settled()
 assert.equal(await bytes('maya-abc'),childParent.abc);assert.deepEqual(await writes(),childParent.writes)
 assert.deepEqual(requests.slice(childParent.requests).map(r=>r.action),['inspect'])
 const leaves=await page.locator('article[data-node-id]').evaluateAll(es=>es.map(e=>e.dataset.nodeId));assert(leaves.length>0)
 const leaf=leaves.at(-1)
 await frameCase(leaf,'read-only level 2 Ctrl+F Enter then native F')
 await frameCase(leaf,'read-only level 2 direct header click then native F',{direct:true})
 await readonlyMutations(leaf,'level2')
 const leafEnd=await checkpoint();await button('返回上一级').click();await settled()
 await unchanged(leafEnd,{view:false});assert.deepEqual(await camera(),childParent.camera);assert.deepEqual(await selection(),childParent.selection)
 const childEnd=await checkpoint();await button('返回上一级').click();await settled()
 await unchanged(childEnd,{view:false});assert.deepEqual(await camera(),parent.camera);assert.deepEqual(await selection(),parent.selection)
 assert.equal(await bytes('maya-abc'),parent.abc);assert.equal(await bytes('maya-fbx'),parent.fbx);assert.deepEqual(await writes(),parent.writes)
 assert.deepEqual(errors,[])
 console.log('READONLY_FOCUS_SUMMARY '+JSON.stringify({dpr,browser:browser.version(),actualRootPositive:outcomes[0],readonly:outcomes.slice(1).map(o=>({label:o.label,centered:o.centered,cameraChanged:o.cameraChanged,beforeFocus:o.before.focus,afterFocus:o.after.focus})),bothParentViewsRestored:true,zeroWrites:true}))
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done.catch(()=>{})}await rm(temp,{force:true,recursive:true})}
