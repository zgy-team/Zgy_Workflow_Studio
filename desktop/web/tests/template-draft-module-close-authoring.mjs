// Actual App native close classifier via test-only Vite transform; no hook in
// official dist. Writes are real, freezes and delivery faults are isolated.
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
const tmp=await mkdtemp(join(tmpdir(),'studio-promotion-close-')),drafts=join(tmp,'drafts'),meta=join(tmp,'meta.json'),dist=join(tmp,'test-dist'),modules=join(tmp,'modules')
const marker='__STUDIO_TEST_ONLY_PROMOTION_CLOSE_CONTEXT__',requests=[],errors=[]
const plugin={name:'promotion-close-test-only',enforce:'pre',transform(code,id){if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){const needle='function warnClose(e){';assert(code.includes(needle));return code.replace(needle,'window.'+marker+'=Object.freeze(trustedCloseContext)\n'+needle)}}}
let browser,server,page,url,actor
const LOAD='template-draft-work-load',EDIT='template-draft-work-edit',SAVE='template-draft-work-save-module',PROOF='template-draft-work-module-proof'
const tid=id=>page.getByTestId(id),row=(id,field)=>page.locator('[data-testid=template-work-row][data-step-id="'+id+'"][data-field="'+field+'"]')
const input=(id,field)=>row(id,field).getByTestId('template-work-input'),revision=()=>tid('template-work-revision'),save=()=>tid('template-promotion-save'),proof=()=>tid('template-promotion-proof')
const read=()=>page.evaluate(k=>window[k].readState(),marker),freeze=value=>page.evaluate(({key,value})=>window[key].freeze(value),{key:marker,value})
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
const wait=async fn=>{const deadline=Date.now()+22000;while(Date.now()<deadline){if(await fn())return;await new Promise(r=>setTimeout(r,25))}throw Error('promotion close wait timeout')}
const rows=v=>JSON.parse(Buffer.from(v.working_base64,'base64')).overrides
async function edit(f,prior,fps){const pending=response(EDIT),i=input(f.camera,'fps');await i.fill(String(fps));await i.press('Enter');const r=await pending;assert.equal(r.status(),200);const v=await r.json();await expect(revision()).toHaveText(v.revision);assert.equal(r.request().postDataJSON().revision,prior.revision);return v}
async function held(entry,work,corrupt=false){
 let release,arrive,fail,actual
 const gate=new Promise(r=>release=r),got=new Promise((yes,no)=>{arrive=yes;fail=no})
 actor=async route=>{
  if(route.request().postDataJSON()?.action!==SAVE)return route.continue()
  try{assert.deepEqual(route.request().postDataJSON(),{api:1,action:SAVE,id:entry.id,snapshotSha256:entry.snapshot_sha256,revision:work.revision});const r=await route.fetch();assert.equal(r.status(),200);actual=await r.json();assert.equal(actual.status,'saved');arrive();await gate;return route.fulfill(corrupt?{response:r,json:{...actual,indexRevision:'stored:'+'0'.repeat(64)}}:{response:r})}
  catch(e){fail(e);await route.abort().catch(()=>{})}
 }
 let timer
 try{
  const pending=response(SAVE);await save().click()
  await Promise.race([got,new Promise((_,no)=>timer=setTimeout(()=>no(Error('actual promotion commit did not arrive')),20000))])
  assert((await read()).busy);assert(!(await read()).unknown)
  const count=requests.length;await freeze(true);await settle()
  await expect(save()).toBeDisabled();await expect(tid('template-work-refresh')).toBeDisabled()
  release();assert.equal((await pending).status(),200);await wait(async()=>!(await read()).busy)
  assert.equal(requests.length,count);assert.equal((await read()).unknown,corrupt)
  return actual
 }finally{clearTimeout(timer);release();actor=null}
}
try{
 assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker))
 await build({...config,configFile:false,root:web,plugins:[plugin,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
 const assets=await readdir(join(dist,'assets'));assert((await Promise.all(assets.filter(x=>x.endsWith('.js')).map(x=>readFile(join(dist,'assets',x),'utf8')))).some(x=>x.includes(marker)))
 const fixture=spawnSync(process.env.STUDIO_PYTHON||'python',['-B','tests/template_draft_work_fixture.py',drafts,meta],{cwd:root,encoding:'utf8'});assert.equal(fixture.status,0,fixture.stderr)
 const all=JSON.parse(await readFile(meta)),f=all.maya,entry=f.entry,base=join(drafts,'module_drafts'),workPath=join(base,'workspaces',entry.id,'state.json'),lib=join(modules,'module_library')
 const files=[join(base,'index.json'),...Object.values(all).flatMap(s=>[join(drafts,s.workspace,'workspace.json'),join(base,'snapshots',s.entry.id,'draft.json'),join(base,'snapshots',s.peer.id,'draft.json')])]
 const original=await Promise.all(files.map(p=>readFile(p)))
 const serverCode=`import sys
from launch_web_studio import server_for
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3]);print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',serverCode,dist,drafts,modules],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',x=>{const m=String(x).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080}});page.setDefaultTimeout(22000)
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())});page.on('pageerror',e=>errors.push(String(e)))
 await page.route('**/api/authoring',r=>actor?actor(r):r.continue())
 await page.goto(url);await wait(async()=>{try{return !(await read()).busy}catch{return false}})
 assert.equal(requests.filter(r=>[SAVE,PROOF,LOAD,EDIT].includes(r.action)).length,0)
 let pending=response('template-draft-list');await tid('template-draft-list').click();assert.equal((await pending).status(),200)
 const rowButton=page.locator('[data-testid=template-draft-entry][data-draft-id="'+entry.id+'"]').getByTestId('template-draft-load')
 pending=response('template-draft-load');await rowButton.click();assert.equal((await pending).status(),200)
 pending=response(LOAD);await tid('template-work-open').click();const start=await pending;assert.equal(start.status(),200);let work=await start.json();await expect(revision()).toHaveText('new');await expect(save()).toBeDisabled()
 const initial=await read();work=await edit(f,work,24);await expect(save()).toBeEnabled();const before=await readFile(workPath)
 // Frozen admission must reject even trusted physical click on enabled
 // prior control position. No library should be created by freezing alone.
 const count=requests.length;await freeze(true);await settle();await expect(save()).toBeDisabled();const r=await save().boundingBox();await page.mouse.click(r.x+r.width/2,r.y+r.height/2);await settle();assert.equal(requests.length,count);await assert.rejects(access(join(lib,'index.json')),{code:'ENOENT'});assert.deepEqual(await readFile(workPath),before)
 await freeze(false);await expect(save()).toBeEnabled()
 const saved=await held(entry,work);assert.deepEqual(await readFile(join(lib,'index.json')),Buffer.from(saved.index_base64,'base64'));assert.deepEqual(await readFile(workPath),before);assert.equal((await read()).revision,initial.revision)
 await freeze(false);await settle();await expect(save()).toBeDisabled();assert(!(await read()).unknown)
 work=await edit(f,work,30);const beforeLost=await readFile(workPath);const lost=await held(entry,work,true);assert.deepEqual(await readFile(join(lib,'index.json')),Buffer.from(lost.index_base64,'base64'));assert.deepEqual(await readFile(workPath),beforeLost);assert.notEqual(saved.ref,lost.ref)
 await expect(tid('template-promotion-unknown')).toBeVisible();await expect(proof()).toBeDisabled();const frozenCount=requests.length;await proof().dispatchEvent('click');await settle();assert.equal(requests.length,frozenCount)
 await freeze(false);await expect(proof()).toBeEnabled();pending=response(PROOF);await proof().click();const rProof=await pending;assert.equal(rProof.status(),200);assert.deepEqual(rProof.request().postDataJSON(),{api:1,action:PROOF,id:entry.id,snapshotSha256:entry.snapshot_sha256,overrides:rows(work)});assert.equal((await rProof.json()).ref,lost.ref)
 await wait(async()=>!(await read()).unknown&&!(await read()).busy);await expect(save()).toBeDisabled();assert.equal((await read()).revision,initial.revision)
 assert.equal(requests.filter(r=>r.action===SAVE).length,2);assert.equal(requests.filter(r=>r.action===PROOF).length,1);assert.deepEqual(await readFile(workPath),beforeLost)
 for(let i=0;i<files.length;i++)assert.deepEqual(await readFile(files[i]),original[i]);assert.deepEqual(errors,[])
 console.log('PASS actual .120 close classifier: freeze blocks trusted save/proof; held exact commit settles safe; real malformed receipt remains unknown; explicit proof clears; no replays or source/working-copy mutation.')
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
