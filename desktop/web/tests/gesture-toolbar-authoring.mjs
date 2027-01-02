// Actual host service and Chromium, isolated synthetic workflow; withhold genuine HTTP receipts.
// STUDIO_DIAGNOSTIC_BASELINE=1 reports historical visual behavior, without the new contract assertions.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,mkdir,rm,writeFile,readFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const dir=await mkdtemp(join(tmpdir(),'studio-gesture-toolbar-'))
const output=process.env.STUDIO_TOOLBAR_OUTPUT, diagnostic=process.env.STUDIO_DIAGNOSTIC_BASELINE==='1'
if(output)await mkdir(output,{recursive:true})
let server,browser,page,url
const requests=[],errors=[],results=[]
const names=['撤销','重做','封装节点','适应画布','执行预检','导出 JSON','聚焦选区','克隆选区','创建分组','添加注释']
const button=name=>page.getByRole('button',{name,exact:true})
const source=()=>page.locator('article[data-node-id="source"] header')
const frames=()=>page.locator('article[data-node-id="frames"] header')
const note=()=>page.getByTestId('note-label')
const redraw=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
const actionOf=r=>r.url().endsWith('/api/authoring')?r.request().postDataJSON()?.action:''
async function receipt(action,fn){
 const [r]=await Promise.all([page.waitForResponse(r=>actionOf(r)===action),fn()])
 assert.equal(r.status(),200);const data=await r.json();await redraw();return data
}

