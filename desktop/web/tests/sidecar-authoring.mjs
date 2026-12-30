// 通过真实父进程启动编辑服务；用两个独立浏览器上下文验证磁盘草稿，而不是浏览器缓存。
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp, readFile, rm} from 'node:fs/promises'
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
let owner, browser

async function withEditor(run) {
  owner = spawn(process.env.STUDIO_PYTHON || 'python', ['-B', '-c', ownerCode, folder], {
    cwd: root, stdio: ['pipe', 'pipe', 'inherit'],
  })
  const ended = once(owner, 'exit')
  const lines = createInterface({input: owner.stdout})
  let timer, context
  try {
    const origin = await Promise.race([
      once(lines, 'line').then(([line]) => line),
      ended.then(([code]) => {throw Error('编辑服务未就绪，退出码: ' + code)}),
      new Promise((_, reject) => {timer = setTimeout(() => reject(Error('编辑服务握手超时')), 15000)}),
    ])
    clearTimeout(timer)
    assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/)
    context = await browser.newContext({viewport: {width: 1440, height: 900}})
    const page = await context.newPage()
    page.setDefaultTimeout(15000)
    const errors = []
    page.on('pageerror', error => errors.push(error.message))
    await page.goto(origin)
    await page.waitForFunction(() => document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接'))
    await page.getByRole('button', {name: /空白工作流/}).click()
    await run(page)
    assert.deepEqual(errors, [])
  } finally {
    clearTimeout(timer)
    lines.close()
    if (context) await context.close()
    owner.stdin.end()
    const watchdog = setTimeout(() => owner?.kill(), 9000)
    try {assert.deepEqual(await ended, [0, null])}
    finally {clearTimeout(watchdog); owner = undefined}
  }
}

try {
  browser = await chromium.launch({headless: true, ...(process.env.STUDIO_BROWSER_EXECUTABLE ?
    {executablePath: process.env.STUDIO_BROWSER_EXECUTABLE} : process.env.STUDIO_BROWSER_CHANNEL ?
    {channel: process.env.STUDIO_BROWSER_CHANNEL} : {})})
  await withEditor(async page => {
    await page.waitForFunction(() => document.querySelectorAll('.zgy-gnode').length === 0)
    await page.getByRole('button', {name: '添加 打开源场景', exact: true}).click()
    await page.getByText('草稿已保存', {exact: true}).waitFor()
  })
  const draft = join(folder, 'maya-blank', 'workspace.json')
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
