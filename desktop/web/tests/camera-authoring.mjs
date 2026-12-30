// Real camera transforms through the local authoring entry. No graph writes.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp, rm, stat} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-camera-'))
let server,browser
const near=(a,b,t=1.1)=>assert.ok(Math.abs(a-b)<t,`${a} != ${b}`)
try{
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',join(tmp,'drafts'),'--module-directory',join(tmp,'modules')],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('server startup')),20000);server.stdout.on('data',buf=>{const m=String(buf).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('exit',c=>no(Error('server exit '+c)))})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const page=await browser.newPage({viewport:{width:1680,height:980}}),writes=[],errors=[]
 page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().endsWith('/api/authoring')){const a=r.postDataJSON()?.action;if(['edit','layout','gesture-commit','journal-commit','undo','redo'].includes(a))writes.push(a)}})
 await page.goto(url);await page.waitForFunction(()=>document.querySelector('.statusbar')?.innerText.includes('本机工作流基座已连接')&&document.querySelector('.workspace .zgy-gnode'))
 const canvas=page.locator('.viewport'),ws=page.locator('.workspace'),frames=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
 const camera=()=>ws.evaluate(e=>{const m=new DOMMatrix(getComputedStyle(e).transform);return {x:m.e,y:m.f,z:m.a}})
 const selected=()=>page.locator('article.zgy-gnode[aria-selected="true"]').evaluateAll(els=>els.map(el=>el.dataset.nodeId).sort())
 const socket=()=>page.locator('article[data-node-id="source"] [data-port-direction="output"] button').first().boundingBox()
 const vp=await canvas.boundingBox(),origin={x:vp.x+12,y:vp.y+12}
 await frames();const baseline=await camera(),initialSocket=await socket(),initialSelected=await selected()
 await page.mouse.move(origin.x,origin.y);await page.mouse.down({button:'middle'})
 await page.mouse.move(origin.x+36,origin.y+22,{steps:8});await page.mouse.up({button:'middle'});await frames()
 const panned=await camera(),shifted=await socket()
 near(panned.x-baseline.x,36);near(panned.y-baseline.y,22);near(panned.z,baseline.z,.0001)
 near(shifted.x-initialSocket.x,36);near(shifted.y-initialSocket.y,22);assert.deepEqual(await selected(),initialSelected)
 // Move, then wheel while capture is active; next pan movement must preserve
 // the anchored zoom rather than snap back to the old pan origin.
 await page.mouse.move(origin.x,origin.y);await page.mouse.down({button:'middle'});await page.mouse.move(origin.x+10,origin.y+8);await frames()
 const a=await camera(),point={x:22,y:20};await page.mouse.wheel(0,-90);await frames();const b=await camera()
 assert.ok(b.z>a.z);near((point.x-a.x)/a.z,(point.x-b.x)/b.z,1);near((point.y-a.y)/a.z,(point.y-b.y)/b.z,1)
 await page.mouse.move(origin.x+19,origin.y+16);await frames();const c=await camera();near(c.x-b.x,9);near(c.y-b.y,8);near(c.z,b.z,.0001)
 // Actual capture loss, then input outside the gesture may not move camera.
 await canvas.evaluate(el=>{el.addEventListener('lostpointercapture',e=>{if(e.isTrusted)el.dataset.cameraLost='1'},{once:true});assertCapture();function assertCapture(){if(!el.hasPointerCapture(1))throw Error('no real capture');el.releasePointerCapture(1)}})
 await page.mouse.move(origin.x+40,origin.y+34);await page.waitForFunction(()=>document.querySelector('.viewport').dataset.cameraLost==='1');await frames()
 assert.deepEqual(await camera(),c);await page.mouse.up({button:'middle'});await frames();assert.deepEqual(await camera(),c)
 // Fit after a camera gesture cancels pending writes. No stale frame wins.
 await page.getByRole('button',{name:'适应画布',exact:true}).click();await frames();const fitted=await camera();await frames();assert.deepEqual(await camera(),fitted)
 assert.deepEqual(writes,[]);assert.deepEqual(errors,[])
 await assert.rejects(stat(join(tmp,'drafts/maya-fbx/workspace.json')),e=>e.code==='ENOENT')
 console.log('PASS: real middle-pan final point, socket transform, wheel anchor and rebase, real lost capture, stable fit and no graph writes')
}finally{if(browser)await browser.close();if(server&&server.exitCode===null){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
