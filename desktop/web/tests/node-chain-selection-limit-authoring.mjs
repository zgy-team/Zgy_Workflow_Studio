// Real normal production bundle: exact maximum authoring graph closure.
// Only synthetic local draft data; never preflight or launch/execute DCC.
// The Python fixture uses the actual GraphWorkflow validator and GraphAuthoring
// checkpoint before exposing a loopback server; 128 nodes, 127 typed edges.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-chain-limit-'))
const drafts=join(tmp,'drafts'),draft=join(drafts,'maya-fbx','workspace.json'),audit=join(tmp,'audit.log')
const dist=resolve(process.env.STUDIO_CHAIN_DIST||join(root,'desktop/web/dist'))
let server,browser,page
const requests=[],errors=[]
const raw=()=>readFile(draft,'utf8'),disk=async()=>JSON.parse(await raw()),writes=async()=>(await readFile(audit,'utf8')).length
const snapshot=x=>({graph:x.graph,layout:x.layout})
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const selected=()=>page.locator('article[data-node-id][aria-selected="true"]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
const camera=()=>page.locator('.viewport').evaluate(v=>({transform:v.querySelector('.workspace').style.transform,scrollLeft:v.scrollLeft,scrollTop:v.scrollTop}))
const ids=Array.from({length:128},(_,i)=>'chain'+String(i).padStart(3,'0'))
const tail=ids.at(-1)
try{
 await writeFile(audit,'')
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from pathlib import Path
from launch_web_studio import server_for
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import MAX_STEPS
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.authoring.layout import validate_layout

drafts=Path(sys.argv[2]);modules=Path(sys.argv[3]);ids=['chain%03d'%i for i in range(128)]
assert MAX_STEPS==128
nodes=[]
for i,id in enumerate(ids):
    ref='builtin.maya.scene.source@1.0.0' if i==0 else 'builtin.context.output@1.0.0' if i==127 else 'builtin.maya.scene.reference-swap@1.1.0'
    params={'host':'maya','source':''} if i==0 else {}
    nodes.append(dict(id=id,ref=ref,params=params,x=(i%12)*302,y=(i//12)*235))
edges=[dict(source=ids[i],output='scene',target=ids[i+1],input='scene') for i in range(127)]
graph=GraphWorkflow.parse(dict(schema=2,name='合法128节点链选择基准',nodes=nodes,edges=edges,composites=[])).document()
assert len(graph['nodes'])==MAX_STEPS and len(graph['edges'])==127 and len(graph['edges'])<=MAX_STEPS*8
layout=validate_layout(dict(groups=[dict(id='group_all',title='完整合法链',nodeIds=ids)],notes=[dict(id='note_safe',text='非节点注释必须保留',x=610,y=2470)]),ids)
store=AuthoringStore(drafts/'maya-fbx')
store.load()
store.save(dict(schema=3,graph=graph,executables={},pending=None,generation='0'*32,undo=[],redo=[],layout=layout))
# Real API validates/loads the exact max-size graph; nothing executes.
service=GraphAuthoring(drafts,module_directory=modules)
state=service.dispatch(dict(api=1,action='load',workspace='maya-fbx'))
assert state['graph']==graph and state['layout']==layout
target=os.path.abspath(drafts/'maya-fbx'/'workspace.json')
def audit(event,args):
    if event=='os.rename' and isinstance(args[1],(str,bytes)) and os.path.abspath(os.fsdecode(args[1]))==target:
        with open(sys.argv[4],'ab') as out:out.write(b'1')
sys.addaudithook(audit)
s=server_for(sys.argv[1],drafts,module_directory=modules)
print('http://127.0.0.1:%d/'%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,join(tmp,'modules'),audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('real fixture timeout')),30000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',code=>{clearTimeout(timer);no(Error('fixture exit '+code))})})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:Number(process.env.STUDIO_CHAIN_DPR||1)});page.setDefaultTimeout(30000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 const loading=response('load');await page.goto(url);const initial=await loading;assert.equal(initial.status(),200);const loaded=await initial.json()
 assert.equal(loaded.graph.nodes.length,128);assert.equal(loaded.graph.edges.length,127)
 await expect(page.locator('article[data-node-id]')).toHaveCount(128);await expect(page.locator('.zgy-gedge')).toHaveCount(127);await ready();await settle()
 const original=await disk(),before=await raw();assert.deepEqual(snapshot(original),snapshot(loaded));assert.equal(await writes(),0)
 // Tail must be genuinely visible. No Playwright auto-scroll or synthetic
 // context event: use actual hit-tested native header coordinate.
 const header=page.locator('article[data-node-id="'+tail+'"] .zgy-gnode__header'),r=await header.boundingBox();assert.ok(r)
 const p={x:Math.round(r.x+r.width*.38),y:Math.round(r.y+r.height*.5)}
 assert.ok(await header.evaluate((e,p)=>e.contains(document.elementFromPoint(p.x,p.y)),p),'max-chain tail not a real visible target')
 await page.mouse.click(p.x,p.y);await expect(page.locator('article[data-node-id][aria-selected="true"]')).toHaveCount(1);assert.deepEqual(await selected(),[tail])
 const focus=await page.locator('.inspector .ref-label').first().textContent(),view=await camera(),startRequests=requests.length
 assert.equal(focus,'builtin.context.output@1.0.0')
 await page.mouse.click(p.x,p.y,{button:'right'});await expect(page.getByRole('menu',{name:'节点操作'})).toBeVisible()
 const upstream=page.getByTestId('node-menu-select-upstream')
 await expect(upstream).toBeEnabled();await expect(page.getByTestId('node-menu-select-downstream')).toBeDisabled()
 const u=await upstream.boundingBox();assert.ok(u);const q={x:Math.round(u.x+u.width/2),y:Math.round(u.y+u.height/2)}
 assert.ok(await upstream.evaluate((e,q)=>e.contains(document.elementFromPoint(q.x,q.y)),q),'upstream row not real hit')
 await page.mouse.click(q.x,q.y);await expect(page.getByRole('menu',{name:'节点操作'})).toBeHidden()
 await expect(page.locator('article[data-node-id][aria-selected="true"]')).toHaveCount(128);assert.deepEqual(await selected(),ids)
 assert.equal(await page.locator('.inspector .ref-label').first().textContent(),focus)
 assert.equal(await page.locator('.viewport').evaluate(e=>e===document.activeElement),true)
 await settle();assert.deepEqual(await camera(),view);assert.equal(await raw(),before);assert.equal(await writes(),0);assert.deepEqual(requests.slice(startRequests),[])
 // Native Del acts on the exact 128 visible selection as one remove-many.
 const saving=response('edit');await page.keyboard.press('Delete');const removed=await saving;assert.equal(removed.status(),200,await removed.text())
 const op=removed.request().postDataJSON().operations;assert.equal(op.length,1);assert.equal(op[0].kind,'remove-many')
 assert.equal(op[0].ids.length,128);assert.deepEqual([...op[0].ids].sort(),ids)
 await ready();await settle();const empty=await disk()
 assert.equal(await writes(),1);assert.deepEqual(empty.graph.nodes,[]);assert.deepEqual(empty.graph.edges,[]);assert.deepEqual(empty.layout.groups,[]);assert.deepEqual(empty.layout.notes,original.layout.notes)
 await expect(page.locator('article[data-node-id]')).toHaveCount(0);await expect(page.locator('.zgy-gedge')).toHaveCount(0)
 const undoing=response('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();const undo=await undoing;assert.equal(undo.status(),200,await undo.text())
 await ready();await settle();assert.equal(await writes(),2)
 const restored=await disk();assert.deepEqual(snapshot(restored),snapshot(original));assert.deepEqual(snapshot(await undo.json()),snapshot(original))
 await expect(page.locator('article[data-node-id]')).toHaveCount(128);await expect(page.locator('.zgy-gedge')).toHaveCount(127)
 assert.deepEqual(requests.slice(startRequests).filter(r=>['edit','layout','gesture-commit','undo','redo'].includes(r.action)),[removed.request().postDataJSON(),undo.request().postDataJSON()])
 assert.deepEqual(errors,[])
 console.log('PASS: real validated 128-node typed chain upstream selection, exact tail inspector and zero write, one max remove-many CAS/undo retaining note')
}finally{
 await browser?.close()
 if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(tmp,{recursive:true,force:true})
}
