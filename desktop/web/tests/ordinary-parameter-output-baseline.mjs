// Falsifiable .124 baseline evidence: actual browser and real local authoring
// and execution-prepare pathways. No DCC executable is ever started.
// The only files/scenes/queue are synthetic temporary fixture data.
// STUDIO_ORDINARY_PARAM_DPR=1|2 STUDIO_ORDINARY_PARAM_DIST=<frozen dist>
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,mkdir,readFile,writeFile,readdir,rm,chmod} from 'node:fs/promises'
import {tmpdir,platform} from 'node:os'
import {join,resolve,relative,basename} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'
const root=fileURLToPath(new URL('../../../',import.meta.url)),tmp=await mkdtemp(join(tmpdir(),'studio-ordinary-draft-'))
const drafts=join(tmp,'drafts'),modules=join(tmp,'modules'),sources=join(tmp,'sources'),outputs=join(tmp,'outputs'),programs=join(tmp,'programs')
const audit=join(tmp,'writes'),consumed=join(tmp,'plans.jsonl'),launchAudit=join(tmp,'launches'),queue=join(drafts,'.execution','queue','queue.json')
const py=process.env.STUDIO_PYTHON||'python',dist=resolve(process.env.STUDIO_ORDINARY_PARAM_DIST||join(root,'desktop/web/dist')),dpr=Number(process.env.STUDIO_ORDINARY_PARAM_DPR||1)
assert.ok([1,2].includes(dpr))
const hostExe=h=>join(programs,(h==='maya'?'mayapy':'blender')+(platform()==='win32'?'.exe':''))
const requests=[],downloadEvents=[],errors=[],evidence=[]
let server,browser,page,url
const sha=b=>createHash('sha256').update(b).digest('hex'),stateFile=h=>join(drafts,h+'-fbx','workspace.json'),
 raw=h=>readFile(stateFile(h)),document=async h=>JSON.parse(await raw(h)),
 button=name=>page.getByRole('button',{name,exact:true}), header=id=>page.locator('article[data-node-id="'+id+'"] header'),
 field=name=>page.getByRole('textbox',{name,exact:true}),footer=()=>page.locator('.canvas-footer')
