// Real Chromium DOM + real Python server/workspace CAS. No DCC execution.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,writeFile,mkdir,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-batch-frames-'))
const drafts=join(tmp,'drafts'),audit=join(tmp,'audit.log'),dist=resolve(process.env.STUDIO_BATCH_DIST||join(root,'desktop/web/dist'))
const trustedBlender=process.env.STUDIO_BATCH_BLENDER||''
let server,browser,page,url,id='maya-fbx'
const req=[],execReq=[],errors=[],downloads=[]
const raw=()=>readFile(join(drafts,id,'workspace.json'),'utf8'),disk=async()=>JSON.parse(await raw()),writes=async()=>(await readFile(audit,'utf8')).split(/\r?\n/).filter(x=>x===id).length
const mut=()=>req.filter(r=>['edit','layout','undo','redo','gesture-commit'].includes(r.action)),mark=async()=>({raw:await raw(),writes:await writes(),mut:mut().length,req:req.length})
const snap=d=>({graph:d.graph,layout:d.layout}),sel=()=>page.locator('article[data-node-id][aria-selected=true]').evaluateAll(es=>es.map(e=>e.dataset.nodeId).sort())
const header=n=>page.locator(`article[data-node-id="${n}"] .zgy-gnode__header`),box=()=>page.getByTestId('frame-batch-editor'),open=()=>page.getByTestId('frame-batch-open'),mode=()=>box().getByLabel('批量时间范围来源'),start=()=>box().getByLabel('批量起始帧'),end=()=>box().getByLabel('批量结束帧'),apply=()=>box().getByRole('button',{name:/应用到 \d+ 个节点/}),cancel=()=>box().getByRole('button',{name:'取消批量设置'})
const footer=()=>page.locator('.canvas-footer'),ready=()=>expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled(),settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const response=a=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===a)
async function choose(ids){await header(ids[0]).click();for(const n of ids.slice(1))await header(n).click({modifiers:['Control']});await settle();assert.deepEqual(await sel(),ids.slice().sort())}
async function unchanged(m,only=[]){await settle();assert.equal(await raw(),m.raw);assert.equal(await writes(),m.writes);assert.equal(mut().length,m.mut);assert.deepEqual(req.slice(m.req).map(r=>r.action),only)}
async function selectMode(v){await mode().focus();await mode().press(v==='custom'?'End':'Home');if(v==='scene')await mode().press('ArrowDown');await expect(mode()).toHaveValue(v)}
async function proposal(v){await expect(open()).toBeEnabled();await open().click();await expect(mode()).toHaveValue('');await expect(apply()).toBeDisabled();await selectMode(v===null?'scene':'custom');if(v!==null){await start().fill(String(v[0]));await end().fill(String(v[1]))}}
const values=()=>disk().then(d=>Object.fromEntries(d.graph.nodes.filter(n=>n.ref.includes('.context.frames@')).map(n=>[n.id,n.params.frames])))
async function committed(ids,v){const m=await mark(),before=await disk(),r=response('edit');await apply().click();const res=await r;assert.equal(res.status(),200);await ready();await settle();assert.equal(mut().length,m.mut+1);assert.equal(await writes(),m.writes+1);const ops=res.request().postDataJSON().operations;assert.equal(ops.length,ids.length);assert.deepEqual(ops.map(o=>o.id).sort(),ids.slice().sort());for(const op of ops)assert.deepEqual(op,{kind:'params',id:op.id,values:{frames:v}});const expected=structuredClone(before);for(const n of expected.graph.nodes)if(ids.includes(n.id))n.params.frames=v;const after=await disk();assert.deepEqual(snap(after),snap(expected));assert.deepEqual(snap(after),snap(await res.json()));assert.equal(after.undo.length,before.undo.length+1);await expect(footer()).toContainText('批量时间范围已保存');return {before,after}}
async function history(action,expected){const m=await mark(),r=response(action);await page.getByRole('button',{name:action==='undo'?'撤销':'重做',exact:true}).click();assert.equal((await r).status(),200);await ready();await settle();assert.equal(await writes(),m.writes+1);assert.equal(mut().length,m.mut+1);assert.deepEqual(snap(await disk()),snap(expected))}
async function reload(){const r=response('load');await page.getByRole('button',{name:'重新读取',exact:true}).click();assert.equal((await r).status(),200);await ready();await settle()}
async function outputBlocked(){const m=await mark(),priorDownloads=downloads.length;await page.getByRole('button',{name:'执行预检',exact:true}).click();await expect(footer()).toContainText('未预检');await page.getByRole('button',{name:'导出 JSON',exact:true}).click();await expect(footer()).toContainText('未导出');await unchanged(m);assert.equal(downloads.length,priorDownloads);if(trustedBlender){const prior=execReq.filter(x=>['prepare','start','enqueue'].includes(x.action)).length;await page.getByRole('button',{name:'后台运行',exact:true}).click();await expect(page.getByTestId('run-prepare')).toBeDisabled();await expect(page.getByRole('button',{name:'刷新队列',exact:true})).toBeEnabled();await page.getByRole('button',{name:'返回画布',exact:true}).click();assert.equal(execReq.filter(x=>['prepare','start','enqueue'].includes(x.action)).length,prior)}}
try{
 const g=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8')),f=structuredClone(g.nodes.find(n=>n.id==='frames'))
 for(const n of g.nodes){[n.x,n.y]=({source:[0,0],output:[340,0],frames:[340,270],result:[720,130]})[n.id]}
 g.nodes.push({...f,id:'frames_b',params:{frames:[12,18]},x:720,y:400})
 const largeIds=Array.from({length:64},(_,i)=>`f${String(i).padStart(2,'0')}`),large={schema:2,name:'64 帧范围测试',nodes:largeIds.map((n,i)=>({...structuredClone(f),id:n,params:{frames:i%2?null:[-5,8]},x:(i%8)*330,y:Math.floor(i/8)*205})),edges:[],composites:[]}
 for(const [workspace,graph] of [['maya-fbx',g],['maya-blank',large]]){await mkdir(join(drafts,workspace),{recursive:true});await writeFile(join(drafts,workspace,'workspace.json'),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[{id:'n_a',text:'保持便签',x:3500,y:2500}]}}))}
 await writeFile(audit,'');await mkdir(join(tmp,'execution-source'));await mkdir(join(tmp,'execution-output'))
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',`import os,sys
from launch_web_studio import server_for
base=os.path.abspath(sys.argv[2])
def audit(event,args):
    if event=='os.rename' and isinstance(args[1],(str,bytes)):
        target=os.path.abspath(os.fsdecode(args[1]))
        if os.path.basename(target)=='workspace.json' and os.path.dirname(os.path.dirname(target))==base:
            with open(sys.argv[4],'a',encoding='utf8',newline='\\r\\n' if os.environ.get('STUDIO_BATCH_AUDIT_CRLF')=='1' else '\\n') as log: log.write(os.path.basename(os.path.dirname(target))+'\\n')
