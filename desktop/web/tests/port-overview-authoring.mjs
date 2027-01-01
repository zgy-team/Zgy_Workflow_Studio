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
const root=fileURLToPath(new URL('../../../',import.meta.url)),temp=await mkdtemp(join(tmpdir(),'studio-port-overview-'))
const drafts=join(temp,'drafts'),modules=join(temp,'modules'),audit=join(temp,'writes.log'),dist=resolve(process.env.STUDIO_PORT_DIST||join(root,'desktop/web/dist'))
const python=process.env.STUDIO_PYTHON||'python',dpr=Number(process.env.STUDIO_PORT_DPR||1)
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
const panel=()=>page.getByTestId('port-overview'),portTab=()=>page.getByTestId('connections-view-ports'),linksTab=()=>page.getByTestId('connections-view-links'),overviewToggle=()=>page.getByTestId('connection-overview-toggle')
const prow=(dir,id)=>panel().locator('[data-port-direction="'+dir+'"] [data-testid="port-overview-row"][data-port-id="'+id+'"]')
const pslot=(node,dir,id)=>page.locator('article[data-node-id="'+node+'"] [data-port-direction="'+dir+'"][data-port-id="'+id+'"] button')
const portGeometry=()=>page.locator('.workspace').evaluate(root=>[...root.querySelectorAll('article[data-node-id] [data-port-id] button')].map(b=>{const p=b.closest('[data-port-id]'),n=b.closest('article[data-node-id]'),r=b.getBoundingClientRect();return {node:n.dataset.nodeId,direction:p.dataset.portDirection,id:p.dataset.portId,label:b.getAttribute('aria-label'),connected:p.classList.contains('zgy-gport--connected'),disabled:b.disabled,x:r.x,y:r.y,w:r.width,h:r.height}}))
async function viewPorts(){if(await overviewToggle().getAttribute('aria-expanded')==='false')await overviewToggle().click();await portTab().click();await expect(portTab()).toHaveAttribute('aria-pressed','true');await expect(panel()).toBeVisible();await settled()}
async function expectPort(dir,id,artifact,count,kind,translated){const r=prow(dir,id);await expect(r).toHaveCount(1);await expect(r.getByTestId('port-overview-id')).toHaveText(id);await expect(r.getByTestId('port-overview-artifact')).toHaveText(artifact);await expect(r).toHaveAttribute('data-port-artifact',artifact);await expect(r).toHaveAttribute('data-connection-count',String(count));await expect(r).toContainText(id);await expect(r).toContainText(artifact);if(kind)await expect(r).toContainText(kind);if(translated)await expect(r).toContainText(translated);if(dir==='output'){assert(!(await r.innerText()).includes('必需'));assert(!(await r.innerText()).includes('可选'))}return r}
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
 const fixture=spawnSync(python,['-B','tests/web_composite_fixture.py',drafts],{cwd:root,encoding:'utf8'});assert.equal(fixture.status,0,fixture.stderr)
 const portsFixture=spawnSync(python,['-B','tests/web_port_overview_fixture.py',drafts,modules],{cwd:root,encoding:'utf8'});assert.equal(portsFixture.status,0,portsFixture.stderr);await writeFile(audit,'')
 server=spawn(python,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
drafts=os.path.abspath(sys.argv[2])
def audit(event,args):
 if event=='os.rename' and isinstance(args[1],(str,bytes)):
  target=os.path.abspath(os.fsdecode(args[1]))
  if target.startswith(drafts+os.sep) and target.endswith(os.sep+'workspace.json'):
   with open(sys.argv[3],'a',encoding='utf-8') as log:log.write(os.path.basename(os.path.dirname(target))+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[4]);print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`,dist,drafts,audit,modules],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('server startup')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000);page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))req.push(r.postDataJSON())})
 await page.goto(url);await page.waitForFunction(()=>document.querySelectorAll('article[data-node-id]').length===100);await ready();await settled()
 const defaultView=await check(),geometry=await portGeometry(),viewBox=await area().boundingBox()
 await expect(overviewToggle()).toHaveAttribute('aria-expanded','false');await expect(panel()).toHaveCount(0);await expect(portTab()).toHaveCount(0)
 // Native buttons reachable by Tab from the existing disclosure control.
 await overviewToggle().click();await expect(linksTab()).toHaveAttribute('aria-pressed','true');await expect(panel()).toHaveCount(0)
 await linksTab().focus();for(let i=0;i<30&&!(await portTab().evaluate(e=>document.activeElement===e));i++)await page.keyboard.press('Tab')
 await expect(portTab()).toBeFocused();await page.keyboard.press('Enter');await expect(panel()).toBeVisible();await expect(portTab()).toHaveAttribute('aria-pressed','true')
 await expectPort('output','scene','Scene',99,null,'场景');await expect(panel().locator('[data-port-direction=input] [data-testid=port-overview-row]')).toHaveCount(0)
 await unchanged(defaultView);assert.deepEqual(await portGeometry(),geometry);assert.deepEqual(await area().boundingBox(),viewBox)
 // Actual visibility filter hides unrelated raw edges, never alters port
 // fanout or machine ID / socket accessibility identity.
 const wireToggle=page.getByTestId('wire-visibility-toggle');await wireToggle.click();await expect(wireToggle).toHaveAttribute('aria-pressed','true');await expect(page.locator('svg.wires .zgy-gedge')).toHaveCount(99)
 await expectPort('output','scene','Scene',99,null,'场景');await unchanged(defaultView);assert.deepEqual(await portGeometry(),geometry)
 await wireToggle.click();await expect(page.locator('svg.wires .zgy-gedge')).toHaveCount(150)
 // Switch to real FBX target with an unconnected optional timeline input.
 await findResult('result32');await viewPorts();const target=await check(),targetGeometry=await portGeometry()
 await expectPort('input','scene','Scene',1,'必需','场景');await expectPort('input','destination','OutputLocation',1,'必需','输出位置');await expectPort('input','timeline','FrameRange',0,'可选')
 await expect(prow('input','timeline')).toContainText('未连接');await unchanged(target);assert.deepEqual(await portGeometry(),targetGeometry)
 // Returning to links keeps original hit-safe exact locate and camera logic.
 await linksTab().focus();await page.keyboard.press('Space');await expect(linksTab()).toHaveAttribute('aria-pressed','true');await expect(panel()).toHaveCount(0)
 const peer=rows('incoming').first(),peerId=await peer.getAttribute('data-peer-id');await navigate(peer,peerId)
 await overviewToggle().click();await expect(overviewToggle()).toHaveAttribute('aria-expanded','false');await expect(panel()).toHaveCount(0)
 await overviewToggle().click();await expect(linksTab()).toHaveAttribute('aria-pressed','true')
 // A validated installed composite keeps unrecognized but exact custom
 // names, including identical names in opposite directions.
 await page.getByRole('button',{name:/空白工作流/}).click();await ready();await settled();await findResult('custom');await viewPorts()
 let small=await check('maya-blank');const [cin,cout]=await Promise.all([expectPort('input','custom_lane_exact','Scene',1,'必需','场景'),expectPort('output','custom_lane_exact','Scene',2,null,'场景')])
 assert.notEqual(await cin.getAttribute('data-connection-count'),await cout.getAttribute('data-connection-count'))
 assert.equal(await pslot('custom','input','custom_lane_exact').getAttribute('aria-label'),'custom_lane_exact')
 assert.equal(await pslot('custom','output','custom_lane_exact').getAttribute('aria-label'),'custom_lane_exact')
 await unchanged(small)
 // Multi-select keeps the current inspector node, does not conflate same
 // raw port names across selected nodes or aggregate counts.
 await fit();await header('src').click();await header('custom').click({modifiers:['Control']});await settled()
 assert.deepEqual(await selected(),['custom','src']);await viewPorts();await expectPort('output','custom_lane_exact','Scene',2,null,'场景');await expect(panel().locator('[data-port-direction=output] [data-testid=port-overview-row]')).toHaveCount(1)
 // Installed interface larger than 16 rows: independent direction pages.
 await findResult('many');await viewPorts();const manyBasis=await check('maya-blank')
 const directions=['input','output'];for(const d of directions){
   const section=panel().locator('[data-port-direction="'+d+'"]'),list=section.getByTestId('port-overview-row')
   await expect(list).toHaveCount(16);const first=await list.evaluateAll(es=>es.map(e=>e.dataset.portId));assert.equal(new Set(first).size,16)
   const next=section.getByTestId('ports-next');await next.focus();await page.keyboard.press('Enter');await expect(list).toHaveCount(2)
   const rest=await list.evaluateAll(es=>es.map(e=>e.dataset.portId));assert.equal(new Set([...first,...rest]).size,18)
   const other=d==='input'?'output':'input';await expect(panel().locator('[data-port-direction="'+other+'"]').getByTestId('port-overview-row')).toHaveCount(16)
   await section.getByTestId('ports-prev').click();await expect(list).toHaveCount(16);assert.deepEqual(await list.evaluateAll(es=>es.map(e=>e.dataset.portId)),first)
 }await unchanged(manyBasis)
 // Optional and required unconnected inputs remain distinguishable.
 await findResult('hair');await viewPorts();small=await check('maya-blank')
 await expectPort('input','scene','Scene',1,'必需');await expectPort('input','destination','OutputLocation',0,'必需');await expectPort('input','selection','Selection',0,'可选');await expectPort('input','timeline','FrameRange',0,'可选')
 await expect(prow('input','selection')).toContainText('未连接');await unchanged(small)
 // Native Ctrl+C and global history keys from actual selectable raw text
 // must not touch the workflow clipboard/history. First create a genuine
 // undo record by explicit existing inspector disconnect.
 await findResult('output');await viewPorts();await expectPort('input','scene','Scene',1,'必需')
 const prior=await disk('maya-blank'),r=response('edit');await page.getByRole('button',{name:'断开 scene',exact:true}).click();const disconnected=await r;assert.equal(disconnected.status(),200);assert.deepEqual(disconnected.request().postDataJSON().operations,[{kind:'disconnect',source:'custom',output:'custom_lane_exact',target:'output',input:'scene'}]);await ready();await settled()
 await viewPorts();const unconnected=await expectPort('input','scene','Scene',0,'必需'),rawCode=unconnected.getByTestId('port-overview-raw');await rawCode.focus();await rawCode.dblclick();await expect(rawCode).toBeFocused()
 assert((await page.evaluate(()=>window.getSelection()?.toString()||'')).length>0,'selectable machine ID missing')
 const historyGuard=await check('maya-blank');await page.keyboard.press('Control+c');await unchanged(historyGuard);await page.keyboard.press('Control+z');await unchanged(historyGuard);await page.keyboard.press('Control+y');await unchanged(historyGuard)
 const undo=response('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await undo).status(),200);await ready();await settled();assert.deepEqual((await disk('maya-blank')).graph,prior.graph);await viewPorts();await expectPort('input','scene','Scene',1,'必需')
 // Original incoming insert preview remains real and cancel-only.
 small=await check('maya-blank');const insert=response('insert-choices');await page.getByRole('button',{name:'在线上插入节点',exact:true}).first().click();assert.equal((await insert).status(),200);await expect(page.locator('[data-insert-picker]')).toBeVisible();await page.keyboard.press('Escape');await expect(page.locator('[data-insert-picker]')).toBeHidden();await unchanged(small,{reads:['insert-choices']})
 // Actual nested readonly projections use the current layer's validated
 // port interface. Entering / switching inspector view cannot enable edits.
 await page.getByRole('button',{name:/精确模型导出 ABC/}).click();await ready();await settled()
 const outer=page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header');await outer.dblclick();await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible();await settled()
 await page.locator('.workspace article[data-node-id] header').first().dblclick();await expect(page.getByText(/复合节点内部 · 第 2 层 · 只读/)).toBeVisible();await settled();await fit()
 const childEdge=await page.locator('.zgy-gedge').first().evaluate(e=>({source:e.dataset.edgeSource,output:e.dataset.edgeOutput,target:e.dataset.edgeTarget,input:e.dataset.edgeInput}))
 await findResult(childEdge.source);await viewPorts();const child=await check('maya-abc'),childRow=prow('output',childEdge.output);await expect(childRow).toBeVisible();assert(Number(await childRow.getAttribute('data-connection-count'))>=1)
 const childPorts=await portGeometry();assert(childPorts.every(p=>p.disabled));await unchanged(child)
 await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settled();await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settled();assert.equal(await raw('maya-abc'),child.raw)
 assert.deepEqual(errors,[]);console.log('PASS real port inventory required/optional, exact installed same names, raw fanout, Tab/Enter/native history guard, connection actions and readonly DPR '+dpr)
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped.catch(()=>{})}await rm(temp,{recursive:true,force:true})}
