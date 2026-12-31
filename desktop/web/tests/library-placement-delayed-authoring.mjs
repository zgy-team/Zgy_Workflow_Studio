// Real local authoring, delay only the successful edit response after server
// persistence. A camera gesture during that interval is user-owned.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-library-delay-'))
let server,browser,permit
const bounded=async(promise,label)=>{let timer;try{return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error(label)),20000)})])}finally{clearTimeout(timer)}}
try{
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',join(tmp,'drafts'),'--module-directory',join(tmp,'modules')],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('server startup')),20000);server.stdout.on('data',buf=>{const m=String(buf).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('exit',c=>no(Error('server exit '+c)))})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const page=await browser.newPage({viewport:{width:1680,height:980}}),errors=[],edits=[]
 page.on('pageerror',e=>errors.push(e.message))
 await page.goto(url)
 await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelector('.workspace .zgy-gnode'))
 const frames=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
 const camera=()=>page.locator('.workspace').evaluate(e=>{const m=new DOMMatrix(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
 const canvas=page.locator('.viewport'),add=page.getByRole('button',{name:'添加 输出位置',exact:true})
 const blank=page.getByRole('button',{name:/空白工作流/})
 let committed
 const pending=()=>new Promise(resolve=>{permit=resolve})
 let hold=pending(),seen=new Promise(resolve=>{committed=resolve})
 await page.route('**/api/authoring',async route=>{
   const data=route.request().postDataJSON()
   if(data.action!=='edit'||!data.operations.some(op=>op.kind==='add'))return route.continue()
   const response=await route.fetch()
   assert.equal(response.status(),200,await response.text())
   edits.push(data.operations);committed(data.operations)
   await hold
   await route.fulfill({response})
 })
 async function pan(dx,dy,wheel=0){
   const v=await canvas.boundingBox(),x=v.x+12,y=v.y+12
   await page.mouse.move(x,y);await page.mouse.down({button:'middle'})
   await page.mouse.move(x+dx,y+dy,{steps:6});await page.mouse.up({button:'middle'})
   if(wheel)await page.mouse.wheel(0,wheel)
   await frames()
 }
 const n=await page.locator('.workspace .zgy-gnode').count()
 // Mixed-size ungrouped nodes: the placement must use actual DOM height
 // rather than relying on the last grouped-node measurement.
 const tallStyle=await page.addStyleTag({content:'article[data-node-id="source"]{min-height:480px!important}'})
 assert.ok(await page.locator('article[data-node-id="source"]').evaluate(el=>el.offsetHeight)>=480)
 await frames()
 await pan(25,15,-800) // crowd viewport; late reveal would visibly jump
 const start=await camera()
 await add.click();const firstOps=await bounded(seen,'first add request not committed')
 assert.equal(await blank.isDisabled(),true,'workspace switch must be blocked while edit is unresolved')
 assert.equal(await add.isDisabled(),true,'no duplicate dispatch')
 await pan(140,95,180)
 const changed=await camera()
 assert.notDeepEqual(changed,start)
 permit()
 await page.waitForFunction(n=>document.querySelectorAll('.workspace .zgy-gnode').length===n+1,n)
 await frames()
 assert.deepEqual(await camera(),changed,'receipt replaced user pan/zoom')
 assert.equal(edits.length,1)
 const newId=firstOps.find(op=>op.kind==='add').id
 const collisions=await page.locator('.workspace').evaluate((root,id)=>{
   const added=root.querySelector('article[data-node-id="'+id+'"]').getBoundingClientRect()
   return [...root.querySelectorAll('article[data-node-id]')].filter(el=>{
     if(el.dataset.nodeId===id)return false
     const box=el.getBoundingClientRect()
     return box.left<added.right-1&&box.right>added.left+1&&box.top<added.bottom-1&&box.bottom>added.top+1
   }).map(el=>el.dataset.nodeId)
 },newId)
 assert.deepEqual(collisions,[],'actual node rectangle overlaps mixed-height existing graph')
 await tallStyle.evaluate(el=>el.remove())
 // Keep the real middle-button gesture held across a second successful edit
 // acknowledgement. The physical capture and further motion must survive.
 hold=pending();seen=new Promise(resolve=>{committed=resolve})
 await add.click();await bounded(seen,'add request not committed')
 const v=await canvas.boundingBox(),x=v.x+12,y=v.y+12
 await page.mouse.move(x,y);await page.mouse.down({button:'middle'})
 await page.mouse.move(x+40,y+30,{steps:4});await frames()
 const beforeAck=await camera()
 permit();await page.waitForFunction(n=>document.querySelectorAll('.workspace .zgy-gnode').length===n+2,n)
 await frames();assert.deepEqual(await camera(),beforeAck)
 assert.equal(await canvas.evaluate(el=>el.hasPointerCapture(1)),true,'edit acknowledgement dropped actual mouse capture')
 await page.mouse.move(x+100,y+70,{steps:6});await frames()
 const afterAck=await camera()
 assert.ok(Math.abs(afterAck.x-beforeAck.x-60)<.2&&Math.abs(afterAck.y-beforeAck.y-40)<.2,'ongoing user pan stopped after receipt')
 assert.equal(afterAck.z,beforeAck.z)
 await page.mouse.up({button:'middle'});await frames()
 assert.equal(edits.length,2)
 assert.equal(await blank.isEnabled(),true)
 // Switch workspace only once its edit settles; no old receipt may reset
 // the new camera or insert the previous node into the blank graph.
 await blank.click()
 await page.waitForFunction(()=>document.querySelector('.templates button.active')?.innerText.includes('空白工作流')&&document.querySelectorAll('.workspace .zgy-gnode').length===0)
 await pan(49,33,-90)
 const blankCamera=await camera();await frames()
 assert.deepEqual(await camera(),blankCamera)
 assert.equal(edits.length,2)
 // A passive page switch is allowed during a delayed request. Returning to
 // the canvas must not apply a reveal calculated for the hidden viewport.
 hold=pending();seen=new Promise(resolve=>{committed=resolve})
 await add.click();await bounded(seen,'add request not committed')
 await page.getByRole('button',{name:'更新管理',exact:true}).click()
 await page.waitForSelector('.update-panel')
 const response=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='edit')
 permit();await response
 // Wait for the response continuation and its Vue render, not merely headers.
 await page.waitForFunction(()=>!document.querySelector('.statusbar')?.innerText.includes('正在保存'))
 await frames()
 await page.getByRole('button',{name:'更新管理',exact:true}).click()
 await page.waitForFunction(()=>document.querySelectorAll('.workspace .zgy-gnode').length===1)
 await frames()
 assert.deepEqual(await camera(),blankCamera,'hidden-page receipt reset camera')
 assert.equal(edits.length,3)
 assert.deepEqual(errors,[])
 console.log('PASS: delayed add preserves completed/ongoing real pan and zoom, mixed-height DOM collision-free, blocks graph switching/duplicate add, no stale camera after graph or passive-page navigation')
}finally{permit?.();if(browser)await browser.close();if(server&&server.exitCode===null){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