const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
const ready=()=>expect(button('刷新模块库')).toBeEnabled({timeout:20000})
const rows=async p=>(await readFile(p,'utf8')).split(/\r?\n/).filter(Boolean)
const logs=async()=> (await rows(consumed)).map(JSON.parse)
async function fileMap(dir){const out={};for(const item of await readdir(dir,{withFileTypes:true}).catch(e=>{if(e.code==='ENOENT')return[];throw e})){const p=join(dir,item.name);if(item.isDirectory())Object.assign(out,await fileMap(p));else if(item.isFile())out[relative(tmp,p).replaceAll('\\','/')]=(await readFile(p)).toString('base64');else throw Error('nonregular fixture entry')}return out}
const requestFor=(endpoint,action)=>r=>new URL(r.url()).pathname===endpoint&&r.request().postDataJSON()?.action===action
// A timeout is allowed only to distinguish no request/download from a real
// attempted action. A sent request with no receipt is an invalid sample.
function responseMaybe(endpoint,action,timeout=4000){
 return page.waitForResponse(requestFor(endpoint,action),{timeout}).catch(e=>{if(e.name==='TimeoutError')return null;throw e})
}
function downloadMaybe(timeout=4000){
 return page.waitForEvent('download',{timeout}).catch(e=>{if(e.name==='TimeoutError')return null;throw e})
}
async function nativeClick(control){
 const r=await control.boundingBox();assert.ok(r,'rendered target unavailable')
 const disabled=await control.isDisabled()
 if(!disabled)await control.click()
 else await page.mouse.click(r.x+r.width/2,r.y+r.height/2)
 return disabled
}
const entries=(m,endpoint,action)=>requests.slice(m.i).filter(r=>r.endpoint===endpoint&&r.body?.action===action)
const graphValue=(g,id,key)=>g.nodes.find(n=>n.id===id)?.params[key]
async function mark(h){return {i:requests.length,writes:await rows(audit),planCount:(await logs()).length,downloads:downloadEvents.length,raw:await raw(h),drafts:await fileMap(drafts),output:await fileMap(outputs),source:await fileMap(sources),launches:await rows(launchAudit)}}
async function noChanges(h,m){
 await settle();assert.deepEqual(await raw(h),m.raw);assert.deepEqual(await rows(audit),m.writes)
 assert.deepEqual(await fileMap(drafts),m.drafts,'prepare/preflight must not alter existing synthetic pending queue or workspace/history')
 assert.deepEqual(await fileMap(outputs),m.output);assert.deepEqual(await fileMap(sources),m.source)
 assert.deepEqual(await rows(launchAudit),m.launches);assert.deepEqual(await rows(launchAudit),[])
}
function actualRequest(m,endpoint,action,response){
 const sent=entries(m,endpoint,action)
 if(response===null){assert.equal(sent.length,0,'request sent but real response absent: invalid observation');return null}
 assert.equal(sent.length,1,'exactly one actual user action');assert.deepEqual(response.request().postDataJSON(),sent[0].body)
 return sent[0].body
}
async function serverPlan(mark,kind,h,watch){
 const witnessed=(await logs()).slice(mark.planCount).filter(x=>x.kind===kind)
 assert.equal(witnessed.length,1,'must observe one actual compiler/prepare plan')
 const p=witnessed[0]
 assert.equal(p.host,h);assert.deepEqual(p.graph,(await document(h)).graph,'actual backend consumes exact persisted graph')
 assert.deepEqual(graphValue(p.graph,watch.node,watch.key),watch.old)
 assert.equal(p.tasks.length,1)
 if(watch.key==='options')assert.deepEqual(p.tasks[0].draft.options,watch.old)
 if(watch.key==='targets')assert.deepEqual(p.tasks[0].draft.targets,watch.old)
 return{kind:p.kind,oldValue:graphValue(p.graph,watch.node,watch.key),taskDraftValue:watch.key==='options'?p.tasks[0].draft.options:p.tasks[0].draft.targets,revisionBound:true}
}
async function preflight(h,watch,expectNormal=false){
 const m=await mark(h),wait=responseMaybe('/api/authoring','preflight'),disabled=await nativeClick(button('执行预检'))
 const r=await wait,payload=actualRequest(m,'/api/authoring','preflight',r)
 let result={operation:'preflight',disabled,request:payload,occurred:!!r,ready:false}
 if(r){
  assert.equal(r.status(),200,await r.text());const value=await r.json();assert.equal(payload.workspace,h+'-fbx')
  assert.equal(payload.revision,'stored:'+sha(m.raw));assert.equal(value.revision,payload.revision)
  result={...result,ready:value.ready,message:value.message}
  if(value.ready){result.plan=await serverPlan(m,'authoring-preflight',h,watch);result.emittedOldValue=true}
 }else assert.equal((await logs()).length,m.planCount)
 if(expectNormal)assert.ok(r&&result.ready,'normal saved-graph preflight control must genuinely succeed: '+JSON.stringify(result))
 await noChanges(h,m);return result
}
async function exported(h,watch,expectNormal=false){
 const m=await mark(h),wait=downloadMaybe(),disabled=await nativeClick(button('导出 JSON')),d=await wait
 let result={operation:'download',disabled,occurred:!!d}
 if(d){
  assert.equal(downloadEvents.length,m.downloads+1);assert.equal(d.suggestedFilename(),h+'-fbx.json')
  const rawDownload=await readFile(await d.path()),graph=JSON.parse(rawDownload)
  assert.deepEqual(graph,(await document(h)).graph)
  assert.deepEqual(graphValue(graph,watch.node,watch.key),watch.old)
  result={...result,emittedOldValue:true,oldValue:graphValue(graph,watch.node,watch.key),downloadSha256:sha(rawDownload)}
 }else assert.equal(downloadEvents.length,m.downloads)
 if(expectNormal)assert.ok(d,'normal saved-graph download control must work')
 await noChanges(h,m);return result
}
async function prepare(h,watch,expectNormal=false){
 await button('后台运行').click();await expect(page.getByTestId('run-prepare')).toBeVisible()
 await expect(button('刷新队列')).toBeEnabled();await settle()
 const m=await mark(h),wait=responseMaybe('/api/execution','prepare'),disabled=await nativeClick(page.getByTestId('run-prepare'))
 const r=await wait,payload=actualRequest(m,'/api/execution','prepare',r)
 let result={operation:'prepare',disabled,occurred:!!r,request:payload,ready:false}
 if(r){
  const body=await r.json();result.status=r.status();result.ready=r.status()===200&&body.ok===true
  assert.equal(payload.workspace,h+'-fbx');assert.equal(payload.revision,'stored:'+sha(m.raw))
  if(result.ready){
   assert.equal(body.revision,payload.revision);assert.equal(body.host,h);assert.ok(body.ticket&&body.taskCount===1&&body.outputs.length)
   await expect(page.getByTestId('run-start')).toBeVisible();await expect(page.getByTestId('queue-add')).toBeVisible()
   result={...result,taskCount:body.taskCount,outputs:body.outputs.map(p=>basename(p)),plan:await serverPlan(m,'execution-plan',h,watch),
      emittedOldValue:true,startEnabled:await page.getByTestId('run-start').isEnabled(),enqueueEnabled:await page.getByTestId('queue-add').isEnabled()}
  }
 }else assert.equal((await logs()).length,m.planCount)
 if(expectNormal)assert.ok(result.ready,'normal valid execution-prepare control must succeed: '+JSON.stringify(result))
 await noChanges(h,m);return result
}
async function returnCanvas(){await button('返回画布').click();await expect(page.locator('.workbench')).toBeVisible();await settle()}
async function selectNode(id){await header(id).click();await settle()}
async function changeHost(h){
 await page.getByRole('combobox',{name:'制作软件'}).click();await page.getByRole('option',{name:h==='maya'?'Maya':'Blender',exact:true}).click()
 await expect(page.locator('.canvas-toolbar small').first()).toHaveText(h.toUpperCase());await ready()
 await button('适应画布').click();await settle()
}
async function invalidInput(watch){
 await selectNode(watch.node);const c=field(watch.label);await expect(c).toHaveValue(JSON.stringify(watch.old))
 const before=await page.evaluate(()=>window.__ordinaryDraftEvents.length)
 await c.click();await page.keyboard.press('Control+A');await page.keyboard.type(watch.invalid)
 await expect(c).toHaveValue(watch.invalid);await page.getByPlaceholder('搜索节点').click();await settle()
 await expect(c).toHaveValue(watch.invalid)
 const events=await page.evaluate(i=>window.__ordinaryDraftEvents.slice(i),before)
 const fieldEvents=events.filter(e=>e.label===watch.label)
 for(const type of ['input','change','blur'])assert.ok(fieldEvents.some(e=>e.type===type&&e.trusted&&e.value===watch.invalid),'missing native '+type+' for '+watch.label+': '+JSON.stringify(fieldEvents))
 return fieldEvents
}
async function normalTextControl(h,{node,key,label,text,value,noOp=false}){
 await selectNode(node);const c=field(label),m=await mark(h),old=JSON.parse(m.raw)
 const before=await page.evaluate(()=>window.__ordinaryDraftEvents.length)
 await c.click();await page.keyboard.press('Control+A');await page.keyboard.type(text)
 const wait=page.waitForResponse(requestFor('/api/authoring','edit'));await page.getByPlaceholder('搜索节点').click()
 const res=await wait;assert.equal(res.status(),200,await res.text());await ready();await settle()
 assert.deepEqual(res.request().postDataJSON(),{api:1,action:'edit',workspace:h+'-fbx',revision:'stored:'+sha(m.raw),operations:[{kind:'params',id:node,values:{[key]:value}}]})
 const now=await document(h);assert.deepEqual(graphValue(now.graph,node,key),value)
 const ev=(await page.evaluate(i=>window.__ordinaryDraftEvents.slice(i),before)).filter(x=>x.label===label)
 for(const type of ['input','change','blur'])assert.ok(ev.some(e=>e.type===type&&e.trusted&&e.value===text),'native valid control missing '+type)
 if(noOp){await noChanges(h,m);assert.equal((await res.json()).revision,'stored:'+sha(m.raw))}
 else{
  const expected=structuredClone(old.graph);expected.nodes.find(n=>n.id===node).params[key]=value
  assert.deepEqual(now.graph,expected);assert.deepEqual(now.layout,old.layout)
  assert.deepEqual(now.undo,[...old.undo,{graph:old.graph,layout:old.layout}]);assert.deepEqual(now.redo,[])
  assert.deepEqual(await rows(audit),[...m.writes,h+'-fbx/workspace.json'])
  const after=await fileMap(drafts),changed=Object.keys(after).filter(k=>after[k]!==m.drafts[k])
  assert.deepEqual(changed,['drafts/'+h+'-fbx/workspace.json']);assert.deepEqual(Object.keys(after).sort(),Object.keys(m.drafts).sort())
  assert.deepEqual(await fileMap(sources),m.source);assert.deepEqual(await fileMap(outputs),m.output);assert.deepEqual(await rows(launchAudit),[])
 }
 return{node,key,value,noOp,revision:(await res.json()).revision,actualNativeInput:ev}
}
async function createFixtures(){
 for(const p of [drafts,modules,sources,outputs,programs])await mkdir(p,{recursive:true})
 for(const p of [audit,consumed,launchAudit])await writeFile(p,'')
 for(const h of ['maya','blender']){
  const source=join(sources,h==='maya'?'synthetic.ma':'synthetic.blend')
  await writeFile(source,Buffer.from('INERT synthetic source for prepare only, not a DCC scene'))
  // Name/permissions satisfy the explicit trusted-path contract, but this
  // inert regular file is NOT a DCC executable and must never be started.
  await writeFile(hostExe(h),Buffer.from('NONEXECUTABLE QA SENTINEL'));await chmod(hostExe(h),0o700)
  const graph=JSON.parse(await readFile(join(root,'workflow_studio/workflows',h,h+'-fbx','1.0.0','workflow.json'),'utf8'))
  const positions={source:[0,0],output:[350,0],frames:[350,270],selection:[350,540],result:[740,130]}
  for(const n of graph.nodes){[n.x,n.y]=positions[n.id];if(n.id==='source')n.params.source=source;if(n.id==='output'){n.params.directory=outputs;n.params.name=h+'-saved'}if(n.id==='selection')n.params.targets=['QA_BODY']}
  await mkdir(join(drafts,h+'-fbx'),{recursive:true})
  await writeFile(stateFile(h),JSON.stringify({schema:3,graph,executables:{},pending:null,generation:'0'.repeat(32),undo:[],redo:[],layout:{groups:[],notes:[]}}))
 }
}
try{
 await createFixtures()
 server=spawn(py,['-B','-u','-c',`import json,os,sys
from launch_web_studio import server_for
from workflow_studio.authoring import service
from workflow_studio.web_execution import WebExecution
from workflow_studio.authoring.store import AuthoringStore
from pathlib import Path
# Normalize initial synthetic disk envelope and initialize real workspace
# mutex before measuring: later prepare's read-only snapshot must not be
# mistaken for a graph write when first creating a lock file.
for h in ('maya','blender'):
    store=AuthoringStore(Path(sys.argv[2])/(h+'-fbx'));doc=store.load();store.save(doc)
base=os.path.realpath(sys.argv[2])
def audit(event,args):
    if event=='subprocess.Popen':
        with open(sys.argv[7],'a',encoding='utf8') as f:f.write('FORBIDDEN CHILD ATTEMPT\\n')
        raise RuntimeError('QA forbids all DCC/process execution')
    if event=='os.rename' and isinstance(args[1],(str,bytes)):
        p=os.path.realpath(os.fsdecode(args[1]))
        if p==base or p.startswith(base+os.sep):
            with open(sys.argv[4],'a',encoding='utf8') as f:f.write(os.path.relpath(p,base).replace(os.sep,'/')+'\\n')
sys.addaudithook(audit)
def record(kind,host,graph,plan):
    with open(sys.argv[5],'a',encoding='utf8') as f:
        f.write(json.dumps(dict(kind=kind,host=host,graph=graph.document(),tasks=[dict(path=list(x.path),draft=x.draft) for x in plan.tasks]),ensure_ascii=False,default=str)+'\\n')
actual_compile=service.compile_graph
def compile_witness(graph):
    plan=actual_compile(graph)
    host=next(n.instance.params['host'] for n in graph.nodes if n.id=='source')
    record('authoring-preflight',host,graph,plan)
    return plan
service.compile_graph=compile_witness
actual_plan=WebExecution._plan
def prepare_witness(self,host,graph):
    plan=actual_plan(self,host,graph)
    record('execution-plan',host,graph,plan)
    return plan
WebExecution._plan=prepare_witness
s=server_for(sys.argv[1],sys.argv[2],module_directory=sys.argv[3],execution=True,
    execution_source_root=sys.argv[6],execution_output_root=sys.argv[8],executables={'maya':sys.argv[9],'blender':sys.argv[10]})
print('http://127.0.0.1:%d/'%s.server_port,flush=True)
s.serve_forever()`,dist,drafts,modules,audit,consumed,sources,launchAudit,outputs,hostExe('maya'),hostExe('blender')],{cwd:root,stdio:['ignore','pipe','inherit']})
 url=await new Promise((yes,no)=>{const timer=setTimeout(()=>no(Error('fixture timeout')),20000);server.stdout.on('data',b=>{const m=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);yes(m[0])}});server.once('error',no);server.once('exit',no)})
 browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
 page=await browser.newPage({viewport:{width:1900,height:1080},deviceScaleFactor:dpr,acceptDownloads:true});page.setDefaultTimeout(22000)
 page.on('pageerror',e=>errors.push(String(e)));page.on('download',d=>downloadEvents.push(d.suggestedFilename()))
 page.on('request',r=>{const endpoint=new URL(r.url()).pathname;if(['/api/authoring','/api/execution'].includes(endpoint))requests.push({endpoint,body:r.postDataJSON()})})
 await page.addInitScript(()=>{
  window.__ordinaryDraftEvents=[]
  for(const type of ['pointerdown','click','input','change','blur'])window.addEventListener(type,e=>{
   const target=e.target,button=target?.closest?.('button')
   const label=target?.getAttribute?.('aria-label')||button?.textContent?.trim()||''
   if(['宿主参数','对象名单','独立输出基名','执行预检','导出 JSON','预检后台运行'].includes(label))window.__ordinaryDraftEvents.push({type:e.type,trusted:e.isTrusted,label,value:target.value??null})
  },true)
 })
 await page.goto(url);await ready();assert.equal(await page.evaluate(()=>devicePixelRatio),dpr)
 await expect(page.locator('meta[name=studio-execution]')).toHaveAttribute('content','enabled')
 await button('适应画布').click();await settle()
 const watches={maya:{node:'result',key:'options',label:'宿主参数',old:{},invalid:'{'},blender:{node:'selection',key:'targets',label:'对象名单',old:['QA_BODY','QA_EXTRA'],invalid:'['}}
 const mayaAutoSave=await normalTextControl('maya',{node:'result',key:'name',label:'独立输出基名',text:'maya-valid-autosave',value:'maya-valid-autosave'})
 const mayaNoOp=await normalTextControl('maya',{node:'result',key:'options',label:'宿主参数',text:' { } ',value:{},noOp:true})
 const normalMaya={validAutoSave:mayaAutoSave,validNoOp:mayaNoOp,preflight:await preflight('maya',watches.maya,true),download:await exported('maya',watches.maya,true),prepare:await prepare('maya',watches.maya,true)}
 // Seed one actual already-confirmed, pending, frozen queue item on the
 // normal saved graph. Enqueue is not execute; never press queue start.
 const adding=page.waitForResponse(requestFor('/api/execution','enqueue'));await expect(page.getByTestId('queue-add')).toBeEnabled()
 await page.getByTestId('queue-add').click();const q=await adding;assert.equal(q.status(),200,await q.text());await settle()
 const queueRaw=await readFile(queue),queueDoc=JSON.parse(queueRaw)
 assert.equal(queueDoc.items.length,1);assert.equal(queueDoc.items[0].status,'pending')
 assert.deepEqual(graphValue(queueDoc.items[0].graph,'result','options'),{})
 assert.deepEqual(await rows(launchAudit),[]);assert.deepEqual(await fileMap(outputs),{})
 await returnCanvas()
 for(const h of ['maya','blender']){
  if(h==='blender')await changeHost(h)
  const watch=watches[h]
  let blenderAutoSave=null,blenderNoOp=null
  if(h==='blender'){
   blenderAutoSave=await normalTextControl(h,{node:'selection',key:'targets',label:'对象名单',text:'["QA_BODY","QA_EXTRA"]',value:watch.old})
   blenderNoOp=await normalTextControl(h,{node:'selection',key:'targets',label:'对象名单',text:' [ "QA_BODY", "QA_EXTRA" ] ',value:watch.old,noOp:true})
  }
  const normal=h==='maya'?normalMaya:{validAutoSave:blenderAutoSave,validNoOp:blenderNoOp,preflight:await preflight(h,watch,true),download:await exported(h,watch,true),prepare:await prepare(h,watch,true)}
  if(h==='blender')await returnCanvas()
  const before=await mark(h),eventAt=await page.evaluate(()=>window.__ordinaryDraftEvents.length),events=await invalidInput(watch)
  // The local invalid input must remain visibly buffered and not have
  // created an actual authoring write or silently changed saved value.
  assert.deepEqual(graphValue((await document(h)).graph,watch.node,watch.key),watch.old)
  assert.equal(requests.slice(before.i).filter(r=>r.endpoint==='/api/authoring'&&r.body?.action==='edit').length,0)
  await noChanges(h,before)
  const invalidNotice=await footer().textContent(),pre=await preflight(h,watch),download=await exported(h,watch)
  await expect(field(watch.label)).toHaveValue(watch.invalid)
  const run=await prepare(h,watch);await returnCanvas();await selectNode(watch.node);await expect(field(watch.label)).toHaveValue(watch.invalid)
  await noChanges(h,before);assert.deepEqual(await readFile(queue),queueRaw)
  const physical=(await page.evaluate(i=>window.__ordinaryDraftEvents.slice(i),eventAt)).filter(e=>['执行预检','导出 JSON','预检后台运行'].includes(e.label))
  for(const op of [pre,download,run])if(op.occurred){
   const label=op.operation==='preflight'?'执行预检':op.operation==='download'?'导出 JSON':'预检后台运行'
   assert.ok(physical.some(e=>e.label===label&&e.type==='click'&&e.trusted),'actual user click witness absent: '+label)
  }
  const reproduced=[pre,download,run].some(x=>x.emittedOldValue===true)
  evidence.push({host:h,field:watch.key,invalidText:watch.invalid,oldSavedValue:watch.old,unappliedDraftNotice:invalidNotice,fieldEvents:events,physical,
   unchangedWorkspaceSha256:sha(before.raw),unchangedFrozenQueueSha256:sha(queueRaw),normal,invalid:{preflight:pre,download,prepare:run},reproduced})
  // Clear this diagnostic input only by explicit reload before host switch;
  // no successful edit or hidden graph mutation is used to remove it.
  const reloaded=page.waitForResponse(requestFor('/api/authoring','load'));await button('重新读取').click();assert.equal((await reloaded).status(),200);await ready();await settle()
  await noChanges(h,before)
 }
 // No start/enqueue was allowed after the invalid proposal. Only the
 // explicitly constructed normal frozen queue item was ever enqueued.
 assert.equal(requests.filter(r=>r.endpoint==='/api/execution'&&r.body?.action==='enqueue').length,1)
 assert.deepEqual(requests.filter(r=>r.endpoint==='/api/execution'&&['start','queueStart','queueReenqueue'].includes(r.body?.action)),[])
 assert.deepEqual(await rows(launchAudit),[]);assert.deepEqual(await fileMap(outputs),{});assert.deepEqual(await readFile(queue),queueRaw);assert.deepEqual(errors,[])
 console.log(JSON.stringify({baseline:'0.1.124-dev exact 6bac655e1eceabeeca430970bb5dbb859760e607',purpose:'falsifiable real user-flow evidence, no application behavior patched',DPR:dpr,browser:browser.version(),evidence,
   conclusion:evidence.some(x=>x.reproduced)?'REPRODUCED at least one actual stale-saved output':'NOT REPRODUCED; do not assume stale output',dccLaunches:0,executionStarts:0,outputFiles:0,onlyNormalPendingQueueEnqueue:1}))
}finally{
 if(browser)await browser.close()
 if(server&&server.exitCode===null&&!server.signalCode){const done=once(server,'exit');server.kill();await done}
 await rm(tmp,{recursive:true,force:true})
}
