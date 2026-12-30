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
const temp = await mkdtemp(join(tmpdir(), 'studio-keyboard-'))
const drafts = join(temp, 'drafts')
const disk = () => readFile(join(drafts, 'maya-fbx', 'workspace.json'), 'utf8')
let server, browser, page
let url
const requests = [], errors = []
const edits = () => requests.filter(req => ['edit','gesture-commit'].includes(req.action)).length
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
const ids=['source','frames','output']
const selectAllThree=async()=>{
  await header('source').click()
  for(const id of ids.slice(1))await header(id).click({modifiers:['Control']})
  await selectIs(...ids)
}
const near=(a,b)=>assert.ok(Math.abs(a-b)<1.5, a+' ≠ '+b)
const box=id=>page.locator('article[data-node-id="'+id+'"]').boundingBox()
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
  await receipt('layout',()=>page.getByTestId('annotation-save').click())
  await selectAllThree();await page.getByTestId('create-visual-group').click()
  await page.getByTestId('annotation-input').fill('键盘预览选区')
  const {state:baseline}=await receipt('layout',()=>page.getByTestId('annotation-save').click())
  await selectAllThree()
  const arrow=page.keyboard,focus=()=>area().focus()
  assert.ok(await area().evaluate(el=>el===document.activeElement),'选中节点后画布应直接接收键盘操作')
  const geometry=()=>page.evaluate(()=>{
    const w=document.querySelector('.workspace'), scale=new DOMMatrix(getComputedStyle(w).transform).a
    const point=el=>{const r=el.getBoundingClientRect();return [r.x,r.y]}
    const nodes=Object.fromEntries([...w.querySelectorAll('article[data-node-id]')].map(el=>[el.dataset.nodeId,point(el)]))
    const edges=[...w.querySelectorAll('[data-edge-source]')].map(el=>{
      const path=el.matches('path')?el:el.querySelector('path')
      const endpoints=[0,path.getTotalLength()].map(d=>{const p=path.getPointAtLength(d);return [p.x,p.y]})
      return {ends:[el.dataset.edgeSource,el.dataset.edgeTarget],endpoints}
    })
    return {scale,nodes,group:point(w.querySelector('.visual-group')),edges}
  })
  const moved=async(before,dx,dy)=>{
    await redraw();const after=await geometry()
    const compare=(p,q,k,selected)=>[dx,dy].forEach((d,i)=>assert.ok(Math.abs(q[i]-p[i]-(selected?k*d:0))<.2,
      JSON.stringify({p,q,k,selected,dx,dy})))
    for(const id of Object.keys(before.nodes))compare(before.nodes[id],after.nodes[id],before.scale,ids.includes(id))
    compare(before.group,after.group,before.scale,true)
    assert.ok(before.edges.length>0);assert.deepEqual(after.edges.map(e=>e.ends),before.edges.map(e=>e.ends))
    before.edges.forEach((e,i)=>e.ends.forEach((id,j)=>compare(e.endpoints[j],after.edges[i].endpoints[j],1,ids.includes(id))))
  }
  const initialGeometry=await geometry()
  const start=edits()
  for(let i=1;i<=3;i++){await arrow.down('ArrowRight');await moved(initialGeometry,i,0);assert.equal(edits(),start)}
  await arrow.down('Shift');await arrow.down('ArrowUp')
  await arrow.up('ArrowRight');await redraw();assert.equal(edits(),start)
  const {state:saved,op}=await receipt('gesture-commit',()=>arrow.up('ArrowUp'))
  await arrow.up('Shift')
  assert.equal(edits(),start+1);assert.equal(requests.filter(r=>r.action==='gesture-commit').at(-1).revision,baseline.revision)
  assert.equal(op.length,1);assert.equal(op[0].kind,'translate')
  assert.deepEqual([...op[0].ids].sort(),[...ids].sort());assert.equal(op[0].dx,3);assert.equal(op[0].dy,-10)
  const expected=structuredClone(baseline.graph)
  for(const id of ids){const row=n(expected,id);row.x+=3;row.y-=10}
  assert.deepEqual(saved.graph,expected);assert.deepEqual(saved.layout,baseline.layout)
  const reverted=await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())
  assert.deepEqual(reverted.state.graph,baseline.graph)
  const redone=await receipt('redo',()=>page.getByRole('button',{name:'重做',exact:true}).click())
  assert.deepEqual(redone.state.graph,expected)
  const loaded=await receipt('load',()=>page.reload());assert.deepEqual(loaded.state.graph,expected)
  await selectAllThree();const writes=edits(),bytes=await disk()
  const cancelBase=await geometry();await arrow.down('ArrowLeft');await moved(cancelBase,-1,0);await arrow.press('Escape');await arrow.up('ArrowLeft');await moved(cancelBase,0,0)
  await arrow.down('ArrowDown');await page.getByTestId('focus-selection').focus();await focus();await arrow.up('ArrowDown');await moved(cancelBase,0,0)
  await page.getByTestId('focus-selection').focus()
  await arrow.press('ArrowDown')
  await page.getByTestId('create-canvas-note').click()
  await page.getByTestId('annotation-input').focus();await arrow.press('ArrowLeft');await arrow.press('f')
  assert.ok((await page.getByTestId('annotation-input').inputValue()).includes('f'))
  await page.getByTestId('annotation-cancel').click()
  const blank=await area().evaluate(el=>{
    const r=el.getBoundingClientRect()
    for(let y=r.top+9;y<r.bottom;y+=28)for(let x=r.left+9;x<r.right;x+=28)
      if(document.elementFromPoint(x,y)===el)return {x,y}
    throw Error('无空白画布')
  })
  await focus();const pointerBase=await geometry();await arrow.down('ArrowDown');await moved(pointerBase,0,1)
  await receipt('palette',()=>page.mouse.click(blank.x,blank.y,{button:'right'}))
  await arrow.up('ArrowDown');await moved(pointerBase,0,0)
  const search=page.locator('[data-node-picker] input')
  await search.fill('场景');await search.press('ArrowDown');await search.press('f')
  assert.ok((await search.inputValue()).includes('f'))
  await search.press('Escape');await selectAllThree()
  // 保持节点尺寸不变来验证不同倍率；其后再单独检验非默认节点尺寸的聚焦。
  const scales=[]
  for(const wheel of [-200,300]){
    const v=await area().boundingBox();await page.mouse.move(v.x+25,v.y+25)
    await page.mouse.wheel(0,wheel);await redraw();await focus()
    const scaled=await geometry();scales.push(scaled.scale)
    await arrow.down('ArrowDown');await moved(scaled,0,1);await arrow.press('Escape');await arrow.up('ArrowDown');await moved(scaled,0,0)
  }
  assert.notEqual(scales[0],scales[1])
  await page.addStyleTag({content:'article[data-node-id="frames"]{width:245px!important;min-height:145px!important}'})
  for(const [i,trigger] of ['f','button'].entries()){
    const v=await area().boundingBox()
    await page.mouse.move(v.x+25,v.y+25);await page.mouse.wheel(0,i?300:-200);await redraw()
    await focus()
    if(trigger==='f')await arrow.press('f');else await page.getByTestId('focus-selection').click()
    await redraw()
    const bounds=await Promise.all(ids.map(box))
    for(const [axis,dim] of [['x','width'],['y','height']]){
      const lo=Math.min(...bounds.map(b=>b[axis])),hi=Math.max(...bounds.map(b=>b[axis]+b[dim]))
      near((hi+lo)/2,v[axis]+v[dim]/2)
      assert.ok(lo>=v[axis]-2&&hi<=v[axis]+v[dim]+2)
    }
  }
  assert.equal(edits(),writes);assert.equal(await disk(),bytes)
  await page.getByRole('button',{name:'封装节点',exact:true}).click()
  await page.getByLabel('复合节点名称').fill('键盘测试子图')
  await receipt('compose',()=>page.getByRole('button',{name:'确认封装',exact:true}).click())
  await page.getByRole('button',{name:'进入复合节点'}).click()
  await page.getByRole('button',{name:'返回上一级'}).waitFor()
  await focus();await arrow.press('ArrowDown');await redraw();assert.equal(edits(),writes)
  await page.getByRole('button',{name:'返回上一级'}).click()
  const {state:current}=await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())
  await selectAllThree()
  const winner=await external(current.revision,[{kind:'rename',name:'其他客户端的新名称'}])
  assert.equal(winner.status(),200,await winner.text());const winning=await disk()
  const conflictBase=await geometry();await arrow.down('ArrowRight');await moved(conflictBase,1,0)
  const [res,proof]=await Promise.all([page.waitForResponse(r=>actionOf(r)==='gesture-commit'),page.waitForResponse(r=>actionOf(r)==='gesture-receipt'),arrow.up('ArrowRight')])
  assert.equal(res.status(),409);assert.equal((await proof.json()).status,'unknown')
  await page.getByText(/待保存手势已暂停/).waitFor()
  await moved(conflictBase,1,0)
  assert.equal(await disk(),winning);assert.deepEqual(errors,[])
  console.log('PASS: held/chorded arrows, one revision, focus guards, history, framing and concurrent-edit protection')
} finally {
  if(browser)await browser.close()
  await stop()
  await rm(temp,{recursive:true,force:true})
}
