// Test-only native-close/stale graph guard for actual terminal-only header input.
// Builds a separate Vite artifact exposing the pre-existing close context and
// one explicitly labeled stale-graph identity fault; never modifies dist.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdir,mkdtemp,readFile,readdir,writeFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {build} from 'vite'
import {chromium,expect} from '@playwright/test'
import config from '../vite.config.js'
const root=fileURLToPath(new URL('../../../',import.meta.url)),web=fileURLToPath(new URL('../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-header-close-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),file=join(drafts,'maya-fbx','workspace.json'),dist=join(tmp,'test-dist'),audit=join(tmp,'audit.log'),marker='__STUDIO_TEST_ONLY_HEADER_CLOSE__',nativeMarker='__STUDIO_TEST_ONLY_HEADER_CLOSE_EVENTS__'
const plugin={name:'header-close-test-only',enforce:'pre',transform(code,id){if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){const needle='function warnClose(e){';assert(code.includes(needle));return code.replace(needle,'window.'+marker+'=Object.freeze({readState:trustedCloseContext.readState,freeze:trustedCloseContext.freeze,replaceGraphIdentityForTest(){graph.value=copyGraph(graph.value)}})\n'+needle)}}}
let server,browser,page,cdp
const requests=[],errors=[]
const read=()=>page.evaluate(k=>window[k].readState(),marker),freeze=value=>page.evaluate(({key,value})=>window[key].freeze(value),{key:marker,value})
const redraw=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const header=id=>page.locator('article[data-node-id="'+id+'"] .zgy-gnode__header'),selected=()=>page.locator('article[data-node-id][aria-selected=true]').evaluateAll(rows=>rows.map(r=>r.dataset.nodeId).sort())
const camera=()=>page.locator('.workspace').evaluate(el=>el.style.transform),positions=()=>page.locator('article[data-node-id]').evaluateAll(rows=>rows.map(e=>[e.dataset.nodeId,e.style.transform]))
const native=()=>page.evaluate(k=>window[k].slice(),nativeMarker),reset=()=>page.evaluate(k=>window[k].length=0,nativeMarker),writes=async()=> (await readFile(audit,'utf8')).split(/\r?\n/).filter(Boolean)
const mark=async()=>({count:requests.length,raw:await readFile(file),writes:await writes(),camera:await camera(),positions:await positions()})
const wait=async(fn,label)=>{const start=Date.now();while(Date.now()-start<22000){if(await fn())return;await new Promise(r=>setTimeout(r,25))}throw Error('timeout '+label)}
async function choose(){await page.getByRole('button',{name:'适应画布',exact:true}).click();await redraw();await header('source').click();await header('frames').click({modifiers:['Control']});await redraw();assert.deepEqual(await selected(),['frames','source'])}
async function hit(){return header('source').evaluate(el=>{const r=el.getBoundingClientRect();for(const fx of [.35,.45,.6])for(const fy of [.35,.45,.5]){const x=Math.round(r.x+r.width*fx),y=Math.round(r.y+r.height*fy);if([0,14].every(dx=>el.contains(document.elementFromPoint(x+dx,y))))return {x,y}}throw Error('actual header hit corridor required')})}
async function mouse(type,p,buttons=type==='mouseReleased'?0:1){const e={type,x:p.x,y:p.y,button:type==='mouseMoved'?(buttons?'left':'none'):'left',buttons,modifiers:0,pointerType:'mouse'};if(type==='mouseMoved'||type==='mousePressed')e.force=buttons ? .5 : 0;if(type!=='mouseMoved')e.clickCount=1;await cdp.send('Input.dispatchMouseEvent',e)}
async function stage(p){await mouse('mouseMoved',p,0);await reset();await mouse('mousePressed',p)}
function verify(rows,p,up){const sequence=rows.filter(r=>['pointerdown','pointermove','pointerup'].includes(r.type)),down=sequence[0];assert.deepEqual(sequence.map(e=>e.type),['pointerdown','pointerup']);assert(sequence.every(e=>e.trusted&&e.primary&&e.pointerType==='mouse'&&e.id===down.id));assert.equal(down.header,'source');assert.equal(down.x,p.x);assert.equal(down.y,p.y);assert.equal(sequence[1].x,up.x);assert.equal(sequence[1].y,up.y);assert.equal(sequence[1].button,0);assert.equal(sequence[1].buttons,0);assert(up.x!==p.x);assert(!rows.some(r=>r.type==='dblclick'));return sequence}
async function unchanged(m,label){await redraw();await page.waitForTimeout(350);assert.equal(requests.length,m.count,label+' no API read/write');assert.deepEqual(await writes(),m.writes);assert.deepEqual(await readFile(file),m.raw);assert.equal(await camera(),m.camera);assert.deepEqual(await positions(),m.positions);assert.deepEqual(errors,[])}
try{
 assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker));await build({...config,configFile:false,root:web,plugins:[plugin,...config.plugins],build:{...config.build,outDir:dist,emptyOutDir:true}})
 const assets=await readdir(join(dist,'assets'));assert((await Promise.all(assets.filter(n=>n.endsWith('.js')).map(n=>readFile(join(dist,'assets',n),'utf8')))).some(x=>x.includes(marker)))
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8')),pos={source:[0,0],output:[560,0],frames:[560,320],result:[1500,170]};for(const n of graph.nodes)[n.x,n.y]=pos[n.id]
 await mkdir(join(drafts,'maya-fbx'),{recursive:true});await writeFile(file,JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}));await writeFile(audit,'')
 const serverCode=`import os,sys
from launch_web_studio import server_for
root=os.path.normcase(os.path.realpath(sys.argv[2]))
def audit(event,args):
 if event=='os.rename' and isinstance(args[1],(str,bytes)):
  path=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))
  if path.startswith(root+os.sep):
   with open(sys.argv[4],'a',encoding='utf8',newline='\\r\\n') as f:f.write(os.path.basename(path)+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3]);print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',serverCode,dist,drafts,modules,audit],{cwd:root,stdio:['ignore','pipe','inherit']});const url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('server startup')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})});page=await browser.newPage({viewport:{width:1900,height:1080}});page.setDefaultTimeout(22000)
 await page.addInitScript(k=>{const data=[];Object.defineProperty(window,k,{value:data});for(const type of ['pointerdown','pointermove','pointerup','pointercancel','gotpointercapture','lostpointercapture','click','dblclick'])window.addEventListener(type,e=>{const h=e.target?.closest?.('.zgy-gnode__header');data.push({type:e.type,trusted:e.isTrusted,id:e.pointerId,primary:e.isPrimary,pointerType:e.pointerType,x:e.clientX,y:e.clientY,button:e.button,buttons:e.buttons,header:h?.closest('article[data-node-id]')?.dataset.nodeId})},{capture:true,passive:true})},nativeMarker)
 page.on('request',r=>{if(new URL(r.url()).pathname.startsWith('/api/'))requests.push({method:r.method(),payload:r.url().endsWith('/api/authoring')?r.postDataJSON():null})});page.on('pageerror',e=>errors.push(e.message));cdp=await page.context().newCDPSession(page);await page.goto(url);await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled();await redraw();
 // actual trusted header press, native close freeze while pending, actual up.
 await choose();let p=await hit(),m=await mark();await stage(p);assert((await read()).active);await freeze(true);await redraw();const terminal={x:p.x+14,y:p.y};await mouse('mouseReleased',terminal);const frozen=verify(await native(),p,terminal);await unchanged(m,'freeze before terminal release');assert.equal((await read()).unknown,false);await freeze(false);await wait(async()=>!(await read()).active,'frozen pending actor retired')
 // Explicit stale-identity fault (not claimed native user navigation): the
 // graph object is replaced with the same real content during native press.
 // No DOM spoofed release, no graph contents changed, pointerup is actual.
 await choose();p=await hit();m=await mark();await stage(p);assert((await read()).active);await page.evaluate(k=>window[k].replaceGraphIdentityForTest(),marker);await redraw();const stale={x:p.x+14,y:p.y};await mouse('mouseReleased',stale);verify(await native(),p,stale);await unchanged(m,'stale graph identity must not admit terminal');await wait(async()=>!(await read()).active,'stale actor retired')
 // A fresh actual native terminal on the same header after both refused
 // paths must still commit exactly once through the existing CAS chain.
 await choose();p=await hit();m=await mark();await stage(p);const current={x:p.x+14,y:p.y};const receipt=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='gesture-commit');const proof=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='gesture-receipt');const loaded=page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action==='load');await mouse('mouseReleased',current);verify(await native(),p,current);const r=await receipt,b=await proof,l=await loaded;assert.equal(r.status(),200);assert.equal(b.status(),200);assert.equal(l.status(),200);const op=r.request().postDataJSON().operation;assert.equal(op.kind,'translate');assert.deepEqual([...op.ids].sort(),['frames','source']);const before=JSON.parse(m.raw),after=JSON.parse(await readFile(file)),expected=structuredClone(before.graph);for(const node of expected.nodes)if(op.ids.includes(node.id)){node.x+=op.dx;node.y+=op.dy}assert.deepEqual(after.graph,expected);assert.deepEqual(after.layout,before.layout);assert.deepEqual(await writes(),[...m.writes,'workspace.json']);assert.deepEqual(requests.slice(m.count).map(x=>x.payload.action),['gesture-commit','gesture-receipt','load']);await redraw();assert.deepEqual(await selected(),['frames','source']);assert.deepEqual(errors,[])
 console.log('PASS actual header terminal freeze/stale identity faults, fresh trusted gesture afterward exactly one real commit; no production hook.')
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
