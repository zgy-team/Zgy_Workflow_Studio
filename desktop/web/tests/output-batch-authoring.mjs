// Real project browser + real local authoring server, isolated synthetic workspaces.
// The directory is only authoring metadata. No execution API or output roots are enabled.
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,mkdir,readFile,writeFile,rm,access} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-output-qa-'))
const drafts=join(tmp,'drafts'),audit=join(tmp,'writes'),dist=resolve(process.env.STUDIO_OUTPUT_BATCH_DIST||join(root,'desktop/web/dist'))
const target=join(tmp,'不存在的输出目录','镜头 一'),ids=['output','second'],maxIds=Array.from({length:65},(_,i)=>'o'+String(i).padStart(2,'0'))
const dpr=Number(process.env.STUDIO_OUTPUT_BATCH_DPR||1),ref='builtin.context.output@1.0.0'
assert.ok([1,2].includes(dpr))
let id='maya-fbx',server,browser,page,url
const requests=[],forbidden=[],errors=[]
const folder=()=>join(drafts,id,'workspace.json'),raw=()=>readFile(folder(),'utf8'),doc=async()=>JSON.parse(await raw())
const writes=async()=>(await readFile(audit,'utf8')).split(/\r?\n/).filter(x=>x===id).length
const snap=d=>({graph:d.graph,layout:d.layout}),mark=async()=>({bytes:await raw(),n:await writes(),i:requests.length})
const actions=m=>requests.slice(m.i).map(r=>r.action),settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const button=name=>page.getByRole('button',{name,exact:true}),open=()=>page.getByTestId('output-batch-open'),box=()=>page.getByTestId('output-batch-editor')
const input=()=>box().getByLabel('批量输出目录',{exact:true}),apply=()=>box().getByRole('button',{name:/应用到 \d+ 个节点/}),cancel=()=>box().getByRole('button',{name:'取消批量设置'})
const footer=()=>page.locator('.canvas-footer'),ready=()=>expect(button('刷新模块库')).toBeEnabled(),header=n=>page.locator('article[data-node-id="'+n+'"] header')
const sel=()=>page.locator('article[data-node-id][aria-selected=true]').evaluateAll(els=>els.map(e=>e.dataset.nodeId).sort())
const response=action=>page.waitForResponse(r=>r.url().endsWith('/api/authoring')&&r.request().postDataJSON()?.action===action)
async function choose(selected){await header(selected[0]).click();for(const n of selected.slice(1))await header(n).click({modifiers:['Control']});await settle();assert.deepEqual(await sel(),selected.slice().sort())}
async function unchanged(m,want=[]){await settle();assert.equal(await raw(),m.bytes);assert.equal(await writes(),m.n);assert.deepEqual(actions(m),want)}
async function begin(value){await expect(open()).toBeEnabled();await open().click();await expect(box()).toBeVisible();if(value!==undefined)await input().fill(value)}
// Real browser clipboard over an isolated local origin. Observe the trusted event before the
// application handles it: native type=text may otherwise strip CR/LF before the input event.
async function paste(value){
 const roundtrip=await page.evaluate(async text=>{await navigator.clipboard.writeText(text);return navigator.clipboard.readText()},value)
 // Windows native clipboard may terminate CF_UNICODETEXT at NUL. Do not claim rejection
 // of bytes the actual OS/browser did not transport into the page.
 if(value.includes('\0')&&!roundtrip.includes('\0'))return {roundtrip,event:null}
 await input().focus();await input().press('Control+a')
 await input().evaluate(el=>{window.__outputBatchPasteProbe=null;el.addEventListener('paste',e=>{window.__outputBatchPasteProbe={trusted:e.isTrusted,text:e.clipboardData.getData('text/plain')}},{once:true,capture:true})})
 await input().press('Control+v');await page.waitForFunction(()=>window.__outputBatchPasteProbe!==null)
 const event=await page.evaluate(()=>{const result=window.__outputBatchPasteProbe;delete window.__outputBatchPasteProbe;return result})
 assert.equal(event.trusted,true);return {roundtrip,event}
}

