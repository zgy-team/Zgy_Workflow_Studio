// Actual host service and Chromium, isolated synthetic workflow; withhold genuine HTTP receipts.
// STUDIO_DIAGNOSTIC_BASELINE=1 reports historical visual behavior, without the new contract assertions.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,mkdir,rm,writeFile,readFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'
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
async function sample(label){
 const computed=await page.evaluate(names=>{
  const describe=el=>{
   const s=getComputedStyle(el),r=el.getBoundingClientRect()
   return {disabled:el.disabled,aria:el.getAttribute('aria-disabled'),role:el.getAttribute('role'),geometry:[r.x,r.y,r.width,r.height],
    style:{opacity:s.opacity,color:s.color,backgroundColor:s.backgroundColor,backgroundImage:s.backgroundImage,borderColor:s.borderColor,boxShadow:s.boxShadow,filter:s.filter,transform:s.transform}}
  }
  const buttons=[...document.querySelectorAll('.canvas-toolbar button,.selection-tools button')]
  const status=document.querySelector('[data-testid="gesture-save-status"]')
  return {buttons:Object.fromEntries(names.map(name=>[name,describe(buttons.find(b=>b.textContent.trim()===name))])),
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
  await page.locator('.topbar').getByRole('combobox').nth(1).click()
  await page.getByRole('option',{name:theme,exact:true}).click()
  await page.waitForTimeout(300)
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
  await page.locator('.topbar').getByRole('combobox').nth(1).click()
  await page.getByRole('option',{name:themes[2],exact:true}).click()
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
