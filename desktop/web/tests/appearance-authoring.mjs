// Real server, real browser, stable draft directory across changing sidecar
// ports. Test-only Vite transform exposes the existing private close context.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,writeFile,rm,access} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {build} from 'vite'
import {chromium,expect} from '@playwright/test'
import config from '../vite.config.js'
const root=fileURLToPath(new URL('../../../',import.meta.url)),web=fileURLToPath(new URL('../',import.meta.url))
const temp=await mkdtemp(join(tmpdir(),'studio-appearance-')),dist=join(temp,'dist'),drafts=join(temp,'drafts'),modules=join(temp,'modules')
const marker='__STUDIO_TEST_ONLY_APPEARANCE_CLOSE__',prefs=join(drafts,'preferences','appearance.json'),workspace=join(drafts,'maya-fbx','workspace.json')
const transform={name:'appearance-close-test-only',enforce:'pre',transform(code,id){if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){const needle='function warnClose(e){';assert(code.includes(needle));return code.replace(needle,'window.'+marker+'=Object.freeze(trustedCloseContext)\n'+needle)}}}
const serverCode=`
import sys
from launch_web_studio import server_for
s=server_for(sys.argv[1],sys.argv[2] if sys.argv[4]=='authoring' else None,module_directory=sys.argv[3] if sys.argv[4]=='authoring' else None)
print("http://127.0.0.1:%d/"%s.server_port,flush=True);s.serve_forever()
`
let browser,servers=[]
async function start(mode='authoring'){
 const child=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',serverCode,dist,drafts,modules,mode],{cwd:root,stdio:['ignore','pipe','pipe']})
 const ended=once(child,'exit');let error='';child.stderr.on('data',b=>error+=String(b));servers.push({child,ended})
 const url=await new Promise((res,rej)=>{const t=setTimeout(()=>rej(Error('server startup '+error)),20000);child.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);res(m[0])}});ended.then(()=>{clearTimeout(t);rej(Error('server exited '+error))})})
 return {url,async stop(){if(child.exitCode===null&&!child.signalCode){child.kill();await ended}}}
}
const control=(page,field)=>page.getByRole('combobox',{name:field==='theme'?'界面主题':'界面画质'})
const shown=(page,field,value)=>expect(page.locator('.zgy-root')).toHaveAttribute('data-zgy-'+field,value)
const response=(page,action)=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const choose=async(page,field,label)=>{await control(page,field).click();await page.getByRole('option',{name:label,exact:true}).click()}
const graphBytes=()=>readFile(workspace,'utf8')
const wait=(ms=100)=>new Promise(r=>setTimeout(r,ms))
async function visit(context,s,holdInitial=false){
 const page=await context.newPage(),requests=[],errors=[];page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(e.message))
 let release,seen,delay,submitted
 if(holdInitial){submitted=new Promise(r=>seen=r);const hold=new Promise(r=>release=r)
  delay=async route=>{if(route.request().postDataJSON()?.action==='appearance-get'){seen();await hold}await route.continue()};await page.route('**/api/authoring',delay)}
 await page.goto(s.url)
 if(holdInitial){await submitted;await expect(control(page,'theme')).toBeDisabled();await expect(control(page,'quality')).toBeDisabled();assert(!requests.some(r=>r.action==='appearance-set'));const received=response(page,'appearance-get');release();assert.equal((await received).status(),200);await page.unroute('**/api/authoring',delay)}
 await expect(control(page,'theme')).toBeEnabled();await page.waitForSelector('article[data-node-id]');return {page,requests,errors}
}
try{
 assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker))
 await build({...config,configFile:false,root:web,plugins:[transform,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 // Seed real draft exactly once so comparing bytes also compares revision,
 // graph, undo/redo, layout and parameters, not just rendered node count.
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
 await mkdir(join(drafts,'maya-fbx'),{recursive:true})
 await writeFile(workspace,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))
 const ctx=await browser.newContext({viewport:{width:1680,height:980}})
 let s=await start(),{page,requests,errors}=await visit(ctx,s,true)
 await shown(page,'theme','liquid-dark');await shown(page,'quality','full');await assert.rejects(access(prefs))
 const initialRequests=requests.filter(r=>r.action==='appearance-get');assert.equal(initialRequests.length,1);assert.deepEqual(initialRequests[0],{api:1,action:'appearance-get'})
 // Put real entries on both history stacks before taking exact byte baseline.
 await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
 await page.locator('article[data-node-id="source"] .zgy-gnode__header').click()
 for(let i=0;i<2;i++){const r=response(page,'edit');await page.getByTestId('duplicate-selection').click();assert.equal((await r).status(),200);await expect(page.getByTestId('duplicate-selection')).toBeEnabled()}
 const undone=response(page,'undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await undone).status(),200)
 await expect(page.getByRole('button',{name:'重做',exact:true})).toBeEnabled()
 const before=await graphBytes(),history=JSON.parse(before);assert(history.undo.length>0&&history.redo.length>0)
 // Hold the real SET transport: no optimistic switch or global toolbar gray.
 let release,seen;const submitted=new Promise(r=>seen=r),hold=new Promise(r=>release=r)
 const delay=async route=>{if(route.request().postDataJSON()?.action==='appearance-set'){seen();await hold}await route.continue()}
 await page.route('**/api/authoring',delay)
 const pending=response(page,'appearance-set');await choose(page,'quality','流畅优先');await submitted
 await shown(page,'quality','full');await expect(control(page,'quality')).toBeDisabled();await expect(control(page,'theme')).toBeDisabled()
 await expect(page.getByTestId('create-canvas-note')).toBeEnabled()
 assert.equal(await page.evaluate(k=>window[k].readState().busy,marker),true)
 release();assert.equal((await pending).status(),200);await page.unroute('**/api/authoring',delay);await shown(page,'quality','minimal')
 await expect(control(page,'theme')).toBeEnabled()
 for(const [themeLabel,theme]of [['黛青 · 扁平','daiqing-dark'],['国风 · 扁平','heritage'],['液态玻璃','liquid-dark']]){
   let r=response(page,'appearance-set');await choose(page,'theme',themeLabel);assert.equal((await r).status(),200);await shown(page,'theme',theme)
   for(const [qLabel,q]of [['完整效果','full'],['流畅优先','minimal']]){r=response(page,'appearance-set');await choose(page,'quality',qLabel);assert.equal((await r).status(),200);await shown(page,'quality',q);assert.equal(await graphBytes(),before)}
 }
 assert(requests.filter(r=>r.action==='appearance-set').every(r=>Object.keys(r).length===3&&!Object.hasOwn(r,'workspace')))
 // Native keyboard selection in narrow layout, including accessible names.
 await page.setViewportSize({width:640,height:820});const bar=await page.locator('.topbar').boundingBox()
 const q=await control(page,'quality').boundingBox();assert(q.x>=bar.x-1&&q.x+q.width<=bar.x+bar.width+1&&q.y+q.height<=bar.y+bar.height+1)
 await control(page,'quality').focus();await page.keyboard.press('Enter');await page.keyboard.press('Home');const keyboardReceipt=response(page,'appearance-set');await page.keyboard.press('Enter');assert.equal((await keyboardReceipt).status(),200);await shown(page,'quality','full')
 // Freeze blocks just like other ordinary writes; no new appearance request.
 await page.evaluate(k=>window[k].freeze(true),marker);await expect(control(page,'theme')).toBeDisabled();await expect(control(page,'quality')).toBeDisabled();const count=requests.length
 await page.keyboard.press('Enter');await wait();assert.equal(requests.length,count);await page.evaluate(k=>window[k].freeze(false),marker)
 await expect(control(page,'theme')).toBeEnabled();const good=response(page,'appearance-set');await choose(page,'theme','国风 · 扁平');assert.equal((await good).status(),200);await shown(page,'theme','heritage')
 assert.equal(await graphBytes(),before)
 // Restart at another port with same draft directory, renderer localStorage
 // intentionally contains conflicting data under the new origin.
 assert.deepEqual(errors,[]);const priorURL=s.url;const next=await start();assert.notEqual(next.url,priorURL,'test requires different origin');await page.close();await s.stop();s=next
 await ctx.addInitScript(()=>localStorage.setItem('studio.preview.appearance.v1',JSON.stringify({api:1,appearance:{theme:'daiqing-dark',quality:'minimal'}})))
 ;({page,requests,errors}=await visit(ctx,s));await shown(page,'theme','heritage');await shown(page,'quality','full');assert.equal(await graphBytes(),before)
 // Reject a lost/malformed ACK without optimistic state or retry; explicit
 // re-read is allowed, but admission uncertainty remains sticky for close.
 let denied=0;const fail=async route=>{if(route.request().postDataJSON()?.action==='appearance-set'){denied++;const actual=await route.fetch();assert.equal(actual.status(),200);return route.fulfill({status:200,json:{api:1,appearance:{theme:'heritage',quality:'full'}}})}await route.continue()}
 const beforeFailureRect=await page.locator('.viewport').boundingBox();await page.route('**/api/authoring',fail);await choose(page,'quality','流畅优先');await expect(page.getByTestId('appearance-status')).toContainText('外观保存未确认');assert.deepEqual(await page.locator('.viewport').boundingBox(),beforeFailureRect,'appearance failure must not move canvas during gestures')
 await shown(page,'quality','full');await expect(control(page,'quality')).toBeDisabled();assert.equal(denied,1);await page.unroute('**/api/authoring',fail)
 await page.getByRole('button',{name:'重新读取外观'}).click();await expect(control(page,'quality')).toBeEnabled();await shown(page,'quality','minimal')
 assert.equal(await page.evaluate(k=>window[k].readState().unknown,marker),true)
 // Corrupt preferences file must survive unchanged; app must not quietly reset.
 await writeFile(prefs,'{broken');await page.reload();await expect(page.getByTestId('appearance-status')).toContainText('外观设置读取失败')
 await shown(page,'quality','full');await expect(control(page,'quality')).toBeDisabled();assert.equal(await readFile(prefs,'utf8'),'{broken');assert.equal(await graphBytes(),before)
 assert.deepEqual(errors,[]);await s.stop();await ctx.close()
 // Offline preview has no authoring requests, persists only its origin's
 // storage, defaults full, preserves corrupt bytes and reports failure.
 const preview=await start('preview'),offline=await browser.newContext();let off=await visit(offline,preview)
 await shown(off.page,'theme','liquid-dark');await shown(off.page,'quality','full');await choose(off.page,'quality','流畅优先');await shown(off.page,'quality','minimal')
 await off.page.reload();await shown(off.page,'quality','minimal');assert.equal(off.requests.length,0)
 await off.page.evaluate(()=>localStorage.setItem('studio.preview.appearance.v1','corrupt'));await off.page.reload()
 await expect(off.page.getByTestId('appearance-status')).toContainText('外观设置读取失败');assert.equal(await off.page.evaluate(()=>localStorage.getItem('studio.preview.appearance.v1')),'corrupt')
 await offline.close();await preview.stop();assert.equal(await graphBytes(),before)
 console.log('appearance six combinations, local sidecar restart, graph bytes, keyboard/freeze/failure and preview persistence passed')
}finally{await browser?.close();for(const {child,ended}of servers)if(child.exitCode===null&&!child.signalCode){child.kill();await ended.catch(()=>{})}await rm(temp,{recursive:true,force:true})}