async function truth(action,extra={}){
 const origin=new URL(url).origin,token=await page.locator('meta[name="studio-session"]').getAttribute('content')
 const r=await page.request.post(origin+'/api/authoring',{headers:{Origin:origin,'X-Studio-Session':token,'Content-Type':'application/json'},data:{api:1,action,workspace:id,...extra}})
 assert.equal(r.status(),200,await r.text());return r.json()
}
async function reload(){const pending=response('load');await button('重新读取').click();assert.equal((await pending).status(),200);await ready();await settle()}
async function project(selected,value){
 const m=await mark(),before=await doc(),serverTruth=await truth('load'),pending=response('edit')
 await apply().click();const r=await pending;assert.equal(r.status(),200,await r.text());await ready();await settle()
 const sent=r.request().postDataJSON(),receipt=await r.json()
 assert.equal(sent.workspace,id);assert.equal(sent.revision,serverTruth.revision);assert.notEqual(receipt.revision,sent.revision)
 assert.equal(sent.operations.length,selected.length);assert.deepEqual(sent.operations.map(o=>o.id).sort(),selected.slice().sort())
 for(const op of sent.operations)assert.deepEqual(op,{kind:'params',id:op.id,values:{directory:value}})
 const expected=structuredClone(before);for(const n of expected.graph.nodes)if(selected.includes(n.id))n.params.directory=value
 const after=await doc();assert.deepEqual(snap(after),snap(expected));assert.deepEqual(snap(receipt),snap(expected));assert.deepEqual(after.executables,before.executables);assert.deepEqual(after.pending,before.pending)
 assert.equal(after.undo.length,before.undo.length+1);assert.deepEqual(after.redo,[]);assert.equal(await writes(),m.n+1);assert.deepEqual(actions(m),['edit']);await expect(box()).toHaveCount(0)
 return {before,after}
}
async function history(which,expected){const m=await mark(),wait=response(which);await button(which==='undo'?'撤销':'重做').click();assert.equal((await wait).status(),200);await ready();await settle();assert.deepEqual(snap(await doc()),snap(expected));assert.equal(await writes(),m.n+1);assert.deepEqual(actions(m),[which])}
async function blocked(){
 await choose(ids);await expect(open()).toBeDisabled();const m=await mark()
 for(const [b,notice] of [['执行预检','未预检'],['导出 JSON','未导出']]){
  const ctl=button(b);if(await ctl.isEnabled()){await ctl.click();await expect(footer()).toContainText(notice)}
 }
 await unchanged(m)
}
async function held(action,trigger,onHeld){
 let allow,arrive,fail;const gate=new Promise(r=>allow=r),got=new Promise((yes,no)=>{arrive=yes;fail=no})
 const intercept=async route=>{if(route.request().postDataJSON()?.action!==action)return route.continue();try{const r=await route.fetch();assert.equal(r.status(),200);arrive();await gate;await route.fulfill({response:r})}catch(e){fail(e);await route.abort().catch(()=>{})}}
 await page.route('**/api/authoring',intercept)
 let t
 try{const pending=response(action);await trigger();await Promise.race([got,new Promise((_,no)=>{t=setTimeout(()=>no(Error('real '+action+' did not arrive')),15000)})]);await onHeld();allow();assert.equal((await pending).status(),200);await ready();await settle()}finally{clearTimeout(t);allow();await page.unroute('**/api/authoring',intercept)}
}
async function awayBack(){await button('更新管理').click();await expect(button('关闭')).toBeVisible();await button('关闭').click();await settle()}
const seed=async(workspace,g,groups=[])=>{await mkdir(join(drafts,workspace),{recursive:true});await writeFile(join(drafts,workspace,'workspace.json'),JSON.stringify({schema:3,graph:g,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups,notes:[{id:'note_keep',text:'不得丢失',x:2600,y:900}]}}))}
try{
 const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json'),'utf8')),first=graph.nodes.find(n=>n.id==='output')
 for(const n of graph.nodes){[n.x,n.y]=({source:[0,0],output:[340,0],frames:[340,260],result:[700,80]})[n.id]}
 first.params={name:'镜头_A',directory:'原路 A'};graph.nodes.push({...structuredClone(first),id:'second',params:{name:'镜头_B',directory:'relative/乙'},x:700,y:340},{...structuredClone(first),id:'keep',params:{name:'未选择',directory:'never change'},x:1050,y:80})
 await seed('maya-fbx',graph,[{id:'g_keep',title:'保留分组',nodeIds:ids}])
 const large={schema:2,name:'65个输出',nodes:maxIds.map((n,i)=>({id:n,ref,x:i%8*330,y:Math.floor(i/8)*205,params:{name:'name_'+i,directory:'dir'+i}})),edges:[],composites:[]}
 await seed('maya-blank',large)
 const blender=JSON.parse(await readFile(join(root,'workflow_studio/workflows/blender/blender-fbx/1.0.0/workflow.json'),'utf8')),bo=blender.nodes.find(n=>n.id==='output')
 assert.equal(bo.ref,ref);blender.nodes.push({...structuredClone(bo),id:'second',x:650,y:360,params:{directory:'blender relative',name:'不同的名称'}});await seed('blender-fbx',blender)
 await writeFile(audit,'')
 server=spawn(process.env.STUDIO_PYTHON||'python',['-B','-u','-c',[
  'import os,sys','from launch_web_studio import server_for','root=os.path.normcase(os.path.realpath(sys.argv[2]))',
  'def audit(event,args):','    if event=="os.rename" and isinstance(args[1],(str,bytes)):','        p=os.path.normcase(os.path.realpath(os.fsdecode(args[1])))',
  '        if os.path.basename(p)=="workspace.json" and os.path.dirname(os.path.dirname(p))==root:',
  '            with open(sys.argv[4],"a",encoding="utf8",newline="\\r\\n") as f:f.write(os.path.basename(os.path.dirname(p))+"\\n")',
  'sys.addaudithook(audit)','s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3])','print("http://127.0.0.1:%d/"%s.server_port,flush=True);s.serve_forever()'
 ].join('\n'),dist,drafts,join(tmp,'modules'),audit],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const t=setTimeout(()=>no(Error('authoring server timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(t);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr});page.setDefaultTimeout(20000)
 await page.context().grantPermissions(['clipboard-read','clipboard-write'],{origin:new URL(url).origin})
 page.on('request',r=>{const p=new URL(r.url()).pathname;if(p==='/api/authoring')requests.push(r.postDataJSON());if(p==='/api/execution')forbidden.push(r.method()+' '+p)})
 page.on('pageerror',e=>errors.push(String(e)));page.on('download',d=>forbidden.push(d.suggestedFilename()))
 await page.goto(url);await ready();await button('适应画布').click();await settle();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 await choose(['source','output']);await expect(open()).toHaveCount(0);await choose(['output']);await expect(open()).toHaveCount(0)
 await choose(ids)
 // Stable baseline probe: genuine compatible multi-selection, previously only active-node properties.
 if(process.env.STUDIO_OUTPUT_BATCH_BASELINE==='1'){await expect(open()).toHaveCount(0);assert.equal(await writes(),0);console.log('BASELINE: 2 actual output nodes selected, no batch editor, zero workspace writes');process.exitCode=0}
 else{
  let m=await mark();await begin();await expect(box()).toContainText('混合值');await expect(input()).toHaveValue('');await expect(apply()).toBeDisabled()
  await input().fill(target);await input().press('Enter');await page.getByPlaceholder('搜索节点').focus();await unchanged(m);await apply().evaluate(b=>b.click());await unchanged(m)
  await cancel().click();await expect(box()).toHaveCount(0);await unchanged(m)
  await begin('先取消');await input().press('Escape');await expect(box()).toHaveCount(0);await unchanged(m)
  await begin('新提案');await choose(['keep']);await expect(box()).toHaveCount(0);await unchanged(m);await choose(ids)
  // One selected node already has this directory. Both IDs still belong to one reversible edit.
  await begin('relative/乙');const firstEdit=await project(ids,'relative/乙');await history('undo',firstEdit.before);await history('redo',firstEdit.after);await reload();await choose(ids)
  m=await mark();await begin();await expect(input()).toHaveValue('relative/乙');await expect(apply()).toBeEnabled();await apply().click();await expect(box()).toHaveCount(0);await unchanged(m)
  const path='  \\\\server\\共享目录\\镜 头  ';m=await mark();await begin();let pasted=await paste(path)
  assert.equal(pasted.roundtrip,path);assert.equal(pasted.event.text,path);await expect(input()).toHaveValue(path);await unchanged(m)
  for(const invalid of ['修改第一行\r\n修改第二行','修改第一行\n修改第二行']){
   pasted=await paste(invalid);assert.match(pasted.roundtrip,/[\r\n]/);assert.match(pasted.event.text,/[\r\n]/)
   await expect(input()).toHaveValue(path);await expect(box().getByRole('alert')).toContainText('原输入未修改');await expect(apply()).toBeDisabled();await input().press('Enter');await unchanged(m)
  }
  pasted=await paste('前缀\0后缀')
  if(pasted.event?.text.includes('\0')){
   await expect(input()).toHaveValue(path);await expect(box().getByRole('alert')).toContainText('原输入未修改');await expect(apply()).toBeDisabled();await input().press('Enter');await unchanged(m)
  }else{
   // The real clipboard transport stripped NUL before JS: explicitly distinguish this from application rejection.
   console.log('NOTE: native clipboard NUL was not delivered to paste event; application-level NUL rejection covered by pure contract')
   await unchanged(m)
  }
  pasted=await paste(path);assert.equal(pasted.roundtrip,path);assert.equal(pasted.event.text,path);await expect(input()).toHaveValue(path);await expect(box().getByRole('alert')).toHaveCount(0);await expect(apply()).toBeEnabled();await unchanged(m)
  const exactPath=await project(ids,path);await history('undo',exactPath.before);await history('redo',exactPath.after);await choose(ids)
  m=await mark();await begin();await input().fill('');await expect(apply()).toBeDisabled();await box().getByRole('button',{name:'清空目录',exact:true}).click();await expect(apply()).toBeEnabled();await unchanged(m);const cleared=await project(ids,'');await history('undo',cleared.before);await history('redo',cleared.after)
  // An invalid local typed draft remains owned by its parent and cannot be silently included.
  await choose(['frames']);const fr=page.getByTestId('frame-range-editor'),mode=fr.getByLabel('时间范围来源');await mode.focus();await mode.press('End');await fr.getByLabel('起始帧').fill('99');await fr.getByLabel('结束帧').fill('1');await choose(ids);await expect(open()).toBeDisabled();await choose(['frames']);await expect(fr.getByLabel('起始帧')).toHaveValue('99');await fr.getByLabel('结束帧').press('Escape');await choose(ids)
  // Genuine competing revision: old client emits precisely one failing request, keeping the winner.
  await begin(target);const prev=await truth('load');await truth('edit',{revision:prev.revision,operations:[{kind:'rename',name:'另一窗口已保存'}]});m=await mark();const conflict=response('edit');await apply().click();assert.equal((await conflict).status(),409);await ready();await unchanged(m,['edit']);await blocked();await reload();await expect(footer()).toContainText('0/2');await choose(ids)
  // Real write, forged ACK changes only the unselected sibling's basename. Must still be rejected.
  await begin(target);m=await mark();const tamper=async r=>{if(r.request().postDataJSON()?.action!=='edit')return r.continue();const src=await r.fetch();assert.equal(src.status(),200);const s=await src.json();s.graph.nodes.find(n=>n.id==='keep').params.name='伪回执';return r.fulfill({response:src,json:s})}
  await page.route('**/api/authoring',tamper);try{await apply().click();await expect(footer()).toContainText('未确认');await ready()}finally{await page.unroute('**/api/authoring',tamper)}
  assert.equal(await writes(),m.n+1);assert.deepEqual(actions(m),['edit']);let current=await doc();assert.equal(current.graph.nodes.find(n=>n.id==='keep').params.name,'未选择');for(const n of current.graph.nodes.filter(n=>ids.includes(n.id)))assert.equal(n.params.directory,target)
  await blocked()
  m=await mark();await held('load',()=>button('重新读取').click(),awayBack);await unchanged(m,['load']);await blocked()
  await reload();await expect(footer()).toContainText('2/2');await choose(ids)
  m=await mark();await begin('other/目录');await held('edit',()=>apply().click(),awayBack);assert.equal(await writes(),m.n+1);assert.deepEqual(actions(m),['edit']);await blocked();await reload();await expect(footer()).toContainText('2/2')
  // Readonly child consisting of two real outputs; compose/inspect genuine, no inner commits.
  const old=await truth('load'),made=await truth('compose',{revision:old.revision,ids,name:'两路输出'}),cid=made.graph.nodes.find(n=>!old.graph.nodes.some(prior=>prior.id===n.id)).id
  await reload();await button('适应画布').click();await choose([cid]);const ins=response('inspect');await button('进入复合节点').click();const inspected=await ins,body=await inspected.json();assert.equal(inspected.status(),200);assert.equal(body.graph.nodes.length,2);assert.ok(body.graph.nodes.every(n=>n.ref===ref));await expect(button('返回上一级')).toBeVisible();m=await mark()
  for(const n of body.graph.nodes)await header(n.id).click();await expect(open()).toHaveCount(0);await expect(box()).toHaveCount(0);await unchanged(m);await button('返回上一级').click()
  // 65 cannot bulk-edit; deselect one to hit the inclusive limit of 64.
  await page.getByRole('button',{name:/空白工作流/}).click();id='maya-blank';await ready();await button('适应画布').click();await page.locator('.viewport').focus();await page.keyboard.press('Control+a');await settle();assert.deepEqual(await sel(),maxIds);await expect(open()).toHaveCount(0)
  await header(maxIds.at(-1)).click({modifiers:['Control']});await settle();assert.deepEqual(await sel(),maxIds.slice(0,-1));await begin('  ');const many=await project(maxIds.slice(0,-1),'  ');await history('undo',many.before);await history('redo',many.after)
  // Same common built-in at a genuine Blender workspace; never change Maya or execute the directory.
  const oldBytes=await raw();await page.getByRole('combobox',{name:'制作软件'}).click();await page.getByRole('option',{name:'Blender',exact:true}).click();id='blender-fbx';await ready();await expect(header('second')).toBeVisible();await button('适应画布').click();await choose(ids);await begin('../相对/待输出');await project(ids,'../相对/待输出');assert.equal(await readFile(join(drafts,'maya-blank','workspace.json'),'utf8'),oldBytes)
  await assert.rejects(access(target),{code:'ENOENT'});assert.deepEqual(forbidden,[]);assert.deepEqual(errors,[]);console.log('PASS output batch DPR'+dpr+': actual CAS/undo/redo, explicit clear, parent drafts, readonly, CAS conflict, changed-view ACK/readback, forged ACK, 64/65 and cross-host; no outputs or execution.')
 }
}finally{await browser?.close();if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}await rm(tmp,{recursive:true,force:true})}
