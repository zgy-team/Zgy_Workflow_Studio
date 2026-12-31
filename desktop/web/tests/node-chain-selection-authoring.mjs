// Real normal dist: transitive directed selection menu, not graph mutation.
// Synthetic diamond/fanout + disconnected branch/isolated node; real Python
// authoring, browser keyboard/mouse, audit of actual atomic workspace writes.
import assert from 'node:assert/strict'
import {spawn,execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-chain-selection-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),audit=join(tmp,'atomic.log')
const dist=resolve(process.env.STUDIO_CHAIN_DIST||join(root,'desktop/web/dist')),py=process.env.STUDIO_PYTHON||'python'
const dpr=Number(process.env.STUDIO_CHAIN_DPR||1);assert.ok([1,2].includes(dpr))
let server,browser,page
const requests=[],errors=[]
const file=id=>join(drafts,id,'workspace.json'),bytes=id=>readFile(file(id),'utf8'),disk=async id=>JSON.parse(await bytes(id))
const writes=async()=> (await readFile(audit,'utf8')).trim().split('\n').filter(Boolean)
const mutations=()=>requests.filter(r=>['edit','layout','undo','redo','gesture-commit','journal-commit'].includes(r.action))
const mark=async id=>({text:await bytes(id),writes:(await writes()).length,mutations:mutations().length,requests:requests.length})
const sorted=ids=>[...new Set(ids)].sort()
const snapshot=x=>({graph:x.graph,layout:x.layout})
const area=()=>page.locator('.viewport'),header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const menu=()=>page.getByRole('menu',{name:'节点操作'})
const up=()=>page.getByTestId('node-menu-select-upstream'),down=()=>page.getByTestId('node-menu-select-downstream')
const item=dir=>dir==='up'?up():down()
const selected=()=>page.locator('article[data-node-id][aria-selected="true"]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const camera=()=>area().evaluate(v=>({transform:v.querySelector('.workspace').style.transform,scrollLeft:v.scrollLeft,scrollTop:v.scrollTop}))
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
async function exact(ids){
 await page.waitForFunction(expected=>JSON.stringify([...document.querySelectorAll('article[data-node-id][aria-selected="true"]')].map(n=>n.dataset.nodeId).sort())===JSON.stringify(expected),sorted(ids))
 assert.deepEqual(await selected(),sorted(ids))
}
async function unchanged(id,before,{allowLoad=false}={}){
 await settle();assert.equal(await bytes(id),before.text);assert.equal((await writes()).length,before.writes);assert.equal(mutations().length,before.mutations)
 const extra=requests.slice(before.requests)
 if(!allowLoad)assert.deepEqual(extra,[],'selection should use current graph, not a server call')
 else assert.ok(extra.every(r=>['load','catalog'].includes(r.action)),JSON.stringify(extra))
}
async function seed(id,graph,layout={groups:[],notes:[]}){
 await mkdir(join(drafts,id),{recursive:true});await writeFile(file(id),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))
}
async function choose(ids){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']});await exact(ids);assert.equal(await area().evaluate(e=>e===document.activeElement),true)}
async function openRight(id){await header(id).click({button:'right'});await expect(menu()).toBeVisible();await expect(up()).toHaveText('选择上游链');await expect(down()).toHaveText('选择下游链')}
async function focusMenuItem(dir){
 const loc=item(dir);await expect(loc).toBeEnabled();await page.keyboard.press('Home')
 for(let i=0;i<12;i++){
   if(await loc.evaluate(e=>e===document.activeElement))return
   await page.keyboard.press('ArrowDown')
 }
 throw Error('native keyboard could not focus '+dir)
}
async function expand(id,dir,seeds,target,wanted,{keyboard=false}={}){
 await choose(seeds)
 const before=await mark(id),view=await camera()
 if(keyboard){await page.keyboard.press('Shift+F10');await expect(menu()).toBeVisible();await focusMenuItem(dir);await page.keyboard.press('Enter')}
 else {await openRight(target);await expect(item(dir)).toBeEnabled();await item(dir).click()}
 await expect(menu()).toBeHidden();await exact(wanted)
 assert.equal(await area().evaluate(e=>e===document.activeElement),true,'chain command restores canvas keyboard focus')
 const focused=(await disk(id)).graph.nodes.find(n=>n.id===target);assert.ok(focused)
 await expect(page.locator('.inspector .ref-label').first()).toHaveText(focused.ref)
 assert.deepEqual(await camera(),view,'selection expansion must not move camera or native scroll position')
 await unchanged(id,before)
}
async function disabled(id,target,dirs){
 await choose([target]);const before=await mark(id),view=await camera();await openRight(target)
 for(const dir of dirs)await expect(item(dir)).toBeDisabled()
 // Real keyboard navigation omits disabled native buttons.
 await page.keyboard.press('Home')
 for(let i=0;i<10;i++){for(const dir of dirs)assert.equal(await item(dir).evaluate(e=>e===document.activeElement),false);await page.keyboard.press('ArrowDown')}
 // Physical hit on a disabled native row must not activate. Native focus
 // can leave the menu and dismiss it; either way the selection stays exact.
 const loc=item(dirs[0]);await loc.scrollIntoViewIfNeeded();const r=await loc.boundingBox();assert.ok(r)
 const hit={x:r.x+r.width/2,y:r.y+r.height/2}
 assert.ok(await loc.evaluate((e,p)=>e.contains(document.elementFromPoint(p.x,p.y)),hit),'disabled button physically occluded')
 await page.mouse.click(hit.x,hit.y);await settle();await exact([target])
 if(await menu().count())await page.keyboard.press('Escape')
 await expect(menu()).toBeHidden();assert.deepEqual(await camera(),view);await unchanged(id,before)
}
async function open(name){await page.getByRole('button',{name}).click();await expect(page.locator('.templates button.active')).toContainText(name);await ready();await settle()}
async function fit(){await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()}
async function receipt(action,id,fn){
 const before=await mark(id),waiting=response(action);await fn();const res=await waiting;assert.equal(res.status(),200,await res.text())
 await ready();await settle();assert.equal(mutations().length,before.mutations+1);assert.deepEqual((await writes()).slice(before.writes),[id])
 const state=await res.json(),after=await disk(id);assert.deepEqual(snapshot(state),snapshot(after));return {state,after,request:res.request().postDataJSON()}
}
function expectedDelete(before,ids){
 const removed=new Set(ids)
 return {graph:{...before.graph,nodes:before.graph.nodes.filter(n=>!removed.has(n.id)),edges:before.graph.edges.filter(e=>!removed.has(e.source)&&!removed.has(e.target))},
  layout:{...before.layout,groups:before.layout.groups.map(g=>({...g,nodeIds:g.nodeIds.filter(n=>!removed.has(n))})).filter(g=>g.nodeIds.length)}}
}
try{
 const maya='maya-fbx',blender='blender-fbx'
 const base=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const positions={source:[0,0],output:[350,0],frames:[350,260],result:[740,120],source2:[0,560],frames2:[350,560],isolated:[740,560]}
 for(const n of base.nodes)[n.x,n.y]=positions[n.id]
 const clone=(source,id)=>({...structuredClone(base.nodes.find(n=>n.id===source)),id,x:positions[id][0],y:positions[id][1]})
 base.nodes.push(clone('source','source2'),clone('frames','frames2'),clone('output','isolated'))
 base.edges.push({source:'source2',output:'scene',target:'frames2',input:'scene'})
 const layout={groups:[{id:'main-part',title:'部分主链',nodeIds:['source','frames','result']},{id:'keep',title:'另一分支保留',nodeIds:['source2','frames2']}],notes:[{id:'note-safe',text:'链路选择不能修改注释',x:380,y:820}]}
 await seed(maya,base,layout)
 const blend=JSON.parse(await readFile(join(root,'workflow_studio/workflows/blender/blender-fbx/1.0.0/workflow.json'),'utf8'))
 for(const n of blend.nodes){const q={source:[0,0],output:[340,0],frames:[340,260],selection:[340,520],result:[740,260]}[n.id];[n.x,n.y]=q}
 await seed(blender,blend)
 const cameraTemplate=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-camera/1.0.0/workflow.json'),'utf8'))
 await seed('maya-camera',cameraTemplate)
 execFileSync(py,['-B','tests/web_composite_fixture.py',drafts,modules],{cwd:root})
 await writeFile(audit,'')
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.abspath(sys.argv[2])
def audit(event,args):
    if event=='os.rename' and isinstance(args[1],(str,bytes)):
        target=os.path.abspath(os.fsdecode(args[1]))
        if os.path.basename(target)=='workspace.json' and os.path.dirname(os.path.dirname(target))==base:
            with open(sys.argv[4],'a',encoding='utf8') as log: log.write(os.path.basename(os.path.dirname(target))+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print('http://127.0.0.1:%d/'%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 await page.goto(url);await expect(header('isolated')).toBeVisible();await ready();await settle()
 assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 for(const theme of ['黛青 · 扁平','国风 · 扁平','液态玻璃']){
   await page.getByRole('combobox',{name:'界面主题'}).click();const option=page.getByRole('option',{name:theme,exact:true})
   if(await option.getAttribute('aria-selected')==='true')await page.keyboard.press('Escape')
   else {const r=response('appearance-set');await option.click();assert.equal((await r).status(),200)}
   await fit()
   // Exact initial graph: source branches to output and frames; both share
   // result. Direction must not follow siblings, reverse edges, unrelated
   // source2/frames2 or isolated node. Starting node is always included.
   await expand(maya,'up',['output'],'output',['source','output'])
   await expand(maya,'down',['frames'],'frames',['frames','result'])
   await expand(maya,'up',['result'],'result',['source','output','frames','result'])
   await expand(maya,'down',['source'],'source',['source','output','frames','result'])
   // A selected context target preserves every seed in the union. Keyboard
   // invokes from actual canvas with focus set to the last selected seed.
   await expand(maya,'up',['output','frames2'],'output',['source','output','source2','frames2'])
   await expand(maya,'down',['frames','source2'],'source2',['frames','result','source2','frames2'],{keyboard:true})
   // An unselected right-click replaces the old seeds, not a hidden union.
   await choose(['source','frames2']);let stamp=await mark(maya),view=await camera()
   await openRight('result');await exact(['result']);await up().click();await exact(['source','output','frames','result'])
   assert.deepEqual(await camera(),view);await unchanged(maya,stamp)
   // Already-complete selection disables both additions, even when edges
   // exist internally. Right-click selected target does not collapse it.
   await openRight('source');await expect(up()).toBeDisabled();await expect(down()).toBeDisabled()
   await page.keyboard.press('Escape');await exact(['source','output','frames','result'])
   await unchanged(maya,stamp)
   await disabled(maya,'source',['up']);await disabled(maya,'result',['down']);await disabled(maya,'isolated',['up','down'])
   // Real native article Tab context starts from that focused node rather
   // than stale previous selected node. Then Enter executes chain action.
   await choose(['source']);await area().focus();let native=false
   for(let i=0;i<50;i++){await page.keyboard.press('Tab');native=await page.evaluate(()=>document.activeElement?.matches('article[data-node-id="output"]'));if(native)break}
   assert.equal(native,true,'native article focus not reached')
   stamp=await mark(maya);view=await camera();await page.keyboard.press('Shift+F10');await expect(menu()).toBeVisible();await exact(['output'])
   await focusMenuItem('up');await page.keyboard.press('Enter');await exact(['source','output']);await expect(menu()).toBeHidden()
   assert.deepEqual(await camera(),view);await unchanged(maya,stamp)
   // Escape without invoking leaves the context selection, not a graph edit.
   await choose(['frames','source2']);stamp=await mark(maya);view=await camera();await openRight('frames');await page.keyboard.press('Escape')
   await exact(['frames','source2']);assert.deepEqual(await camera(),view);await unchanged(maya,stamp)
   console.log('PASS real directed selection under',theme,'DPR',dpr)
 }
 // F remains explicitly user-triggered after a chain action. Chain itself
 // has not changed camera, writes or selection ordering.
 await fit();await expand(maya,'down',['frames'],'frames',['frames','result'])
 let stamp=await mark(maya),view=await camera()
 await page.keyboard.press('f');await settle();assert.notDeepEqual(await camera(),view);await exact(['frames','result']);await unchanged(maya,stamp)
 // Del only deletes the actual selected upstream closure in one CAS,
 // including its incident links, never the main siblings or other branch.
 await fit();await expand(maya,'up',['output'],'output',['source','output'])
 const old=await disk(maya),removed=await receipt('edit',maya,()=>page.keyboard.press('Delete'))
 assert.equal(removed.request.operations.length,1);assert.equal(removed.request.operations[0].kind,'remove-many')
 assert.deepEqual(sorted(removed.request.operations[0].ids),['output','source'])
 assert.deepEqual(snapshot(removed.after),expectedDelete(snapshot(old),['source','output']))
 assert.deepEqual(removed.after.graph.nodes.map(n=>n.id).sort(),['frames','frames2','isolated','result','source2'])
 const undone=await receipt('undo',maya,()=>page.getByRole('button',{name:'撤销',exact:true}).click());assert.deepEqual(snapshot(undone.after),snapshot(old))
 // Opening a chain menu then choosing another workspace cannot apply its
 // captured scope/selection. Both workspaces stay byte-identical.
 await fit();await choose(['source']);const priorMaya=await mark(maya),priorCamera=await mark('maya-camera');await openRight('source')
 await open(/镜头拍屏/);await expect(menu()).toBeHidden();await unchanged(maya,priorMaya,{allowLoad:true});await unchanged('maya-camera',priorCamera,{allowLoad:true})
 // Blender uses its own actual current-graph topology, same IDs are not
 // stale Maya catalog results. New source-selection branch is included.
 await page.getByRole('combobox',{name:'制作软件'}).click();await page.getByRole('option',{name:'Blender',exact:true}).click()
 await expect(page.locator('.templates button.active')).toContainText(/选中对象导出 FBX/);await ready();await settle();await fit()
 const blenderStart=await mark(blender)
 await expand(blender,'down',['source'],'source',['source','output','frames','selection','result'])
 await expand(blender,'up',['selection'],'selection',['source','selection'])
 await unchanged(blender,blenderStart)
 // Readonly nested composite keeps existing no mutation-menu behavior.
 await page.getByRole('combobox',{name:'制作软件'}).click();await page.getByRole('option',{name:'Maya',exact:true}).click();await ready();await open(/精确模型导出 ABC/)
 const ro=await mark('maya-abc')
 await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').click({button:'right'})
 await expect(menu()).toBeVisible();await page.getByTestId('node-menu-open').click()
 await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible()
 await page.locator('article[data-node-id] .zgy-gnode__header').first().click({button:'right'});await expect(menu()).toBeHidden()
 await page.keyboard.press('Shift+F10');await expect(menu()).toBeHidden()
 await page.getByRole('button',{name:'返回上一级'}).click();await settle()
 // Composite inspect is a read, not a chain/menu write.
 assert.equal(await bytes('maya-abc'),ro.text);assert.equal((await writes()).length,ro.writes);assert.equal(mutations().length,ro.mutations)
 assert.deepEqual(errors,[]);console.log('PASS chain selection direction, union, disabled, native keyboard, no-write, exact Del/undo, workspace/DCC/readonly')
}finally{
 await browser?.close()
 if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(tmp,{recursive:true,force:true})
}
