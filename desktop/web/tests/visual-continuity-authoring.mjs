// 真实 Chromium compositor screenshots + DOM samples, real persisted HTTP ACK held at the browser.
// Historic builds may be measured with STUDIO_DIAGNOSTIC_BASELINE=1; normal CI requires continuity.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,rm,mkdir,writeFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createHash} from 'node:crypto'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url))
const temp=await mkdtemp(join(tmpdir(),'studio-continuity-'))
const output=process.env.STUDIO_CONTINUITY_OUTPUT
const diagnostic=process.env.STUDIO_DIAGNOSTIC_BASELINE==='1'
if(output)await mkdir(output,{recursive:true})
let browser,server,page
const errors=[], measurements=[]
const near=(a,b)=>Math.abs(a-b)<1.6
const hash=b=>createHash('sha256').update(b).digest('hex')
const redraw=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
const locator=id=>page.locator('article[data-node-id="'+id+'"]')
const header=id=>locator(id).locator('header')
const note=()=>page.getByTestId('note-label')
async function receipt(action,fn){
  const [r]=await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action),fn()])
  assert.equal(r.status(),200);await r.json();await redraw()
}
async function capture(label,target){
  const frame=await page.evaluate(sel=>{
    const describe=el=>{const r=el.getBoundingClientRect(),s=getComputedStyle(el);return {x:r.x,y:r.y,w:r.width,h:r.height,opacity:s.opacity,visibility:s.visibility,display:s.display}}
    const el=document.querySelector(sel)
    return {target:el&&describe(el),stable:['.studio-shell','.topbar','.library','.viewport','.statusbar','article[data-node-id="frames"]'].map(sel=>describe(document.querySelector(sel)))}
  },target)
  // Fixed brand + library area is outside the gesture. Record actual PNG bytes (lossless).
  const shot=await page.screenshot({clip:{x:0,y:0,width:180,height:400}})
  frame.stablePixels=hash(shot)
  if(output){await writeFile(join(output,label+'-stable.png'),shot);await page.screenshot({path:join(output,label+'.png')})}
  return frame
}
async function dragAndHoldAck(name,target,dragHandle,action,dx,dy,conflict=false){
  action=diagnostic?action:'gesture-commit'
  const before=await capture(name+'-before',target)
  const r=await dragHandle.boundingBox(),x=r.x+r.width*.4,y=r.y+Math.min(r.height*.5,14)
  await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x+dx,y+dy,{steps:8});await redraw()
  const moving=await capture(name+'-moving',target)
  assert.ok(near(moving.target.x-before.target.x,dx)&&near(moving.target.y-before.target.y,dy),'drag geometry')
  let fetchedResolve,fetchedReject,unblock,blocked=false
  const fetched=new Promise((resolve,reject)=>{fetchedResolve=resolve;fetchedReject=reject}), gate=new Promise(resolve=>{unblock=resolve})
  const timeout=setTimeout(()=>fetchedReject(Error('actual '+action+' request was not observed')),10000)
  const handler=async route=>{
    const p=route.request().postDataJSON()
    if(blocked||p?.action!==action)return route.continue()
    blocked=true
    try{
    // A competing real CAS wins before the original request is forwarded.
    if(conflict){
      const token=await page.locator('meta[name="studio-session"]').getAttribute('content')
      const winner=await page.request.post(route.request().url(),{
        headers:{Origin:new URL(route.request().url()).origin,'X-Studio-Session':token},
        data:{api:1,action:'layout',workspace:p.workspace,revision:p.revision,operation:{...p.operation,x:p.operation.x+40,y:p.operation.y+30}}
      })
      assert.equal(winner.status(),200)
    }
    // Forward to actual server; only browser delivery is gated.
    const response=await route.fetch()
    fetchedResolve(response.status())
    await gate
    await route.fulfill({response})
    }catch(error){fetchedReject(error);await route.abort().catch(()=>{})}
  }
  await page.route('**/api/authoring',handler)
  let held=[],after,authoritative
  try{
    const ack=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
    await page.mouse.up()
    assert.equal(await fetched,conflict?409:200)
    for(let i=0;i<4;i++){await redraw();held.push(await capture(name+'-held-'+i,target))}
    const proof=diagnostic?null:page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='gesture-receipt')
    const reloaded=!diagnostic&&!conflict?page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='load'):null
    unblock();assert.equal((await ack).status(),conflict?409:200)
    if(proof){
      const response=await proof;assert.equal(response.status(),200)
      assert.equal((await response.json()).status,conflict?'unknown':'current')
    }
    if(reloaded)assert.equal((await reloaded).status(),200)
    if(conflict){
      await page.getByRole('button',{name:'导出待确认手势',exact:true}).waitFor()
      const token=await page.locator('meta[name="studio-session"]').getAttribute('content')
      const url=new URL('/api/authoring',page.url())
      const load=await page.request.post(url.href,{headers:{Origin:url.origin,'X-Studio-Session':token},data:{api:1,action:'load',workspace:'maya-fbx'}})
      assert.equal(load.status(),200);authoritative=await load.json()
    }
    await redraw()
    after=await capture(name+'-after',target)
  }finally{clearTimeout(timeout);unblock();await page.unroute('**/api/authoring',handler)}
  const scale=await page.locator('.workspace').evaluate(e=>new DOMMatrix(getComputedStyle(e).transform).a)
  assert.ok(near(after.target.x,moving.target.x)&&near(after.target.y,moving.target.y),'released projection must stay visible')
  if(conflict){
    const winner=authoritative.layout.notes[0], initial=await page.locator('.workspace').evaluate(el=>{const r=el.getBoundingClientRect();return {x:r.x,y:r.y}})
    assert.ok(near(initial.x+winner.x*scale,moving.target.x+40*scale)&&near(initial.y+winner.y*scale,moving.target.y+30*scale),'real competing CAS remains authoritative')
  }
  const heldContinuous=held.every(f=>f.target&&near(f.target.x,moving.target.x)&&near(f.target.y,moving.target.y))
  // No unrelated shell geometry may change during drag or receipt; target changes alone are allowed.
  const stableGeometry=[moving,...held,after].every(f=>f.stable.every((v,i)=>near(v.x,before.stable[i].x)&&near(v.y,before.stable[i].y)&&near(v.w,before.stable[i].w)&&near(v.h,before.stable[i].h)&&v.opacity===before.stable[i].opacity&&v.visibility===before.stable[i].visibility&&v.display===before.stable[i].display))
  const stablePixelCount=new Set([before,moving,...held,after].map(f=>f.stablePixels)).size
  measurements.push({name,before,moving,held,after,heldContinuous,stableGeometry,stablePixelCount})
}
try{
  server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',join(temp,'drafts'),'--module-directory',join(temp,'library')],{cwd:root,stdio:['ignore','pipe','pipe']})
  const url=await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('server timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);resolve(m[0])}});server.once('exit',reject)})
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  page=await browser.newPage({viewport:{width:1680,height:980},deviceScaleFactor:1})
  page.setDefaultTimeout(15000);page.on('pageerror',e=>errors.push(String(e)))
  await receipt('load',()=>page.goto(url))
  await page.waitForFunction(()=>[...document.querySelectorAll('button')].some(b=>b.textContent.trim()==='刷新模块库'&&!b.disabled))
  await dragAndHoldAck('node','article[data-node-id="source"]',header('source'),'edit',28,22)
  await page.getByTestId('create-canvas-note').click()
  await page.getByTestId('annotation-input').fill('连续性验收\n注释')
  await receipt('layout',()=>page.getByTestId('annotation-save').click())
  await page.mouse.move(800,80);await redraw()
  await dragAndHoldAck('note','[data-testid="note-label"]',note(),'layout',28,24)
  if(!diagnostic){
    // Edit dialog's local input survives a real competing text update and 409.
    const local='尚未保存的本地输入',winnerText='另一客户端已经保存'
    await note().click()
    await page.getByTestId('annotation-input').fill(local)
    let submits=0
    const handler=async route=>{
      const p=route.request().postDataJSON()
      if(p?.action!=='layout'||p.operation?.kind!=='edit-note')return route.continue()
      submits++
      if(submits===1){
        const token=await page.locator('meta[name="studio-session"]').getAttribute('content')
        const winner=await page.request.post(route.request().url(),{
          headers:{Origin:new URL(route.request().url()).origin,'X-Studio-Session':token},
          data:{...p,operation:{...p.operation,text:winnerText}}
        })
        assert.equal(winner.status(),200)
      }
      return route.continue()
    }
    await page.route('**/api/authoring',handler)
    try{
      const rejected=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='layout')
      const reload=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='load')
      await page.getByTestId('annotation-save').click()
      assert.equal((await rejected).status(),409);assert.equal((await reload).status(),200)
      await page.getByRole('alert').filter({hasText:'已重新读取，未重复提交'}).waitFor()
      assert.equal(await page.getByTestId('annotation-input').inputValue(),local)
      await page.getByTestId('annotation-cancel').click()
      assert.equal(await page.getByTestId('annotation-input').count(),0)
      assert.ok((await note().innerText()).includes(winnerText))
      assert.equal(submits,1,'must not auto-resubmit stale text')
    }finally{await page.unroute('**/api/authoring',handler)}
    await dragAndHoldAck('note-conflict','[data-testid="note-label"]',note(),'layout',18,15,true)
  }
  const report={browser:browser.version(),diagnostic,measurements,errors}
  console.log(JSON.stringify(report,null,2))
  if(output)await writeFile(join(output,'report.json'),JSON.stringify(report,null,2))
  assert.deepEqual(errors,[])
  for(const m of measurements){
    assert.ok(m.stableGeometry,m.name+' unrelated geometry')
    if(!diagnostic)assert.ok(m.heldContinuous,m.name+' moved backwards while authoritative receipt pending')
    // PNG byte identity is a diagnostic compositor sample, not a cross-GPU timing assertion.
    if(process.env.STUDIO_CONTINUITY_PIXEL_STRICT==='1')assert.equal(m.stablePixelCount,1,m.name+' stable canvas-external sample changed')
  }
}finally{
  if(browser)await browser.close()
  if(server&&server.exitCode===null&&!server.signalCode){const stopped=once(server,'exit');server.kill();await stopped}
  await rm(temp,{recursive:true,force:true})
}
