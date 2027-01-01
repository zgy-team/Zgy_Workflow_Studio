// Real Kit SVG / native mouse, authenticated local CAS only. Synthetic graphs,
// not a DCC execution path. View mode must never mutate topology or history.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=resolve(fileURLToPath(new URL('../../../',import.meta.url))),dist=resolve(process.env.STUDIO_BENCH_DIST||join(root,'desktop/web/dist'))
const tmp=await mkdtemp(join(tmpdir(),'studio-wire-focus-')),drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),audit=join(tmp,'writes.log')
const keys=['source','output','target','input'],key=e=>JSON.stringify(keys.map(k=>e[k])),selector=e=>keys.map(k=>'[data-edge-'+k+'="'+e[k]+'"]').join('')
let server,browser,page
const requests=[],errors=[]
const raw=id=>readFile(join(drafts,id,'workspace.json'),'utf8'),disk=async id=>JSON.parse(await raw(id)),writes=async()=> (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const area=()=>page.locator('.viewport'),toggle=()=>page.getByTestId('wire-visibility-toggle'),node=id=>page.locator('article[data-node-id="'+id+'"]'),header=id=>node(id).locator('.zgy-gnode__header'),line=e=>page.locator(selector(e)),port=(id,dir,name)=>node(id).locator('[data-port-direction="'+dir+'"][data-port-id="'+name+'"] button')
async function expectRenderedEdge(e){
 await expect(line(e)).toHaveCount(1)
 const hit=line(e).locator('.zgy-gedge__hit');await expect(hit).toHaveCount(1)
 const rendered=await hit.evaluate(el=>{const cs=getComputedStyle(el);return {d:el.getAttribute('d'),display:cs.display,visibility:cs.visibility,length:el.getTotalLength()}})
 assert(rendered.d&&rendered.display!=='none'&&rendered.visibility==='visible'&&rendered.length>0,'actual SVG hit path not rendered')
}
const actual=()=>page.locator('svg.wires .zgy-gedge').evaluateAll(es=>es.map(e=>JSON.stringify(['source','output','target','input'].map(k=>e.getAttribute('data-edge-'+k)))).sort())
const selected=()=>page.locator('article[aria-selected=true]').evaluateAll(es=>es.map(e=>e.dataset.nodeId).sort())
const incident=(all,ids)=>all.filter(e=>!ids.length||ids.includes(e.source)||ids.includes(e.target)).map(key).sort()
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const camera=()=>page.locator('.workspace').evaluate(e=>e.style.transform)
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
async function ready(){await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled();await settle()}
async function expectEdges(es){await page.waitForFunction(expected=>JSON.stringify([...document.querySelectorAll('svg.wires .zgy-gedge')].map(e=>JSON.stringify(['source','output','target','input'].map(k=>e.getAttribute('data-edge-'+k)))).sort())===JSON.stringify(expected),es);assert.deepEqual(await actual(),es)}
async function select(ids){await header(ids[0]).click();for(const id of ids.slice(1))await header(id).click({modifiers:['Control']});await settle();assert.deepEqual(await selected(),[...ids].sort())}
async function snap(id='maya-fbx'){return {id,raw:await raw(id),w:await writes(),q:requests.length,cam:await camera()}}
async function unchanged(s,{reads=[],view=true}={}){await settle();assert.equal(await raw(s.id),s.raw);assert.deepEqual(await writes(),s.w);assert.deepEqual(requests.slice(s.q).map(r=>r.action),reads);if(view)assert.equal(await camera(),s.cam)}
async function seed(id,graph,layout={groups:[],notes:[]}){await mkdir(join(drafts,id),{recursive:true});await writeFile(join(drafts,id,'workspace.json'),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout}))}
async function setMode(on){const requested=String(on);if(await toggle().getAttribute('aria-pressed')!==requested)await toggle().click();await expect(toggle()).toHaveAttribute('aria-pressed',requested);await settle()}
async function fit(){await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()}
async function action(a,fn){const w=response(a);await fn();const r=await w;assert.equal(r.status(),200,await r.text());await ready();return r}
async function undo(id,prior){await action('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click());const state=await disk(id);assert.deepEqual(state.graph,prior.graph);assert.deepEqual(state.layout,prior.layout)}
async function edgePoint(e,largeBlank=false){return await (await page.waitForFunction(({sel,largeBlank})=>{
 const p=document.querySelector(sel+' .zgy-gedge__hit'),vp=document.querySelector('.viewport'),len=p?.getTotalLength(),mx=p?.getScreenCTM()
 if(!len||!mx)return false
 const occupied=[...vp.querySelectorAll('article[data-node-id],.canvas-note,[data-testid=group-label]')].map(n=>n.getBoundingClientRect()),z=new DOMMatrix(getComputedStyle(vp.querySelector('.workspace')).transform).a
 for(let i=15;i<86;i+=2){const q=p.getPointAtLength(len*i/100).matrixTransform(mx),x=Math.round(q.x),y=Math.round(q.y)
   if(![[0,0],[-1,0],[1,0],[0,-1],[0,1]].every(([a,b])=>document.elementFromPoint(x+a,y+b)===p))continue
   if(document.elementsFromPoint(x,y).filter(n=>n.matches('.zgy-gedge__hit')).length!==1)continue
   if(largeBlank&&occupied.some(n=>x<n.right&&x+248*z>n.left&&y<n.bottom&&y+210*z>n.top))continue
   return {x,y}
 }return false
 },{sel:selector(e),largeBlank})).jsonValue()}
async function pick(e){const p=await edgePoint(e);await page.mouse.click(p.x,p.y);await expect(line(e)).toHaveClass(/zgy-gedge--selected/);assert.deepEqual(await selected(),[]);await expect(area()).toBeFocused()}
async function selectedEdgeNone(){await expect(page.locator('.zgy-gedge--selected')).toHaveCount(0)}
async function expectNoNativeHit(p){assert.deepEqual(await page.evaluate(p=>document.elementsFromPoint(p.x,p.y).filter(e=>e.matches('.zgy-gedge__hit')).length,p),0)}
async function getBlank(){return area().evaluate(vp=>{const r=vp.getBoundingClientRect();for(let y=r.top+30;y<r.bottom-30;y+=19)for(let x=r.left+30;x<r.right-30;x+=21)if(document.elementFromPoint(x,y)===vp)return{x,y};throw Error('no true blank')})}
async function dragCard(ref,p){const label=page.locator('.module-row[data-library-source=builtin][data-library-ref="'+ref+'"] strong');await label.scrollIntoViewIfNeeded();const r=await label.boundingBox();await page.mouse.move(r.x+r.width/2,r.y+r.height/2);await page.mouse.down();await page.mouse.move(p.x,p.y,{steps:7});await expect(page.getByTestId('library-drag-preview')).toBeVisible()}
try{
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 // Actual reversed, negative-coordinate FBX graph, an isolated alternate source.
 const coords={source:[600,-280],output:[-480,-280],frames:[600,100],result:[1320,160]}
 for(const n of graph.nodes)[n.x,n.y]=coords[n.id]
 graph.nodes.push({...graph.nodes.find(n=>n.id==='source'),id:'alternate',x:-500,y:410})
 const layout={groups:[{id:'frames_group',title:'输出与时间',nodeIds:['output','frames']}],notes:[]}
 await seed('maya-fbx',graph,layout)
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
 const dpr=Number(process.env.STUDIO_WIRES_DPR||1);assert([1,2].includes(dpr));page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(e.message))
 await page.goto(url);await ready();await expect(node('alternate')).toBeVisible()
 const all=graph.edges,allKeys=incident(all,[]),hidden=all.find(e=>e.source==='source'&&e.target==='output'),visible=all.find(e=>e.source==='source'&&e.target==='frames')
 await expect(toggle()).toHaveAttribute('aria-pressed','false');await expectEdges(allKeys)
 await select(['frames']);await expectEdges(allKeys)
 // Capture a genuine unoccluded stroke point BEFORE hiding; its endpoints
 // stay occupied and all node geometry remains in precisely the same place.
 const hiddenPoint=await edgePoint(hidden,true),before=await snap(),beforeDoc=await disk('maya-fbx')
 const occupiedBefore=await port('output','input','scene').evaluate(e=>({html:e.outerHTML,parent:e.parentElement.outerHTML}))
 const allGeom=await page.locator('svg.wires .zgy-gedge').evaluateAll(es=>es.map(e=>[e.getAttribute('data-edge-source'),e.querySelector('.zgy-gedge__hit').getAttribute('d')]))
 await setMode(true);await expectEdges(incident(all,['frames']));await expect(line(hidden)).toHaveCount(0)
 assert.deepEqual(await selected(),['frames']);await expectNoNativeHit(hiddenPoint)
 assert.deepEqual(await port('output','input','scene').evaluate(e=>({html:e.outerHTML,parent:e.parentElement.outerHTML})),occupiedBefore,'filter must not make a connected input look vacant')
 await unchanged(before)
 // Multi-select is incident OR, not induced subgraph or transitive traversal.
 await select(['frames','output']);await expectEdges(incident(all,['frames','output']))
 const group=page.getByTestId('group-label');await group.click();await expect(page.locator('.annotation-editor')).toBeVisible();await expect(toggle()).toBeDisabled();await page.getByTestId('annotation-cancel').click();await settle();assert.deepEqual(await selected(),['frames','output']);await expectEdges(incident(all,['frames','output']))
 await select(['alternate']);await expectEdges([]);await setMode(false);await expectEdges(allKeys)
 assert.deepEqual(await page.locator('svg.wires .zgy-gedge').evaluateAll(es=>es.map(e=>[e.getAttribute('data-edge-source'),e.querySelector('.zgy-gedge__hit').getAttribute('d')])),allGeom)
 await setMode(true);await expectEdges([])
 // A true blank releases selection (all wires again). Selection then only
 // affects display: choosing a visible edge restores all and preserves exact
 // path's native selection, including a mode toggle on that selected edge.
 const blank=await getBlank();await area().focus();await page.mouse.click(blank.x,blank.y);await settle();assert.deepEqual(await selected(),[]);await expectEdges(allKeys)
 await select(['frames']);await pick(visible);await expectEdges(allKeys)
 await setMode(false);await expect(line(visible)).toHaveClass(/zgy-gedge--selected/);await setMode(true);await expect(line(visible)).toHaveClass(/zgy-gedge--selected/)
 await area().focus();await page.keyboard.press('Escape');await selectedEdgeNone();await expectEdges(allKeys);await unchanged(before)
 // Pending connection from isolated alternate, selected frames stays put:
 // old hidden input is STILL occupied; exact replacement warning and original
 // edge become visible while confirmation is open. No mutation on cancel.
 await select(['frames']);await expectEdges(incident(all,['frames']))
 await port('alternate','output','scene').click();await expect(toggle()).toBeDisabled()
 await port('output','input','scene').click();const replacement=page.locator('[data-wire-replace]');await expect(replacement).toBeVisible();await expectRenderedEdge(hidden);await expect(toggle()).toBeDisabled()
 await replacement.getByRole('button',{name:'取消',exact:true}).click();await expect(replacement).toBeHidden();await expectEdges(incident(all,['frames']));await unchanged(before)
 await port('alternate','output','scene').click();await port('output','input','scene').click();await expect(replacement).toBeVisible()
 const replaced=await action('edit',()=>replacement.getByRole('button',{name:'确认替换连线'}).click())
 assert.deepEqual(replaced.request().postDataJSON().operations,[{kind:'disconnect',...hidden},{kind:'connect',source:'alternate',output:'scene',target:'output',input:'scene',replace:false}])
 assert.equal((await disk('maya-fbx')).graph.edges.length,all.length);await undo('maya-fbx',beforeDoc);await fit()
 // Actual hidden native path point is ordinary blank, not a nearby insert
 // target. A compatible library module may only add (never splice/duplicate)
 // if it fits the same valid blank rectangle.
 await select(['frames']);await setMode(false);const p=await edgePoint(hidden,true);await setMode(true);await expectNoNativeHit(p)
 const library='builtin.maya.scene.reference-swap@1.1.0',prior=await disk('maya-fbx'),n=requests.length
 await dragCard(library,p);const preview=page.getByTestId('library-drag-preview');await expect(preview).toHaveAttribute('data-drop-mode','blank')
 assert.equal(requests.slice(n).filter(r=>r.action==='insert-choices').length,0)
 // A genuine release may be rejected by the more conservative geometry guard;
 // accepting only one pure add is allowed, never an edge mutation.
 await page.mouse.up();await expect(preview).toHaveCount(0);await ready()
 const issued=requests.slice(n).filter(r=>r.action==='edit');assert(issued.length<=1);if(issued.length){assert.deepEqual(issued[0].operations.map(o=>o.kind),['add']);assert.deepEqual((await disk('maya-fbx')).graph.edges,prior.graph.edges);await undo('maya-fbx',prior)}else assert.deepEqual((await disk('maya-fbx')).graph,prior.graph)
 assert.equal(requests.slice(n).filter(r=>['insert-choices','insert-preview'].includes(r.action)).length,0)
 // Exact inserted-edge menu from visible native path remains usable and
 // hides nothing during its own pending context; cancel leaves disk unchanged.
 await fit();await select(['frames']);const visiblePoint=await edgePoint(visible),s=await snap(),ins=response('insert-choices')
 await page.mouse.dblclick(visiblePoint.x,visiblePoint.y);assert.equal((await ins).status(),200);await expect(page.locator('[data-insert-picker]')).toBeVisible();await expect(toggle()).toBeDisabled();await expectRenderedEdge(visible);await page.keyboard.press('Escape');await expect(page.locator('[data-insert-picker]')).toBeHidden();await unchanged(s,{reads:['insert-choices']})
 // Exact Del operates on real selected edge; hidden ones retained; one CAS.
 await select(['frames']);await pick(visible);const delPrior=await disk('maya-fbx'),del=await action('edit',()=>page.keyboard.press('Delete'))
 assert.deepEqual(del.request().postDataJSON().operations,[{kind:'disconnect',...visible}]);assert.deepEqual((await disk('maya-fbx')).graph.edges,all.filter(e=>key(e)!==key(visible)));await undo('maya-fbx',delPrior)
 // Compose temporarily sees every connection and is not a draft write.
 await fit();await select(['frames','output']);await expectEdges(incident(all,['frames','output']));const compose=await snap()
 await page.getByRole('button',{name:'封装节点',exact:true}).click();await expect(page.locator('.compose-bar')).toBeVisible();await expectEdges(allKeys);await expect(toggle()).toBeDisabled()
 await page.locator('.compose-bar').getByRole('button',{name:'取消',exact:true}).click();await expect(page.locator('.compose-bar')).toBeHidden();await expect(toggle()).toHaveAttribute('aria-pressed','true');await expectEdges(incident(all,await selected()));await unchanged(compose,{view:false})
 // Other read-only navigation still uses the authoritative graph.
 await select(['frames']);await page.getByTestId('connection-overview-toggle').click();await expect(page.getByTestId('connection-overview')).toBeVisible()
 const map=page.getByTestId('canvas-minimap-toggle');await map.click();await expect(page.getByTestId('canvas-minimap-map')).toBeVisible();await map.click()
 await page.getByTestId('connection-overview').locator('[data-connection-direction=incoming]').getByTestId('connection-locate').first().click();await settle();assert.deepEqual(await selected(),['source']);await expectEdges(incident(all,['source']))
 // Real readonly nested layer can filter locally without changing parent
 // bytes, selection, graph or enabling connection authoring.
 await page.getByRole('button',{name:/精确模型导出 ABC/}).click();await ready()
 const outer=page.locator('.zgy-gnode').filter({hasText:'Nested delivery'}).locator('.zgy-gnode__header');await outer.dblclick();await expect(page.getByText(/复合节点内部 · 第 1 层 · 只读/)).toBeVisible();await settle()
 await page.locator('.workspace article[data-node-id] header').first().dblclick();await expect(page.getByText(/复合节点内部 · 第 2 层 · 只读/)).toBeVisible();await settle()
 await expect(toggle()).toHaveAttribute('aria-pressed','true');const child=await snap('maya-abc');await setMode(false);const childKeys=await actual();assert(childKeys.length>0);const childAll=childKeys.map(s=>Object.fromEntries(keys.map((k,i)=>[k,JSON.parse(s)[i]])))
 await select([childAll[0].source]);await setMode(true);await expectEdges(incident(childAll,[childAll[0].source]));await area().focus();await page.keyboard.press('Delete');await unchanged(child)
 await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settle();await page.getByRole('button',{name:'返回上一级',exact:true}).click();await settle();assert.equal(await raw('maya-abc'),child.raw)
 assert.deepEqual(errors,[]);console.log('PASS wire focus native SVG/hits/occupancy, exact CAS, mode toggle, library, readonly DPR '+dpr)
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped.catch(()=>{})}await rm(tmp,{recursive:true,force:true})}
