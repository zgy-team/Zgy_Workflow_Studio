// No DCC or production data: actual Chromium pointer events against an isolated real store.
import assert from 'node:assert/strict'
import {spawn, execFileSync} from 'node:child_process'
import {once} from 'node:events'
import {mkdtemp,readFile,rm} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium,expect} from '@playwright/test'

const root=fileURLToPath(new URL('../../../',import.meta.url)), python=process.env.STUDIO_PYTHON||'python'
const temp=await mkdtemp(join(tmpdir(),'studio-insert-wire-')), drafts=join(temp,'drafts')
const disk=()=>readFile(join(drafts,'maya-blank','workspace.json'),'utf8')
const ref='builtin.maya.scene.reference-swap@1.1.0', edge={source:'src',output:'scene',target:'dst',input:'scene'}
const errors=[],actions=[]
let page,browser,server
const picker=()=>page.locator('[data-insert-picker]')
const option=()=>picker().locator('[data-insert-ref="'+ref+'"][data-insert-input="scene"][data-insert-output="scene"]')
const match=(r,action)=>r.url().endsWith('/api/authoring') && r.request().postDataJSON()?.action===action
async function receipt(action,op,status=200) {
  const [r]=await Promise.all([page.waitForResponse(x=>match(x,action)),op()])
  assert.equal(r.status(),status,await r.text())
  return {request:r.request().postDataJSON(),state:await r.json()}
}
async function openBlank() {
  await page.getByRole('button',{name:/空白工作流/}).click()
  await page.waitForFunction(()=>document.querySelector('.canvas-toolbar')?.innerText.includes('空白工作流'))
  await page.locator('article[data-node-id="dst"]').waitFor()
  await page.getByRole('button',{name:'适应画布',exact:true}).click()
}
async function openEdge(right=false) {
  // Indices change when edges are inserted/undone. Wait for the requested
  // semantic edge, not an array position left over from the previous graph.
  const selector=['source','output','target','input'].map(k=>'[data-edge-'+k+'="'+edge[k]+'"]').join('')+' .zgy-gedge__hit'
  await page.evaluate(()=>{delete window.__studioTestEdgePoint})
  const point=await (await page.waitForFunction(selector=>{
    function locate(){
      const el=document.querySelector(selector)
      if(!el)return null
      const matrix=el.getScreenCTM(),length=el.getTotalLength()
      if(!matrix||!length)return null
      for(const fraction of [.50,.38,.62,.25,.75,.15,.85]){
        const p=el.getPointAtLength(length*fraction).matrixTransform(matrix)
        const x=Math.round(p.x),y=Math.round(p.y)
        if([[0,0],[-1,0],[1,0],[0,-1],[0,1]].every(([dx,dy])=>document.elementFromPoint(x+dx,y+dy)===el))return {x,y}
      }
      return null
    }
    const a=window.__studioTestEdgePoint,b=locate()
    window.__studioTestEdgePoint=b
    return a&&b&&a.x===b.x&&a.y===b.y?b:false
  },selector)).jsonValue()
  const result=await receipt('insert-choices',()=>right
    ?page.mouse.click(point.x,point.y,{button:'right'})
    :page.mouse.dblclick(point.x,point.y))
  assert.deepEqual(result.request.edge,edge)
  await option().waitFor()
  return result
}
try {
  execFileSync(python,['-B','-c',[
    'import sys','from pathlib import Path',"sys.path.insert(0,'tests')",
    'from test_insert_authoring import seed_graph,GraphAuthoring,EDGE',
    "api=GraphAuthoring(Path(sys.argv[1]),module_directory=Path(sys.argv[2]))",
    "seed=seed_graph(api)",
    "api.dispatch(dict(api=1,action='edit',workspace='maya-blank',revision=seed['revision'],operations=[dict(EDGE,kind='disconnect'),dict(EDGE,kind='connect',replace=False)]))"
  ].join(';'),drafts,join(temp,'modules')],{cwd:root})
  const initial=await disk(), original=JSON.parse(initial).graph
  assert.equal(original.edges[0].target,'sibling','fixture: first SVG edge is intentionally not our target')
  server=spawn(python,['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',drafts,
    '--module-directory',join(temp,'modules')],{cwd:root,stdio:['ignore','pipe','pipe']})
  const url=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('本机服务启动超时')),15000)
    server.stdout.on('data',c=>{const u=String(c).match(/http:\/\/127\.0\.0\.1:\d+\//);if(u){clearTimeout(timer);resolve(u[0])}})
    server.on('error',e=>{clearTimeout(timer);reject(e)})
    server.on('exit',n=>{clearTimeout(timer);reject(Error('服务退出：'+n))})
  })
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?
    {executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  page=await browser.newPage({viewport:{width:1500,height:920}})
  page.setDefaultTimeout(7000)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('request',r=>{if(r.url().endsWith('/api/authoring'))actions.push(r.postDataJSON().action)})
  await page.goto(url);await openBlank()
  for(const pin of [ref,'builtin.maya.scene.source@1.0.0']){
    const star=page.locator('button[data-favorite-ref="'+pin+'"][data-source="builtin"]')
    await expect(star).toBeEnabled();await receipt('favorite-set',()=>star.click());await expect(star).toHaveAttribute('aria-pressed','true')
  }
  await openEdge()
  const only=picker().getByTestId('picker-favorites-only')
  await expect(only).toHaveAttribute('aria-pressed','false')
  await only.click();await expect(option()).toHaveAttribute('data-favorite','true')
  assert.deepEqual([...new Set(await picker().locator('[data-insert-ref]').evaluateAll(xs=>xs.map(x=>x.dataset.insertRef)))],[ref])
  await only.click()
  assert.equal(await picker().locator('[data-insert-ref*=".blender."]').count(),0)
  assert.equal(await picker().locator('[data-insert-ref="builtin.context.output@1.0.0"]').count(),0)
  await picker().getByRole('textbox').fill('不存在的-synthetic-fixture-search')
  await picker().getByText('没有同时匹配两端的节点，原连线未改变').waitFor()
  assert.equal(await picker().locator('[data-insert-ref]').count(),0)
  await page.keyboard.press('Escape');await picker().waitFor({state:'hidden'})
  assert.equal(await disk(),initial)
  assert.equal(actions.filter(a=>a==='edit').length,0)
  const candidate=await openEdge(true)
  await expect(only).toHaveAttribute('aria-pressed','false')
  await only.click();await expect(picker().getByRole('textbox')).toBeFocused()
  const saved=await receipt('edit',()=>picker().getByRole('textbox').press('Enter'))
  assert.equal(saved.request.revision,candidate.state.revision)
  assert.equal(actions.filter(a=>a==='edit').length,1)
  const ops=saved.request.operations
  assert.equal(ops.length,4)
  assert.deepEqual(ops.find(op=>op.kind==='disconnect'),{kind:'disconnect',...edge})
  assert.ok(ops.filter(op=>op.kind==='connect').every(op=>op.replace===false))
  const graph=saved.state.graph, middle=graph.nodes.find(n=>n.ref===ref)?.id
  assert.ok(middle)
  assert.deepEqual(new Set(graph.edges.map(e=>JSON.stringify([e.source,e.output,e.target,e.input]))),new Set([
    ['src','scene','sibling','scene'],['src','scene',middle,'scene'],[middle,'scene','dst','scene']].map(e=>JSON.stringify(e))))
  assert.deepEqual(JSON.parse(await disk()).graph,graph)
  await page.reload();await openBlank()
  assert.deepEqual((await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())).state.graph,original)
  assert.deepEqual((await receipt('redo',()=>page.getByRole('button',{name:'重做',exact:true}).click())).state.graph,graph)
  await receipt('undo',()=>page.getByRole('button',{name:'撤销',exact:true}).click())
  const stale=await openEdge()
  const token=await page.locator('meta[name="studio-session"]').getAttribute('content')
  const changed=await page.request.post(new URL('/api/authoring',url).href,{
    headers:{Origin:new URL(url).origin,'X-Studio-Session':token},data:{api:1,action:'edit',workspace:'maya-blank',
    revision:stale.state.revision,operations:[{kind:'move',id:'sibling',x:590,y:284}]}})
  assert.equal(changed.status(),200,await changed.text())
  const external=await disk()
  const nBefore=actions.filter(a=>a==='edit').length
  await receipt('insert-preview',()=>option().click(),409)
  await expect(page.getByRole('button',{name:'刷新模块库'})).toBeEnabled()
  assert.equal(actions.filter(a=>a==='edit').length,nBefore,'stale read-only preview must prevent edit')
  assert.equal(await disk(),external)
  assert.deepEqual(JSON.parse(external).graph.edges,original.edges)
  assert.deepEqual(errors,[])
  console.log('PASS: real SVG double/right click; typed chooser/cancel; one CAS; fanout, undo/redo/reload; competing editor preserves wire.')
}finally{
  if(browser)await browser.close()
  if(server && server.exitCode===null && server.signalCode===null){const done=once(server,'exit');server.kill();await done.catch(()=>{})}
  await rm(temp,{recursive:true,force:true})
}
