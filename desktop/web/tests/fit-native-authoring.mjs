// Native pointer/keyboard focus mode against actual loopback authoring state.
// No DCC execution, synthetic scene only. Responsive and geometry invariants.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=resolve(fileURLToPath(new URL('../../../',import.meta.url))),dist=resolve(process.env.STUDIO_BENCH_DIST||join(root,'desktop/web/dist'))
const tmp=await mkdtemp(join(tmpdir(),'studio-canvas-focus-')),drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),audit=join(tmp,'writes.log')
const keys=['source','output','target','input'],selector=e=>keys.map(k=>'[data-edge-'+k+'="'+e[k]+'"]').join('')
let server,browser,page
const requests=[],errors=[]
const raw=id=>readFile(join(drafts,id,'workspace.json'),'utf8'),disk=async id=>JSON.parse(await raw(id)),writes=async()=> (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const area=()=>page.locator('.viewport'),toggle=()=>page.getByTestId('canvas-focus-toggle'),node=id=>page.locator('article[data-node-id="'+id+'"]'),header=id=>node(id).locator('.zgy-gnode__header'),line=e=>page.locator(selector(e)),port=(id,dir,name)=>node(id).locator('[data-port-direction="'+dir+'"][data-port-id="'+name+'"] button'),library=()=>page.locator('.workbench>.library'),inspector=()=>page.locator('.workbench>.inspector')
const selected=()=>page.locator('article[aria-selected=true]').evaluateAll(es=>es.map(e=>e.dataset.nodeId).sort())
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrix(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
const near=(a,b,t=1)=>assert.ok(Math.abs(a-b)<=t,JSON.stringify({a,b,t}))
async function view(){const [r,c]=await Promise.all([area().boundingBox(),camera()]);assert(r);return {r,c,world:{x:(r.width/2-c.x)/c.z,y:(r.height/2-c.y)/c.z}}}
async function sameCenter(a,b){near(a.c.z,b.c.z,.0001);near(a.world.x,b.world.x,1/a.c.z);near(a.world.y,b.world.y,1/a.c.z)}
async function ready(){await expect(page.getByRole('button',{name:'刷新模块库'})).toBeAttached();await page.waitForFunction(()=>!document.querySelector('.topbar [aria-label="制作软件"]')?.disabled);await settle()}
async function select(ids){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']});await settle();assert.deepEqual(await selected(),[...ids].sort())}
async function snap(id='maya-fbx'){return {id,raw:await raw(id),w:await writes(),q:requests.length,s:await selected(),edge:await page.locator('.zgy-gedge--selected').count()}}
async function unchanged(s,{reads=[],selection=true}={}){await settle();assert.equal(await raw(s.id),s.raw);assert.deepEqual(await writes(),s.w);assert.deepEqual(requests.slice(s.q).map(r=>r.action),reads);if(selection){assert.deepEqual(await selected(),s.s);assert.equal(await page.locator('.zgy-gedge--selected').count(),s.edge)}}
async function seed(id,graph,layout={groups:[],notes:[]}){await mkdir(join(drafts,id),{recursive:true});await writeFile(join(drafts,id,'workspace.json'),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))}
async function fit(){await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()}
async function zoomTo(z){const v=await area().boundingBox(),p={x:v.x+18,y:v.y+18};await page.mouse.move(p.x,p.y);if(z!==1){await page.mouse.wheel(0,z===.25?20000:-20000);await settle()}else{let sensitivity=.0015;for(let i=0;i<4;i++){const before=(await camera()).z;if(Math.abs(before-z)<=.002)break;const delta=-Math.log(z/before)/sensitivity;await page.mouse.wheel(0,delta);await settle();const after=(await camera()).z;if(after!==before)sensitivity=Math.abs(Math.log(after/before)/delta)}}near((await camera()).z,z,z===1?.002:.0001)}

const strict=process.env.STUDIO_FIT_EXPECT_TRANSLATION==='1',annotationCases=process.env.STUDIO_FIT_ANNOTATIONS==='1'
async function geom(){return area().evaluate(v=>{
 const b=v.getBoundingClientRect(),root=v.querySelector('.workspace'),m=new DOMMatrix(getComputedStyle(root).transform)
 const rect=e=>{const r=e.getBoundingClientRect();return{x:r.left-b.left,y:r.top-b.top,w:r.width,h:r.height}}
 const nodes=[...root.querySelectorAll('article[data-node-id]')].map(e=>({id:e.dataset.nodeId,...rect(e)}))
 const rs=[...nodes,...[...root.querySelectorAll('.visual-group,.canvas-note')].map(rect)]
 const bounds=rs.length?{left:Math.min(...rs.map(r=>r.x)),top:Math.min(...rs.map(r=>r.y)),right:Math.max(...rs.map(r=>r.x+r.w)),bottom:Math.max(...rs.map(r=>r.y+r.h))}:null
 return {w:b.width,h:b.height,camera:{x:m.e,y:m.f,z:m.a},nodes,bounds,visible:!!bounds&&bounds.left>=-2&&bounds.top>=-2&&bounds.right<=b.width+2&&bounds.bottom<=b.height+2}
})}
async function fitOnly(id,label){const s=await snap(id),before=await geom();await fit();const after=await geom();await unchanged(s);assert(Object.values(after.camera).every(Number.isFinite));console.log(JSON.stringify({label,before,after,apiDelta:requests.length-s.q,casDelta:(await writes()).length-s.w.length}));return after}
async function pan(sign){
 const v=await area().boundingBox(),p={x:v.x+v.width*.80,y:v.y+v.height*.80},q={x:v.x+v.width*.15,y:v.y+v.height*.15},[from,to]=sign>0?[p,q]:[q,p],old=await camera()
 for(let i=0;i<5;i++){await page.mouse.move(from.x,from.y);await page.mouse.down({button:'middle'});await page.mouse.move(to.x,to.y,{steps:5});await page.mouse.up({button:'middle'});await settle()}
 const after=await camera();assert(sign*(old.x-after.x)>v.width&&sign*(old.y-after.y)>v.height,'actual native pan')
}
async function key(k){await area().focus();await page.keyboard.press(k)}
async function paste(token,source,copyIds,sign){
 const id='maya-blank',before=await disk(id),w=(await writes()).length,n=requests.length
 await zoomTo(.25);await pan(sign)
 const v=await area().boundingBox(),m=await camera(),p={x:v.x+v.width*.50,y:v.y+v.height*.50}
 const expected={x:Math.round((p.x-v.x-m.x)/m.z),y:Math.round((p.y-v.y-m.y)/m.z)}
 assert(sign*expected.x>4000&&sign*expected.y>2000,'native far-world paste')
 await page.mouse.move(p.x,p.y);const wait=response('clipboard-paste');await key('Control+v');const r=await wait;assert.equal(r.status(),200,await r.text());const req=r.request().postDataJSON(),receipt=await r.json();await ready()
 assert.equal(req.clipboardToken,token);assert.deepEqual({x:req.x,y:req.y},expected);assert.deepEqual(receipt.pastedIds,req.newIds);assert.deepEqual(await selected(),[...req.newIds].sort())
 const after=await disk(id),map=Object.fromEntries(copyIds.map((id,i)=>[id,req.newIds[i]]))
 assert.equal(after.graph.nodes.length,before.graph.nodes.length+source.nodes.length);assert.equal(after.graph.edges.length,before.graph.edges.length+source.edges.length)
 assert.equal(after.undo.length,before.undo.length+1);assert.deepEqual((await writes()).slice(w),[id]);assert.equal(requests.slice(n).filter(r=>r.action==='clipboard-paste').length,1)
 for(const o of source.nodes){const a=after.graph.nodes.find(n=>n.id===map[o.id]);assert(a);assert.equal(a.ref,o.ref);assert.deepEqual(a.params,o.params);assert.equal(a.x-o.x,req.x);assert.equal(a.y-o.y,req.y)}
 const edgeKey=e=>JSON.stringify([e.source,e.output,e.target,e.input])
 const newEdges=after.graph.edges.filter(e=>req.newIds.includes(e.source)&&req.newIds.includes(e.target))
 assert.deepEqual(newEdges.map(edgeKey).sort(),source.edges.map(e=>edgeKey({...e,source:map[e.source],target:map[e.target]})).sort())
 console.log(JSON.stringify({label:'native-paste',sign,expected,ids:req.newIds,undo:after.undo.length,cas:1}));return map
}
async function open(name){await page.locator('.templates').getByRole('button',{name}).click();await expect(page.locator('.templates button.active')).toContainText(name);await ready()}
function compare(a,b,ids){
 near(a.w,b.w,2);near(a.h,b.h,2)
 const delta=a.nodes.map(n=>{const t=b.nodes.find(x=>x.id===ids[n.id]);assert(t);return{id:n.id,x:t.x-n.x,y:t.y-n.y,w:t.w-n.w,h:t.h-n.h}})
 return {sameZoom:Math.abs(a.camera.z-b.camera.z)<=.0001,sameCenter:['left','right','top','bottom'].every(k=>Math.abs(a.bounds[k]-b.bounds[k])<=2),sameNodes:delta.every(d=>['x','y','w','h'].every(k=>Math.abs(d[k])<=2)),visible:b.visible,delta}
}
// In unclamped axes and oversized axes alike use the pre-existing conservative
// fit dimensions (248 x max(210,height)), not the actual shorter article DOM.
// This fixture has no groups, hence no nodeHeights inputs and 210 is exact.
function modelCenter(g,model){
 const minX=Math.min(...model.nodes.map(n=>n.x)),maxX=Math.max(...model.nodes.map(n=>n.x+248))
 const minY=Math.min(...model.nodes.map(n=>n.y)),maxY=Math.max(...model.nodes.map(n=>n.y+210))
 const {x,y,z}=g.camera
 return {dx:x+(minX+maxX)*z/2-g.w/2,dy:y+(minY+maxY)*z/2-g.h/2,
   world:{minX,minY,maxX,maxY},overflow:{x:(maxX-minX)*z-g.w,y:(maxY-minY)*z-g.h}}
}
async function loadUI(id,fn){
 const next=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a&&r.request().postDataJSON()?.workspace===id)
 const [load,catalog]=await Promise.all([next('load'),next('catalog'),fn()])
 assert.equal(load.status(),200,await load.text());assert.equal(catalog.status(),200,await catalog.text());await ready();await settle()
}
async function implicit(origin,ids,mode){
 const id='maya-blank',s=await snap(id),source=await snap('maya-fbx')
 // Disturb the previous fit by an actual wheel so the reset is observable
 // even if the preceding explicit fit already gave the right camera.
 const v=await area().boundingBox();await page.mouse.move(v.x+20,v.y+20);await page.mouse.wheel(0,-240);await settle()
 const before=await geom()
 if(mode==='reload')await loadUI(id,()=>page.getByRole('button',{name:'重新读取',exact:true}).click())
 else{await loadUI('maya-fbx',()=>open(/场景导出 FBX/));await loadUI(id,()=>open(/空白工作流/))}
 const after=await geom(),actions=requests.slice(s.q).map(x=>x.action)
 assert.deepEqual(actions,mode==='reload'?['load','catalog']:['load','catalog','load','catalog'])
 assert.equal(await raw(id),s.raw);assert.equal(await raw('maya-fbx'),source.raw);assert.deepEqual(await writes(),s.w)
 await expect(page.locator('article[data-node-id]')).toHaveCount(origin.nodes.length)
 assert.equal(await page.locator('svg.wires .zgy-gedge').count(),5)
 const result=compare(origin,after,ids);console.log(JSON.stringify({label:'implicit-'+mode,before,after,actions,casDelta:0,selectionBefore:s.s,selectionAfter:await selected(),...result}))
 return result
}
try{
 const model=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 await seed('maya-fbx',model);await seed('maya-blank',{schema:2,name:'空白工作流',nodes:[],edges:[],composites:[]})
 if(annotationCases){
   // Static synthetic documents (NOT UI-created). Production load, rendering
   // and Fit are still exercised; separate opt-in from the native clipboard.
   const note={id:'far_note',text:'远离原点注释',x:20000,y:12000}
   await seed('maya-report',{schema:2,name:'场景检查报告',nodes:[],edges:[],composites:[]},{groups:[],notes:[note]})
   const groupModel=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-camera/1.0.0/workflow.json'),'utf8'))
   for(const n of groupModel.nodes){n.x+=20000;n.y+=12000}
   await seed('maya-camera',groupModel,{groups:[{id:'far_group',title:'远离原点分组',nodeIds:groupModel.nodes.map(n=>n.id)}],notes:[{...note,x:21130,y:12400}]})
 }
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
 const url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('server timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',()=>no(Error('early exit')))})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const dpr=Number(process.env.STUDIO_FIT_DPR||1);assert([1,2].includes(dpr));page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(e.message))

 await page.goto(url);await ready();await expect(page.locator('article[data-node-id]')).toHaveCount(4);await expect(page.locator('svg.wires .zgy-gedge')).toHaveCount(5)
 await key('Control+a');assert.deepEqual(await selected(),model.nodes.map(n=>n.id).sort())
 const origin=await fitOnly('maya-fbx','origin-fit');assert(origin.visible);assert(origin.camera.z>.25)
 const beforeCopy=await snap(),copy=response('clipboard-copy');await key('Control+c');const cr=await copy;assert.equal(cr.status(),200);const token=(await cr.json()).clipboardToken,copyIds=cr.request().postDataJSON().ids;assert(token);await ready()
 assert.equal(await raw('maya-fbx'),beforeCopy.raw);assert.deepEqual(await writes(),beforeCopy.w)
 await open(/空白工作流/);await expect(page.locator('article[data-node-id]')).toHaveCount(0);await fitOnly('maya-blank','empty-start')
 const results=[]
 for(const sign of [1,-1]){
   const ids=await paste(token,model,copyIds,sign)
   const b=await fitOnly('maya-blank',sign===1?'native-positive-fit':'native-negative-fit')
   const result=compare(origin,b,ids);console.log(JSON.stringify({label:'translation-invariance',sign,...result}));results.push(result)
   if(sign===1){results.push(await implicit(origin,ids,'reload'));results.push(await implicit(origin,ids,'switch-away-back'))}
   const r=response('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await r).status(),200);await ready();assert.equal((await disk('maya-blank')).graph.nodes.length,0);await fitOnly('maya-blank','empty-reset')
 }
 // An actual positive/negative double-pasted graph is too large at min zoom.
 await paste(token,model,copyIds,1);await pan(-1);await paste(token,model,copyIds,-1)
 const huge=await fitOnly('maya-blank','minimum-zoom-control');assert.equal(huge.camera.z,.25);assert(!huge.visible)
 const symmetry=modelCenter(huge,(await disk('maya-blank')).graph);console.log(JSON.stringify({label:'minimum-zoom-model-center',...symmetry}));assert(symmetry.overflow.x>0&&symmetry.overflow.y>0);if(strict){near(symmetry.dx,0,2);near(symmetry.dy,0,2)}
 await open(/精确模型导出 ABC/);const parent=await fitOnly('maya-abc','composite-parent')
 await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').dblclick()
 await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible();await settle()
 const child=await fitOnly('maya-abc','composite-child');assert(child.visible)
 await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settle();assert.deepEqual(await camera(),parent.camera)
 assert.deepEqual(errors,[])
 if(strict)for(const r of results)assert(r.sameZoom&&r.sameCenter&&r.sameNodes&&r.visible,JSON.stringify(r))
 console.log(JSON.stringify({label:'fit-native-observed',strict,dpr,results}))
 if(annotationCases){
   await loadUI('maya-report',()=>open(/场景检查报告/))
   await expect(page.locator('article[data-node-id]')).toHaveCount(0);await expect(page.getByTestId('note-label')).toHaveCount(1)
   const noteOnly=await fitOnly('maya-report','static-fixture-note-only')
   assert(noteOnly.bounds&&noteOnly.nodes.length===0)
   await loadUI('maya-camera',()=>open(/镜头拍屏/))
   await expect(page.getByTestId('group-label')).toHaveCount(1);await expect(page.getByTestId('note-label')).toHaveCount(1)
   const group=await fitOnly('maya-camera','static-fixture-group-and-note')
   assert(group.nodes.length>0&&group.bounds)
   console.log(JSON.stringify({label:'static-annotation-fit-observed',noteVisible:noteOnly.visible,groupVisible:group.visible}))
   if(strict){assert(noteOnly.visible,'far note-only fixture must fit');assert(group.visible,'far grouped nodes and note must fit')}
   assert.deepEqual(errors,[])
 }
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped.catch(()=>{})}await rm(tmp,{recursive:true,force:true})}
