// Real authoring loopback document; native inputs, SVG world oracle, disk audit.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),temp=await mkdtemp(join(tmpdir(),'studio-minimap-'))
const drafts=join(temp,'drafts'),audit=join(temp,'writes'),dist=resolve(process.env.STUDIO_BENCH_DIST||join(root,'desktop/web/dist'))
const dpr=Number(process.env.STUDIO_MINIMAP_DPR||1),py=process.env.STUDIO_PYTHON||'python';assert.ok([1,2].includes(dpr))
let page,browser,server,cdp
const req=[],errors=[],file=id=>join(drafts,id,'workspace.json'),raw=id=>readFile(file(id),'utf8'),writes=()=>readFile(audit,'utf8')
const mutations=()=>req.filter(r=>!['load','catalog','choices','inspect','palette','favorites-list','appearance-get'].includes(r.action))
const area=()=>page.locator('.viewport'),toggle=()=>page.getByTestId('canvas-minimap-toggle'),panel=()=>page.getByTestId('canvas-minimap'),map=()=>page.getByTestId('canvas-minimap-map'),marker=()=>page.getByTestId('canvas-minimap-viewport'),surface=()=>panel().locator('button.minimap-surface')
const header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header')
const selected=()=>page.locator('article[aria-selected=true]').evaluateAll(es=>es.map(e=>e.dataset.nodeId).sort())
const edges=()=>page.locator('.zgy-gedge--selected').count()
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const camera=()=>page.locator('.workspace').evaluate(el=>{const m=new DOMMatrixReadOnly(getComputedStyle(el).transform);return {x:m.e,y:m.f,z:m.a}})
const near=(a,b,t=.05)=>assert.ok(Math.abs(a-b)<=t,`${a} != ${b} (±${t})`)
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
async function ready(){await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled();await settle()}
async function checkpoint(id='maya-fbx'){return {id,raw:await raw(id),writes:await writes(),mut:mutations().length,all:req.length,selected:await selected(),edges:await edges(),camera:await camera()}}
async function unchanged(s,{cameraSame=true,selectionSame=true,reads=false}={}){await settle();assert.equal(await raw(s.id),s.raw);assert.equal(await writes(),s.writes);assert.equal(mutations().length,s.mut);if(!reads)assert.equal(req.length,s.all);if(selectionSame){assert.deepEqual(await selected(),s.selected);assert.equal(await edges(),s.edges)}if(cameraSame)assert.deepEqual(await camera(),s.camera)}
async function show(){if(!await map().isVisible())await toggle().click();await expect(map()).toBeVisible();await expect(toggle()).toHaveAttribute('aria-pressed','true');await settle()}
async function hide(){if(await map().isVisible())await toggle().click();await expect(panel()).not.toBeVisible();await expect(toggle()).toHaveAttribute('aria-pressed','false');await settle()}
async function geometry(){return map().evaluate(el=>{const b=el.viewBox.baseVal,m=el.getScreenCTM(),r=el.getBoundingClientRect();return {b:{x:b.x,y:b.y,w:b.width,h:b.height},m:{a:m.a,b:m.b,c:m.c,d:m.d,e:m.e,f:m.f},r:{x:r.x,y:r.y,w:r.width,h:r.height}}})}
async function markerCheck(){const cam=await camera(),v=await area().evaluate(el=>({width:el.clientWidth,height:el.clientHeight})),r=await marker().evaluate(el=>({x:el.x.baseVal.value,y:el.y.baseVal.value,w:el.width.baseVal.value,h:el.height.baseVal.value}));near(r.x,-cam.x/cam.z,.15);near(r.y,-cam.y/cam.z,.15);near(r.w,v.width/cam.z,.15);near(r.h,v.height/cam.z,.15)}
async function point(x,y){const {m}=await geometry();const p={x:m.a*x+m.c*y+m.e,y:m.b*x+m.d*y+m.f};assert.equal(await surface().evaluate((el,p)=>el.contains(document.elementFromPoint(p.x,p.y)),p),true,'physical map target occluded');return p}
async function navigate(x,y,id='maya-fbx'){const s=await checkpoint(id),g=await geometry(),p=await point(x,y),v=await area().boundingBox()
 await surface().evaluate(el=>{el.addEventListener('pointerup',e=>{if(e.isTrusted)el.dataset.qaRelease=JSON.stringify([e.clientX,e.clientY])},{once:true})})
 await page.mouse.click(p.x,p.y);await settle();const actual=JSON.parse(await surface().getAttribute('data-qa-release')),m=g.m,cam=await camera()
 near(cam.x,v.width/2-(actual[0]-m.e)/m.a*cam.z,.75);near(cam.y,v.height/2-(actual[1]-m.f)/m.d*cam.z,.75);near(cam.z,s.camera.z,.0001)
 assert.deepEqual((await geometry()).b,g.b);await markerCheck();await unchanged(s,{cameraSame:false})
}
async function fit(){await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()}
async function zoomTo(z){const v=await area().boundingBox(),p={x:v.x+18,y:v.y+18};await page.mouse.move(p.x,p.y);if(z!==1){await page.mouse.wheel(0,z===.25?20000:-20000);await settle()}else{let sensitivity=.0015;for(let i=0;i<4;i++){const before=(await camera()).z;if(Math.abs(before-z)<=.002)break;const wheel=-Math.log(z/before)/sensitivity;await page.mouse.wheel(0,wheel);await settle();const after=(await camera()).z;if(after!==before)sensitivity=Math.abs(Math.log(after/before)/wheel)}}near((await camera()).z,z,z===1?.002:.0001)}
async function pickEdge(){const p=await (await page.waitForFunction(()=>{for(const el of document.querySelectorAll('.zgy-gedge__hit')){const m=el.getScreenCTM(),len=el.getTotalLength();if(!m||!len)continue;for(let i=20;i<80;i+=3){const p=el.getPointAtLength(len*i/100).matrixTransform(m),x=Math.round(p.x),y=Math.round(p.y);if(document.elementFromPoint(x,y)===el)return {x,y}}}return false})).jsonValue();await page.mouse.click(p.x,p.y);await expect(page.locator('.zgy-gedge--selected')).toHaveCount(1)}
try{
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 const pos={source:[-900,-130],frames:[-420,90],output:[440,-90],result:[1080,90]};for(const n of graph.nodes)[n.x,n.y]=pos[n.id]
 const layout={groups:[{id:'map-group',title:'远端组',nodeIds:['frames','output']}],notes:[{id:'map-note',text:'不改变注释',x:0,y:220}]}
 await mkdir(join(drafts,'maya-fbx'),{recursive:true});await writeFile(file('maya-fbx'),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))
 const fixture=spawnSync(py,['-B','tests/web_composite_fixture.py',drafts],{cwd:root,encoding:'utf8'});assert.equal(fixture.status,0,fixture.stderr);await writeFile(audit,'')
 server=spawn(py,['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
drafts=os.path.abspath(sys.argv[2])
def audit(event,args):
 if event=='os.rename' and isinstance(args[1],(str,bytes)):
  target=os.path.abspath(os.fsdecode(args[1]))
  if target.startswith(drafts+os.sep) and target.endswith(os.sep+'workspace.json'):
   with open(sys.argv[3],'a',encoding='utf-8',newline='\\r\\n' if os.environ.get('STUDIO_MINIMAP_AUDIT_CRLF')=='1' else '\\n') as log:log.write(os.path.basename(os.path.dirname(target))+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2]);print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`,dist,drafts,audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('server timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});cdp=await page.context().newCDPSession(page);page.setDefaultTimeout(15000);page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))req.push(r.postDataJSON())})
 await page.goto(url);await expect(header('source')).toBeVisible();await ready();await fit();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 await expect(toggle()).toHaveAttribute('aria-pressed','false');await expect(panel()).toHaveCount(0);await header('source').click();await header('frames').click({modifiers:['Control']});assert.deepEqual(await selected(),['frames','source'])
 let s=await checkpoint();const initialViewport=await area().boundingBox();await show();assert.deepEqual(await area().boundingBox(),initialViewport);await unchanged(s)
 const initial=await geometry();assert(initial.b.x<=-947);assert(initial.b.x+initial.b.w>=1080+248+47);assert(initial.b.y<=-177);await markerCheck()
 for(const z of [.25,1,2.5]){s=await checkpoint();await zoomTo(z);await markerCheck();assert.deepEqual((await geometry()).b,initial.b);await unchanged(s,{cameraSame:false});await navigate(-780,-60);await navigate(1180,150)}
 const b=await geometry(),top=b.m.f+b.b.y*b.m.d;assert.ok(top-b.r.y>5);s=await checkpoint();await page.mouse.click(b.r.x+b.r.w*.5,b.r.y+(top-b.r.y)/2);await unchanged(s)
 const p=await point(-780,-60);s=await checkpoint();await page.mouse.move(p.x,p.y);await page.mouse.wheel(0,-500);await page.mouse.click(p.x,p.y,{button:'right'});await unchanged(s);await page.mouse.dblclick(p.x,p.y);await expect(page.locator('.wire-panel')).toHaveCount(0);await unchanged(s,{cameraSame:false})
 for(const mode of ['drag','outside','capture']){s=await checkpoint();const q=await point(-780,-60);await page.mouse.move(q.x,q.y);await page.mouse.down()
  if(mode==='drag')await page.mouse.move(q.x+20,q.y+2,{steps:4})
  else if(mode==='outside')await page.mouse.move(b.r.x-10,b.r.y-10,{steps:4})
  else {await surface().evaluate(el=>{if(!el.hasPointerCapture(1))throw Error('no actual pointer capture');el.releasePointerCapture(1)});await page.mouse.move(q.x+1,q.y)}
  await page.mouse.up();await unchanged(s)
 }
 s=await checkpoint();const q=await point(-780,-60);await cdp.send('Input.dispatchMouseEvent',{type:'mouseMoved',x:q.x,y:q.y,buttons:0});await cdp.send('Input.dispatchMouseEvent',{type:'mousePressed',x:q.x,y:q.y,button:'left',buttons:1,clickCount:1});await cdp.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:q.x+18,y:q.y,button:'left',buttons:0,clickCount:1});await unchanged(s)
 const card=page.locator('.module-row[data-library-source="builtin"][data-library-ref="builtin.context.output@1.0.0"] strong').first()
 await expect(card).toBeVisible();await card.scrollIntoViewIfNeeded();s=await checkpoint();const c=await card.boundingBox(),drop=await point(1180,150);await page.mouse.move(c.x+c.width/2,c.y+c.height/2);await page.mouse.down();await page.mouse.move(drop.x,drop.y,{steps:12});await page.mouse.up();await unchanged(s,{selectionSame:false,reads:true})
 await hide();await fit();await pickEdge();s=await checkpoint();await show();await unchanged(s);await navigate(-780,-60);assert.equal(await edges(),1)
 s=await checkpoint();const g=await geometry(),v=await area().boundingBox();await surface().focus();await page.keyboard.press('Enter');await settle();const cam=await camera();near(cam.x,v.width/2-(g.b.x+g.b.w/2)*cam.z,.75);near(cam.y,v.height/2-(g.b.y+g.b.h/2)*cam.z,.75);await unchanged(s,{cameraSame:false});await page.keyboard.press('Escape');await expect(panel()).not.toBeVisible();await unchanged(s,{cameraSame:false})
 await page.getByRole('button',{name:/精确模型导出 ABC/}).click();await ready();await page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header').dblclick();await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible();await settle();s=await checkpoint('maya-abc');await show();await unchanged(s);const child=await geometry();assert.notDeepEqual(child.b,initial.b);await navigate(child.b.x+child.b.w*.55,child.b.y+child.b.h*.45,'maya-abc');await page.getByRole('button',{name:'返回上一级',exact:true}).click();await ready();assert.equal(await raw('maya-abc'),s.raw)
 await show();s=await checkpoint('maya-abc');await page.setViewportSize({width:860,height:280});await settle();await expect(panel()).not.toBeVisible();await unchanged(s,{cameraSame:false})
 assert.deepEqual(mutations(),[]);assert.equal(await writes(),'')
 // Independent intentional paste/undo proves map motion does not overwrite the cursor anchor.
 await page.setViewportSize({width:1900,height:1080});await page.getByRole('button',{name:/场景导出 FBX/}).click();await ready();await fit();await header('source').click();await area().focus()
 let r=response('clipboard-copy');await page.keyboard.press('Control+c');assert.equal((await r).status(),200);await expect(page.locator('.canvas-footer')).toContainText('已复制 1 个节点');await show()
 const old=JSON.parse(await raw('maya-fbx')),view=await area().boundingBox(),anchor={x:view.x+20,y:view.y+20};await page.mouse.move(anchor.x,anchor.y);await navigate(-780,-60);assert.equal(await writes(),'');await expect(area()).toBeFocused()
 const n=req.length;await surface().focus();await page.keyboard.press('Control+v');await settle();assert.equal(req.length,n);await area().focus();const after=await camera()
 r=response('clipboard-paste');await page.keyboard.press('Control+v');const res=await r;assert.equal(res.status(),200,await res.text());const op=res.request().postDataJSON();near(op.x,Math.round((anchor.x-view.x-after.x)/after.z),1);near(op.y,Math.round((anchor.y-view.y-after.y)/after.z),1);await ready();assert.deepEqual((await writes()).split(/\r?\n/),['maya-fbx',''])
 r=response('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await r).status(),200);await ready();const restored=JSON.parse(await raw('maya-fbx'));assert.deepEqual(restored.graph,old.graph);assert.deepEqual(restored.layout,old.layout);assert.deepEqual((await writes()).split(/\r?\n/),['maya-fbx','maya-fbx','']);const expectedNewline=process.env.STUDIO_MINIMAP_AUDIT_CRLF==='1'?'\r\n':'\n';assert.equal(await writes(),('maya-fbx'+expectedNewline).repeat(2))
 assert.deepEqual(errors,[]);console.log('PASS DPR '+dpr+': minimap CTM/zoom/terminal/cancel/edge/clipboard/overlay/readonly/zero map writes')
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(temp,{recursive:true,force:true})}
