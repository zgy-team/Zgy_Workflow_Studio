// 真实 Chromium 鼠标事件、实际 authoring API、隔离草稿。无需 DCC 或用户工程。
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp, readFile, rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'

const cwd = fileURLToPath(new URL('../../../', import.meta.url))
const temp = await mkdtemp(join(tmpdir(), 'studio-selection-'))
const drafts = join(temp, 'drafts')
const disk = () => readFile(join(drafts, 'maya-fbx', 'workspace.json'), 'utf8')
const diskOrAbsent=()=>disk().catch(e=>{if(e.code==='ENOENT')return null;throw e})
let server, browser, page
let url
const requests = [], errors = []
const edits = () => requests.filter(req => ['edit','gesture-commit'].includes(req.action)).length
const redraw = () => page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))))
const header = id => page.locator('article[data-node-id="'+id+'"] header')
const area = () => page.locator('.viewport')
const selected = () => page.locator('article.zgy-gnode[aria-selected="true"]').evaluateAll(els => els.map(el => el.dataset.nodeId).sort())
async function selectIs(...ids) {
  await page.waitForFunction(expected => JSON.stringify([...document.querySelectorAll('article.zgy-gnode[aria-selected="true"]')]
    .map(el => el.dataset.nodeId).sort()) === JSON.stringify(expected), ids.sort())
}
function actionOf(response) {
  return response.url().endsWith('/api/authoring') && response.request().postDataJSON()?.action
}
async function receipt(action, fn) {
  if(action==='gesture-commit'){
    const [commit,proof,loaded]=await Promise.all([
      page.waitForResponse(r=>actionOf(r)==='gesture-commit'),
      page.waitForResponse(r=>actionOf(r)==='gesture-receipt'),
      page.waitForResponse(r=>actionOf(r)==='load'),fn()])
    assert.equal(commit.status(),200);assert.equal(proof.status(),200);assert.equal(loaded.status(),200)
    const request=commit.request().postDataJSON(),accepted=await commit.json(),confirmed=await proof.json(),state=await loaded.json()
    assert.deepEqual(proof.request().postDataJSON(),{...request,action:'gesture-receipt'})
    assert.equal(accepted.status,'current');assert.deepEqual(confirmed,accepted)
    assert.equal(state.revision,accepted.revision)
    await redraw()
    return {op:[request.operation],state}
  }
  const [res] = await Promise.all([page.waitForResponse(r=>actionOf(r)===action), fn()])
  assert.equal(res.status(), 200, await res.text())
  const state=await res.json()
  await redraw()
  return {op:res.request().postDataJSON().operations, state}
}
async function boot() {
  server=spawn(process.env.STUDIO_PYTHON||'python', ['-B','launch_web_studio.py','--no-browser','--authoring',
    '--draft-directory',drafts,'--module-directory',join(temp,'modules')], {cwd,stdio:['ignore','pipe','pipe']})
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('本机工作流服务启动超时')),15000)
    server.stdout.on('data',chunk=>{const u=String(chunk).match(/http:\/\/127\.0\.0\.1:\d+\//);if(u){clearTimeout(timer);resolve(u[0])}})
    server.once('error',e=>{clearTimeout(timer);reject(e)})
    server.once('exit',code=>{clearTimeout(timer);reject(Error('服务退出: '+code))})
  })
}
async function stop() {
  if(server && server.exitCode===null && server.signalCode===null){const done=once(server,'exit');server.kill();await done}
}
async function point(id) {
  const b=await header(id).boundingBox()
  assert.ok(b)
  return {x:b.x+b.width*.38,y:b.y+b.height*.5}
}
async function location(id) {
  const r=await page.locator('article[data-node-id="'+id+'"]').boundingBox()
  return {x:r.x,y:r.y}
}
async function beginDrag(id,dx,dy,steps=7) {
  const p=await point(id)
  await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(p.x+dx,p.y+dy,{steps})
  await redraw()
}
function near(actual,expected) {assert.ok(Math.abs(actual-expected)<1.5,actual+' ≠ '+expected)}
function n(graph,id) {return graph.nodes.find(row=>row.id===id)}
try {
  url=await boot()
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:
    process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  page=await browser.newPage({viewport:{width:1680,height:980}});page.setDefaultTimeout(7000)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
  const initial=await receipt('load',()=>page.goto(url))
  const original=initial.state.graph
  assert.equal(initial.state.host,'maya');assert.ok(n(original,'frames'))
  await page.getByTestId('group-selection').waitFor()
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('button')).some(b=>b.textContent.trim()==='刷新模块库'&&!b.disabled))
  await header('source').click()
  await header('frames').click({modifiers:['Control']})
  await selectIs('source','frames')
  await header('frames').click({modifiers:['Control']});await selectIs('source')
  await header('frames').click({modifiers:['Shift']});await selectIs('source','frames')
  const baseline=edits()
  // 缩放和平移只改变观察位置，不做选择或产生编辑请求。
  const ws=page.locator('.workspace')
  const previous=await ws.evaluate(el=>el.style.transform)
  const vr=await area().boundingBox(), bx=vr.x+10, by=vr.y+12
  await page.mouse.move(bx,by);await page.mouse.wheel(0,120)
  await page.waitForFunction(old=>document.querySelector('.workspace').style.transform!==old,previous)
  const scaled=await ws.evaluate(el=>el.style.transform)
  const scale=await ws.evaluate(el=>new DOMMatrix(getComputedStyle(el).transform).a)
  await page.mouse.move(bx,by);await page.mouse.down({button:'middle'})
  await page.mouse.move(bx+28,by+18,{steps:4});await page.mouse.up({button:'middle'});await redraw()
  assert.notEqual(await ws.evaluate(el=>el.style.transform),scaled)
  assert.deepEqual(await selected(),['frames','source']);assert.equal(edits(),baseline)

  const a=await location('source'),b=await location('frames'),c=await location('output')
  await beginDrag('source',36,22)
  const aa=await location('source'),bb=await location('frames')
  near(aa.x-a.x,36);near(bb.x-b.x,36);near(aa.y-a.y,22);near(bb.y-b.y,22)
  assert.deepEqual(await location('output'),c);assert.equal(edits(),baseline,'拖动中不应发起保存')
  await page.keyboard.press('Escape');await page.mouse.up();await redraw()
  assert.deepEqual(await location('source'),a);assert.deepEqual(await location('frames'),b);assert.equal(edits(),baseline)
  await selectIs('source','frames')

  // 在组件首次 drag-start 之前取消，也不得改变选区或提交移动。
  for(const kind of ['escape-release','escape-move','blur-move','lost-capture','lost-capture-release','lost-established-capture','lost-active-capture']){
    const p=await point('output')
    const early=kind==='lost-capture'||kind==='lost-capture-release'
    const preCancelBytes=await diskOrAbsent()
    if(kind.startsWith('lost-'))await header('output').evaluate((el,early)=>{
      el.dataset.gotCapture='0'
      el.dataset.captureReleased='0'
      el.dataset.realLost='0'
      el.addEventListener('lostpointercapture',e=>{if(e.isTrusted&&e.pointerId===1)el.dataset.realLost='1'},{once:true})
      el.addEventListener('gotpointercapture',()=>{el.dataset.gotCapture='1'},{once:true})
      // Release immediately after Kit's header handler, before the UA processes
      // pending capture. Releasing from a later task is engine-dependent.
      if(early)el.addEventListener('pointerdown',e=>{
        if(!el.hasPointerCapture(e.pointerId))throw Error('header did not capture real pointer')
        el.releasePointerCapture(e.pointerId)
        el.dataset.captureReleased='1'
      },{once:true})
    },early)
    await page.mouse.move(p.x,p.y);await page.mouse.down()
    if(kind.startsWith('escape'))await page.keyboard.press('Escape')
    else if(kind==='blur-move')await page.evaluate(()=>window.dispatchEvent(new Event('blur')))
    else {
      // Chromium mouse pointer id 为 1，真实释放尚未生效或已生效的捕获。
      if(kind==='lost-established-capture')await page.mouse.move(p.x+1,p.y)
      if(kind==='lost-active-capture'){await page.mouse.move(p.x+10,p.y+8);await redraw()}
      const received=await header('output').evaluate((el,early)=>{
        if(early){
          if(el.dataset.captureReleased!=='1')throw Error('pending capture was not released')
        }else{
          if(!el.hasPointerCapture(1))throw Error('header did not capture real pointer')
          el.releasePointerCapture(1)
        }
        return el.dataset.gotCapture==='1'
      },early)
      assert.equal(received,!early,kind+' gotpointercapture phase')
    }
    if(kind==='lost-active-capture'){
      // One real next event lets Chromium deliver the loss. Assert rollback
      // before pointerup; no later release is needed to correct the view.
      await page.mouse.move(p.x+24,p.y+18)
      await page.waitForFunction(()=>document.querySelector('article[data-node-id=output] header')?.dataset.realLost==='1')
      await redraw()
      assert.deepEqual(await selected(),['frames','source'])
      assert.equal(edits(),baseline);assert.equal(await diskOrAbsent(),preCancelBytes)
      assert.deepEqual(await location('source'),a);assert.deepEqual(await location('frames'),b);assert.deepEqual(await location('output'),c)
    }else if(kind!=='escape-release'&&kind!=='lost-capture-release')await page.mouse.move(p.x+24,p.y+18,{steps:4})
    await page.mouse.up();await redraw()
    assert.deepEqual(await selected(),['frames','source'],kind+' should retain selection')
    assert.equal(edits(),baseline,kind+' should not persist')
    assert.deepEqual(await location('source'),a)
    assert.deepEqual(await location('frames'),b)
    assert.deepEqual(await location('output'),c)
  }

  // 短步进先低于组件拖动阈值；消费者也必须保留真实按下坐标。
  await beginDrag('source',36,22,60);assert.equal(edits(),baseline)
  const {state:moved,op}=await receipt('gesture-commit',()=>page.mouse.up())
  assert.equal(edits(),baseline+1);assert.equal(op.length,1);assert.equal(op[0].kind,'translate')
  assert.deepEqual(op[0].ids.slice().sort(),['frames','source'])
  for(const id of ['frames','source']) {
    near(n(moved.graph,id).x-n(original,id).x,36/scale)
    near(n(moved.graph,id).y-n(original,id).y,22/scale)
  }
  assert.deepEqual(n(moved.graph,'output'),n(original,'output'))
  assert.deepEqual(JSON.parse(await disk()).graph,moved.graph)
  // 组件会吞掉拖动生成的 click，但之后的真实 Ctrl/Shift 不能被吞掉。
  await header('source').click({modifiers:['Control']});await selectIs('frames')
  await header('source').click({modifiers:['Shift']});await selectIs('frames','source')
  assert.equal(edits(),baseline+1)
  assert.deepEqual((await receipt('undo',()=>page.keyboard.press('Control+z'))).state.graph,original)
  assert.deepEqual((await receipt('redo',()=>page.keyboard.press('Control+Shift+z'))).state.graph,moved.graph)

  await header('source').click();await header('frames').click({modifiers:['Control']});await selectIs('source','frames')
  const {state:copied,op:[dup]}=await receipt('edit',()=>page.keyboard.press('Control+d'))
  assert.equal(dup.kind,'duplicate');assert.deepEqual(dup.ids.slice().sort(),['frames','source'])
  const newId=Object.fromEntries(dup.ids.map((id,i)=>[id,dup.newIds[i]]))
  assert.deepEqual(copied.graph.edges.filter(e=>dup.newIds.includes(e.target)||dup.newIds.includes(e.source)),
    [{source:newId.source,output:'scene',target:newId.frames,input:'scene'}])
  assert.deepEqual(copied.graph.nodes.filter(v=>!dup.newIds.includes(v.id)),moved.graph.nodes)
  await selectIs(...dup.newIds)
  const persisted=await disk()
  // 不是仅 F5：真正重启 Python 服务，草稿和一步撤销都应恢复。
  await stop();url=await boot()
  const afterRestart=await receipt('load',()=>page.goto(url))
  assert.deepEqual(afterRestart.state.graph,copied.graph);assert.equal(await disk(),persisted)
  const restored=(await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())).state
  assert.deepEqual(restored.graph,moved.graph)
  await page.getByRole('button',{name:'适应画布',exact:true}).click();await redraw()

  // 同一行的 source 和 output 可以从空白处框入，不应包含下一行的 frames。
  await header('source').click();await selectIs('source')
  const s=await location('source'),o=await header('output').boundingBox()
  const start={x:s.x-6,y:Math.min(s.y,o.y)-8},end={x:o.x+o.width*.45,y:Math.max(s.y,o.y)+o.height*.55}
  const startTarget=await area().evaluate((el,p)=>document.elementFromPoint(p.x,p.y)===el,start)
  assert.ok(startTarget,'框选必须从真实画布空白处开始')
  const previousBytes=await disk(), previousWrites=edits()
  await page.keyboard.down('Shift');await page.mouse.move(start.x,start.y);await page.mouse.down()
  await page.mouse.move(end.x,end.y,{steps:10});await page.mouse.up();await page.keyboard.up('Shift')
  await selectIs('source','output')
  await page.keyboard.press('Control+a');await selectIs(...original.nodes.map(v=>v.id))
  assert.equal(await disk(),previousBytes);assert.equal(edits(),previousWrites)
  // 输入框中 Ctrl+A 必须留给文字编辑，不能改变画布选区。
  await header('source').click();await selectIs('source')
  const input=page.getByLabel('源场景',{exact:true})
  await input.focus();await input.press('Control+a');await selectIs('source')
  assert.equal(edits(),previousWrites)
  await header('frames').click({modifiers:['Control']});await selectIs('source','frames')
  // 直接以多选启动封装；取消不写入，也不吃掉原有连接。
  await page.getByRole('button',{name:'封装节点',exact:true}).click()
  const checked=await page.locator('.compose-choice input:checked').count()
  assert.equal(checked,2)
  await page.getByRole('button',{name:'取消',exact:true}).click()
  assert.equal(await disk(),previousBytes)
  await selectIs('source','frames')

  // 第二个真实客户端先提交后，当前窗口保留待恢复投影、停止FIFO，不覆盖权威。
  const beforeConflict=await location('source')
  await beginDrag('source',29,18)
  const token=await page.locator('meta[name="studio-session"]').getAttribute('content')
  const winner=await page.request.post(new URL('/api/authoring',url).href,{
    headers:{Origin:new URL(url).origin,'X-Studio-Session':token},
    data:{api:1,action:'edit',workspace:'maya-fbx',revision:restored.revision,
      operations:[{kind:'rename',name:'另一窗口的修改'}]}
  })
  assert.equal(winner.status(),200,await winner.text())
  const winnerDisk=await disk()
  const [conflict,proof]=await Promise.all([page.waitForResponse(r=>actionOf(r)==='gesture-commit'),page.waitForResponse(r=>actionOf(r)==='gesture-receipt'),page.mouse.up()])
  assert.equal(conflict.status(),409)
  await page.locator('.canvas-footer').getByText(/待保存手势已暂停/).waitFor()
  assert.equal((await proof.json()).status,'unknown')
  assert.equal(await disk(),winnerDisk)
  const preserved=await location('source');near(preserved.x-beforeConflict.x,29);near(preserved.y-beforeConflict.y,18)
  assert.equal(await page.getByRole('button',{name:'撤销',exact:true}).isDisabled(),true)
  assert.deepEqual(errors,[])
  console.log('PASS: toggle/marquee/select-all, middle-pan + zoom, live group drag, Escape rollback, one translated transaction, duplicate/internal edges, undo/redo and actual server restart')
} finally {
  if(browser)await browser.close()
  await stop()
  await rm(temp,{recursive:true,force:true})
}
