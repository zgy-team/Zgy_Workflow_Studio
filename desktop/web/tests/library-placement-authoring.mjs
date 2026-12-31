import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp, rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-library-camera-'))
let server,browser
try{
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',join(tmp,'drafts'),'--module-directory',join(tmp,'modules')],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('server startup')),20000);server.stdout.on('data',buf=>{const m=String(buf).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('exit',c=>no(Error('server exit '+c)))})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const page=await browser.newPage({viewport:{width:1680,height:980}}),errors=[],edits=[]
 page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().endsWith('/api/authoring')){const data=r.postDataJSON();if(data?.action==='edit')edits.push(data.operations)}})
 await page.goto(url);await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelector('.workspace .zgy-gnode'))
 const canvas=page.locator('.viewport'),ws=page.locator('.workspace'),frames=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
 const camera=()=>ws.evaluate(e=>{const m=new DOMMatrix(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
 const vp=await canvas.boundingBox(),origin={x:vp.x+12,y:vp.y+12}
 await frames();const initial=await camera()
 await page.mouse.move(origin.x,origin.y);await page.mouse.down({button:'middle'})
 await page.mouse.move(origin.x+100,origin.y+70,{steps:10});await page.mouse.up({button:'middle'});await page.mouse.wheel(0,-170);await frames()
 const prior=await camera();assert.notDeepEqual(prior,initial)
 const n=await page.locator('.workspace .zgy-gnode').count()
 await page.getByRole('button',{name:'添加 输出位置',exact:true}).click()
 await page.waitForFunction(n=>document.querySelectorAll('.workspace .zgy-gnode').length===n+1,n);await frames()
 const after=await camera()
 assert.equal(edits.filter(ops=>ops.some(op=>op.kind==='add')).length,1);assert.deepEqual(errors,[])
 assert.equal(after.z,prior.z,'adding from the shelf must never reset zoom');assert.ok(Math.hypot(after.x-prior.x,after.y-prior.y)<100,'this fixture should need only a small reveal');console.log(JSON.stringify({initial,prior,after,cameraChanged:JSON.stringify(prior)!==JSON.stringify(after),addedExactlyOne:true}))
 await page.screenshot({path:join(tmp,'library-camera.png')})
}finally{if(browser)await browser.close();if(server&&server.exitCode===null){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
