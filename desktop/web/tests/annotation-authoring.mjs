// 实际鼠标、公开 HTTP 服务、持久化磁盘与进程重启。仅使用临时草稿。
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp, readFile, rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'

const cwd = fileURLToPath(new URL('../../../', import.meta.url))
const temp = await mkdtemp(join(tmpdir(), 'studio-annotations-'))
const drafts = join(temp, 'drafts')
const disk = () => readFile(join(drafts, 'maya-fbx', 'workspace.json'), 'utf8')
const empty = {groups: [], notes: []}
const writes = [], errors = []
let proc, page, browser, url
const el = key => page.getByTestId(key)
const header = id => page.locator('article[data-node-id="'+id+'"] header')
const redraw = () => page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))))
function start() {
  proc = spawn(process.env.STUDIO_PYTHON || 'python', ['-B','launch_web_studio.py','--no-browser','--authoring',
    '--draft-directory',drafts,'--module-directory',join(temp,'lib')], {cwd,stdio:['ignore','pipe','pipe']})
  return new Promise((resolve,reject) => {
    const timer = setTimeout(() => reject(Error('工作台未在规定时间内启动')), 20000)
    let stdout = '', stderr = ''
    proc.stdout.on('data', chunk => {
      stdout += chunk
      const address = stdout.match(/http:\/\/127\.0\.0\.1:\d+\//)
      if (address) {clearTimeout(timer); resolve(address[0])}
    })
    proc.stderr.on('data', chunk => { stderr = (stderr+chunk).slice(-2048) })
    proc.once('error', e => {clearTimeout(timer); reject(e)})
    proc.once('exit', code => {clearTimeout(timer); reject(Error('服务退出 '+code+': '+stderr))})
  })
}
async function stop() {
  if (proc && proc.exitCode === null && proc.signalCode === null) {
    const done = once(proc, 'exit')
    proc.kill()
    await done
  }
}
function isAction(r, action) {
  return r.url().endsWith('/api/authoring') && r.request().postDataJSON()?.action === action
}
async function receipt(action, fn) {
  if(action==='gesture-commit'){
    const [commit,proof,loaded]=await Promise.all([
      page.waitForResponse(r=>isAction(r,'gesture-commit')),
      page.waitForResponse(r=>isAction(r,'gesture-receipt')),
      page.waitForResponse(r=>isAction(r,'load')),fn()])
    assert.equal(commit.status(),200);assert.equal(proof.status(),200);assert.equal(loaded.status(),200)
    const request=commit.request().postDataJSON(),accepted=await commit.json(),confirmed=await proof.json(),state=await loaded.json()
    assert.deepEqual(proof.request().postDataJSON(),{...request,action:'gesture-receipt'})
    assert.equal(accepted.status,'current');assert.deepEqual(confirmed,accepted)
    assert.equal(state.revision,accepted.revision)
    await redraw()
    return state
  }
  const [res] = await Promise.all([page.waitForResponse(r => isAction(r,action)), fn()])
  assert.equal(res.status(),200, await res.text())
  const state = await res.json()
  await redraw()
  return state
}
async function ready() {
  await page.waitForFunction(() => [...document.querySelectorAll('button')]
    .some(b => b.textContent.trim() === '刷新模块库' && !b.disabled))
}
async function saveInput(value) {
  await el('annotation-input').fill(value)
  return receipt('layout', () => el('annotation-save').click())
}
async function dragNote(dx,dy) {
  const rect = await el('note-label').boundingBox()
  assert.ok(rect && rect.width > 0 && rect.height > 0)
  const x = rect.x+rect.width/2, y = rect.y+Math.min(rect.height/2,14)
  await page.mouse.move(x,y); await page.mouse.down()
  await page.mouse.move(x+dx,y+dy,{steps:8}); await redraw()
}
const near = (actual,expected) => assert.ok(Math.abs(actual-expected)<1.5, actual+' ≠ '+expected)
try {
  url = await start()
  browser = await chromium.launch({headless:true, ...(process.env.STUDIO_BROWSER_EXECUTABLE
    ? {executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}
    : process.env.STUDIO_BROWSER_CHANNEL ? {channel:process.env.STUDIO_BROWSER_CHANNEL} : {})})
  page = await browser.newPage({viewport:{width:1680,height:980}})
  page.setDefaultTimeout(13000)
  page.on('pageerror', e => errors.push(e.message))
  page.on('request', r => {if(r.url().endsWith('/api/authoring')) {
    const p = r.postDataJSON()
    if (['layout','edit','gesture-commit','undo','redo'].includes(p?.action)) writes.push(p)
  }})
  const initial = await receipt('load', () => page.goto(url))
  await ready()
  assert.deepEqual(initial.layout,empty)
  await header('source').click(); await header('frames').click({modifiers:['Control']})
  await el('create-visual-group').click()
  await el('annotation-input').fill('取消的草稿')
  await el('annotation-cancel').click()
  assert.equal(writes.length,0)
  await el('create-visual-group').click()
  const grouped = await saveInput('① 交付准备')
  assert.deepEqual(grouped.graph, initial.graph)
  assert.deepEqual([...grouped.layout.groups[0].nodeIds].sort(), ['frames','source'])
  assert.equal(grouped.layout.groups[0].title,'① 交付准备')
  await el('group-label').waitFor()
  assert.ok((await el('group-label').textContent()).includes('① 交付准备'))
  await el('create-canvas-note').click()
  const literal = '镜头交付前核对\n<b>保留原文字标记</b>'
  await el('annotation-input').fill(literal)
  const beforeShortcut = writes.length
  await el('annotation-cancel').focus()
  await page.keyboard.press('Control+z'); await redraw()
  assert.equal(writes.length,beforeShortcut,'原生 dialog 获得焦点时不应撤销底层图')
  assert.equal(await el('annotation-input').inputValue(),literal)
  await page.keyboard.press('Control+y'); await redraw()
  assert.equal(writes.length,beforeShortcut)
  assert.equal(await el('annotation-input').inputValue(),literal)
  const added = await receipt('layout', () => el('annotation-save').click())
  assert.equal(added.layout.notes[0].text, literal)
  assert.deepEqual(added.graph, initial.graph)
  assert.ok((await el('note-label').textContent()).includes('<b>保留原文字标记</b>'))
  assert.equal(await el('note-label').locator('b').count(),0,'注释不能被作为富文本控件渲染')
  const startNote = added.layout.notes[0]
  const scale = await page.locator('.workspace').evaluate(e => new DOMMatrix(getComputedStyle(e).transform).a)
  const beforeMove = writes.length
  const initialPosition = await el('note-label').boundingBox()
  await dragNote(-15,-12)
  await page.keyboard.press('Escape'); await page.mouse.up(); await redraw()
  assert.equal(writes.length,beforeMove,'Esc 取消拖动不得保存或打开编辑器')
  assert.equal(await el('annotation-input').count(),0)
  const cancelledPosition = await el('note-label').boundingBox()
  near(cancelledPosition.x,initialPosition.x); near(cancelledPosition.y,initialPosition.y)
  await dragNote(28,24)
  assert.equal(writes.length,beforeMove,'拖动中的标注不能逐帧写入磁盘')
  const moved = await receipt('gesture-commit', () => page.mouse.up())
  assert.equal(writes.length,beforeMove+1)
  assert.equal(writes.at(-1).operation.kind,'move-note')
  near(moved.layout.notes[0].x-startNote.x,28/scale)
  near(moved.layout.notes[0].y-startNote.y,24/scale)
  assert.deepEqual(moved.graph,initial.graph)
  const raw = await disk()
  assert.deepEqual(JSON.parse(raw).layout,moved.layout)
  await stop(); url = await start()
  const reloaded = await receipt('load', () => page.goto(url))
  await ready()
  assert.deepEqual(reloaded.layout,moved.layout)
  assert.equal(await disk(),raw)
  const unmove = await receipt('undo', () => page.getByRole('button',{name:'撤销',exact:true}).click())
  assert.deepEqual(unmove.layout,added.layout)
  const again = await receipt('redo', () => page.getByRole('button',{name:'重做',exact:true}).click())
  assert.deepEqual(again.layout,moved.layout)
  await el('note-label').click()
  const changed = await saveInput('重新核对帧率')
  assert.equal(changed.layout.notes[0].text,'重新核对帧率')
  assert.deepEqual(changed.layout.groups,grouped.layout.groups)
  await el('note-label').click()
  const removed = await receipt('layout', () => el('annotation-remove').click())
  assert.deepEqual(removed.layout,grouped.layout)
  assert.deepEqual(removed.graph,initial.graph)
  await el('group-label').click()
  const renamed = await saveInput('交付阶段')
  assert.equal(renamed.layout.groups[0].title,'交付阶段')
  assert.deepEqual(renamed.graph,initial.graph)
  const rect = await el('group-label').boundingBox(), source = await header('source').boundingBox()
  const qx = source.x + source.width * .35, qy = source.y + source.height*.5
  await page.mouse.move(qx,qy); await page.mouse.down(); await page.mouse.move(qx+24,qy+16,{steps:6}); await redraw()
  const moving = await el('group-label').boundingBox()
  near(moving.x-rect.x,24); near(moving.y-rect.y,16)
  const dragged = await receipt('gesture-commit', () => page.mouse.up())
  assert.deepEqual(dragged.layout,renamed.layout)
  const reverted = await receipt('undo', () => page.getByRole('button',{name:'撤销',exact:true}).click())
  assert.deepEqual(reverted.graph,initial.graph); assert.deepEqual(reverted.layout,renamed.layout)
  assert.deepEqual(errors,[])
  console.log('PASS: visual group from selection, literal note, one atomic drag, restart, undo/redo, edit and delete without runnable graph changes')
} finally {
  if(browser) await browser.close()
  await stop()
  await rm(temp,{recursive:true,force:true})
}
