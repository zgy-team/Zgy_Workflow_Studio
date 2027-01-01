// Real 100-node/150-edge document, true Python authoring service, actual
// pointer / keyboard and world geometry. Navigation has no CAS/undo writes.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,mkdir,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
import {invalidFrames,clearInvalidFrames} from './frame-range-ui-fixture.mjs'
const root=fileURLToPath(new URL('../../../',import.meta.url)),temp=await mkdtemp(join(tmpdir(),'studio-direct-connections-'))
const drafts=join(temp,'drafts'),audit=join(temp,'writes.log'),dist=resolve(process.env.STUDIO_CONNECTION_DIST||join(root,'desktop/web/dist'))
const python=process.env.STUDIO_PYTHON||'python',dpr=Number(process.env.STUDIO_CONNECTION_DPR||1)
assert.ok([1,2].includes(dpr))
let server,browser,page
const req=[],errors=[],area=()=>page.locator('.viewport'),card=()=>page.getByTestId('connection-overview')
const section=dir=>card().locator('[data-connection-direction="'+dir+'"]')
const rows=dir=>section(dir).getByTestId('connection-overview-row')
const peerRow=(dir,peer)=>section(dir).locator('[data-testid="connection-overview-row"][data-peer-id="'+peer+'"]')
const locate=loc=>loc.getByTestId('connection-locate')
const header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const raw=id=>readFile(join(drafts,id,'workspace.json'),'utf8'),disk=async id=>JSON.parse(await raw(id))
const writes=async()=> (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const selected=()=>page.locator('article[aria-selected=true]').evaluateAll(es=>es.map(e=>e.dataset.nodeId).sort())
const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrixReadOnly(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
const settled=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
const near=(a,b,t=.1)=>assert.ok(Math.abs(a-b)<=t,`${a} != ${b} (±${t})`)
const check=async(id='maya-fbx')=>({id,raw:await raw(id),write:await writes(),req:req.length,selection:await selected(),camera:await camera(),edges:await page.locator('.zgy-gedge--selected').count()})
async function unchanged(s,{selection=true,view=true,reads=[]}={}){await settled();assert.equal(await raw(s.id),s.raw);assert.deepEqual(await writes(),s.write);assert.deepEqual(req.slice(s.req).map(r=>r.action),reads);if(selection)assert.deepEqual(await selected(),s.selection);if(view)assert.deepEqual(await camera(),s.camera);assert.equal(await page.locator('.zgy-gedge--selected').count(),s.edges)}
async function fit(){await page.getByRole('button',{name:'适应画布',exact:true}).click();await settled()}
async function zoomTo(z){const v=await area().boundingBox(),p={x:v.x+18,y:v.y+18};await page.mouse.move(p.x,p.y);if(z!==1){await page.mouse.wheel(0,z===.25?20000:-20000);await settled()}else{let sensitivity=.0015;for(let i=0;i<4;i++){const before=(await camera()).z;if(Math.abs(before-z)<=.002)break;const wheel=-Math.log(z/before)/sensitivity;await page.mouse.wheel(0,wheel);await settled();const after=(await camera()).z;if(after!==before)sensitivity=Math.abs(Math.log(after/before)/wheel)}}near((await camera()).z,z,z===1?.002:.0001)}
async function center(id,z){await settled();assert.deepEqual(await selected(),[id]);near((await camera()).z,z,.0001);const v=await area().boundingBox(),r=await page.locator('article[data-node-id="'+id+'"]').boundingBox();assert(r&&v);near(r.x+r.width/2,v.x+v.width/2,1);near(r.y+r.height/2,v.y+v.height/2,1)}
async function navigate(r,id,sid='maya-fbx',{keyboard=false}={}){const s=await check(sid),b=locate(r);await expect(b).toBeEnabled();if(keyboard){await expect(b).toBeFocused();await page.keyboard.press('Enter')}else await b.click();await center(id,s.camera.z);await expect(area()).toBeFocused();await unchanged(s,{selection:false,view:false})}
const key=e=>JSON.stringify([e.source,e.output,e.target,e.input])
async function listed(dir){return rows(dir).evaluateAll(es=>es.map(e=>({id:e.dataset.peerId,key:e.dataset.edgeKey,text:e.innerText})))}
async function findResult(id){await area().focus();await page.keyboard.press('Control+f');const find=page.locator('.canvas-find');await expect(find).toBeVisible();await find.locator('input').fill(id);await find.locator('[role=option]').filter({hasText:id}).first().click();await settled();assert.deepEqual(await selected(),[id])}
try{
 const model=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const by=new Map(model.nodes.map(n=>[n.id,n])),graph={schema:2,name:'直连查看实际大图',nodes:[],edges:[],composites:[]}
 const fixed={source0:[-900,-90],output0:[-550,-90],frames0:[-550,210],frames1:[-250,210],result0:[100,210]}
 for(const type of ['source','output','frames','result']){
  const n=type==='source'?1:33
  for(let i=0;i<n;i++){const id=type+i,index=graph.nodes.length,[x,y]=fixed[id]||[ index%10*350,450+Math.floor(index/10)*230];graph.nodes.push({...structuredClone(by.get(type)),id,x,y})}
 }
 const wire=(source,output,target,input)=>graph.edges.push({source,output,target,input})
 for(let i=0;i<33;i++){
  wire('source0','scene','output'+i,'scene');wire('source0','scene','frames'+i,'scene');wire('source0','scene','result'+i,'scene');wire('output'+i,'destination','result'+i,'destination')
  if(i<18)wire('frames'+i,'timeline','result'+i,'timeline')
 }
 assert.equal(graph.nodes.length,100);assert.equal(graph.edges.length,150)
 await mkdir(join(drafts,'maya-fbx'),{recursive:true});await writeFile(join(drafts,'maya-fbx','workspace.json'),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))
 const fixture=spawnSync(python,['-B','tests/web_composite_fixture.py',drafts],{cwd:root,encoding:'utf8'});assert.equal(fixture.status,0,fixture.stderr);await writeFile(audit,'')
 server=spawn(python,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
drafts=os.path.abspath(sys.argv[2])
def audit(event,args):
 if event=='os.rename' and isinstance(args[1],(str,bytes)):
  target=os.path.abspath(os.fsdecode(args[1]))
  if target.startswith(drafts+os.sep) and target.endswith(os.sep+'workspace.json'):
   with open(sys.argv[3],'a',encoding='utf-8') as log:log.write(os.path.basename(os.path.dirname(target))+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2]);print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`,dist,drafts,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('server startup')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000);page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))req.push(r.postDataJSON())})
 await page.goto(url);await page.waitForFunction(()=>document.querySelectorAll('article[data-node-id]').length===100);await ready();await settled();const toggle=page.getByTestId('connection-overview-toggle');await expect(toggle).toHaveAttribute('aria-expanded','false');await expect(card()).toHaveCount(0);const closed=await check();await toggle.click();await expect(toggle).toHaveAttribute('aria-expanded','true');await expect(card()).toBeVisible();await unchanged(closed);assert.deepEqual(await selected(),['source0'])
 assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 // Default compact rows, exact high fanout without rendering a 99-item inspector.
 const outgoing=section('outgoing'),expand=outgoing.getByTestId('connections-expand'),next=outgoing.getByTestId('connections-next'),prev=outgoing.getByTestId('connections-prev')
 let s=await check();await expect(rows('outgoing')).toHaveCount(3);await expect(rows('incoming')).toHaveCount(0)
 await expect(outgoing).toContainText('99')
 const idCode=rows('outgoing').first().getByTestId('connection-peer-id'),actualId=await rows('outgoing').first().getAttribute('data-peer-id')
 await expect(idCode).toHaveText(actualId);await expect(idCode).toHaveAttribute('title',actualId)
 await idCode.dblclick();assert((await page.evaluate(()=>window.getSelection()?.toString()||'')).length>0,'native ID selection missing')
 await page.keyboard.press('Control+c');await unchanged(s)
 await expand.click();await expect(rows('outgoing')).toHaveCount(16)
 let collected=[]
 for(let i=0;i<7;i++){
  const listedRows=await listed('outgoing');assert(listedRows.length>0&&listedRows.length<=16)
  for(const item of listedRows){const edge=graph.edges.find(e=>key(e)===item.key);assert(edge);assert.equal(edge.source,'source0');assert.equal(item.id,edge.target);assert(item.text.includes(edge.output)&&item.text.includes(edge.input)&&item.text.includes(item.id));collected.push(item.key)}
  if(i<6){await expect(next).toBeEnabled();await next.click();await settled()}
 }
 assert.equal(new Set(collected).size,99);assert.deepEqual(collected.sort(),graph.edges.filter(e=>e.source==='source0').map(key).sort())
 await expect(next).toBeDisabled();await expect(prev).toBeEnabled();await prev.click();await settled()
 await locate(rows('outgoing').first()).focus();await page.keyboard.press('Escape');await expect(rows('outgoing')).toHaveCount(3);await expect(expand).toBeFocused();await unchanged(s)
 // Preserve exact current zoom; actual target center measured from real DOM.
 for(const z of [.25,1,2.5]){
  await zoomTo(z);const peer=(await listed('outgoing'))[0].id
  await navigate(peerRow('outgoing',peer),peer);await navigate(peerRow('incoming','source0'),'source0')
 }
 // Different direct inputs on one node, same-ID display names never replace exact peer IDs.
 await findResult('result0');await expect(rows('incoming')).toHaveCount(3)
 assert.deepEqual((await listed('incoming')).map(x=>x.key).sort(),graph.edges.filter(e=>e.target==='result0').map(key).sort())
 const buttons=rows('incoming').getByTestId('connection-locate');assert.equal(await buttons.count(),3)
 const target=buttons.nth(1),targetId=await rows('incoming').nth(1).getAttribute('data-peer-id')
 await buttons.first().focus();for(let i=0;i<10&&!(await target.evaluate(el=>el===document.activeElement));i++)await page.keyboard.press('Tab')
 await navigate(rows('incoming').nth(1),targetId,'maya-fbx',{keyboard:true})
 // Real multi-select keeps its exact prior IDs; the navigation card is absent.
 await fit();await header('source0').click();await header('frames0').click({modifiers:['Control']});await settled();assert.deepEqual(await selected(),['frames0','source0']);await expect(card()).toBeVisible();await expect(card().getByTestId('connection-locate').first()).toBeDisabled()
 // Invalid typed frame text is neither blurred into a write nor discarded by a disabled locator.
 await header('frames0').click();const field=await invalidFrames(page);await expect(card()).toBeVisible();const jump=locate(peerRow('incoming','source0'));await expect(jump).toBeDisabled();s=await check();await jump.scrollIntoViewIfNeeded();const q=await jump.boundingBox();await page.mouse.click(q.x+q.width/2,q.y+q.height/2);await unchanged(s)
 await expect(field).toHaveValue('2');await expect(page.getByTestId('frame-range-editor').getByLabel('结束帧')).toHaveValue('1');await clearInvalidFrames(field);await expect(jump).toBeEnabled()
 // Actual batch proposal remains intact; no one-node shortcut can discard it.
 await header('frames1').click({modifiers:['Control']});await expect(card()).toBeVisible();await expect(card().getByTestId('connection-locate').first()).toBeDisabled();const batchOpen=page.getByTestId('frame-batch-open')
 await expect(batchOpen).toBeEnabled();await batchOpen.click();const batch=page.getByTestId('frame-batch-editor')
 await expect(batch).toBeVisible();await expect(card().getByTestId('connection-locate').first()).toBeDisabled();s=await check();await expect(batch.getByRole('button',{name:'取消批量设置'})).toBeEnabled();await batch.getByRole('button',{name:'取消批量设置'}).click();await unchanged(s)
 // A real in-progress node drag cannot use inspector navigation.
 await fit();await header('source0').click();const pos=await header('source0').boundingBox();s=await check();await page.mouse.move(pos.x+pos.width/2,pos.y+pos.height/2);await page.mouse.down();await page.mouse.move(pos.x+pos.width/2+28,pos.y+pos.height/2+19,{steps:7});await settled()
 await expect(locate(rows('outgoing').first())).toBeDisabled();await page.keyboard.press('Escape');await page.mouse.up();await unchanged(s)
 // Actual template/layer change gives only that layer's connections. This
 // sample wraps a packaged graph: enter two readonly layers before navigation.
 const old=await check();await page.getByRole('button',{name:/精确模型导出 ABC/}).click();await ready();await settled()
 assert.equal(await raw('maya-fbx'),old.raw);assert.deepEqual(await writes(),old.write);assert(req.slice(old.req).every(r=>['load','catalog'].includes(r.action)))
 const outer=page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header')
 await outer.click();const parent=await check('maya-abc');await outer.dblclick();await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible();await settled()
 await page.locator('.workspace article[data-node-id] header').first().dblclick();await expect(page.getByText(/复合节点内部 · 第 2 层 · 只读/)).toBeVisible();await settled();await fit()
 const edge=await page.locator('.zgy-gedge').first().evaluate(e=>({source:e.dataset.edgeSource,output:e.dataset.edgeOutput,target:e.dataset.edgeTarget,input:e.dataset.edgeInput}))
 assert(edge.source&&edge.target);await findResult(edge.source);const child=await check('maya-abc')
 const childRow=rows('outgoing').first(),childTarget=await childRow.getAttribute('data-peer-id'),childEdge=JSON.parse(await childRow.getAttribute('data-edge-key'))
 assert.equal(childEdge[0],edge.source);assert.equal(childEdge[2],childTarget);assert((await page.locator('article[data-node-id]').evaluateAll(es=>es.map(e=>e.dataset.nodeId))).includes(childTarget))
 await expect(childRow).toBeVisible();await navigate(childRow,childTarget,'maya-abc');await unchanged(child,{selection:false,view:false})
 await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settled();await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settled()
 assert.deepEqual(await camera(),parent.camera);assert.deepEqual(await selected(),parent.selection);assert.equal(await raw('maya-abc'),parent.raw);assert.deepEqual(await writes(),[])
 // Intentional old incoming insert/disconnect workflows separately prove
 // navigation did not replace them. Insert opens the existing dialog and cancels.
 await page.getByRole('button',{name:/场景导出 FBX/}).click();await ready();await settled();await findResult('result0')
 s=await check();const inserted=response('insert-choices');await page.getByRole('button',{name:'在线上插入节点',exact:true}).first().click();await expect(page.locator('[data-insert-picker]')).toBeVisible();assert.equal((await inserted).status(),200);await page.keyboard.press('Escape');await expect(page.locator('[data-insert-picker]')).not.toBeVisible();await unchanged(s,{reads:['insert-choices']})
 assert.deepEqual(await writes(),[])
 // Actual explicit disconnect is the only authoring operation in this stage.
 const before=await disk('maya-fbx');let r=response('edit');await page.getByRole('button',{name:'断开 timeline',exact:true}).click();const disconnected=await r;assert.equal(disconnected.status(),200);await ready();await settled()
 assert.deepEqual(disconnected.request().postDataJSON().operations,[{kind:'disconnect',source:'frames0',output:'timeline',target:'result0',input:'timeline'}])
 assert.deepEqual(await writes(),['maya-fbx'])
 // A selected native ID is not a canvas shortcut origin, even with a real
 // undo record now available. Copy/undo-key tests must not modify the draft.
 await expect(page.getByRole('button',{name:'撤销',exact:true})).toBeEnabled()
 const textId=card().getByTestId('connection-peer-id').first();await textId.focus();await textId.dblclick();await expect(textId).toBeFocused()
 const keyGuard=await check();await page.keyboard.press('Control+z');await unchanged(keyGuard);await page.keyboard.press('Control+y');await unchanged(keyGuard)
 r=response('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await r).status(),200);await ready();await settled();const restored=await disk('maya-fbx')
 assert.deepEqual(restored.graph,before.graph);assert.deepEqual(restored.layout,before.layout);assert.deepEqual(await writes(),['maya-fbx','maya-fbx']);assert.deepEqual(errors,[])
 console.log('PASS actual direct connection overview / 100 nodes 150 edges / 99 fanout / camera, keyboard, drafts, readonly / no navigation writes DPR '+dpr)
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(temp,{recursive:true,force:true})}
