// 真实 Chromium 鼠标事件、实际 authoring API、隔离草稿。无需 DCC 或用户工程。
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp, readFile, rm, stat} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'

const cwd = fileURLToPath(new URL('../../../', import.meta.url))
const temp = await mkdtemp(join(tmpdir(), 'studio-arrange-'))
const drafts = join(temp, 'drafts')
const disk = () => readFile(join(drafts, 'maya-fbx', 'workspace.json'), 'utf8')
let server, browser, page
let url
const requests = [], errors = []
const edits = () => requests.filter(req => req.action === 'edit').length
const redraw = () => page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))))
const header = id => page.locator('article[data-node-id="'+id+'"] header')
const area = () => page.locator('.viewport')
async function selectIs(...ids) {
  await page.waitForFunction(expected => JSON.stringify([...document.querySelectorAll('article.zgy-gnode[aria-selected="true"]')]
    .map(el => el.dataset.nodeId).sort()) === JSON.stringify(expected), ids.sort())
}
function actionOf(response) {
  return response.url().endsWith('/api/authoring') && response.request().postDataJSON()?.action
}
async function receipt(action, fn) {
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
const ids=['source','frames','output']
const tool=()=>page.getByTestId('selection-arrange')
const selectAllThree=async()=>{
  await header('source').click()
  for(const id of ids.slice(1))await header(id).click({modifiers:['Control']})
  await selectIs(...ids)
}
const near=(a,b)=>assert.ok(Math.abs(a-b)<1.5, a+' ≠ '+b)
const box=id=>page.locator('article[data-node-id="'+id+'"]').boundingBox()
// The reload fits the right-aligned graph. Undo intentionally preserves
// that camera, so the restored leftmost source may no longer be onscreen.
// Restore user access with the actual Fit button only when needed, before the
// original selection; the earlier non-1x measured cases are unaffected.
async function alignmentView(){
 return area().evaluate(v=>{
   const root=v.querySelector('.workspace'),m=new DOMMatrixReadOnly(getComputedStyle(root).transform)
   const rect=e=>{const r=e.getBoundingClientRect();return{x:r.x,y:r.y,right:r.right,bottom:r.bottom,w:r.width,h:r.height}}
   const viewport=rect(v)
   const nodes=[...root.querySelectorAll('article[data-node-id]')].map(e=>{
     const h=e.querySelector('header'),r=rect(h),cx=r.x+r.w/2,cy=r.y+r.h/2,hit=document.elementFromPoint(cx,cy)
     return{id:e.dataset.nodeId,header:r,article:rect(e),center:{x:cx,y:cy},outside:cx<viewport.x||cx>viewport.right||cy<viewport.y||cy>viewport.bottom,hit:hit?{tag:hit.tagName,cls:typeof hit.className==='string'?hit.className:hit.className.baseVal,article:hit.closest('article[data-node-id]')?.dataset.nodeId,insideHeader:h.contains(hit)}:null}
   })
   return {viewport,camera:{x:m.e,y:m.f,z:m.a},nodes,selected:[...root.querySelectorAll('article[aria-selected=true]')].map(e=>e.dataset.nodeId).sort()}
 })
}
async function restoreAfterRightUndo(cameras,model){
 const file=join(drafts,'maya-fbx','workspace.json'),raw=await disk(),count=requests.length
 const stamp=async()=>{const s=await stat(file,{bigint:true});return [s.ino,s.size,s.mtimeNs,s.ctimeNs].map(String)}
 const beforeStamp=await stamp(),before=await alignmentView()
 let after=before;const didFit=before.nodes.find(n=>n.id==='source').outside
 if(didFit){
   await page.getByRole('button',{name:'适应画布',exact:true}).click();await redraw()
   after=await alignmentView()
   assert(after.nodes.filter(n=>ids.includes(n.id)).every(n=>!n.outside&&n.hit?.insideHeader),'all original header clicks must be genuinely reachable')
 }else assert.deepEqual(after.camera,before.camera)
 assert.deepEqual(after.selected,before.selected);assert.equal(await disk(),raw);assert.deepEqual(await stamp(),beforeStamp);assert.equal(requests.length,count)
 console.log(JSON.stringify({label:'right-redo-reload-undo-native-fit',cameras,model:model.nodes.map(n=>({id:n.id,x:n.x,y:n.y})),before,after,didFit,selectionUnchanged:true,workspaceBytesAndStatUnchanged:true,apiDelta:0}))
}

async function assertGeometry(mode,before,after){
  const vertical=['top','bottom','vertical'].includes(mode)
  const start=vertical?'y':'x',size=vertical?'height':'width'
  const low=Math.min(...before.map(b=>b[start]))
  const high=Math.max(...before.map(b=>b[start]+b[size]))
  for(let i=0;i<3;i++){
    near(after[i][vertical?'x':'y'],before[i][vertical?'x':'y'])
    if(mode==='top'||mode==='left')near(after[i][start],low)
    if(mode==='bottom'||mode==='right')near(after[i][start]+after[i][size],high)
  }
  if(mode==='horizontal'||mode==='vertical'){
    const sorted=after.slice().sort((a,b)=>a[start]-b[start])
    near(sorted[0][start],low);near(sorted[2][start]+sorted[2][size],high)
    near(sorted[1][start]-sorted[0][start]-sorted[0][size],sorted[2][start]-sorted[1][start]-sorted[1][size])
  }
}
function n(graph,id){return graph.nodes.find(row=>row.id===id)}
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
  const token=await page.locator('meta[name="studio-session"]').getAttribute('content')
  const external=async(revision,operations)=>page.request.post(new URL('/api/authoring',url).href,{
    headers:{Origin:new URL(url).origin,'X-Studio-Session':token},
    data:{api:1,action:'edit',workspace:'maya-fbx',revision,operations}})
  const seeded=await external(initial.state.revision,[
    {kind:'move',id:'source',x:0,y:0},{kind:'move',id:'frames',x:350,y:180},
    {kind:'move',id:'output',x:580,y:390},{kind:'move',id:'result',x:900,y:380}])
  assert.equal(seeded.status(),200,await seeded.text())
  await receipt('load',()=>page.reload())
  await page.getByTestId('create-canvas-note').click()
  await page.getByTestId('annotation-input').fill('布局不能改动此便签')
  const {state:baseline}=await receipt('layout',()=>page.getByTestId('annotation-save').click())
  // 改变真实 DOM 外框尺寸，不能把固定宽度或标题尺寸当作节点尺寸。
  const custom=() => page.addStyleTag({content:ids.map((id,i)=>
    'article[data-node-id="'+id+'"]{width:'+(150+i*22)+'px!important;min-height:'+(105+i*20)+'px!important}').join('\n')})
  await custom()
  await header('source').click();await selectIs('source')
  assert.ok(await tool().count()===0||await tool().isDisabled())
  await header('frames').click({modifiers:['Control']})
  assert.ok(await tool().locator('option[value="horizontal"]').isDisabled())
  assert.ok(await tool().locator('option[value="vertical"]').isDisabled())
  await page.getByRole('button',{name:'适应画布',exact:true}).click()
  const viewport=await area().boundingBox()
  await page.mouse.move(viewport.x+15,viewport.y+15);await page.mouse.wheel(0,160);await redraw()
  assert.notEqual(await page.locator('.workspace').evaluate(el=>new DOMMatrix(getComputedStyle(el).transform).a),1)
  await selectAllThree()
  const beforeGuard=edits()
  // 中键活动手势不能被排列抢占；丢失 pointer capture 后必须恢复。
  await area().evaluate(el=>el.addEventListener('pointerdown',e=>el.dataset.testPointer=e.pointerId,{once:true}))
  await page.mouse.move(viewport.x+12,viewport.y+15);await page.mouse.down({button:'middle'})
  await page.mouse.move(viewport.x+22,viewport.y+25,{steps:3});await redraw()
  assert.ok(await tool().isDisabled())
  await area().evaluate(el=>el.dispatchEvent(new PointerEvent('lostpointercapture',{pointerId:Number(el.dataset.testPointer)+1000})))
  assert.ok(await tool().isDisabled())
  await area().evaluate(el=>el.releasePointerCapture(Number(el.dataset.testPointer)))
  await page.mouse.move(viewport.x+24,viewport.y+26);await redraw()
  assert.ok(await tool().isEnabled());await page.mouse.up({button:'middle'})
  await page.getByTestId('create-canvas-note').click()
  await page.getByTestId('annotation-input').fill('输入文字不应触发画布')
  await page.keyboard.press('Control+a');await selectIs(...ids)
  assert.ok(await tool().isDisabled())
  await page.getByTestId('annotation-cancel').click();assert.equal(edits(),beforeGuard)
  let current=baseline
  for(const mode of ['left','right','top','bottom','horizontal','vertical']){
    await selectAllThree()
    const before=await Promise.all(ids.map(box)),writes=edits()
    assert.ok(new Set(before.map(b=>b.width)).size===3)
    const {state:saved,op}=await receipt('edit',()=>tool().selectOption(mode))
    assert.equal(edits(),writes+1);assert.equal(requests.filter(r=>r.action==='edit').at(-1).revision,current.revision)
    assert.ok(op.length);assert.deepEqual(saved.graph.edges,baseline.graph.edges)
    assert.deepEqual(saved.layout,baseline.layout);assert.deepEqual(n(saved.graph,'result'),n(baseline.graph,'result'))
    assert.deepEqual(JSON.parse(await disk()).graph,saved.graph)
    await assertGeometry(mode,before,await Promise.all(ids.map(box)))
    await tool().selectOption(mode);await redraw();assert.equal(edits(),writes+1,'重复 '+mode+' 不应写盘')
    const reverted=await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())
    assert.deepEqual(reverted.state.graph,baseline.graph);current=reverted.state
    if(mode==='right'){
      const redone=await receipt('redo',()=>page.getByRole('button',{name:'重做',exact:true}).click())
      const afterRedo=await alignmentView()
      assert.deepEqual(redone.state.graph,saved.graph)
      const loaded=await receipt('load',()=>page.reload())
      assert.deepEqual(loaded.state.graph,saved.graph);await custom()
      const afterReload=await alignmentView(),beforeUndoRequests=requests.length
      current=(await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())).state
      assert.deepEqual(current.graph,baseline.graph)
      const afterUndo=await alignmentView();assert.deepEqual(afterUndo.camera,afterReload.camera,'undo does not fit or replace camera')
      await restoreAfterRightUndo({afterRedo:afterRedo.camera,afterReload:afterReload.camera,afterUndo:afterUndo.camera,undoRequests:requests.slice(beforeUndoRequests).map(r=>r.action)},current.graph)
    }
  }
  await selectAllThree()
  await page.getByRole('button',{name:'封装节点',exact:true}).click()
  await page.getByLabel('复合节点名称').fill('排版测试子图')
  await receipt('compose',()=>page.getByRole('button',{name:'确认封装',exact:true}).click())
  await page.getByRole('button',{name:'进入复合节点'}).click()
  await page.getByRole('button',{name:'返回上一级'}).waitFor()
  assert.equal(await tool().count(),0,'只读子图不应提供排列')
  await page.getByRole('button',{name:'返回上一级'}).click()
  current=(await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())).state
  await selectAllThree()
  const winner=await external(current.revision,[{kind:'rename',name:'保留其他客户端的修改'}])
  assert.equal(winner.status(),200,await winner.text());const bytes=await disk()
  const [res]=await Promise.all([page.waitForResponse(r=>actionOf(r)==='edit'),tool().selectOption('left')])
  assert.equal(res.status(),409);await redraw();assert.equal(await disk(),bytes)
  assert.deepEqual(errors,[])
  console.log('PASS: six measured multi-node arrangements, immutability, CAS, no-op, undo/redo, persisted reload and conflict')
} finally {
  if(browser)await browser.close()
  await stop()
  await rm(temp,{recursive:true,force:true})
}