const themeIds={'液态玻璃':'liquid-dark','黛青 · 扁平':'daiqing-dark','国风 · 扁平':'heritage'}
const themeControl=()=>page.getByRole('combobox',{name:'界面主题'})
const themeRoot=()=>page.locator('.zgy-root')
async function settledTheme(label){
 const expected=themeIds[label];assert(expected)
 await expect(themeControl()).toBeEnabled()
 const before=await themeRoot().getAttribute('data-zgy-theme'),quality=await themeRoot().getAttribute('data-zgy-quality')
 assert(Object.values(themeIds).includes(before));assert(['full','minimal'].includes(quality))
 const graph=join(dir,'drafts','maya-fbx','workspace.json'),bytes=await readFile(graph,'utf8')
 const count=requests.filter(a=>a==='appearance-set').length
 const expectedWrite=before!==expected
 const delayed=expectedWrite&&process.env.STUDIO_TOOLBAR_DELAY_APPEARANCE==='1'
 let handler,release,timer,fetched
 if(delayed){
   // Optional fault injection: the real service saves first, then we delay
   // only delivery of its real ACK. No manufactured response or app clock.
   let resolveFetched,rejectFetched
   const gate=new Promise(r=>release=r)
   fetched=new Promise((yes,no)=>{resolveFetched=yes;rejectFetched=no})
   timer=setTimeout(()=>rejectFetched(Error('real theme receipt not fetched')),10000)
   let hits=0
   handler=async route=>{
     if(route.request().postDataJSON()?.action!=='appearance-set')return route.continue()
     try{
       assert.equal(++hits,1)
       assert.deepEqual(route.request().postDataJSON(),{api:1,action:'appearance-set',theme:expected})
       const real=await route.fetch()
       assert.equal(real.status(),200,await real.text())
       assert.deepEqual(await real.json(),{api:1,appearance:{theme:expected,quality}})
       resolveFetched();await gate;await route.fulfill({response:real})
     }catch(error){rejectFetched(error);await route.abort().catch(()=>{})}
   }
   await page.route('**/api/authoring',handler)
 }
 const ack=expectedWrite?page.waitForResponse(r=>actionOf(r)==='appearance-set'):null
 try{
   await themeControl().click();await page.getByRole('option',{name:label,exact:true}).click()
   if(delayed){
     const graphActions=()=>requests.filter(a=>['edit','layout','gesture-commit','gesture-receipt','undo','redo','compose'].includes(a))
     const actions=graphActions()
     await fetched;const since=performance.now()
     const held=async()=>{
       await expect(themeRoot()).toHaveAttribute('data-zgy-theme',before)
       await expect(themeRoot()).toHaveAttribute('data-zgy-quality',quality)
       await expect(themeControl()).toBeDisabled()
       assert.equal(requests.filter(a=>a==='appearance-set').length,count+1)
       assert.deepEqual(graphActions(),actions)
       assert.equal(await readFile(graph,'utf8'),bytes)
     }
     await held();await page.waitForTimeout(800);await held()
     console.log(JSON.stringify({label:'toolbar-theme-ack-held-test-only',serverSaved:true,elapsedMs:performance.now()-since,requested:expected,displayed:before,gestureEditsDelta:0}))
     release()
   }
   if(ack){
     const r=await ack;assert.equal(r.status(),200,await r.text())
     assert.deepEqual(r.request().postDataJSON(),{api:1,action:'appearance-set',theme:expected})
     assert.deepEqual(await r.json(),{api:1,appearance:{theme:expected,quality}})
   }
 }finally{
   clearTimeout(timer)
   if(handler){release();await page.unroute('**/api/authoring',handler)}
 }
 await expect(themeRoot()).toHaveAttribute('data-zgy-theme',expected)
 await expect(themeRoot()).toHaveAttribute('data-zgy-quality',quality)
 await expect(themeControl()).toBeEnabled();await redraw()
 // The authoritative ACK updates the root, but actual CSS transitions may
 // still interpolate. Wait only for transitions affecting the measured
 // toolbars (including their ancestors); never disable animation or alter CSS.
 await page.waitForFunction(()=>{
   const toolbars=[...document.querySelectorAll('.canvas-toolbar,.selection-tools')]
   return toolbars.length===2&&!document.getAnimations().some(a=>{
     const t=a.effect?.target
     return a instanceof CSSTransition&&t instanceof Element&&
       toolbars.some(bar=>bar.contains(t)||t.contains(bar))&&(a.pending||a.playState==='running')
   })
 })
 await redraw()
 assert.equal(requests.filter(a=>a==='appearance-set').length,count+Number(expectedWrite))
 assert.equal(await readFile(graph,'utf8'),bytes,'theme selection cannot write workflow/history')
 console.log(JSON.stringify({label:'toolbar-theme-ready',before,theme:expected,quality,appearanceSetDelta:Number(expectedWrite)}))
}
async function sample(label){
 const computed=await page.evaluate(names=>{
  const describe=el=>{
   const s=getComputedStyle(el),r=el.getBoundingClientRect()
   return {disabled:el.disabled,aria:el.getAttribute('aria-disabled'),role:el.getAttribute('role'),geometry:[r.x,r.y,r.width,r.height],
    style:{opacity:s.opacity,color:s.color,backgroundColor:s.backgroundColor,backgroundImage:s.backgroundImage,borderColor:s.borderColor,boxShadow:s.boxShadow,filter:s.filter,transform:s.transform}}
  }
  const buttons=[...document.querySelectorAll('.canvas-toolbar button,.selection-tools button')]
  const status=document.querySelector('[data-testid="gesture-save-status"]')
  return {theme:document.querySelector('.zgy-root')?.getAttribute('data-zgy-theme'),quality:document.querySelector('.zgy-root')?.getAttribute('data-zgy-quality'),buttons:Object.fromEntries(names.map(name=>[name,describe(buttons.find(b=>b.textContent.trim()===name))])),
    status:status?{...describe(status),text:status.textContent.trim()}:null}
 },names)
 if(output)await page.locator('.canvas-toolbar').screenshot({path:join(output,label+'-toolbar.png')})
 if(output)await page.locator('.selection-tools').screenshot({path:join(output,label+'-selection.png')})
 return computed
}
async function heldGesture(theme,type,handle,action,kind='success'){
 action=diagnostic?action:'gesture-commit'
 const target=await handle.boundingBox(),x=target.x+target.width*.4,y=target.y+Math.min(target.height*.5,14)
 await page.mouse.move(x,y);await page.waitForTimeout(300)
 const prefix=theme+'-'+type+'-'+kind
 const before=await sample(prefix+'-before')
 const preflightBefore=requests.filter(a=>a==='preflight').length
 const position=await handle.boundingBox()
 await page.mouse.down();await page.mouse.move(x+28,y+18,{steps:8});await redraw()
 const moving=await sample(prefix+'-moving'),movedPosition=await handle.boundingBox()
 assert.ok(Math.abs(movedPosition.x-position.x-28)<1.6)
 assert.equal(before.buttons['重做'].disabled,true,'redo genuinely disabled')
 assert.equal(before.buttons['撤销'].disabled,false,'undo genuinely available before')
 let resolveFetched,rejectFetched,release,intercepted=false,original
 const gate=new Promise(r=>release=r),fetched=new Promise((r,j)=>{resolveFetched=r;rejectFetched=j})
 const timer=setTimeout(()=>rejectFetched(Error('receipt not intercepted')),10000)
 const handler=async route=>{
   const p=route.request().postDataJSON()
   if(intercepted||p?.action!==action)return route.continue()
   intercepted=true;original=p
   try{
    // The real service receives all successful/conflict requests. For a network failure
    // no write occurs; abort the transport after the observation window.
    if(kind==='failure'){resolveFetched(0);await gate;await route.abort('failed');return}
    if(kind==='conflict'){
      const token=await page.locator('meta[name=studio-session]').getAttribute('content')
      const winner=await page.request.post(route.request().url(),{
        headers:{Origin:new URL(url).origin,'X-Studio-Session':token},
        data:{api:1,action:'layout',workspace:p.workspace,revision:p.revision,operation:{...p.operation,x:p.operation.x+35,y:p.operation.y+26}}
      })
      assert.equal(winner.status(),200)
    }
    const response=await route.fetch()
    resolveFetched(response.status());await gate;await route.fulfill({response})
   }catch(error){rejectFetched(error);await route.abort().catch(()=>{})}
 }
 await page.route('**/api/authoring',handler)
 let held,after,afterActions,attempted=0,serverState
 try{
  const ack=kind==='failure'?page.waitForEvent('requestfailed',{predicate:r=>r.url().endsWith('/api/authoring')&&r.postDataJSON()?.action===action}):page.waitForResponse(r=>actionOf(r)===action)
  await page.mouse.up();assert.equal(await fetched,kind==='conflict'?409:kind==='failure'?0:200)
  await page.waitForTimeout(250);held=await sample(prefix+'-held')
  const count=requests.length
  let preflight=null
  if(!diagnostic){
   // A deliberate structural action establishes a barrier. It must wait for
   // receipt proof and the authoritative load, and never submit while held.
   const r=await button('执行预检').boundingBox()
   await page.mouse.click(r.x+r.width/2,r.y+r.height/2);attempted++
   await page.waitForTimeout(100)
   assert.equal(requests.length,count,'gesture save pending must not submit other commands')
   // Additional mouse and keyboard actions during the explicit barrier may
   // not submit another command or change this operation's target.
   for(const name of ['撤销','封装节点','导出 JSON','添加注释']){
     const l=button(name),r=await l.boundingBox()
     await page.mouse.click(r.x+r.width/2,r.y+r.height/2);attempted++
   }
   await page.keyboard.press('Control+z');await page.keyboard.press('Control+d')
   assert.equal(requests.length,count,'only one structural action can wait behind this barrier')
   assert.equal(await page.getByTestId('annotation-input').count(),0)
   assert.equal(await page.getByRole('button',{name:'确认封装',exact:true}).count(),0)
   afterActions=await sample(prefix+'-held-after-actions')
   const afterPosition=await handle.boundingBox()
   assert.ok(Math.abs(afterPosition.x-movedPosition.x)<1.6&&Math.abs(afterPosition.y-movedPosition.y)<1.6,'pending gesture must not change graph/view')
   if(kind==='success')preflight=page.waitForResponse(r=>actionOf(r)==='preflight')
  }
  const proof=diagnostic?null:page.waitForResponse(r=>actionOf(r)==='gesture-receipt')
  const reload=!diagnostic&&kind==='success'?page.waitForResponse(r=>actionOf(r)==='load'):null
  release();const response=await ack
  if(kind!=='failure')assert.equal(response.status(),kind==='conflict'?409:200)
  if(proof){const r=await proof;assert.equal(r.status(),200);assert.equal((await r.json()).status,kind==='success'?'current':'unknown')}
  if(reload)assert.equal((await reload).status(),200)
  if(preflight){
   assert.equal((await preflight).status(),200)
   assert.deepEqual(requests.slice(count),['gesture-receipt','load','preflight'])
   assert.equal(await page.evaluate(()=>{const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented}),false,'confirmed queue can close normally')
  }
  if(!diagnostic && kind!=='success'){
   await page.getByRole('button',{name:'导出待确认手势',exact:true}).waitFor()
   assert.equal(requests.filter(a=>a==='preflight').length,preflightBefore,'failed gesture must not cross the structural barrier')
   const token=await page.locator('meta[name=studio-session]').getAttribute('content')
   const load=await page.request.post(new URL('/api/authoring',url).href,{headers:{Origin:new URL(url).origin,'X-Studio-Session':token},data:{api:1,action:'load',workspace:'maya-fbx'}})
   assert.equal(load.status(),200);serverState=await load.json()
   assert.equal(await page.evaluate(()=>{const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented}),true,'unconfirmed queue must retain close warning')
   const [download]=await Promise.all([page.waitForEvent('download'),page.getByRole('button',{name:'导出待确认手势',exact:true}).click()])
   const recovery=JSON.parse(await readFile(await download.path(),'utf8'))
   assert.equal(recovery.workspace,original.workspace)
   assert.deepEqual(recovery.unconfirmed,[{workspace:original.workspace,gestureId:original.gestureId,operation:original.operation,revision:original.revision}])
   assert.deepEqual(requests.slice(count),['gesture-receipt'],'queries are read-only, no automatic replay')
   await download.delete()
  }
  await redraw();await page.mouse.move(x,y);await page.waitForTimeout(300)
  after=await sample(prefix+'-after')
  const finalPosition=await handle.boundingBox()
  assert.ok(Math.abs(finalPosition.x-movedPosition.x)<1.6&&Math.abs(finalPosition.y-movedPosition.y)<1.6,'released projection remains visible')
  if(kind!=='success'){
   const zoom=await page.locator('.workspace').evaluate(e=>new DOMMatrix(getComputedStyle(e).transform).a)
   const origin=await page.locator('.workspace').evaluate(el=>{const r=el.getBoundingClientRect();return {x:r.x,y:r.y}})
   const authoritative=serverState.layout.notes[0]
   const expected=kind==='failure'?position:{x:movedPosition.x+35*zoom,y:movedPosition.y+26*zoom}
   assert.ok(Math.abs(origin.x+authoritative.x*zoom-expected.x)<1.6&&Math.abs(origin.y+authoritative.y*zoom-expected.y)<1.6,'actual server retained the correct durable position')
  }
 }finally{clearTimeout(timer);release();await page.unroute('**/api/authoring',handler)}
 const checks=names.map(name=>({name,before:before.buttons[name],held:held.buttons[name],moving:moving.buttons[name],after:after.buttons[name]}))
 const changed=checks.filter(c=>JSON.stringify(c.before.style)!==JSON.stringify(c.held.style)).map(c=>c.name)
 const disabled=checks.filter(c=>!c.before.disabled&&c.held.disabled).map(c=>c.name)
 results.push({theme,type,kind,changed,disabled,attempted,before,moving,held,afterActions,after})
 if(!diagnostic){
  for(const stage of [before,moving,held,afterActions,after]){assert.equal(stage.theme,themeIds[theme],'gesture samples must retain requested authoritative theme');assert.equal(stage.quality,before.quality)}
  assert.equal(before.status,null);assert.equal(held.status,null);assert.equal(after.status,null,'no new save indicator per latest user request')
  for(const c of checks){
   assert.equal(c.moving.disabled,c.before.disabled,c.name+' moving native disabled must not flash')
   assert.deepEqual(c.moving.style,c.before.style,c.name+' moving material must remain stable')
   assert.equal(c.held.disabled,c.before.disabled,c.name+' native disabled must not flash')
   assert.deepEqual(c.held.style,c.before.style,c.name+' computed material must remain stable')
   assert.deepEqual(c.held.geometry,c.before.geometry,c.name+' location must remain stable')
   if(kind==='success')assert.equal(c.after.disabled,c.before.disabled,c.name+' restore semantic availability')
   if(!c.before.disabled&&c.name!=='适应画布')assert.equal(c.held.aria,null,c.name+' remains available for deliberate action while saving')
  }
 }else assert.ok(disabled.length>=5,'historical disabled flash observed')
}
try{
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',join(dir,'drafts'),'--module-directory',join(dir,'library')],{cwd:root,stdio:['ignore','pipe','pipe']})
 url=await new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error('server timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);resolve(m[0])}});server.once('exit',reject)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1680,height:980}});page.setDefaultTimeout(15000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON()?.action)})
 page.on('pageerror',e=>errors.push(String(e)))
 await receipt('load',()=>page.goto(url))
 await page.waitForFunction(()=>[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='刷新模块库'&&!b.disabled))
 await page.getByTestId('create-canvas-note').click()
 await page.getByTestId('annotation-input').fill('持续保存测试')
 await receipt('layout',()=>page.getByTestId('annotation-save').click())
 const themes=['液态玻璃','黛青 · 扁平','国风 · 扁平']
 for(const theme of themes){
  await settledTheme(theme)
  await source().click();await heldGesture(theme,'node',source(),'edit')
 }
 if(!diagnostic){
  await source().click();await frames().click({modifiers:['Control']})
  await heldGesture(themes[2],'group',source(),'edit')
  await heldGesture(themes[2],'note',note(),'layout')
  await heldGesture(themes[2],'note',note(),'layout','conflict')
  // A fault freezes this window. A fresh independent window observes the
  // authoritative server without discarding the previous pending intent.
  page=await browser.newPage({viewport:{width:1680,height:980}});page.setDefaultTimeout(15000)
  page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON()?.action)})
  page.on('pageerror',e=>errors.push(String(e)))
  await receipt('load',()=>page.goto(url))
  await page.waitForFunction(()=>[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='刷新模块库'&&!b.disabled))
  await settledTheme(themes[2])
  await heldGesture(themes[2],'note',note(),'layout','failure')
 }
 assert.deepEqual(errors,[])
 console.log(JSON.stringify({diagnostic,results},null,2))
 if(output)await writeFile(join(output,'report.json'),JSON.stringify({diagnostic,results},null,2))
}finally{
 if(browser)await browser.close()
 if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}
 await rm(dir,{recursive:true,force:true})
}
