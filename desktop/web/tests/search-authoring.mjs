// Real mouse + keyboard, served Vue build, real temporary module library and draft.
import assert from 'node:assert/strict'
import {spawn, spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp, readFile, rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'studio-node-search-'))
const drafts=join(tmp,'drafts'), modules=join(tmp,'modules'), python=process.env.STUDIO_PYTHON||'python'
const draft=join(drafts,'maya-blank','workspace.json')
const sourceRef='builtin.maya.scene.source@1.0.0', installed='zgy.test.maya.delivery@1.0.0'
const errors=[], mutations=[]
let server,browser,page,url
const snapshot=()=>readFile(draft,'utf8').catch(e=>{if(e.code==='ENOENT')return null;throw e})
const palette=()=>page.locator('[data-node-picker]')
const input=()=>palette().locator('input')
const isAction=(response,action)=>response.url().endsWith('/api/authoring') && response.request().postDataJSON()?.action===action
async function receipt(action, gesture, status=200) {
  const [res]=await Promise.all([page.waitForResponse(r=>isAction(r,action)),gesture()])
  assert.equal(res.status(),status,await res.text())
  return {state:await res.json(), request:res.request().postDataJSON()}
}
async function blank() {
  return page.locator('.viewport').evaluate(view=>{
    const r=view.getBoundingClientRect(), g=view.querySelector('.workspace').getBoundingClientRect()
    const mat=new DOMMatrix(getComputedStyle(view.querySelector('.workspace')).transform)
    for(const fy of [.36,.65,.18,.78])for(const fx of [.42,.63,.18,.73]){
      const x=Math.round(r.x+fx*r.width),y=Math.round(r.y+fy*r.height),hit=document.elementFromPoint(x,y)
      if(hit && view.contains(hit) && !hit.closest('[data-node-id],button,input,[role=dialog]'))return {x,y,gx:(x-g.left)/mat.a,gy:(y-g.top)/mat.d}
    }
    throw Error('没有空白落点')
  })
}
async function open(mode) {
  const pt=await blank()
  const r=await receipt('palette',()=>mode==='double'?page.mouse.dblclick(pt.x,pt.y):page.mouse.click(pt.x,pt.y,{button:'right'}))
  await input().waitFor({state:'visible'})
  assert.ok(r.state.choices.some(row=>row.ref===installed && row.source==='installed'))
  assert.ok(!r.state.choices.some(row=>row.ref.includes('.blender.')))
  return {pt,...r}
}
function positioned(request,pt){
  const [node]=request.operations
  assert.ok(Math.abs(node.x-pt.gx)<2 && Math.abs(node.y-pt.gy)<2,
    '节点落点应是换算后的图坐标 '+JSON.stringify({node,pt}))
}
async function blankWorkflow(){
  await page.getByRole('button',{name:/空白工作流/}).click()
  await page.waitForFunction(()=>document.querySelector('.canvas-toolbar')?.innerText.includes('空白工作流'))
  await page.getByRole('button',{name:'刷新模块库'}).waitFor()
  // Loading the graph changes the title before the module catalog is ready.
  // Gestures are intentionally disabled until that operation finishes.
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('button')).some(b=>b.textContent.trim()==='刷新模块库'&&!b.disabled))
}
try{
  const fixture=spawnSync(python,['-B',join(root,'tests','web_composite_fixture.py'),drafts,modules],{cwd:root,encoding:'utf8'})
  assert.equal(fixture.status,0,fixture.stderr)
  server=spawn(python,['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',drafts,'--module-directory',modules],
    {cwd:root,stdio:['ignore','pipe','pipe']})
  url=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('本机服务未就绪')),15000)
    server.stdout.on('data',c=>{const u=String(c).match(/http:\/\/127\.0\.0\.1:\d+\//);if(u){clearTimeout(timer);resolve(u[0])}})
    server.once('error',e=>{clearTimeout(timer);reject(e)})
    server.once('exit',n=>{clearTimeout(timer);reject(Error('服务退出 '+n))})
  })
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:
    process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  page=await browser.newPage({viewport:{width:1500,height:920}})
  page.setDefaultTimeout(6500)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',req=>{if(req.url().endsWith('/api/authoring')){
    const msg=req.postDataJSON();if(['edit','undo','redo'].includes(msg.action))mutations.push(msg)
  }})
  await page.goto(url);await blankWorkflow()
  assert.equal(await snapshot(),null)
  const sidebarPin=(ref,source)=>page.locator('button[data-favorite-ref="'+ref+'"][data-source="'+source+'"]')
  async function favorite(ref,source){
    const pin=sidebarPin(ref,source)
    await expect(pin).toBeEnabled()
    await receipt('favorite-set',()=>pin.click())
    await expect(pin).toHaveAttribute('aria-pressed','true')
  }
  // A real preference store may contain pins for a different DCC, detached
  // draft copy, older digest or version. None authorizes highlighting this row.
  const probe=await open('right')
  const candidate=probe.state.choices.find(c=>c.ref===installed && c.source==='installed')
  await input().press('Escape')
  const auth=await page.locator('meta[name="studio-session"]').getAttribute('content')
  for(const wrongPin of [
    ['blender','installed',installed,candidate.sha256],
    ['maya','embedded',installed,candidate.sha256],
    ['maya','installed',installed,(candidate.sha256[0]==='a'?'b':'a')+candidate.sha256.slice(1)],
    ['maya','installed',installed.replace('@1.0.0','@1.1.0'),candidate.sha256]
  ]){
    const resp=await page.request.post(new URL('/api/authoring',url).href,{
      headers:{Origin:new URL(url).origin,'X-Studio-Session':auth},
      data:{api:1,action:'favorite-set',pin:wrongPin,selected:true}})
    assert.equal(resp.status(),200,await resp.text())
  }
  await page.reload();await blankWorkflow()
  await expect(sidebarPin(installed,'installed')).toHaveAttribute('aria-pressed','false')
  await open('right')
  await expect(palette().locator('[data-node-choice="'+installed+'"]')).toHaveAttribute('data-favorite','false')
  await palette().getByTestId('picker-favorites-only').click()
  await expect(palette().locator('[data-node-choice]')).toHaveCount(0)
  await input().press('Escape')
  await favorite(installed,'installed')
  await favorite(sourceRef,'builtin')
  const opened=await open('right')
  const only=palette().getByTestId('picker-favorites-only')
  await expect(only).toHaveAttribute('aria-pressed','false')
  const rendered=palette().locator('[data-node-choice]')
  const keys=()=>rendered.evaluateAll(rows=>rows.map(b=>[b.dataset.nodeChoice,b.dataset.source]))
  assert.deepEqual(await keys(),opened.state.choices.map(c=>[c.ref,c.source]))
  await only.click();await expect(input()).toBeFocused()
  assert.deepEqual(await keys(),opened.state.choices.filter(c=>c.ref===installed&&c.source==='installed'||c.ref===sourceRef&&c.source==='builtin').map(c=>[c.ref,c.source]))
  assert.equal(await rendered.count(),2)
  assert.equal(await palette().locator('[data-favorite="true"] [aria-label="已收藏"]').count(),2)
  await input().press('ArrowDown');await expect(rendered.nth(1)).toHaveClass(/highlight/)
  await input().fill('绝无此节点-1475');await expect(rendered).toHaveCount(0)
  await expect(palette().getByRole('status')).toContainText('没有匹配的收藏')
  await input().press('Enter');await expect(only).toBeVisible()
  await input().press('Escape');await expect(only).toHaveCount(0)
  assert.equal(await snapshot(),null);assert.equal(mutations.length,0)
  // Both entry points, browsing results and cancelling are purely observational.
  for(const mode of ['double','right']){
    await open(mode)
    await expect(only).toHaveAttribute('aria-pressed','false')
    await input().fill('does-not-exist-64528')
    assert.equal(await palette().locator('[data-node-choice]').count(),0)
    await input().fill('scene');await input().press('ArrowDown');await input().press('ArrowUp')
    // 模拟输入法仍持有组合文本时的 Esc / Enter, 不是手动操作操作系统输入法。
    for(const key of ['Escape','Enter']){
      await input().evaluate((el,k)=>el.dispatchEvent(new KeyboardEvent('keydown',
        {key:k,isComposing:true,bubbles:true,cancelable:true})),key)
      assert.equal(await palette().isVisible(),true)
      assert.equal(mutations.length,0)
    }
    await input().press('Escape');await palette().waitFor({state:'hidden'})
  }
  assert.equal(await snapshot(),null);assert.equal(mutations.length,0)

  // Non-default zoom and real middle-button pan to catch viewport-vs-graph coordinate bugs.
  const area=page.locator('.viewport'),firstTransform=await page.locator('.workspace').getAttribute('style')
  const start=await blank();await page.mouse.move(start.x,start.y);await page.mouse.wheel(0,-180)
  await page.waitForFunction(old=>document.querySelector('.workspace').getAttribute('style')!==old,firstTransform)
  await page.mouse.down({button:'middle'});await page.mouse.move(start.x+55,start.y+35,{steps:6});await page.mouse.up({button:'middle'})
  const addFromPalette=async(mode,ref)=>{
    const shown=await open(mode)
    await input().fill(ref);await palette().locator('[data-node-choice="'+ref+'"]').waitFor()
    const added=await receipt('edit',()=>input().press('Enter'))
    positioned(added.request,shown.pt)
    return {shown,added}
  }
  const first=await addFromPalette('double',sourceRef)
  assert.deepEqual(first.added.request.operations.map(o=>o.kind),['add'])
  const source=first.added.request.operations[0].id
  const second=await addFromPalette('right',installed)
  const pin=second.shown.state.choices.find(r=>r.ref===installed).sha256
  const op=second.added.request.operations[0]
  assert.equal(op.kind,'add-installed');assert.equal(op.sha256,pin)
  const undo=()=>receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())
  assert.deepEqual((await undo()).state.graph,first.added.state.graph)

  // The real wire picker must issue one pinned add-installed+connect edit and undo both.
  const origin=page.locator('[data-node-id="'+source+'"] [data-port-direction="output"][data-port-id="scene"] button')
  const bb=await origin.boundingBox();assert.ok(bb)
  const end=await blank()
  await receipt('choices',async()=>{
    await page.mouse.move(bb.x+bb.width/2,bb.y+bb.height/2);await page.mouse.down()
    await page.mouse.move(end.x,end.y,{steps:12});await page.mouse.up()
  })
  const wire=page.locator('[data-wire-picker]'), wireOnly=wire.getByTestId('picker-favorites-only')
  const wireSearch=wire.getByRole('textbox')
  await wireOnly.click()
  await expect(wireSearch).toBeFocused()
  await expect(wire.locator('[data-choice-ref="'+sourceRef+'"]')).toHaveCount(0) // source has no compatible input
  const matches=wire.locator('[data-choice-ref]')
  assert.ok(await matches.count()>0)
  for(const c of await matches.evaluateAll(rows=>rows.map(b=>b.dataset))) {
    assert.equal(c.choiceRef,installed);assert.equal(c.source,'installed');assert.equal(c.favorite,'true')
  }
  await wireSearch.fill(installed)
  const wired=await receipt('edit',()=>wireSearch.press('Enter'))
  assert.deepEqual(wired.request.operations.map(o=>o.kind),['add-installed','connect'])
  assert.equal(wired.request.operations[0].sha256,pin)
  assert.deepEqual(wired.state.graph.edges,[{source,output:'scene',target:wired.request.operations[0].id,input:'in_1'}])
  assert.deepEqual((await undo()).state.graph,first.added.state.graph)

  // Changing workspace while the picker is open never commits to either graph.
  const bytes=await snapshot(),count=mutations.length
  await open('right')
  await page.locator('.templates button').filter({hasNotText:'空白工作流'}).first().click()
  await palette().waitFor({state:'hidden'})
  assert.equal(mutations.length,count);assert.equal(await snapshot(),bytes)
  await blankWorkflow()

  // The picker was opened on an old revision. A second client wins the CAS.
  const stale=await open('double')
  await input().fill(installed)
  const session=await page.locator('meta[name="studio-session"]').getAttribute('content')
  const result=await page.request.post(new URL('/api/authoring',url).href,{headers:{Origin:new URL(url).origin,'X-Studio-Session':session},
    data:{api:1,action:'edit',workspace:'maya-blank',revision:stale.state.revision,operations:[{kind:'move',id:source,x:222,y:333}]}})
  assert.equal(result.status(),200)
  const fromOther=await snapshot()
  await receipt('edit',()=>input().press('Enter'),409)
  assert.equal(await snapshot(),fromOther);assert.deepEqual(errors,[])
  console.log('PASS: double/right node search; transformed positions; Escape/no-write; pinned installed wire + undo; switch/stale protection')
}finally{
  if(browser)await browser.close()
  if(server&&server.exitCode===null&&server.signalCode===null){const exited=once(server,'exit');server.kill();await exited.catch(()=>{})}
  await rm(tmp,{recursive:true,force:true})
}
