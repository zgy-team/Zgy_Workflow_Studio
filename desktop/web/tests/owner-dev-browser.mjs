// Actual normal editor UI + real P4 Python developer entry, not native events.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {randomBytes} from 'node:crypto'
import {cp,mkdir,mkdtemp,readFile,rm,writeFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {createInterface} from 'node:readline'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-developer-owner-')),fixture=join(tmp,'project')
const python=process.env.STUDIO_PYTHON||'python'
const wait=async(promise,ms)=>{let timer;try{return await Promise.race([promise,new Promise((_,no)=>timer=setTimeout(()=>no(Error('fixture timeout')),ms))])}finally{clearTimeout(timer)}}
let browser,proc,ended
try{
 for(const item of ['tools/studio_native_authoring.py','workflow_studio','launch_web_studio.py','desktop/web/src/snapshot.json','desktop/web/kit-lock.json','desktop/native/protocol/src/lib.rs','registry']){
  await mkdir(join(fixture,item,'..'),{recursive:true});await cp(join(root,item),join(fixture,item),{recursive:true})
 }
 await cp(join(root,'desktop/web/owner-dev-dist'),join(fixture,'desktop/web/owner-dev-dist'),{recursive:true})
 await writeFile(join(fixture,'.p4-owner-dev'),'developer-safe-close')
 proc=spawn(python,['-I','-S','-B',join(fixture,'tools/studio_native_authoring.py'),'--developer-owner'],{cwd:tmp,stdio:['pipe','pipe','inherit']})
 ended=once(proc,'exit')
 const lines=createInterface({input:proc.stdout})[Symbol.asyncIterator]()
 const send=async(frame)=>{proc.stdin.write(JSON.stringify(frame)+'\n');const {value,done}=await wait(lines.next(),20000);assert(!done);return JSON.parse(value)}
 const nonce=randomBytes(16).toString('hex')
 const ready=await send({kind:'native-hello',protocol:4,nonce,publisherKey:null,closeControl:1})
 assert.equal(ready.protocol,4);assert.equal(ready.kind,'native-ready');assert.equal(ready.closeControl,1)
 const origin='http://127.0.0.1:'+ready.port+'/'
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const page=await browser.newPage();assert.equal((await page.goto(origin)).status(),200)
 await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelector('.workspace .zgy-gnode'))
 const messages=[]
 await page.route('**/__studio_dev_*',async route=>{messages.push(new URL(route.request().url()));await route.fulfill({status:204})})
 const next=async(count)=>{for(let i=0;messages.length<count&&i<200;i++)await new Promise(r=>setTimeout(r,30));assert.equal(messages.length,count);return messages[count-1]}
 // Real UI edit, first close blocked by an actual draft (no owner arm).
 await page.getByTestId('create-canvas-note').click()
 const input=page.getByTestId('annotation-input');await input.fill('Developer safe close note')
 const first=randomBytes(16).toString('hex')
 await page.evaluate(id=>{void window.__STUDIO_DEV_OWNER_CLOSE__.begin(id)},first)
 const blocked=await next(1)
 assert.equal(blocked.pathname,'/__studio_dev_blocked_'+first);assert.equal(blocked.searchParams.get('reason'),'drafts')
 assert.equal(await input.inputValue(),'Developer safe close note')
 await page.getByTestId('annotation-save').click()
 await input.waitFor({state:'detached'})
 const id=randomBytes(16).toString('hex')
 await page.evaluate(id=>{void window.__STUDIO_DEV_OWNER_CLOSE__.begin(id)},id)
 const checkpoint=await next(2)
 assert.equal(checkpoint.pathname,'/__studio_dev_checkpoint_'+id)
 const {workspace,revision}=Object.fromEntries(checkpoint.searchParams)
 assert.equal(workspace,'maya-fbx');assert.match(revision,/^stored:[a-f0-9]{64}$/)
 const call=async(action,status)=>{const frame={kind:'native-close-control',protocol:1,nonce,action,closeId:id,...(action==='arm'?{}:{workspace,revision})};assert.deepEqual(await send(frame),{...frame,kind:'native-close-result',status})}
 await call('arm','armed');await call('prepare','sealed');await call('status','sealed')
 const confirm=randomBytes(16).toString('hex')
 await page.evaluate(({id,confirm})=>window.__STUDIO_DEV_OWNER_CLOSE__.confirm(id,confirm),{id,confirm})
 const confirmation=await next(3)
 assert.equal(confirmation.pathname,'/__studio_dev_confirmed_'+id+'_'+confirm)
 assert.deepEqual(Object.fromEntries(confirmation.searchParams),{workspace,revision})
 await call('status','sealed')
 assert(await page.getByTestId('create-canvas-note').isDisabled())
 await page.close();proc.stdin.end();assert.deepEqual(await wait(ended,9000),[0,null]);proc=null
 const workspaceDoc=JSON.parse(await readFile(join(fixture,'config/workflow_studio/web_graph/maya-fbx/workspace.json'),'utf8'))
 assert.equal(workspaceDoc.layout.notes.length,1);assert.equal(workspaceDoc.layout.notes[0].text,'Developer safe close note');assert.equal(workspaceDoc.undo.length,1);assert.deepEqual(workspaceDoc.undo[0].layout.notes,[])
 console.log('PASS: real editor draft blocked, retained text saved once, actual developer P4 exact seal/confirmation, browser page closed; not native window')
}finally{
 if(proc&&proc.exitCode===null){proc.kill();await ended}
 if(browser)await browser.close()
 await rm(tmp,{recursive:true,force:true})
}
