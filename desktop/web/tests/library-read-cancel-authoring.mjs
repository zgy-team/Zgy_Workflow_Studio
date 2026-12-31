// Real Chromium/Edge physical library drag with delayed actual Python HTTP
// handlers. No page.route or fake backend. Builds an isolated test-only App
// bundle exposing private counters/freeze (never production IPC).
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {randomUUID} from 'node:crypto'
import {build} from 'vite'
import {chromium,expect} from '@playwright/test'
import config from '../vite.config.js'

const root=fileURLToPath(new URL('../../../',import.meta.url)),web=fileURLToPath(new URL('../',import.meta.url))
const temp=await mkdtemp(join(tmpdir(),'studio-library-cancel-browser-')),dist=join(temp,'isolated-dist'),drafts=join(temp,'drafts')
const marker='__STUDIO_LIBRARY_READ_CANCEL_TEST_ONLY__'
const plugin={name:'library-read-cancel-test-only',enforce:'pre',transform(code,id){
 if(!id.endsWith('/src/App.vue')&&!id.endsWith('\\src\\App.vue'))return
 const needle='function warnClose(e){';assert.ok(code.includes(needle)&&!code.includes(marker))
 return code.replace(needle,`window.${marker}=Object.freeze({snapshot:()=>authoringAdmission.snapshot(),read:()=>trustedCloseContext.readState(),freeze:trustedCloseContext.freeze})
`+needle)
}}
let browser,page,server,stderr='',events=[],requests=[],failed=[],pageErrors=[]
const wireA={source:'src',output:'scene',target:'dst',input:'scene'},wireB={source:'src',output:'scene',target:'sibling',input:'scene'}
const edgeKeys=['source','output','target','input'],sel=e=>edgeKeys.map(k=>'[data-edge-'+k+'="'+e[k]+'"]').join('')
const ref='builtin.maya.scene.reference-swap@1.1.0'
const raw=()=>readFile(join(drafts,'maya-blank','workspace.json'),'utf8')
const graph=async()=>JSON.parse(await raw())
const preview=()=>page.getByTestId('library-drag-preview'),highlight=()=>page.locator('.zgy-gedge--highlighted')
const wait=async(fn,name,timeout=20000)=>{const start=Date.now();while(Date.now()-start<timeout){const found=await fn();if(found)return found;await new Promise(r=>setTimeout(r,20))}throw Error('timeout '+name+' '+stderr)}
const snapshot=()=>page.evaluate(k=>window[k].snapshot(),marker)
const context=()=>page.evaluate(k=>window[k].read(),marker)
const freeze=value=>page.evaluate(({k,value})=>window[k].freeze(value),{k:marker,value})
const mutationActions=new Set(['edit','layout','undo','redo','gesture-commit'])
const count=action=>requests.filter(r=>r.action===action).length
const mutateCount=()=>requests.filter(r=>mutationActions.has(r.action)).length
const waitClosed=()=>expect(preview()).toHaveCount(0)
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
let serial=0
async function cmd(cmd,extra={}){
 const id=++serial;server.stdin.write(JSON.stringify({id,cmd,...extra})+'\n')
 const row=await wait(()=>events.find(e=>e.event==='reply'&&e.id===id),cmd)
 assert.equal(row.error,undefined,row.error);return row.result
}
const backend=()=>cmd('snapshot')
const hold=async(action,after=0)=>wait(()=>events.find(e=>e.event==='entered'&&e.action===action&&e.serial>after),action+' service entry')
const release=async row=>{await cmd('release',{serial:row.serial});await wait(()=>events.find(e=>e.event==='handler-exited'&&e.serial===row.serial),'real handler exit')}
async function point(edge){
 return await (await page.waitForFunction(selector=>{
   const el=document.querySelector(selector+' .zgy-gedge__hit'),vp=document.querySelector('.viewport'),m=el?.getScreenCTM(),len=el?.getTotalLength()
   if(!m||!len||!vp)return false
   const zoom=new DOMMatrix(getComputedStyle(vp.querySelector('.workspace')).transform).a
   const occupied=[...vp.querySelectorAll('article[data-node-id],.canvas-note,[data-testid="group-label"]')].map(n=>n.getBoundingClientRect())
   for(let i=15;i<90;i+=2){const p=el.getPointAtLength(len*i/100).matrixTransform(m),x=Math.round(p.x),y=Math.round(p.y),stack=document.elementsFromPoint(x,y)
     if(stack[0]!==el||stack.filter(e=>e.matches('.zgy-gedge__hit')).length!==1)continue
     if(![[-1,0],[1,0],[0,-1],[0,1]].every(([a,b])=>document.elementFromPoint(x+a,y+b)===el))continue
     if(!occupied.some(n=>x<n.right&&x+248*zoom>n.left&&y<n.bottom&&y+210*zoom>n.top))return {x,y}
   }
   return false
 },sel(edge))).jsonValue()
}
async function blank(){
 return await page.locator('.viewport').evaluate(v=>{const r=v.getBoundingClientRect()
   for(let y=r.top+30;y<r.bottom-30;y+=30)for(let x=r.left+30;x<r.right-30;x+=30){
     if(document.elementFromPoint(x,y)===v)return {x:Math.round(x),y:Math.round(y)}
   }
   throw Error('no real blank target')
 })
}
async function start(p){
 const label=page.locator('.module-row[data-library-source="builtin"][data-library-ref="'+ref+'"] strong')
 await label.scrollIntoViewIfNeeded();const r=await label.boundingBox();assert.ok(r)
 await page.mouse.move(r.x+r.width/2,r.y+r.height/2);await page.mouse.down();await page.mouse.move(p.x,p.y)
 await expect(preview()).toBeVisible()
}
async function ready(edge){
 await expect(preview()).toHaveAttribute('data-wire-phase','ready')
 await expect(highlight()).toHaveCount(1);await expect(page.locator(sel(edge))).toHaveClass(/zgy-gedge--highlighted/)
}
async function clientReadIdle(){
 await wait(async()=>(await snapshot()).ordinaryInFlight===0,'client ordinary read settled')
 const s=await snapshot();assert.equal(s.ordinaryWrites,0);assert.equal(s.ordinaryUnknown,false)
}
async function wasAborted(row,base){
 await wait(()=>failed.slice(base).some(x=>x.action==='insert-choices'&&x.edge?.target===row.edge.target&&/ABORT|CANCEL/i.test(x.error)),'real browser requestfailed abort')
}
async function noWrite(prior,mutations){await waitClosed();await settle();assert.equal(await raw(),prior);assert.equal(mutateCount(),mutations);assert.equal((await backend()).writes,0)}
try{
 await build({...config,configFile:false,root:web,plugins:[plugin,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','tests/web_library_abort_fixture.py',dist,drafts,join(temp,'modules')],{cwd:root,stdio:['pipe','pipe','pipe']})
 let buffer=''
 server.stdout.on('data',b=>{buffer+=String(b);let i;while((i=buffer.indexOf('\n'))>=0){const line=buffer.slice(0,i);buffer=buffer.slice(i+1);events.push(JSON.parse(line))}})
 server.stderr.on('data',b=>stderr+=String(b))
 const {url}=await wait(()=>events.find(e=>e.event==='ready'),'local Python fixture')
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const dpr=Number(process.env.STUDIO_WIRE_DPR||1),theme=process.env.STUDIO_WIRE_THEME||'液态玻璃'
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 page.on('requestfailed',r=>{if(r.url().endsWith('/api/authoring'))failed.push({...r.postDataJSON(),error:r.failure()?.errorText})})
 page.on('pageerror',e=>pageErrors.push(String(e)))
 await page.goto(url);await page.getByRole('button',{name:/空白工作流/}).click()
 await expect(page.locator('.templates button.active')).toContainText(/空白工作流/)
 await expect(page.locator('article[data-node-id="dst"]')).toBeVisible()
 const themeSelect=page.getByRole('combobox',{name:'界面主题'})
 await themeSelect.click();const option=page.getByRole('option',{name:theme,exact:true})
 const selected=await option.getAttribute('aria-selected')==='true'
 if(selected)await page.keyboard.press('Escape')
 else {const appearance=response('appearance-set');await option.click();assert.equal((await appearance).status(),200)}
 await clientReadIdle()
 const a=await point(wireA),b=await point(wireB),empty=await blank()
 const before=await raw(),mutations=mutateCount()
 // Genuine delayed A, then leave to physically blank. The canceled browser
 // request settles but native gate must still reject while A handler held.
 let base=failed.length
 await start(a);let old=await hold('insert-choices');assert.deepEqual(old.edge,wireA)
 assert.equal((await snapshot()).ordinaryInFlight,1)
 await page.mouse.move(empty.x,empty.y);await wasAborted(old,base);await clientReadIdle()
 assert.equal((await backend()).active.includes(old.serial),true)
 const identity={closeId:randomUUID().replaceAll('-',''),workspace:'maya-blank',revision:(await context()).revision}
 assert.deepEqual(await cmd('prepare',identity),{status:'busy'})
 // Different B starts while old A still actually blocked on Python server.
 await page.mouse.move(b.x,b.y);let newer=await hold('insert-choices',old.serial);assert.deepEqual(newer.edge,wireB)
 assert.equal((await snapshot()).ordinaryInFlight,1)
 await release(newer);await ready(wireB);await clientReadIdle()
 assert.equal((await backend()).active.includes(old.serial),true)
 // Old response cannot replace the new ready highlight or add/write.
 await release(old);await ready(wireB);assert.equal((await backend()).replies[String(old.serial)]?.length,1,'aborted read must not attempt a second HTTP reply')
 await wait(async()=>{const r=await cmd('prepare',identity);return r.status==='sealed'},'native gate released after handler actually exited')
 assert.equal((await cmd('cancel',identity)).status,'released')
 await page.keyboard.press('Escape');await page.mouse.up();await noWrite(before,mutations)
 // While newer B is itself held, release older A: no clear or stale publish.
 base=failed.length;await start(a);old=await hold('insert-choices',newer.serial);await page.mouse.move(b.x,b.y);await wasAborted(old,base)
 newer=await hold('insert-choices',old.serial);await release(old)
 assert.equal((await snapshot()).ordinaryInFlight,1)
 await expect(preview()).toHaveAttribute('data-wire-phase','checking');assert.equal(await highlight().count(),0)
 await release(newer);await ready(wireB)
 await page.keyboard.press('Escape');await page.mouse.up();await noWrite(before,mutations)
 // Checking release, Escape/new gesture and freeze: no preview or CAS.
 let cursor=newer.serial
 for(const action of ['release-checking','escape','freeze']){
   base=failed.length;await start(a);const row=await hold('insert-choices',cursor);cursor=row.serial
   if(action==='release-checking')await page.mouse.up()
   if(action==='escape'){await page.keyboard.press('Escape');await page.mouse.up()}
   if(action==='freeze'){await freeze(true);await page.mouse.up()}
   await wasAborted(row,base);await clientReadIdle();await noWrite(before,mutations)
   await release(row);if(action==='freeze')await freeze(false)
 }
 // Revisiting canceled same edge really reissues after dwell, max eight
 // physical attempts per gesture even though canceled cache rows are removed.
 // Previous independent scenarios intentionally spend the same actual
 // rolling window. Let that production window expire rather than relaxing it.
 await page.waitForTimeout(12050)
 const initialChoices=count('insert-choices'),budgetStart=Date.now()
 for(let gesture=0;gesture<2;gesture++){
   await start(a)
   for(let i=0;i<8;i++){
     const row=await hold('insert-choices',cursor);cursor=row.serial;base=failed.length
     await page.mouse.move(empty.x,empty.y);await wasAborted(row,base);await clientReadIdle();await release(row)
     if(i<7)await page.mouse.move(a.x,a.y)
   }
   // The ninth within this specific physical drag cannot be interpreted as
   // blank add merely because its previously canceled cache entries vanished.
   await page.mouse.move(a.x,a.y);await page.waitForTimeout(350)
   await expect(preview()).toHaveAttribute('data-wire-phase','invalid')
   assert.equal(count('insert-choices'),initialChoices+8*(gesture+1))
   await page.mouse.up();await noWrite(before,mutations)
 }
 // Third gesture should still be refused while all 16 genuine starts remain
 // inside the 12-second global read-attempt window.
 assert.ok(Date.now()-budgetStart<11300,'fixture exceeded budget window before seventeenth request')
 await start(a);await page.waitForTimeout(350)
 await expect(preview()).toHaveAttribute('data-wire-phase','invalid')
 assert.equal(count('insert-choices'),initialChoices+16)
 assert.equal(await highlight().count(),0)
 await page.mouse.up();await noWrite(before,mutations)
 // Fresh admission after the actual global time window, not a reset hook.
 await page.waitForTimeout(12050)
 // Ready release runs one real preview+CAS. Escape after each dispatch
 // cannot cancel a committed write (no cancellation beyond choices).
 await start(b);const choice=await hold('insert-choices',cursor);await release(choice);await ready(wireB)
 const previewCount=count('insert-preview'),editCount=count('edit'),prior=await graph()
 await page.mouse.up();const check=await hold('insert-preview',choice.serial)
 await page.keyboard.press('Escape');assert.equal((await snapshot()).ordinaryInFlight,1)
 await release(check);const edit=await hold('edit',check.serial)
 await page.keyboard.press('Escape');assert.equal((await snapshot()).ordinaryWrites,1)
 const saved=response('edit');await release(edit);assert.equal((await saved).status(),200)
 await clientReadIdle();await waitClosed();assert.equal(count('insert-preview'),previewCount+1);assert.equal(count('edit'),editCount+1)
 assert.equal((await backend()).writes,1)
 assert.equal(failed.filter(r=>r.action==='edit'||r.action==='insert-preview').length,0)
 const after=await graph();assert.equal(after.graph.nodes.length,prior.graph.nodes.length+1);assert.equal(after.graph.edges.length,prior.graph.edges.length+1)
 const undo=response('undo');await page.getByRole('button',{name:'撤销',exact:true}).click();assert.equal((await undo).status(),200)
 assert.deepEqual((await graph()).graph,prior.graph);assert.deepEqual((await graph()).layout,prior.layout)
 assert.equal((await backend()).writes,2)
 assert.deepEqual(pageErrors,[])
 assert.ok(!/Traceback|BrokenPipeError|ConnectionResetError/.test(stderr),stderr)
 const backendFinal=await backend()
 assert.ok(Object.values(backendFinal.replies).every(statuses=>statuses.length===1),JSON.stringify(backendFinal.replies))
 assert.ok(!events.some(e=>e.event==='fixture-timeout'))
 console.log(JSON.stringify({result:'real cancellation passed',dpr,theme,failed,backend:backendFinal},null,2))
}finally{
 await browser?.close()
 if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(temp,{recursive:true,force:true})
}