sys.addaudithook(audit)
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3],**({'execution':True,'execution_source_root':sys.argv[5],'execution_output_root':sys.argv[6],'executables':{'blender':sys.argv[7]}} if sys.argv[7] else {}))
print('http://127.0.0.1:%d/'%s.server_port,flush=True);s.serve_forever()`,dist,drafts,join(tmp,'modules'),audit,join(tmp,'execution-source'),join(tmp,'execution-output'),trustedBlender],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('server timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:Number(process.env.STUDIO_BATCH_DPR||1)});page.setDefaultTimeout(20000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(r.url().endsWith('/api/authoring'))req.push(r.postDataJSON());if(r.url().endsWith('/api/execution'))execReq.push(r.postDataJSON())});page.on('download',d=>downloads.push(d.suggestedFilename()))
 await page.goto(url);await expect(header('frames_b')).toBeVisible();await ready();await settle();await page.getByRole('button',{name:'适应画布',exact:true}).click();await settle()
 const ids=['frames','frames_b'];await choose(['source','frames']);await expect(open()).toHaveCount(0);await choose(ids)
 // Verify the new inspector's native controls fit and remain visible in all themes.
 assert.equal(await page.evaluate(()=>devicePixelRatio),Number(process.env.STUDIO_BATCH_DPR||1))
 for(const theme of ['黛青 · 扁平','国风 · 扁平','液态玻璃']){
   await page.getByRole('combobox',{name:'界面主题'}).click();const row=page.getByRole('option',{name:theme,exact:true})
   if(await row.getAttribute('aria-selected')==='true')await page.keyboard.press('Escape')
   else {const r=response('appearance-set');await row.click();assert.equal((await r).status(),200)}
   await settle();const beforeTheme=await mark();await proposal([-3,5]);const bound=await box().evaluate(el=>{const outer=el.getBoundingClientRect();return [...el.querySelectorAll('button,input,select')].every(n=>{const b=n.getBoundingClientRect();return b.width>0&&b.height>0&&b.left>=outer.left-1&&b.right<=outer.right+1&&getComputedStyle(n).visibility==='visible'})})
   assert.equal(bound,true);await cancel().click();await expect(box()).toHaveCount(0);await unchanged(beforeTheme)
   console.log('PASS batch editor actual inspector bounds/cancel:',theme,'DPR',Number(process.env.STUDIO_BATCH_DPR||1))
 }
 let m=await mark();await open().click();await expect(box()).toContainText('混合值');await expect(mode()).toHaveValue('');await expect(apply()).toBeDisabled();await selectMode('custom');await start().fill('99');await end().fill('1');await expect(apply()).toBeDisabled();await end().press('Enter');await page.getByPlaceholder('搜索节点').focus();await unchanged(m);await end().fill('110');await end().press('Escape');await expect(box()).toHaveCount(0);await unchanged(m)
 // Untrusted DOM-generated click must not open or commit. Genuine switch cancels proposal.
 await open().evaluate(e=>e.click());await expect(box()).toHaveCount(0);await unchanged(m);await proposal([-8,0]);await end().press('Enter');await page.getByPlaceholder('搜索节点').focus();await unchanged(m);await choose(['source']);await expect(box()).toHaveCount(0);await unchanged(m);await choose(ids)
 await proposal([12,18]);await apply().evaluate(e=>e.click());await unchanged(m);const first=await committed(ids,[12,18]);assert.deepEqual(await values(),{frames:[12,18],frames_b:[12,18]})
 await choose(ids);m=await mark();await proposal([12,18]);await apply().click();await expect(box()).toHaveCount(0);await expect(footer()).toContainText('无需保存');await unchanged(m)
 await history('undo',first.before);await history('redo',first.after);await reload();await choose(ids)
 // Ordinary invalid input remains buffered and precludes a batch; cancel only that field.
 await choose(['frames']);const single=page.getByTestId('frame-range-editor');await single.getByLabel('起始帧').fill('99');await choose(ids);await expect(open()).toBeDisabled();await choose(['frames']);await single.getByLabel('结束帧').press('Escape');await choose(ids);await expect(open()).toBeEnabled()
 const token=await page.locator('meta[name="studio-session"]').getAttribute('content'),origin=new URL(url).origin
 async function external(action,extra={}){const r=await page.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:{api:1,action,workspace:id,...extra}});assert.equal(r.status(),200,await r.text());return r.json()}
 // Make real disk CAS stale, no automatic load or retry on actual 409.
 await proposal([-3,0]);const st=await external('load');await external('edit',{revision:st.revision,operations:[{kind:'rename',name:'外部保存'}]});m=await mark();const conflict=response('edit');await apply().click();assert.equal((await conflict).status(),409);await ready();await expect(footer()).toContainText('保存结果未确认');assert.equal(await raw(),m.raw);assert.equal(await writes(),m.writes);assert.equal(mut().length,m.mut+1);assert.deepEqual(req.slice(m.req).map(r=>r.action),['edit']);await choose(ids);await expect(open()).toBeDisabled();await choose(['source','output']);await expect(page.getByTestId('selection-arrange').locator('option[value=topology]')).toBeDisabled();await outputBlocked()
 // Actual write then malformed success response, plus malformed readbacks from real service.
 await reload();await expect(footer()).toContainText('0/2');await choose(ids);await proposal(null);m=await mark();const corrupt=async route=>{if(route.request().postDataJSON()?.action!=='edit')return route.continue();const r=await route.fetch();assert.equal(r.status(),200);const state=await r.json();state.graph.nodes.find(n=>n.id==='frames').params.frames=[88,89];return route.fulfill({status:200,json:state})}
 await page.route('**/api/authoring',corrupt);try{await apply().click();await expect(footer()).toContainText('保存结果未确认');await ready();assert.equal(await writes(),m.writes+1);assert.deepEqual(await values(),{frames:null,frames_b:null});assert.deepEqual(req.slice(m.req).map(r=>r.action),['edit'])}finally{await page.unroute('**/api/authoring',corrupt)}
 await choose(ids);await expect(open()).toBeDisabled();await outputBlocked();await choose(['frames']);await expect(single.getByLabel('时间范围来源')).toBeDisabled()
 for(const wrong of ['host','shape']){m=await mark();const bad=async route=>{if(route.request().postDataJSON()?.action!=='load')return route.continue();const r=await route.fetch();assert.equal(r.status(),200);const s=await r.json();if(wrong==='host')s.host='blender';else s.graph.nodes=null;return route.fulfill({status:200,json:s})};await page.route('**/api/authoring',bad);try{await reload();await expect(footer()).toContainText('读回未确认');await unchanged(m,['load']);await choose(ids);await expect(open()).toBeDisabled();await outputBlocked()}finally{await page.unroute('**/api/authoring',bad)}}
 await reload();await expect(footer()).toContainText('2/2');await choose(ids);await expect(open()).toBeEnabled();await proposal([0,0]);await committed(ids,[0,0])
 // Genuine single editor still autosaves one parameter on Enter.
 await choose(['frames']);m=await mark();await single.getByLabel('结束帧').fill('2');const saved=response('edit');await single.getByLabel('结束帧').press('Enter');const ack=await saved;assert.equal(ack.status(),200);await ready();await settle();assert.deepEqual(ack.request().postDataJSON().operations,[{kind:'params',id:'frames',values:{frames:[0,2]}}]);assert.equal(await writes(),m.writes+1);assert.deepEqual(await values(),{frames:[0,2],frames_b:[0,0]})
 // An arrangement with a real stale revision blocks the batch entry until exact readback.
 await choose(['source','output']);const priorTopo=await external('load');await external('edit',{revision:priorTopo.revision,operations:[{kind:'rename',name:'另一窗口'}]});m=await mark();const arrange=page.getByTestId('selection-arrange'),topology=arrange.locator('option[value=topology]');await expect(topology).toBeEnabled();const staleTopo=response('edit');await arrange.focus();await arrange.press('End');assert.equal((await staleTopo).status(),409);await ready();await expect(footer()).toContainText('节点排列结果未确认');assert.equal(await raw(),m.raw);assert.equal(await writes(),m.writes);assert.deepEqual(req.slice(m.req).map(x=>x.action),['edit']);await choose(ids);await expect(open()).toBeDisabled();await reload();await choose(ids);await expect(open()).toBeEnabled()
 // A real admitted batch may finish while viewing passive updates.
 await proposal([-2,4]);m=await mark();let release,arrive;const arrived=new Promise(r=>arrive=r),held=new Promise(r=>release=r);const delayed=async route=>{if(route.request().postDataJSON()?.action!=='edit')return route.continue();const actual=await route.fetch();assert.equal(actual.status(),200);arrive();await held;return route.fulfill({response:actual})};await page.route('**/api/authoring',delayed)
 try{const exact=response('edit');await apply().click();await arrived;assert.equal(await writes(),m.writes+1);await page.getByRole('button',{name:'更新管理',exact:true}).click();await expect(page.getByRole('button',{name:'关闭',exact:true})).toBeVisible();release();assert.equal((await exact).status(),200);await page.getByRole('button',{name:'关闭',exact:true}).click();await ready();await settle();await expect(footer()).toContainText('批量时间范围已保存');assert.deepEqual(req.slice(m.req).map(x=>x.action),['edit']);assert.deepEqual(await values(),{frames:[-2,4],frames_b:[-2,4]});await choose(ids);await expect(open()).toBeEnabled()}finally{release();await page.unroute('**/api/authoring',delayed)}
 // Maximum 64 real isolated canvas nodes and one atomic edit/undo.
 await page.getByRole('button',{name:/空白工作流/}).click();id='maya-blank';await ready();await settle();await expect(page.locator('article[data-node-id]')).toHaveCount(64);await page.locator('.viewport').focus();await page.keyboard.press('Control+a');await settle();assert.deepEqual(await sel(),largeIds);await proposal([-1000000,1000000]);const max=await committed(largeIds,[-1000000,1000000]);await history('undo',max.before);await history('redo',max.after);assert.deepEqual(errors,[])
 console.log('PASS real explicit mixed batch 2/64, one CAS/undo/redo, true 409, real write forged ACK, wrong readback and output gate, legacy single auto save.')
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
