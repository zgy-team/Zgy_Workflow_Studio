// Real pointer input, real localhost authoring API and an isolated persisted draft.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp, readFile, rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const temp = await mkdtemp(join(tmpdir(), 'studio-wire-authoring-'))
const drafts = join(temp, 'drafts'), draftFile = join(drafts, 'maya-blank', 'workspace.json')
const sourceRef = 'builtin.maya.scene.source@1.0.0', outputRef = 'builtin.context.output@1.0.0'
let server, browser, page
const disk = () => readFile(draftFile, 'utf8')
const graph = async () => JSON.parse(await disk()).graph
const requests = [], errors = []
function isAction(response, action) {
  return response.url().endsWith('/api/authoring') && response.request().postDataJSON()?.action === action
}
async function receipt(action, operation) {
  const [response] = await Promise.all([page.waitForResponse(r => isAction(r, action)), operation()])
  assert.equal(response.status(), 200, await response.text())
  return {request:response.request().postDataJSON(), state:await response.json()}
}
const port = (id, direction) => page.locator('[data-node-id="' + id + '"] [data-port-direction="' + direction + '"][data-port-id="scene"] button')
const picker = () => page.locator('[data-wire-picker]')
const replacement = () => page.locator('[data-wire-replace]')
const option = ref => picker().locator('button[data-choice-ref="' + ref + '"][data-choice-port="scene"]')
async function point(locator) {
  await locator.waitFor({state:'visible'})
  const box = await locator.boundingBox()
  assert.ok(box, '缺少端口几何信息')
  const xy = {x:box.x + box.width/2, y:box.y + box.height/2}
  const hit = await locator.evaluate((el,p) => {
    const target = document.elementFromPoint(p.x,p.y)
    return el.contains(target) ? null : {wanted:el.closest('[data-node-id]')?.dataset.nodeId,
      covering:target?.closest('[data-node-id]')?.dataset.nodeId, element:target?.tagName,
      rects:[...document.querySelectorAll('.zgy-gnode')].map(n=>[n.innerText.slice(0,12),n.getBoundingClientRect().toJSON()])}
  },xy)
  assert.equal(hit,null,'端口必须能被真实鼠标命中: '+JSON.stringify(hit))
  return xy
}
async function blankPoint() {
  return page.locator('.viewport').evaluate(el => {
    const r = el.getBoundingClientRect()
    const occupied = [...el.querySelectorAll('.zgy-gnode')].map(n=>n.getBoundingClientRect())
    const w = occupied[0]?.width || 250, h=(occupied[0]?.height || 100)+25
    for(const yf of [.17,.48,.7,.35,.58,.08,.82]) for(const xf of [.55,.1,.33,.7,.22,.44,.05]) {
      const x = r.x + r.width*xf, y = r.y + r.height*yf, target = document.elementFromPoint(x,y)
      if(x+w>r.right-5 || y+h>r.bottom-5 || occupied.some(b=>x+w>b.left-24 && x<b.right+24 && y+h>b.top-24 && y<b.bottom+24))continue
      if(target && el.contains(target) && !target.closest('[data-node-id],button,[data-wire-picker],[data-wire-replace]')) return {x,y}
    }
    throw new Error('找不到可命中的空白画布')
  })
}
async function drag(origin, end) {
  const a = await point(origin)
  await page.mouse.move(a.x,a.y); await page.mouse.down()
  await page.mouse.move(end.x,end.y,{steps:12}); await page.mouse.up()
}
async function openPicker(id, direction) {
  const hit=await blankPoint()
  const expected=await page.locator('.workspace').evaluate((el,p)=>{
    const rect=el.getBoundingClientRect(), t = new DOMMatrix(getComputedStyle(el).transform)
    return {x:(p.x-rect.left)/t.a,y:(p.y-rect.top)/t.d}
  },hit)
  const res = await receipt('choices', () => drag(port(id,direction),hit))
  res.dropPosition=expected
  assert.equal(res.request.output, direction==='output')
  assert.equal(res.request.id,id); assert.equal(res.request.port,'scene')
  await picker().waitFor({state:'visible'})
  return res
}
async function readyBlank() {
  await page.getByRole('button',{name:/空白工作流/}).click()
  await page.waitForFunction(() => document.querySelector('.canvas-toolbar')?.innerText.includes('空白工作流'))
}
async function fit() {
  await page.getByRole('button',{name:'适应画布',exact:true}).click()
  await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))))
}
try {
  server = spawn(process.env.STUDIO_PYTHON || 'python', ['-B','launch_web_studio.py','--no-browser','--authoring',
    '--draft-directory',drafts,'--module-directory',join(temp,'modules')], {cwd:root,stdio:['ignore','pipe','pipe']})
  const url = await new Promise((resolve,reject) => {
    const timer = setTimeout(() => reject(Error('等待启动本机工作流服务超时')),15000)
    server.stdout.on('data', c => {const u=String(c).match(/http:\/\/127\.0\.0\.1:\d+\//); if(u){clearTimeout(timer);resolve(u[0])}})
    server.on('error', e=>{clearTimeout(timer);reject(e)})
    server.on('exit', n=>{clearTimeout(timer);reject(Error('服务退出 '+n))})
  })
  browser = await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE ? {executablePath:process.env.STUDIO_BROWSER_EXECUTABLE} :
    process.env.STUDIO_BROWSER_CHANNEL ? {channel:process.env.STUDIO_BROWSER_CHANNEL} : {})})
  page = await browser.newPage({viewport:{width:1500,height:920}}); page.setDefaultTimeout(7000)
  page.on('pageerror', e=>errors.push(e.message))
  page.on('request', req=>{if(req.url().endsWith('/api/authoring')) requests.push(req.postDataJSON())})
  await page.goto(url); await readyBlank()
  const initial = await receipt('edit',()=>page.getByRole('button',{name:'添加 打开源场景',exact:true}).click())
  const source = initial.state.graph.nodes[0].id
  const original = await disk()
  // A non-port on a node is not blank canvas. Show transient feedback during
  // an actual drag; dropping on the header must create neither a node nor a picker.
  const a=await point(port(source,'output'))
  const header=page.locator('[data-node-id="'+source+'"] .zgy-gnode__header')
  const b=await point(header)
  const initialChoices=requests.filter(r=>r.action==='choices').length
  await page.mouse.move(a.x,a.y); await page.mouse.down(); await page.mouse.move(b.x,b.y,{steps:8})
  await page.locator('[data-wire-preview]').waitFor({state:'visible'})
  await page.mouse.up(); await page.locator('[data-wire-preview]').waitFor({state:'hidden'})
  assert.equal(await picker().count(),0); assert.equal(await disk(),original)
  assert.equal(requests.filter(r=>r.action==='choices').length,initialChoices)
  const forward = await openPicker(source,'output')
  assert.ok(forward.state.choices.some(c=>c.ref===outputRef && c.port==='scene' && c.output===false))
  assert.equal(await picker().locator('[data-choice-ref*=".blender."]').count(),0)
  const search = () => page.getByRole('textbox',{name:'搜索兼容节点',exact:true})
  await search().fill('nothing-matches-this-node')
  assert.equal(await picker().locator('button[data-choice-ref]').count(),0)
  await search().fill('输出位置'); await option(outputRef).waitFor()
  await page.keyboard.press('Escape'); await picker().waitFor({state:'hidden'})
  // First actual camera movement invalidates a transient picker before release.
  await openPicker(source,'output');const cameraPoint=await blankPoint()
  await page.mouse.move(cameraPoint.x,cameraPoint.y);await page.mouse.down({button:'middle'})
  await page.mouse.move(cameraPoint.x+12,cameraPoint.y+9)
  await picker().waitFor({state:'hidden'});assert.equal(await disk(),original)
  await page.mouse.up({button:'middle'});await fit();assert.equal(await disk(),original)
  assert.equal(await disk(),original); assert.equal(requests.filter(r=>r.action==='edit').length,1)

  // A drop point is in viewport CSS pixels; persisted coordinates are in graph units.
  const previousTransform=await page.locator('.workspace').evaluate(el=>el.style.transform)
  await page.locator('.viewport').hover(); await page.mouse.wheel(0,100)
  await page.waitForFunction(old=>document.querySelector('.workspace').style.transform!==old,previousTransform)
  const intended=await openPicker(source,'output'); await search().fill('输出位置')
  await option(outputRef).waitFor()
  const connected = await receipt('edit',()=>search().press('Enter'))
  assert.deepEqual(connected.request.operations.map(op=>op.kind),['add','connect'])
  assert.equal(connected.request.operations[1].replace,false)
  for(const axis of ['x','y'])assert.ok(Math.abs(connected.request.operations[0][axis]-intended.dropPosition[axis])<2,
    '缩放后应在释放位置放置节点: '+axis)
  const once = connected.state.graph, dest = once.nodes.find(n=>n.ref===outputRef).id
  assert.deepEqual(once.edges,[{source,output:'scene',target:dest,input:'scene'}])
  assert.deepEqual(await graph(),once)
  const undone = await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())
  assert.deepEqual(undone.state.graph,initial.state.graph)
  const redone = await receipt('redo',()=>page.getByRole('button',{name:'重做',exact:true}).click())
  assert.deepEqual(redone.state.graph,once)
  await fit()

  // Drag from an occupied INPUT toward blank; preview is read-only, never silently rewires.
  const beforeReplace = await disk(), edits = () => requests.filter(r=>r.action==='edit').length
  const beforeCount=edits()
  for(const pin of [sourceRef,outputRef]){
    const star=page.locator('button[data-favorite-ref="'+pin+'"][data-source="builtin"]')
    await expect(star).toBeEnabled();await receipt('favorite-set',()=>star.click());await expect(star).toHaveAttribute('aria-pressed','true')
  }
  const reverse = await openPicker(dest,'input')
  assert.ok(reverse.state.choices.some(c=>c.ref===sourceRef && c.port==='scene' && c.output===true))
  await picker().getByTestId('picker-favorites-only').click()
  assert.deepEqual(await picker().locator('button[data-choice-ref]').evaluateAll(rows=>rows.map(b=>b.dataset.choiceRef)),[sourceRef])
  await expect(option(sourceRef)).toHaveAttribute('data-favorite','true')
  await search().fill('打开源场景'); await search().press('Enter')
  await replacement().waitFor({state:'visible'})
  assert.equal(await disk(),beforeReplace); assert.equal(edits(),beforeCount)
  await page.keyboard.press('Escape'); await replacement().waitFor({state:'hidden'})
  assert.equal(await disk(),beforeReplace); assert.equal(edits(),beforeCount)
  await openPicker(dest,'input'); await search().fill('打开源场景'); await option(sourceRef).click()
  const replaced = await receipt('edit',()=>page.getByRole('button',{name:'确认替换连线',exact:true}).click())
  assert.deepEqual(replaced.request.operations.map(op=>op.kind),['add','disconnect','connect'])
  assert.deepEqual(replaced.request.operations[1],{kind:'disconnect',...once.edges[0]})
  assert.equal(replaced.request.operations[2].replace,false)
  assert.equal(replaced.state.graph.nodes.length,3); assert.equal(replaced.state.graph.edges.length,1)
  const newSource = replaced.request.operations[0].id
  assert.deepEqual(replaced.state.graph.edges,[{source:newSource,output:'scene',target:dest,input:'scene'}])
  assert.deepEqual(await graph(),replaced.state.graph)

  // Direct socket to occupied socket uses the same explicit replacement.
  await fit()
  await drag(port(source,'output'), await point(port(dest,'input')))
  await replacement().waitFor({state:'visible'})
  const direct = await receipt('edit',()=>page.getByRole('button',{name:'确认替换连线',exact:true}).click())
  assert.deepEqual(direct.request.operations.map(op=>op.kind),['disconnect','connect'])
  assert.equal(direct.request.operations[1].replace,false)
  assert.deepEqual(direct.state.graph.edges,once.edges)
  await page.reload(); await readyBlank()
  await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===3)
  assert.deepEqual(await graph(),direct.state.graph)
  assert.deepEqual((await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())).state.graph,replaced.state.graph)
  // A delayed real choices response must not reopen a cancelled picker.
  await fit()
  let unlock, observed
  const blocker = new Promise(resolve => {unlock=resolve})
  const held = new Promise(resolve => {observed=resolve})
  const routeURL='**/api/authoring'
  const holdChoice = async route => {
    if(route.request().postDataJSON()?.action!=='choices'){await route.continue();return}
    const live=await route.fetch()
    observed(); await blocker; await route.fulfill({response:live})
  }
  await page.route(routeURL,holdChoice)
  const beforeLate=await disk(), editsAt=edits()
  try {
    const deferred = page.waitForResponse(r=>isAction(r,'choices'))
    await drag(port(source,'output'), await blankPoint())
    await Promise.race([held,page.waitForTimeout(5000).then(()=>{throw Error('没有收到候选请求')})])
    await picker().waitFor({state:'visible'})
    await search().press('Escape'); await picker().waitFor({state:'hidden'})
    unlock(); assert.equal((await deferred).status(),200)
    await fit()
    assert.equal(await picker().count(),0); assert.equal(await disk(),beforeLate); assert.equal(edits(),editsAt)
  } finally {unlock(); await page.unroute(routeURL,holdChoice)}

  // A second editor commits while this picker is open: stale candidate cannot add an orphan.
  const stale = await openPicker(source,'output')
  await search().fill('输出位置'); await option(outputRef).waitFor()
  const session=await page.locator('meta[name="studio-session"]').getAttribute('content')
  const external=await page.request.post(new URL('/api/authoring',url).href,{headers:{'Origin':new URL(url).origin,'X-Studio-Session':session},
    data:{api:1,action:'edit',workspace:'maya-blank',revision:stale.state.revision,operations:[{kind:'move',id:source,x:37,y:419}]}})
  assert.equal(external.status(),200)
  const fromOther=await disk()
  const [conflict]=await Promise.all([page.waitForResponse(r=>isAction(r,'edit')),option(outputRef).click()])
  assert.equal(conflict.status(),409)
  await page.locator('.canvas-footer').getByText(/另一个窗口/).waitFor()
  assert.equal(await disk(),fromOther)
  assert.deepEqual(errors,[])
  console.log('PASS: wire picker, search, Escape/no write, bidirectional gestures, exact confirmed replacement, atomic history and reload')
} finally {
  if(browser) await browser.close()
  if(server && server.exitCode===null && server.signalCode===null){ const stopped=once(server,'exit'); server.kill(); await stopped.catch(()=>{}) }
  await rm(temp,{force:true,recursive:true})
}
