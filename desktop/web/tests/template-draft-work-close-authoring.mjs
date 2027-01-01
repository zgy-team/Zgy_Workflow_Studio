// Actual App native-close classifier via the same existing test-only context
// transform as close-admission-authoring.mjs; never expose this hook in dist.
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,rm,readdir,access} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {build} from 'vite'
import {chromium,expect} from '@playwright/test'
import config from '../vite.config.js'
const root=fileURLToPath(new URL('../../../',import.meta.url)),web=fileURLToPath(new URL('../',import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'studio-work-close-')),drafts=join(tmp,'drafts'),meta=join(tmp,'meta.json'),dist=join(tmp,'test-dist')
const marker='__STUDIO_TEST_ONLY_WORK_CLOSE_CONTEXT__',requests=[],errors=[]
const plugin={name:'work-close-test-only',enforce:'pre',transform(code,id){
 if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){
   const needle='function warnClose(e){';assert(code.includes(needle))
   return code.replace(needle,'window.'+marker+'=Object.freeze(trustedCloseContext)\n'+needle)
 }
}}
let browser,server,page,url,actor
const LOAD='template-draft-work-load',EDIT='template-draft-work-edit'
const tid=id=>page.getByTestId(id),row=(id,field)=>page.locator('[data-testid=template-work-row][data-step-id="'+id+'"][data-field="'+field+'"]')
const input=(id,field)=>row(id,field).getByTestId('template-work-input'),revision=()=>tid('template-work-revision')
const read=()=>page.evaluate(k=>window[k].readState(),marker),freeze=value=>page.evaluate(({key,value})=>window[key].freeze(value),{key:marker,value})
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const wait=async fn=>{const deadline=Date.now()+22000;while(Date.now()<deadline){if(await fn())return;await new Promise(r=>setTimeout(r,25))}throw Error('work close wait timeout')}
async function held(trigger,corrupt=false){
 let release,arrive,fail,actual
 const gate=new Promise(r=>release=r),got=new Promise((yes,no)=>{arrive=yes;fail=no})
 actor=async route=>{
   if(route.request().postDataJSON()?.action!==EDIT)return route.continue()
   try{const r=await route.fetch();assert.equal(r.status(),200);actual=await r.json();arrive();await gate;return route.fulfill(corrupt?{response:r,json:{...actual,working_base64:'AA=='}}:{response:r})}
   catch(e){fail(e);await route.abort().catch(()=>{})}
 }
 let timer
 try{
   const waiting=response(EDIT);await trigger()
   await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('actual work commit did not arrive')),15000))])
   assert((await read()).busy);assert(!(await read()).unknown)
   const count=requests.length;await freeze(true);await settle();release();assert.equal((await waiting).status(),200)
   await wait(async()=>!(await read()).busy)
   assert.equal(requests.length,count);assert.equal((await read()).unknown,corrupt);assert.equal((await read()).drafts,corrupt)
   return actual
 }finally{clearTimeout(timer);release();actor=null}
}
try{
 assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker),'marker must not exist in production')
 await build({...config,configFile:false,root:web,plugins:[plugin,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
 const assets=await readdir(join(dist,'assets'));assert((await Promise.all(assets.filter(x=>x.endsWith('.js')).map(x=>readFile(join(dist,'assets',x),'utf8')))).some(x=>x.includes(marker)))
 const fixture=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/template_draft_work_fixture.py',drafts,meta],{cwd:root,encoding:'utf8'});assert.equal(fixture.status,0,fixture.stderr)
 const all=JSON.parse(await readFile(meta)),f=all.maya,entry=f.entry,z=f.expected.find(r=>r.field==='zip'&&r.baseValue===false).stepId
 const base=join(drafts,'module_drafts'),work=join(base,'workspaces',entry.id,'state.json')
 const files=[join(base,'index.json'),...Object.values(all).flatMap(s=>[join(drafts,s.workspace,'workspace.json'),join(base,'snapshots',s.entry.id,'draft.json'),join(base,'snapshots',s.peer.id,'draft.json')])]
 const original=await Promise.all(files.map(p=>readFile(p)))
 const serverCode=`import sys
from launch_web_studio import server_for
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])
print("http://127.0.0.1:%d/"%s.server_port,flush=True);s.serve_forever()`
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',serverCode,dist,drafts,join(tmp,'modules')],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',x=>{const m=String(x).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080}});page.setDefaultTimeout(22000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(String(e)))
 await page.route('**/api/authoring',r=>actor?actor(r):r.continue())
 await page.goto(url);await wait(async()=>{try{return !(await read()).busy}catch{return false}})
 assert.equal(requests.filter(r=>[LOAD,EDIT].includes(r.action)).length,0)
 let pending=response('template-draft-list');await tid('template-draft-list').click();assert.equal((await pending).status(),200)
 const rowButton=page.locator('[data-testid=template-draft-entry][data-draft-id="'+entry.id+'"]').getByTestId('template-draft-load')
 pending=response('template-draft-load');await rowButton.click();assert.equal((await pending).status(),200)
 await expect(tid('template-work-open')).toBeVisible();assert.equal(requests.filter(r=>[LOAD,EDIT].includes(r.action)).length,0)
 pending=response(LOAD);await tid('template-work-open').click();assert.equal((await pending).status(),200);await expect(revision()).toHaveText('new')
 const initial=await read(),width=input(f.camera,'width'),toggle=input(z,'zip')
 await width.fill('65');await width.press('Enter');await expect(tid('template-work-error')).toBeVisible()
 const count=requests.length;assert((await read()).drafts)
 await freeze(true);await settle();await expect(width).toBeDisabled();await expect(toggle).toBeDisabled();await expect(tid('template-work-refresh')).toBeDisabled()
 const r=await toggle.boundingBox();await page.mouse.click(r.x+r.width/2,r.y+r.height/2);await settle()
 assert.equal(requests.length,count);assert((await read()).drafts);await assert.rejects(access(work),{code:'ENOENT'})
 await freeze(false);await expect(width).toBeEnabled();await expect(width).toHaveValue('65')
 await row(f.camera,'width').getByTestId('template-work-discard').click();await wait(async()=>!(await read()).drafts)
 // Exact admitted work result may settle while close is frozen; no mutated
 // original graph revision, no native unknown and no retained proposal.
 const saved=await held(()=>toggle.check())
 assert.equal((await read()).revision,initial.revision);assert.deepEqual(await readFile(work),Buffer.from(saved.working_base64,'base64'))
 await freeze(false);await settle();pending=response(LOAD);await tid('template-work-refresh').click();assert.equal((await pending).status(),200)
 await expect(revision()).toHaveText(saved.revision);await expect(toggle).toBeChecked()
 // Real second work replace, but malformed ACK under freeze keeps native
 // close unsafe until explicit complete verification of changed revision.
 const lost=await held(()=>toggle.uncheck(),true)
 assert.deepEqual(await readFile(work),Buffer.from(lost.working_base64,'base64'));assert.notEqual(lost.revision,saved.revision)
 await freeze(false);await settle();pending=response(LOAD);await tid('template-work-refresh').click();assert.equal((await pending).status(),200)
 await expect(revision()).toHaveText(lost.revision);await wait(async()=>!(await read()).unknown&&!(await read()).drafts)
 await expect(toggle).not.toBeChecked();assert.equal((await read()).revision,initial.revision)
 assert.equal(requests.filter(r=>r.action===EDIT).length,2)
 for(let i=0;i<files.length;i++)assert.deepEqual(await readFile(files[i]),original[i]);assert.deepEqual(errors,[])
 console.log('PASS actual .119 private native close work: disabled frozen controls, buffered proposal, exact held ACK, malformed receipt unknown, explicit changed readback, no source writes.')
}finally{
 await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(tmp,{recursive:true,force:true})
}
