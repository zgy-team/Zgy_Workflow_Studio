// Real browser: negative world-coordinate wire visibility and hit testing.
// This serves one isolated four-node graph from the selected already-built dist.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,rm,writeFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'

const root=resolve(fileURLToPath(new URL('../../../',import.meta.url)))
const dist=resolve(process.env.STUDIO_BENCH_DIST||join(root,'desktop/web/dist'))
const tmp=await mkdtemp(join(tmpdir(),'studio-wire-visibility-')), drafts=join(tmp,'drafts'),draft=join(drafts,'maya-fbx','workspace.json')
const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8'))
const positions={source:[-430,-165],output:[100,-165],frames:[100,145],result:[650,0]}
for(const node of graph.nodes)[node.x,node.y]=positions[node.id]
await mkdir(join(drafts,'maya-fbx'),{recursive:true})
await writeFile(draft,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))
const initial=await readFile(draft,'utf8')
let child,browser
const errors=[],requests=[],result={}
const themes=[['liquid-dark','液态玻璃'],['daiqing-dark','黛青 · 扁平'],['heritage','国风 · 扁平']]
try{
 child=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',
  'import sys; from launch_web_studio import server_for; s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3]); print("http://127.0.0.1:%d/"%s.server_port,flush=True);s.serve_forever()',
  dist,drafts,join(tmp,'modules')],{cwd:root,stdio:['ignore','pipe','inherit']})
 const url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('server timeout')),20000);child.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});child.once('error',no);child.once('exit',()=>no(Error('early exit')))})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 const page=await browser.newPage({viewport:{width:1680,height:980},deviceScaleFactor:1})
 page.on('pageerror',e=>errors.push(e.message))
 page.on('request',r=>{if(r.url().endsWith('/api/authoring'))requests.push(r.postDataJSON())})
 await page.goto(url)
 await page.waitForFunction(()=>document.querySelectorAll('.zgy-gnode').length===4&&document.querySelectorAll('.zgy-gedge').length===5)
 const settle=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
 async function inspect(){
  const sample=await page.evaluate(()=>{
   const vp=document.querySelector('.viewport').getBoundingClientRect(), svg=document.querySelector('.workspace > svg.wires'),s=getComputedStyle(svg)
   const edges=[...svg.querySelectorAll('[data-insert-edge]')]
   const rows=[]
   for(const edge of edges){
    const p=edge.querySelector('.zgy-gedge__hit'), length=p.getTotalLength(),matrix=p.getScreenCTM(), samples=[]
    let endpointError=0
    for(const [type,dir,at] of [['source','output',0],['target','input',length]]){
     const id=edge.getAttribute('data-edge-'+type), port=edge.getAttribute('data-edge-'+dir)
     const el=document.querySelector('[data-node-id="'+id+'"] [data-port-direction="'+dir+'"][data-port-id="'+port+'"] button')
     const r=el.getBoundingClientRect(),pos=p.getPointAtLength(at).matrixTransform(matrix)
     endpointError=Math.max(endpointError,Math.hypot(pos.x-r.x-r.width/2,pos.y-r.y-r.height/2))
    }
    for(const fraction of [.18,.28,.38,.48,.58,.68,.78,.88]){
     const pt=p.getPointAtLength(length*fraction).matrixTransform(matrix)
     if(pt.x<vp.left+10||pt.x>vp.right-10||pt.y<vp.top+10||pt.y>vp.bottom-10)continue
     if([...document.querySelectorAll('.zgy-gnode,.canvas-note')].some(n=>{const r=n.getBoundingClientRect();return pt.x>=r.left-5&&pt.x<=r.right+5&&pt.y>=r.top-5&&pt.y<=r.bottom+5}))continue
     const top=document.elementFromPoint(pt.x,pt.y)
     const before=p.getPointAtLength(Math.max(0,length*fraction-3)).matrixTransform(matrix),after=p.getPointAtLength(Math.min(length,length*fraction+3)).matrixTransform(matrix)
     const dx=after.x-before.x,dy=after.y-before.y,n=Math.hypot(dx,dy)||1
     samples.push({fraction,x:pt.x,y:pt.y,nx:-dy/n,ny:dx/n,negative:p.getPointAtLength(length*fraction).x<0,hit:top===p||top?.closest('[data-insert-edge]')===edge})
    }
    rows.push({id:edge.getAttribute('data-insert-edge'),source:edge.getAttribute('data-edge-source'),target:edge.getAttribute('data-edge-target'),output:edge.getAttribute('data-edge-output'),input:edge.getAttribute('data-edge-input'),endpointError,samples})
   }
   return {style:{width:s.width,height:s.height,overflow:s.overflow,willChange:s.willChange},rows}
  })
  assert.equal(sample.rows.length,5)
  for(const row of sample.rows) assert.ok(row.endpointError<2,JSON.stringify(row))
  const visible=sample.rows.flatMap(r=>r.samples.map(p=>({...p,edge:r.id})))
  assert.ok(visible.length>=10,'insufficient visible world coordinate samples')
  assert.ok(visible.some(p=>p.negative),'negative world segment not sampled')
  // Most visible samples hit their actual SVG hit-path; crossed edges may
  // legitimately resolve to another path on top. Later compare exact baseline.
  assert.ok(visible.filter(p=>p.hit).length>=8,'SVG hit-paths unavailable')
  // Screenshot via actual compositor; CTM alone cannot detect clipping.
  const png=(await page.screenshot()).toString('base64')
  const pixel=await page.evaluate(async({png,visible})=>{
   const img=new Image();img.src='data:image/png;base64,'+png;await img.decode()
   const can=document.createElement('canvas');can.width=img.width;can.height=img.height
   const ctx=can.getContext('2d');ctx.drawImage(img,0,0)
   const rgba=ctx.getImageData(0,0,can.width,can.height).data, read=(x,y)=>Array.from(rgba.slice((Math.round(y)*can.width+Math.round(x))*4,(Math.round(y)*can.width+Math.round(x))*4+3))
   return visible.map(p=>{
    const side=[read(p.x+p.nx*6,p.y+p.ny*6),read(p.x-p.nx*6,p.y-p.ny*6)]
    const bg=side[0].map((v,i)=>(v+side[1][i])/2)
    let maxContrast=0
    for(let dx=-1;dx<=1;dx++)for(let dy=-1;dy<=1;dy++){
     const rgb=read(p.x+dx,p.y+dy)
     maxContrast=Math.max(maxContrast,...rgb.map((v,i)=>Math.abs(v-bg[i])))
    }
    return {edge:p.edge,fraction:p.fraction,hit:p.hit,negative:p.negative,maxContrast:Math.round(maxContrast)}
   })
  },{png,visible})
  const samples=pixel.filter(p=>p.hit)
  assert.ok(samples.filter(p=>p.maxContrast>=12).length>=Math.floor(samples.length*.75),'actual composited wire pixels missing')
  assert.ok(samples.some(p=>p.negative&&p.maxContrast>=12),'negative world wire pixels missing')
  for(const row of sample.rows)assert.ok(samples.some(p=>p.edge===row.id&&p.maxContrast>=12),'wire has no visible hit-path pixel sample: '+row.id)
  return {sample,pixel}
 }
 async function clickExisting(edge,p,button){
  const waiting=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='insert-choices')
  if(button==='right')await page.mouse.click(p.x,p.y,{button:'right'});else await page.mouse.dblclick(p.x,p.y)
  const response=await waiting
  assert.equal(response.status(),200)
  assert.deepEqual(response.request().postDataJSON().edge,{source:edge.source,target:edge.target,output:edge.output,input:edge.input})
  await page.locator('[data-insert-picker]').waitFor({state:'visible'})
  await page.keyboard.press('Escape');await page.locator('[data-insert-picker]').waitFor({state:'hidden'})
 }
 for(const [theme,label] of themes){
  if(theme!=='liquid-dark'){await page.locator('.topbar').getByRole('combobox').nth(1).click();await page.getByRole('option',{name:label,exact:true}).click()}
  await page.waitForFunction(x=>document.querySelector('.zgy-root')?.getAttribute('data-zgy-theme')===x,theme)
  await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()
  const a=await inspect()
  const edge=a.sample.rows.find(r=>r.samples.some(p=>p.hit&&p.negative))||a.sample.rows.find(r=>r.samples.some(p=>p.hit))
  const p=edge.samples.find(p=>p.hit&&p.negative)||edge.samples.find(p=>p.hit)
  // Right click and double click on the same real edge; Esc is nonmutating.
  await clickExisting(edge,p,'right');await settle()
  await clickExisting(edge,p,'double');await settle()
  const vp=await page.locator('.viewport').boundingBox()
  const origin={x:vp.x+vp.width*.62,y:vp.y+vp.height*.58}
  await page.mouse.move(origin.x,origin.y);await page.mouse.down({button:'middle'})
  await page.mouse.move(origin.x+25,origin.y+14,{steps:12});await page.mouse.up({button:'middle'})
  await page.mouse.move(vp.x+vp.width*.5,vp.y+vp.height*.5);await page.mouse.wheel(0,-60);await settle()
  const b=await inspect()
  result[theme]={base:a,panZoom:b}
  assert.equal(await readFile(draft,'utf8'),initial)
 }
 assert.deepEqual(errors,[])
 assert.ok(requests.filter(r=>r.action==='insert-choices').length===6)
 console.log(JSON.stringify(result,null,2))
}catch(e){console.error(e);process.exitCode=1}
finally{if(browser)await browser.close();if(child&&child.exitCode===null&&!child.signalCode){const done=once(child,'exit');child.kill();await done}await rm(tmp,{recursive:true,force:true})}
