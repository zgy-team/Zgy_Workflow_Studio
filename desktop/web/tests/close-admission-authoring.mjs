// Real browser App wiring, in a temporary test-only Vite bundle. The test
// transform exposes a private component context solely to this fixture;
// the production App source and dist are never changed or given a new IPC.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,readdir,rm,access} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {build} from 'vite'
import {chromium} from '@playwright/test'
import config from '../vite.config.js'
const root=fileURLToPath(new URL('../../../',import.meta.url)),web=fileURLToPath(new URL('../',import.meta.url))
const temp=await mkdtemp(join(tmpdir(),'studio-close-admission-browser-'))
const dist=join(temp,'test-dist'),marker='__STUDIO_TEST_ONLY_CLOSE_CONTEXT__'
let browser
const waitFor=async(fn,name)=>{const end=Date.now()+20000;while(Date.now()<end){if(await fn())return;await new Promise(r=>setTimeout(r,20))}throw Error('timeout: '+name)}
const contextCode='window.'+marker+'=Object.freeze(trustedCloseContext)'
const testPlugin={name:'close-admission-test-only',enforce:'pre',transform(code,id){
 if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){
  const needle='function warnClose(e){'
  assert(code.includes(needle),'App close context moved')
  return code.replace(needle,contextCode+'\n'+needle)
 }
}}
const serverCode=`
import sys
from launch_web_studio import server_for
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3],durable_gestures=sys.argv[4]=='1')
print("http://127.0.0.1:%d/"%s.server_port,flush=True)
s.serve_forever()
`
async function start(name,durable){
 const folder=join(temp,name),drafts=join(folder,'drafts')
 await mkdir(folder,{recursive:true})
 const child=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',serverCode,dist,drafts,join(folder,'modules'),durable?'1':'0'],{cwd:root,stdio:['ignore','pipe','pipe']})
 const ended=once(child,'exit');let errors='',ctx
 child.stderr.on('data',b=>errors=(errors+String(b)).slice(-3000))
 try{
  const origin=await new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>reject(Error('server timeout '+errors)),15000)
   child.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);resolve(m[0])}})
   ended.then(v=>{clearTimeout(timer);reject(Error('server exited '+v+' '+errors))})
  })
  ctx=await browser.newContext({viewport:{width:1680,height:980}})
  const page=await ctx.newPage(),requests=[],pageErrors=[]
  page.on('pageerror',e=>pageErrors.push(String(e)))
  page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
  await page.goto(origin)
  const read=()=>page.evaluate(key=>window[key].readState(),marker)
  const freeze=value=>page.evaluate(({key,value})=>window[key].freeze(value),{key:marker,value})
  const drain=()=>page.evaluate(key=>window[key].drain(),marker)
  await waitFor(async()=>{try{const s=await read();return s.workspace==='maya-fbx'&&!s.busy&&s.revision}catch{return false}},'initial authoritative graph')
  return {folder,drafts,child,ended,page,requests,pageErrors,read,freeze,drain,
    async stop(){await ctx.close();if(child.exitCode===null&&!child.signalCode){child.kill();await ended}}}
 }catch(e){if(ctx)await ctx.close();if(child.exitCode===null&&!child.signalCode){child.kill();await ended}throw e}
}
const header=s=>s.page.locator('article[data-node-id="source"] header')
const redraw=s=>s.page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
async function drag(s,dx,dy){
 const box=await header(s).boundingBox(),x=box.x+box.width*.38,y=box.y+Math.min(box.height*.5,14)
 await s.page.mouse.move(x,y);await s.page.mouse.down();await s.page.mouse.move(x+dx,y+dy,{steps:8});await s.page.mouse.up();await redraw(s)
}
const actions=(s,name)=>s.requests.filter(p=>p.action===name)
try{
 assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker),'test-only marker must not be in production App')
 await build({...config,configFile:false,root:web,plugins:[testPlugin,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
 const assets=await readdir(join(dist,'assets'))
 assert((await Promise.all(assets.filter(f=>f.endsWith('.js')).map(f=>readFile(join(dist,'assets',f),'utf8')))).some(code=>code.includes(marker)))
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 for(const durable of [false,true]){
  const s=await start(durable?'durable':'memory',durable),phase=durable?'journal-append-batch':'gesture-commit'
  let release,closeRelease
  try{
   assert.deepEqual(await s.read(),{workspace:'maya-fbx',revision:(await s.read()).revision,mode:durable?'durable':'memory',
     pending:0,undurable:0,active:false,busy:false,drafts:false,unknown:false,fault:false})
   // A real Shift marquee is local selection state. The existing private
   // close fixture must retire it synchronously, preserve the base selection,
   // and reject both its release and a new frozen physical box.
   const sel=()=>s.page.locator('article[data-node-id][aria-selected="true"]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
   await header(s).click();await redraw(s)
   const initialSelection=await sel(),initialRequests=s.requests.length
   assert.deepEqual(initialSelection,['source'])
   // Only the existing private close test fixture controls the freeze.
   await s.page.getByTestId('connection-overview-toggle').click();await redraw(s)
   const connection=s.page.getByTestId('connection-overview').getByTestId('connection-locate').first()
   assert(await connection.isEnabled());const connectionCamera=await s.page.locator('.workspace').evaluate(el=>el.style.transform)
   await s.freeze(true);await redraw(s);assert(await connection.isDisabled())
   await connection.scrollIntoViewIfNeeded();const cbox=await connection.boundingBox();await s.page.mouse.click(cbox.x+cbox.width/2,cbox.y+cbox.height/2);await redraw(s)
   assert.deepEqual(await sel(),initialSelection);assert.equal(await s.page.locator('.workspace').evaluate(el=>el.style.transform),connectionCamera);assert.equal(s.requests.length,initialRequests)
   const focusView=s.page.getByTestId('canvas-focus-toggle')
   assert(await focusView.isDisabled());await focusView.focus();await s.page.keyboard.press('Enter');assert.equal(await focusView.getAttribute('aria-pressed'),'false')
   await s.freeze(false);await redraw(s);assert(await connection.isEnabled())
   await focusView.click();await redraw(s);assert.equal(await focusView.getAttribute('aria-pressed'),'true');assert.equal(await s.page.locator('.workbench>.inspector').isVisible(),false)
   await s.freeze(true);await redraw(s);assert(await focusView.isDisabled());await focusView.focus();await s.page.keyboard.press('Space');assert.equal(await focusView.getAttribute('aria-pressed'),'true')
   await s.freeze(false);await redraw(s);assert(await focusView.isEnabled());await focusView.click();await redraw(s);assert.equal(await focusView.getAttribute('aria-pressed'),'false');assert.equal(await s.page.locator('.workbench>.inspector').isVisible(),true)
   assert.deepEqual(await sel(),initialSelection);assert.equal(s.requests.length,initialRequests)
   const p=await s.page.locator('.viewport').evaluate(v=>{const r=v.getBoundingClientRect()
     for(let y=r.top+15;y<r.bottom-60;y+=24)for(let x=r.left+15;x<r.right-60;x+=24)
       if(document.elementFromPoint(x,y)===v)return {x,y}
     throw Error('freeze fixture: no actual blank viewport point')
   })
   const beginBox=async()=>{await s.page.keyboard.down('Shift');await s.page.mouse.move(p.x,p.y);await s.page.mouse.down();await s.page.mouse.move(p.x+43,p.y+31,{steps:7});await redraw(s)}
   const releaseBox=async()=>{await s.page.mouse.up();await s.page.keyboard.up('Shift');await redraw(s)}
   await beginBox()
   await waitFor(async()=>await s.page.locator('.selection-marquee').count()===1&&Boolean((await s.read()).active),'real marquee active')
   await s.freeze(true)
   await waitFor(async()=>await s.page.locator('.selection-marquee').count()===0&&!(await s.read()).active,'frozen marquee retired')
   await releaseBox();assert.deepEqual(await sel(),initialSelection);assert.equal(s.requests.length,initialRequests)
   await beginBox();assert.equal(await s.page.locator('.selection-marquee').count(),0);await releaseBox()
   assert.deepEqual(await sel(),initialSelection);assert.equal(s.requests.length,initialRequests)
   await s.freeze(false)
   // A group-title press/drag is another local selection actor. Freeze
   // must retire it before its eventual physical release; a frozen native
   // title cannot start another drag or accidentally enter its edit dialog.
   await header(s).click()
   await s.page.locator('article[data-node-id="frames"] header').click({modifiers:['Control']})
   await s.page.getByTestId('create-visual-group').click()
   await s.page.getByTestId('annotation-input').fill('冻结标题拖动')
   const groupSave=s.page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='layout')
   await s.page.getByTestId('annotation-save').click();assert.equal((await groupSave).status(),200)
   await waitFor(async()=>!(await s.read()).busy,'group creation settled')
   await s.page.locator('article[data-node-id="output"] header').click();await redraw(s)
   assert.deepEqual(await sel(),['output'])
   const title=s.page.getByTestId('group-label'),titleBox=await title.boundingBox(),sourceBox=await header(s).boundingBox(),groupRequests=s.requests.length
   assert.ok(titleBox&&sourceBox)
   const titlePress=async()=>{const x=titleBox.x+titleBox.width*.5,y=titleBox.y+titleBox.height*.5;await s.page.mouse.move(x,y);await s.page.mouse.down();await s.page.mouse.move(x+31,y+19,{steps:8});await redraw(s)}
   await titlePress();await waitFor(async()=>Boolean((await s.read()).active),'real group title active')
   assert.notDeepEqual(await header(s).boundingBox(),sourceBox)
   await s.freeze(true);await waitFor(async()=>!(await s.read()).active,'frozen title actor retired')
   await s.page.mouse.up();await redraw(s)
   assert.deepEqual(await header(s).boundingBox(),sourceBox);assert.deepEqual(await sel(),['output'])
   assert.equal(s.requests.length,groupRequests);assert.equal(await s.page.getByTestId('annotation-input').count(),0)
   assert.equal(await title.isDisabled(),true)
   await titlePress();await s.page.mouse.up();await redraw(s)
   assert.deepEqual(await header(s).boundingBox(),sourceBox);assert.deepEqual(await sel(),['output'])
   assert.equal(s.requests.length,groupRequests);assert.equal(await s.page.getByTestId('annotation-input').count(),0)
   await s.freeze(false);await header(s).click();await redraw(s)
   // A library drag is transient authoring state, not a graph mutation.
   // Freezing the private fixture gate must cancel its pointer lifecycle before
   // an ordinary mouse release can create a node.
   const card=s.page.locator('.module-row[data-library-source="builtin"]').filter({has:s.page.getByRole('button',{name:'添加 输出位置',exact:true})})
   const label=card.locator('strong');await label.scrollIntoViewIfNeeded()
   const labelBox=await label.boundingBox(),view=await s.page.locator('.viewport').boundingBox()
   const beforeDragWrites=s.requests.length
   await s.page.mouse.move(labelBox.x+labelBox.width/2,labelBox.y+labelBox.height/2)
   await s.page.mouse.down();await s.page.mouse.move(view.x+view.width*.65,view.y+view.height*.65,{steps:9})
   await waitFor(async()=>Boolean((await s.read()).active),'library pointer active')
   await s.freeze(true);await waitFor(async()=>!(await s.read()).active,'frozen library drag canceled')
   await s.page.mouse.up();await redraw(s)
   assert.equal(await s.page.locator('[data-testid="library-drag-preview"]').count(),0)
   assert.equal(s.requests.length,beforeDragWrites,'canceled library drag cannot write')
   await s.freeze(false)
   await s.page.route('**/api/authoring',async route=>{
    const p=route.request().postDataJSON()
    if(p.action===phase&&!release){
     const response=await route.fetch();assert.equal(response.status(),200)
     await new Promise(r=>release=r);return route.fulfill({response})
    }
    if(durable&&p.action==='journal-close'&&!closeRelease){
     const response=await route.fetch();assert.equal(response.status(),200)
     await new Promise(r=>closeRelease=r);return route.fulfill({response})
    }
    return route.continue()
   })
   await drag(s,26,16);await waitFor(()=>Boolean(release),'first accepted actor ACK held')
   let pending=await s.read();assert.equal(pending.pending,1);assert.equal(pending.undurable,1)
   assert.equal(pending.active,false);assert.equal(pending.unknown,false)
   const projected=await header(s).boundingBox(),before=s.requests.length
   await s.freeze(true);await redraw(s)
   assert(await s.page.getByTestId('create-canvas-note').isDisabled())
   assert(await s.page.getByRole('button',{name:'重新读取',exact:true}).isDisabled())
   // Try new real pointer and keyboard operations while the accepted actor
   // is still in flight. They cannot enter the projection or graph API.
   await drag(s,20,12);await s.page.keyboard.press('ArrowRight');await redraw(s)
   assert.deepEqual(await header(s).boundingBox(),projected)
   assert.equal(s.requests.length,before)
   const drained=s.drain();release()
   if(durable){
    await waitFor(()=>Boolean(closeRelease),'durable cleanup ACK held')
    assert.equal((await s.read()).pending,0)
    closeRelease()
   }
   assert.equal(await drained,true)
   assert.equal((await s.read()).pending,0);assert.equal((await s.read()).fault,false)
   assert.equal(actions(s,durable?'journal-commit-with-marker':'gesture-commit').length,1)
   await s.freeze(false);await redraw(s)
   assert(!await s.page.getByTestId('create-canvas-note').isDisabled())
   await s.page.unroute('**/api/authoring')
   if(!durable){
    // A normal mutation that has actually reached the server but loses ACK
    // must stay unknown even if a later load observes an authoritative graph.
    let layoutRelease
    await s.page.route('**/api/authoring',async route=>{
     const p=route.request().postDataJSON()
     if(p.action!=='layout')return route.continue()
     const response=await route.fetch();assert.equal(response.status(),200)
     await new Promise(r=>layoutRelease=r);return route.abort('failed')
    })
    await s.page.getByTestId('create-canvas-note').click();await s.page.getByTestId('annotation-input').fill('未确认注释文字')
    assert((await s.read()).drafts)
    await s.page.getByTestId('annotation-save').click()
    await waitFor(()=>Boolean(layoutRelease),'ordinary write ACK held')
    assert((await s.read()).busy);assert(!(await s.read()).unknown)
    layoutRelease();await waitFor(async()=>{const q=await s.read();return q.unknown&&!q.busy},'ordinary unknown retained')
    assert.equal(await s.page.getByTestId('annotation-input').inputValue(),'未确认注释文字')
    await s.page.getByTestId('annotation-cancel').click()
    await s.page.unroute('**/api/authoring')
    await s.page.getByRole('button',{name:'重新读取',exact:true}).click()
    await waitFor(async()=>!(await s.read()).busy,'reload after ordinary ambiguity')
    assert((await s.read()).unknown,'unrelated load does not clear unknown')
    // A buffered ordinary parameter remains visible after failed ACK.
    await header(s).click()
    const input=s.page.getByLabel('源场景',{exact:true})
    await input.fill('C:/Synthetic/close-contract.ma');assert((await s.read()).drafts)
    await s.page.route('**/api/authoring',async route=>{
     if(route.request().postDataJSON().action!=='edit')return route.continue()
     const response=await route.fetch();assert.equal(response.status(),200);return route.abort('failed')
    })
    await input.press('Tab')
    await waitFor(async()=>actions(s,'edit').length>0&&!(await s.read()).busy,'failed ordinary field write')
    assert.equal(await input.inputValue(),'C:/Synthetic/close-contract.ma')
    assert((await s.read()).drafts);assert((await s.read()).unknown)
   }
   assert.deepEqual(s.pageErrors,[])
  }finally{release?.();closeRelease?.();await s.stop()}
 }
 // One isolated typed-frame workspace checks actual private freeze without
 // adding a test-only control to production. Ordinary admitted writes are
 // allowed to settle even while the native admission gate is frozen.
 const frame=await start('frame-freeze',false)
 let unlock
 try{
  await frame.page.locator('article[data-node-id="frames"] header').click()
  const editor=frame.page.getByTestId('frame-range-editor'),mode=editor.getByLabel('时间范围来源'),first=editor.getByLabel('起始帧'),last=editor.getByLabel('结束帧')
  await mode.focus();await mode.press('End');await first.fill('99');await last.fill('1')
  const before=frame.requests.length
  assert((await frame.read()).drafts)
  await frame.freeze(true);await redraw(frame)
  assert(await mode.isDisabled());assert(await first.isDisabled());assert(await last.isDisabled())
  assert((await frame.read()).drafts);assert.equal(frame.requests.length,before)
  await frame.freeze(false);await redraw(frame)
  assert.equal(await first.inputValue(),'99');assert.equal(await last.inputValue(),'1')
  await first.focus();await first.press('Escape');await redraw(frame)
  assert.equal(await mode.inputValue(),'scene');assert(!(await frame.read()).drafts);assert.equal(frame.requests.length,before)
  await mode.focus();await mode.press('End');await first.fill('-3');await last.fill('0')
  const accepted=frame.page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='edit')
  await frame.page.route('**/api/authoring',async route=>{
    if(route.request().postDataJSON()?.action!=='edit')return route.continue()
    const actual=await route.fetch();assert.equal(actual.status(),200)
    await new Promise(r=>unlock=r);return route.fulfill({response:actual})
  })
  await last.press('Enter');await waitFor(()=>Boolean(unlock),'typed frame real CAS ACK held')
  assert((await frame.read()).busy);assert(!(await frame.read()).unknown)
  const sent=frame.requests.filter(r=>r.action==='edit')
  assert.equal(sent.length,1);assert.deepEqual(sent[0].operations,[{kind:'params',id:'frames',values:{frames:[-3,0]}}])
  await frame.freeze(true);await redraw(frame);assert(await mode.isDisabled())
  const frozenCount=frame.requests.length
  unlock();assert.equal((await accepted).status(),200)
  await waitFor(async()=>!(await frame.read()).busy,'exact admitted frame ACK settled under freeze')
  assert(!(await frame.read()).unknown);assert(!(await frame.read()).drafts)
  assert.equal(frame.requests.length,frozenCount);assert.equal(frame.requests.filter(r=>r.action==='edit').length,1)
  await frame.freeze(false);await redraw(frame)
  assert.equal(await first.inputValue(),'-3');assert.equal(await last.inputValue(),'0')
  assert.equal(await editor.locator('.frame-range-error').count(),0)
  // Use only the pre-existing private fixture gate, never a production hook.
  // Real topology CAS admitted before freeze must settle without unknown.
  await frame.page.unroute('**/api/authoring')
  unlock=undefined
  const area=frame.page.locator('.viewport'),tool=frame.page.getByTestId('selection-arrange'),option=tool.locator('option[value="topology"]')
  await area.focus();await frame.page.keyboard.press('Control+a');await redraw(frame)
  assert.equal(await frame.page.locator('article[data-node-id][aria-selected="true"]').count(),4)
  assert(!(await option.isDisabled()))
  const previous=await frame.read(),beforeTopology=frame.requests.length
  const exact=frame.page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='edit')
  await frame.page.route('**/api/authoring',async route=>{
    if(route.request().postDataJSON()?.action!=='edit')return route.continue()
    const actual=await route.fetch();assert.equal(actual.status(),200)
    await new Promise(r=>unlock=r);return route.fulfill({response:actual})
  })
  await tool.focus();await tool.press('End');await waitFor(()=>Boolean(unlock),'real topology CAS ACK held')
  const operation=frame.requests.at(-1);assert.equal(operation.action,'edit')
  assert(operation.operations.length>0&&operation.operations.every(op=>op.kind==='move'))
  assert((await frame.read()).busy);assert(!(await frame.read()).unknown)
  await frame.freeze(true);await redraw(frame);assert(await option.isDisabled())
  unlock();const received=await exact;assert.equal(received.status(),200)
  const responseGraph=await received.json()
  await waitFor(async()=>!(await frame.read()).busy,'exact admitted topology ACK settled under freeze')
  const current=await frame.read();assert(!current.unknown);assert(!current.drafts);assert.notEqual(current.revision,previous.revision)
  assert.equal(current.revision,responseGraph.revision);assert.equal(frame.requests.length,beforeTopology+1)
  await frame.freeze(false);await redraw(frame);await frame.page.unroute('**/api/authoring')
  await area.focus();await frame.page.keyboard.press('Control+a');await redraw(frame)
  assert(!(await option.isDisabled()))
  // Seed one same-ref builtin through the actual authoring endpoint and reload.
  const token=await frame.page.locator('meta[name="studio-session"]').getAttribute('content'),origin=new URL(frame.page.url()).origin
  const external=async(action,extra={})=>{const r=await frame.page.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:{api:1,action,workspace:'maya-fbx',...extra}});assert.equal(r.status(),200);return r.json()}
  const authoritative=await external('load');await external('edit',{revision:authoritative.revision,operations:[{kind:'add',id:'batch_extra',ref:'builtin.maya.context.frames@1.0.0',params:{frames:[4,9]},x:1000,y:650}]})
  await frame.page.getByRole('button',{name:'重新读取',exact:true}).click();await waitFor(async()=>!(await frame.read()).busy,'batch fixture reload');await frame.page.getByRole('button',{name:'适应画布',exact:true}).click();await redraw(frame)
  await frame.page.locator('article[data-node-id="frames"] header').click();await frame.page.locator('article[data-node-id="batch_extra"] header').click({modifiers:['Control']});await redraw(frame)
  const batchOpen=frame.page.getByTestId('frame-batch-open');assert(await batchOpen.isEnabled());await batchOpen.click();const batch=frame.page.getByTestId('frame-batch-editor'),bMode=batch.getByLabel('批量时间范围来源'),bStart=batch.getByLabel('批量起始帧'),bEnd=batch.getByLabel('批量结束帧'),bApply=batch.getByRole('button',{name:'应用到 2 个节点'})
  await bMode.focus();await bMode.press('End');await bStart.fill('0');await bEnd.fill('6');assert(await bApply.isEnabled());const batchBefore=frame.requests.length
  await frame.freeze(true);await redraw(frame);assert(await bApply.isDisabled());assert((await frame.read()).drafts);assert.equal(frame.requests.length,batchBefore)
  await frame.freeze(false);await redraw(frame);assert.equal(await bEnd.inputValue(),'6');unlock=undefined
  const batchAck=frame.page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='edit');await frame.page.route('**/api/authoring',async route=>{if(route.request().postDataJSON()?.action!=='edit')return route.continue();const actual=await route.fetch();assert.equal(actual.status(),200);await new Promise(r=>unlock=r);return route.fulfill({response:actual})})
  await bApply.click();await waitFor(()=>Boolean(unlock),'real frame batch CAS ACK held');assert((await frame.read()).busy);assert(!(await frame.read()).unknown)
  const ops=frame.requests.at(-1).operations;assert.equal(ops.length,2);assert.deepEqual(ops.map(o=>o.id).sort(),['batch_extra','frames']);for(const o of ops)assert.deepEqual(o,{kind:'params',id:o.id,values:{frames:[0,6]}})
  await frame.freeze(true);await redraw(frame);unlock();const batchReceived=await batchAck;assert.equal(batchReceived.status(),200);const batchState=await batchReceived.json();await waitFor(async()=>!(await frame.read()).busy,'exact batch ACK under freeze');const batchCurrent=await frame.read();assert(!batchCurrent.unknown);assert(!batchCurrent.drafts);assert.equal(batchCurrent.revision,batchState.revision);assert.equal(frame.requests.length,batchBefore+1);await frame.freeze(false);await redraw(frame);await frame.page.unroute('**/api/authoring');assert.deepEqual(frame.pageErrors,[])
  assert.deepEqual(frame.pageErrors,[])
 }finally{unlock?.();await frame.stop()}
 // Output directory proposals participate in the same real private close freeze.
 // Drive a second fixed output through the ordinary API. Only this isolated
 // fixture can freeze; the production bundle has no test-only native bridge.
 const outputCase=await start('output-batch-close',false)
 let finishOutput
 try{
  const x=outputCase.page,origin=new URL(x.url()).origin,token=await x.locator('meta[name="studio-session"]').getAttribute('content')
  const ext=async(action,extra={})=>{const r=await x.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:{api:1,workspace:'maya-fbx',action,...extra}});assert.equal(r.status(),200,await r.text());return r.json()}
  const startState=await ext('load')
  await ext('edit',{revision:startState.revision,operations:[{kind:'add',id:'second_output',ref:'builtin.context.output@1.0.0',params:{directory:'原路径',name:'保留基名'},x:910,y:290}]})
  const changed=x.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='load');await x.getByRole('button',{name:'重新读取',exact:true}).click();await changed;await waitFor(async()=>!(await outputCase.read()).busy,'output fixture ready');await x.getByRole('button',{name:'适应画布',exact:true}).click();await redraw(outputCase)
  await x.locator('article[data-node-id="output"] header').click();await x.locator('article[data-node-id="second_output"] header').click({modifiers:['Control']});await redraw(outputCase)
  await x.getByTestId('output-batch-open').click();const box=x.getByTestId('output-batch-editor'),input=box.getByLabel('批量输出目录',{exact:true}),apply=box.getByRole('button',{name:'应用到 2 个节点'});await input.fill('relative/只设置字段')
  const mark=outputCase.requests.length;assert((await outputCase.read()).drafts)
  await outputCase.freeze(true);await redraw(outputCase);assert(await input.isDisabled());assert(await apply.isDisabled());assert((await outputCase.read()).drafts);assert.equal(outputCase.requests.length,mark)
  await outputCase.freeze(false);await redraw(outputCase);assert.equal(await input.inputValue(),'relative/只设置字段')
  const ack=x.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='edit')
  await x.route('**/api/authoring',async route=>{if(route.request().postDataJSON()?.action!=='edit')return route.continue();const real=await route.fetch();assert.equal(real.status(),200);await new Promise(r=>finishOutput=r);await route.fulfill({response:real})})
  await apply.click();await waitFor(()=>Boolean(finishOutput),'real output batch ACK held');assert((await outputCase.read()).busy);assert(!(await outputCase.read()).unknown)
  await outputCase.freeze(true);await redraw(outputCase);finishOutput();const received=await ack;assert.equal(received.status(),200);const body=await received.json();await waitFor(async()=>!(await outputCase.read()).busy,'admitted output ACK under freeze')
  const state=await outputCase.read();assert(!state.drafts);assert(!state.unknown);assert.equal(state.revision,body.revision);assert.equal(outputCase.requests.length,mark+1)
  const operations=outputCase.requests.at(-1).operations;assert.deepEqual(operations.map(o=>o.id).sort(),['output','second_output']);for(const op of operations)assert.deepEqual(op,{kind:'params',id:op.id,values:{directory:'relative/只设置字段'}})
  await outputCase.freeze(false);await x.unroute('**/api/authoring');assert.deepEqual(outputCase.pageErrors,[])
 }finally{finishOutput?.();await outputCase.stop()}
 // Actual .118 entry through the pre-existing private native-close fixture.
 // Freeze a preliminary read before create, then an admitted write after real
 // index commit. Unknown receipts must keep close unsafe until exact readback.
 const draftCase=await start('template-draft-close',false)
 let releaseDraft
 try{
  const x=draftCase.page,origin=new URL(x.url()).origin,token=await x.locator('meta[name="studio-session"]').getAttribute('content')
  const ext=async(action,extra={})=>{const r=await x.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:{api:1,workspace:'maya-fbx',action,...extra}});assert.equal(r.status(),200,await r.text());return r.json()}
  const original=await ext('load'),made=await ext('compose',{revision:original.revision,ids:['output','frames'],name:'冻结模板'})
  const local=made.graph.nodes.find(n=>n.ref.startsWith('local.graph.')),source=join(draftCase.drafts,'maya-fbx','workspace.json'),before=await readFile(source),index=join(draftCase.drafts,'module_drafts','index.json')
  let waiting=x.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='load')
  await x.getByRole('button',{name:'重新读取',exact:true}).click();assert.equal((await waiting).status(),200)
  await waitFor(async()=>!(await draftCase.read()).busy,'draft source ready')
  await x.getByRole('button',{name:'适应画布',exact:true}).click();await x.locator('article[data-node-id="'+local.id+'"] header').click()
  waiting=x.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='inspect')
  await x.getByRole('button',{name:'进入复合节点',exact:true}).click();assert.equal((await waiting).status(),200);await redraw(draftCase)
  await x.getByTestId('composite-definition-toggle').click()
  const create=x.getByTestId('template-draft-create'),list=x.getByTestId('template-draft-list')
  await waitFor(()=>create.isEnabled(),'eligible template draft')
  const checkpoint=await draftCase.read(),startRequests=draftCase.requests.length
  await draftCase.freeze(true);await redraw(draftCase);assert(await create.isDisabled());assert(await list.isDisabled())
  for(const control of [create,list]){
    await control.scrollIntoViewIfNeeded();const r=await control.boundingBox();await x.mouse.click(r.x+r.width/2,r.y+r.height/2)
  }
  await redraw(draftCase);assert.equal(draftCase.requests.length,startRequests);await assert.rejects(access(index),{code:'ENOENT'})
  await draftCase.freeze(false);await redraw(draftCase)
  waiting=x.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='template-draft-list')
  await x.route('**/api/authoring',async route=>{
    if(route.request().postDataJSON()?.action!=='template-draft-list')return route.continue()
    const actual=await route.fetch();assert.equal(actual.status(),200);await new Promise(r=>releaseDraft=r);await route.fulfill({response:actual})
  })
  await create.click();await waitFor(()=>Boolean(releaseDraft),'held preliminary list');assert((await draftCase.read()).busy)
  await draftCase.freeze(true);await redraw(draftCase);releaseDraft();assert.equal((await waiting).status(),200)
  await waitFor(async()=>!(await draftCase.read()).busy,'held list retired under close freeze')
  assert.equal(draftCase.requests.length,startRequests+1);await assert.rejects(access(index),{code:'ENOENT'})
  assert(!(await draftCase.read()).unknown);await draftCase.freeze(false);await x.unroute('**/api/authoring');await redraw(draftCase)
  // Legitimate create now crosses the server commit point before freeze.
  releaseDraft=undefined;waiting=x.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='template-draft-create')
  await x.route('**/api/authoring',async route=>{
    if(route.request().postDataJSON()?.action!=='template-draft-create')return route.continue()
    const actual=await route.fetch();assert.equal(actual.status(),200);await new Promise(r=>releaseDraft=r);await route.fulfill({response:actual})
  })
  await create.click();await waitFor(()=>Boolean(releaseDraft),'real template index commit ACK held')
  const committed=await readFile(index);assert((await draftCase.read()).busy);assert(!(await draftCase.read()).unknown)
  await draftCase.freeze(true);await redraw(draftCase);releaseDraft();assert.equal((await waiting).status(),200)
  await waitFor(async()=>!(await draftCase.read()).busy,'valid template ACK settles under freeze')
  let state=await draftCase.read();assert(!state.unknown&&!state.drafts);assert.equal(state.revision,checkpoint.revision)
  assert.equal(draftCase.requests.length,startRequests+3);assert.deepEqual(await readFile(source),before)
  await draftCase.freeze(false);await x.unroute('**/api/authoring');await redraw(draftCase)
  // The same-origin already-saved response is now deliberately corrupted.
  // The actual store still has the identical committed bytes; the UI cannot
  // conclude success, and native close remains unknown until exact list/load.
  releaseDraft=undefined;waiting=x.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='template-draft-create')
  await x.route('**/api/authoring',async route=>{
    if(route.request().postDataJSON()?.action!=='template-draft-create')return route.continue()
    const actual=await route.fetch();assert.equal(actual.status(),200);const body=await actual.json();await new Promise(r=>releaseDraft=r);await route.fulfill({response:actual,json:{...body,snapshot_base64:'AA=='}})
  })
  await create.click();await waitFor(()=>Boolean(releaseDraft),'held malformed template ACK');await draftCase.freeze(true);releaseDraft();assert.equal((await waiting).status(),200)
  await waitFor(async()=>!(await draftCase.read()).busy&&Boolean((await draftCase.read()).unknown),'template unknown survives freeze')
  assert.deepEqual(await readFile(index),committed);assert.deepEqual(await readFile(source),before)
  await draftCase.freeze(false);await x.unroute('**/api/authoring');await redraw(draftCase)
  waiting=x.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='template-draft-list')
  await list.click();assert.equal((await waiting).status(),200);await waitFor(()=>x.getByTestId('template-draft-load').isEnabled(),'explicit template row')
  assert((await draftCase.read()).unknown)
  const load=x.getByTestId('template-draft-load'),refresh=x.getByTestId('template-draft-refresh')
  const count=draftCase.requests.length
  await draftCase.freeze(true);await redraw(draftCase);assert(await load.isDisabled());assert(await refresh.isDisabled());assert.equal(draftCase.requests.length,count)
  await draftCase.freeze(false);await redraw(draftCase)
  waiting=x.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='template-draft-load')
  await load.click();assert.equal((await waiting).status(),200)
  await waitFor(async()=>!(await draftCase.read()).busy&&!(await draftCase.read()).unknown,'exact explicit template readback clears close unknown')
  await x.getByTestId('template-draft-close').click();await redraw(draftCase);assert(await create.isDisabled())
  assert.equal(draftCase.requests.length,count+1);assert.deepEqual(await readFile(index),committed);assert.deepEqual(await readFile(source),before);assert.deepEqual(draftCase.pageErrors,[])
 }finally{releaseDraft?.();await draftCase.stop()}
 // Native gate freezes a real grid drag before release, never a synthetic pointer.
 const gridCase=await start('grid-freeze',false)
 try{const toggle=gridCase.page.getByTestId('grid-snap-toggle'),node=header(gridCase),pos=()=>node.evaluate(e=>{const n=e.closest('article[data-node-id]'),m=new DOMMatrix(getComputedStyle(n).transform);return[m.e,m.f]});await toggle.check();await redraw(gridCase);assert(await toggle.isChecked());const before=gridCase.requests.length,old=await pos(),r=await node.boundingBox(),x=r.x+r.width*.4,y=r.y+Math.min(r.height*.5,13)
  await gridCase.page.mouse.move(x,y);await gridCase.page.mouse.down();await gridCase.page.mouse.move(x+38,y+24,{steps:8});await redraw(gridCase);assert.notDeepEqual(await pos(),old);await gridCase.freeze(true);await redraw(gridCase);assert(await toggle.isDisabled());await gridCase.page.mouse.up();await redraw(gridCase);assert.deepEqual(await pos(),old);assert.equal(gridCase.requests.length,before);assert(!(await gridCase.read()).unknown);await gridCase.freeze(false);await redraw(gridCase);assert(await toggle.isChecked());assert(!(await toggle.isDisabled()));assert.deepEqual(gridCase.pageErrors,[])
 }finally{await gridCase.stop()}
 console.log('PASS: isolated real App admission classifier, B/C accepted drain, frozen real user inputs, ordinary lost ACK and buffered draft retention')
}finally{if(browser)await browser.close();await rm(temp,{recursive:true,force:true})}
