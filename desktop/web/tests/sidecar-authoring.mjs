// 通过真实父进程启动编辑服务；用两个独立浏览器上下文验证磁盘草稿，而不是浏览器缓存。
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {randomBytes} from 'node:crypto'
import {once} from 'node:events'
import {cp, mkdir, mkdtemp, readFile, rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {createInterface} from 'node:readline'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const folder = await mkdtemp(join(tmpdir(), 'studio-sidecar-web-'))
const ownerCode = `
import sys
from workflow_studio.desktop_sidecar import SidecarSession
with SidecarSession.start(draft_directory=sys.argv[1]) as session:
    print(session.origin, flush=True)
    sys.stdin.buffer.read(1)
`
const native = process.argv.includes('--native-project')
const project = join(folder, 'trusted checkout')
const kitVersion = JSON.parse(await readFile(join(root, 'desktop/web/kit-lock.json'), 'utf8')).version
const productVersion = JSON.parse(await readFile(join(root, 'desktop/web/src/snapshot.json'), 'utf8')).productVersion
const draftRoot = native ? join(project, 'config/workflow_studio/web_graph') : folder
async function stageProject() {
  for (const item of ['tools/studio_native_authoring.py', 'launch_web_studio.py', 'workflow_studio', 'desktop/web/dist', 'registry']) {
    await mkdir(join(project, item, '..'), {recursive: true})
    await cp(join(root, item), join(project, item), {recursive: true})
  }
}
let owner, browser

async function withEditor(run) {
  owner = spawn(process.env.STUDIO_PYTHON || 'python', native ? ['-I', '-S', '-B', join(project, 'tools/studio_native_authoring.py')] : ['-B', '-c', ownerCode, folder], {
    cwd: native ? folder : root, stdio: ['pipe', 'pipe', 'inherit'],
  })
  const ended = once(owner, 'exit')
  const lines = createInterface({input: owner.stdout})
  const nonce = randomBytes(16).toString('hex')
  let timer, context, origin
  try {
    const waiting = Promise.race([
      once(lines, 'line').then(([line]) => line),
      ended.then(([code]) => {throw Error('编辑服务未就绪，退出码: ' + code)}),
      new Promise((_, reject) => {timer = setTimeout(() => reject(Error('编辑服务握手超时')), 15000)}),
    ])
    if (native) owner.stdin.write(JSON.stringify({kind:'native-hello', protocol:1, nonce}) + '\n')
    const line = await waiting
    if (native) {
      const ready = JSON.parse(line)
      assert.deepEqual(Object.keys(ready).sort(), ['kind','mode','nonce','port','protocol','version'])
      assert.equal(ready.kind, 'native-ready')
      assert.equal(ready.mode, 'authoring')
      assert.equal(ready.protocol, 1)
      assert.equal(ready.nonce, nonce)
      assert.ok(Number.isInteger(ready.port) && ready.port > 0 && ready.port < 65536)
      origin = 'http://127.0.0.1:' + ready.port
      const html = await (await fetch(origin)).text()
      assert.ok(html.includes('name="studio-product-version" content="' + ready.version + '"'))
    } else origin = line
    clearTimeout(timer)
    assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/)
    context = await browser.newContext({viewport: {width: 1440, height: 900}})
    if (native) await context.addInitScript(() => {
      window.__unexpectedNativeInvoke = 0
      window.__TAURI__ = {core:{invoke() { window.__unexpectedNativeInvoke++; throw Error('unexpected IPC') }}}
    })
    const page = await context.newPage()
    page.setDefaultTimeout(15000)
    const errors = []
    page.on('pageerror', error => errors.push(error.message))
    await page.goto(origin)
    await page.waitForFunction(() => document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接'))
    if (native) {
      assert.match(await page.locator('.brand small').innerText(), /本机项目工作台/)
      assert.equal(await page.evaluate(() => window.__unexpectedNativeInvoke), 0)
      await page.getByRole('button', {name:'更新管理', exact:true}).click()
      const update = page.getByRole('region', {name:'更新管理'})
      assert.equal(await update.getByTestId('studio-web-version').innerText(), productVersion)
      assert.equal(await update.getByTestId('kit-version').innerText(), kitVersion)
      const coreLabel = update.locator('dt', {hasText:'Python 核心'})
      assert.equal(await coreLabel.locator('..').locator('dd').innerText(), productVersion)
      const shellLabel = update.locator('dt', {hasText:'原生启动器'})
      // Python 子进程没有获得原生 EXE 版本，不能把产品修订号冒充为壳版本。
      assert.equal(await shellLabel.locator('..').locator('dd').innerText(), '版本未上报')
      await update.getByText(/本机项目版：.*StartNativeStudio.cmd/).waitFor()
      assert.match(await update.getByTestId('studio-update-status').innerText(), /暂无可安装的工作台更新包/)
      await update.getByRole('button', {name:'关闭',exact:true}).click()
    }
    await page.getByRole('button', {name: /空白工作流/}).click()
    // The initial template can still contain the same source node until the
    // requested blank-workspace load and catalog refresh actually finish.
    await page.waitForFunction(() => {
      const active = document.querySelector('.templates button.active')
      return active?.textContent.includes('空白工作流') && !active.disabled
    })
    await run(page)
    assert.deepEqual(errors, [])
  } finally {
    clearTimeout(timer)
    lines.close()
    if (context) await context.close()
    owner.stdin.end()
    const watchdog = setTimeout(() => owner?.kill(), 9000)
    try {assert.deepEqual(await ended, [0, null]); if (native && origin) await assert.rejects(fetch(origin))}
    finally {clearTimeout(watchdog); owner = undefined}
  }
}

try {
  if (native) await stageProject()
  browser = await chromium.launch({headless: true, ...(process.env.STUDIO_BROWSER_EXECUTABLE ?
    {executablePath: process.env.STUDIO_BROWSER_EXECUTABLE} : process.env.STUDIO_BROWSER_CHANNEL ?
    {channel: process.env.STUDIO_BROWSER_CHANNEL} : {})})
  await withEditor(async page => {
    await page.waitForFunction(() => document.querySelectorAll('.zgy-gnode').length === 0)
    await page.getByRole('button', {name: '添加 打开源场景', exact: true}).click()
    await page.getByText('草稿已保存', {exact: true}).waitFor()
  })
  const draft = join(draftRoot, 'maya-blank', 'workspace.json')
  const saved = await readFile(draft, 'utf8')
  assert.equal(JSON.parse(saved).graph.nodes.length, 1)
  await withEditor(async page => {
    await page.locator('.zgy-gnode').filter({hasText: '打开源场景'}).waitFor()
    assert.equal(await page.locator('.zgy-gnode').count(), 1)
    assert.equal(await readFile(draft, 'utf8'), saved)
  })
  console.log('真实进程与浏览器: 编辑、重启、无缓存恢复通过')
} finally {
  if (owner) owner.kill()
  if (browser) await browser.close()
  await rm(folder, {recursive: true, force: true})
}
