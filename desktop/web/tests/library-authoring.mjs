// Isolated real authoring service, installed manifests, two DCCs and browser preferences.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,rename,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)), tmp=await mkdtemp(join(tmpdir(),'studio-library-'))
const drafts=join(tmp,'drafts'), modules=join(tmp,'modules'), py=process.env.STUDIO_PYTHON||'python'
const key='zgy.workflow-studio.node-favorites.v1', ref='zgy.test.maya.delivery@1.0.0', newer=ref.replace('1.0.0','1.1.0')
const initial='builtin.maya.context.frames@1.0.0', paths=['maya-blank','maya-abc','blender-blank']
async function files(){return Promise.all(paths.map(p=>readFile(join(drafts,p,'workspace.json'),'utf8').catch(e=>{if(e.code==='ENOENT')return null;throw e})))}
function fixture(args){const p=spawnSync(py,['-B',...args],{cwd:root,encoding:'utf8'});assert.equal(p.status,0,p.stderr)}
const changes=[],errors=[], revisions=[]
let browser,server,page,url
const fav=(r,s)=>page.locator('button[data-favorite-ref="'+r+'"][data-source="'+s+'"]')
const only=()=>page.getByTestId('library-favorites-only'), category=()=>page.getByTestId('library-category')
async function blank(){await page.getByRole('button',{name:/空白工作流/}).click();await expect(page.locator('.canvas-toolbar')).toContainText('空白工作流');await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()}
async function host(label){await page.locator('.topbar').getByRole('combobox').first().click();await page.getByRole('option',{name:label,exact:true}).click();await expect(page.locator('.canvas-toolbar small').first()).toHaveText(label.toUpperCase());await blank()}
function watch(p){p.on('pageerror',e=>errors.push(e.message));p.on('request',req=>{if(!req.url().endsWith('/api/authoring'))return;const msg=req.postDataJSON();if(!['load','catalog','inspect','palette','choices','favorites-list','favorite-set','appearance-get'].includes(msg.action))changes.push(msg);if(msg.workspace==='maya-blank'&&msg.action==='catalog')revisions.push(msg.revision)})}
async function stop(){if(server&&server.exitCode===null&&server.signalCode===null){const exit=once(server,'exit');server.kill();await exit}}
async function start(preview=false){  server=spawn(py,['-B','launch_web_studio.py','--no-browser',...(preview?[]:['--authoring','--draft-directory',drafts,'--module-directory',modules])],{cwd:root,stdio:['ignore','pipe','pipe']})
  url=await new Promise((ok,fail)=>{const t=setTimeout(()=>fail(Error('authoring server timeout')),15000);server.stdout.on('data',b=>{const u=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(u){clearTimeout(t);ok(u[0])}});server.once('error',e=>{clearTimeout(t);fail(e)});server.once('exit',n=>{clearTimeout(t);fail(Error('server exit '+n))})})
}
try{
  fixture([join(root,'tests/web_composite_fixture.py'),drafts,modules])
  fixture(['-c',`from pathlib import Path
from copy import deepcopy
from workflow_studio.storage import ModuleLibrary
from workflow_studio.catalog import digest
import sys
lib=ModuleLibrary(Path(sys.argv[1]))
rows=lib.load()
extra=deepcopy(next(m for m in rows if m["module_id"]=="zgy.test.maya.delivery"))
extra["version"]="1.1.0"
extra["sha256"]=digest({k:v for k,v in extra.items() if k!="sha256"})
lib.save(rows+[extra])`,modules])
  const before=await files()
  await start()
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  page=await browser.newPage({viewport:{width:1500,height:920}});watch(page);page.setDefaultTimeout(8000)
  await page.goto(url);await blank()
  const find=()=>page.getByPlaceholder('搜索节点'), item=fav(initial,'builtin'), old=fav(ref,'installed'), next=fav(newer,'installed')
  await expect(old).toBeVisible();await expect(next).toBeVisible()
  await category().selectOption({label:'上下文'});await find().fill('时间范围');await expect(item).toBeVisible()
  await category().selectOption({label:'制作'});await expect(item).toHaveCount(0)
  await category().selectOption({label:'全部分类'});await find().fill('')
  // Wait for the actual favorite transaction, not an arbitrary shorter
  // UI-only assertion timeout: capture a rejected/late response separately.
  const favoriteReceipt=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='favorite-set',{timeout:14500})
  await old.click()
  const favoriteResponse=await favoriteReceipt
  assert.equal(favoriteResponse.status(),200,await favoriteResponse.text())
  const favoriteState=await favoriteResponse.json()
  assert.ok(favoriteState.pins.some(p=>p[0]==='maya'&&p[1]==='installed'&&p[2]===ref),'backend did not confirm exact installed favorite')
  await expect(old).toHaveAttribute('aria-pressed','true');await expect(next).toHaveAttribute('aria-pressed','false')
  await only().click();await expect(old).toBeVisible();await expect(next).toHaveCount(0);await expect(item).toHaveCount(0)
  await page.reload();await blank();await expect(old).toHaveAttribute('aria-pressed','true')
  if(await only().getAttribute('aria-pressed')==='true')await only().click()
  const oldUrl=url;await stop();await start()
  if(url===oldUrl){await stop();await start()}assert.notEqual(url,oldUrl)
  await page.goto(url);await blank();await expect(old).toHaveAttribute('aria-pressed','true')
  // Two independent clients open the same snapshot, then set different favorites.
  const second=await browser.newPage();watch(second);await second.goto(url)
  await second.getByRole('button',{name:/空白工作流/}).click()
  const secondNew=second.locator('button[data-source="installed"][data-favorite-ref="'+newer+'"]')
  await expect(secondNew).toHaveAttribute('aria-pressed','false')
  await Promise.all([secondNew.click(),item.click()])
  await expect(secondNew).toHaveAttribute('aria-pressed','true');await expect(item).toHaveAttribute('aria-pressed','true')
  await page.reload();await blank();await expect(next).toHaveAttribute('aria-pressed','true');await expect(item).toHaveAttribute('aria-pressed','true');await expect(old).toHaveAttribute('aria-pressed','true');await second.close()
  await host('Blender');await expect(old).toHaveCount(0);await expect(fav('zgy.test.blender.delivery@1.0.0','installed')).toHaveAttribute('aria-pressed','false')
  await host('Maya');await expect(old).toHaveAttribute('aria-pressed','true');await old.click();await expect(old).toHaveAttribute('aria-pressed','false')
  await page.reload();await blank();await expect(old).toHaveAttribute('aria-pressed','false')
  // Real project-library swap: the same host/ref/version and display name have
  // new content and a different SHA. No injected or mocked catalog responses.
  await old.click();await expect(old).toHaveAttribute('aria-pressed','true')
  const swapped=join(tmp,'changed-library'), savedLib=join(tmp,'original-library')
  fixture(['-c',`import sys
from pathlib import Path
from workflow_studio.storage import ModuleLibrary
from workflow_studio.catalog import digest
rows=ModuleLibrary(Path(sys.argv[1])).load()
item=next(m for m in rows if m["module_id"]=="zgy.test.maya.delivery" and m["version"]=="1.0.0")
item["description"]="A new approved fixture digest"
item["sha256"]=digest({k:v for k,v in item.items() if k!="sha256"})
dest=ModuleLibrary(Path(sys.argv[2]));dest.load();dest.save(rows)`,modules,swapped])
  await rename(modules,savedLib);await rename(swapped,modules)
  await page.getByRole('button',{name:'刷新模块库'}).click();await expect(old).toHaveAttribute('aria-pressed','false')
  await rename(modules,swapped);await rename(savedLib,modules)
  await page.getByRole('button',{name:'刷新模块库'}).click();await expect(old).toHaveAttribute('aria-pressed','true')
  const pref=join(drafts,'preferences','node-favorites.json'),good=await readFile(pref)
  await writeFile(pref,'{broken','utf8')
  await page.reload();await blank();await expect(page.locator('.library [role=status]')).toBeVisible();await expect(next).toBeVisible()
  await expect(old).toBeEnabled();const rejected=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON().action==='favorite-set');await old.click();assert.equal((await rejected).ok(),false);await expect(page.locator('.library [role=status]')).toContainText('未确认')
  assert.equal(await readFile(pref,'utf8'),'{broken');await writeFile(pref,good);await page.reload();await blank();await expect(old).toHaveAttribute('aria-pressed','true')
  assert.deepEqual(await files(),before);assert.deepEqual(changes,[]);assert.ok(revisions.length>=2);assert.equal(new Set(revisions).size,1)
  const added=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON().action==='edit')
  await old.locator('xpath=ancestor::*[contains(concat(" ",normalize-space(@class)," ")," module-row ")][1]').locator('.module-add').click()
  const response=await added;assert.equal(response.status(),200);const doc=await response.json(),[op]=changes[0].operations
  assert.equal(changes.length,1);assert.equal(changes[0].operations.length,1);assert.equal(changes[0].revision,revisions[0]);assert.equal(op.kind,'add-installed');assert.equal(op.ref,ref);assert.match(op.sha256,/^[a-f0-9]{64}$/)
  assert.equal(doc.graph.nodes.length,1);assert.notEqual(doc.revision,revisions[0])
  const after=await files();assert.notEqual(after[0],before[0]);assert.deepEqual(after.slice(1),before.slice(1));const embedded=fav(ref,'embedded');await expect(embedded).toHaveAttribute('aria-pressed','false');await embedded.click();await old.click();await expect(embedded).toHaveAttribute('aria-pressed','true');await expect(old).toHaveAttribute('aria-pressed','false');assert.deepEqual(await files(),after);assert.equal(changes.length,1);assert.deepEqual(errors,[])
  // Read-only static preview uses browser preferences only. Simulate storage quota
  // denial without changing OS permissions or the authoring user's preferences.
  await stop();await start(true);await page.goto(url)
  await page.evaluate(k=>localStorage.setItem(k,'{malformed'),key);await page.reload()
  await expect(item).toHaveAttribute('aria-pressed','false');await expect(page.locator('.library [role=status]')).toBeVisible()
  await page.addInitScript(k=>{const set=Storage.prototype.setItem;Storage.prototype.setItem=function(name,value){if(name===k)throw new DOMException('Read-only test preference','QuotaExceededError');return set.call(this,name,value)}},key)
  await page.reload();await item.click();await expect(item).toHaveAttribute('aria-pressed','true');await expect(page.locator('.library [role=status]')).toContainText('当前页面');assert.deepEqual(errors,[])
  console.log('PASS: library filters, exact installed versions, favorite persistence/removal, DCC isolation, corrupt/unwritable preferences, no draft mutation, one pinned CAS')
}finally{try{await browser?.close()}finally{if(server&&server.exitCode===null&&server.signalCode===null){const exited=once(server,'exit');server.kill();await exited.catch(()=>{})}await rm(tmp,{recursive:true,force:true})}}
