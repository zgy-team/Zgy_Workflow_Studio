// Real Chromium -> authenticated HTTP authoring -> explicit scene-report confirmation.
// Without Blender, exercise preview and abandon only; never claim native export.
// ZGY_TEST_BLENDER is a trusted absolute executable path, supplied only to the server.
import assert from 'node:assert/strict'
import {spawn, spawnSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {once} from 'node:events'
import {mkdtemp, mkdir, readFile, readdir, rm, writeFile, chmod} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join,isAbsolute} from 'node:path'
import {fileURLToPath} from 'node:url'
import {chromium} from '@playwright/test'

const timing=process.argv.includes('--timing')
const transform=process.argv.includes('--transform')
assert.ok(!(transform && timing),'Select only one report')
const workspace=transform?'blender-transforms':timing?'blender-timing':'blender-report'
const native=process.env.ZGY_TEST_BLENDER
if(native)assert.ok(isAbsolute(native),'ZGY_TEST_BLENDER must be absolute')
const root=fileURLToPath(new URL('../../../', import.meta.url))
const tmp=await mkdtemp(join(tmpdir(),'zgy-web-run-ui-'))
const src=join(tmp,'src'), out=join(tmp,'out'), drafts=join(tmp,'drafts'), scene=join(src,'shot.blend')
const hash=async p=>createHash('sha256').update(await readFile(p)).digest('hex')
const blender=native || join(tmp,process.platform==='win32'?'blender.exe':'blender')
let server,browser
try {
  await Promise.all([mkdir(src),mkdir(out)])
  if(native){
  const fixture=spawnSync(blender,['--background','--factory-startup','--disable-autoexec','--threads','1',
    '--python-exit-code','17','--python-expr',
    "import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='ReportMesh'; bpy.ops.object.camera_add(); bpy.context.object.name='ReportCamera'; s=bpy.context.scene; s.frame_start=101; s.frame_end=104; s.render.fps=30; bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])",
    '--',scene],{cwd:tmp,env:{...process.env,BLENDER_USER_CONFIG:join(tmp,'cfg'),BLENDER_USER_SCRIPTS:join(tmp,'scripts'),BLENDER_USER_DATAFILES:join(tmp,'data')},encoding:'utf8',timeout:90000})
  assert.equal(fixture.status,0,fixture.stdout+'\n'+fixture.stderr)
  }else{await writeFile(blender,'preflight only - not a native executable');await chmod(blender,0o700);await writeFile(scene,'synthetic preflight only')}
  const before=await hash(scene)
  server=spawn(process.env.STUDIO_PYTHON||'python',['-B','launch_web_studio.py','--no-browser','--authoring','--draft-directory',drafts,
    '--execution','--execution-source-root',src,'--execution-output-root',out,'--blender-program',blender],
    {cwd:root,stdio:['ignore','pipe','pipe']})
  const url=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(new Error('Timed out starting Web Studio')),10000)
    server.stdout.on('data',b=>{const u=String(b).match(/http:\/\/127\.0\.0\.1:\d+\//);if(u){clearTimeout(timer);resolve(u[0])}})
    server.once('exit',code=>{clearTimeout(timer);reject(new Error('Server exited '+code))})
  })
  browser=await chromium.launch({headless:true,...(process.env.STUDIO_BROWSER_EXECUTABLE?{executablePath:process.env.STUDIO_BROWSER_EXECUTABLE}:process.env.STUDIO_BROWSER_CHANNEL?{channel:process.env.STUDIO_BROWSER_CHANNEL}:{})})
  const page=await browser.newPage({viewport:{width:1440,height:900}})
  const errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(12000)
  await page.goto(url)
  // Exercise the real draft API for fixture setup, not a mock of Vue or execution.
  await page.evaluate(async ({scene,out,workspace})=>{
    const token=document.querySelector('meta[name="studio-session"]').content
    const call=async p=>{
      const r=await fetch('/api/authoring',{method:'POST',headers:{'Content-Type':'application/json','X-Studio-Session':token},body:JSON.stringify({api:1,workspace,...p})})
      const result=await r.json()
      if(!r.ok)throw Error(JSON.stringify(result))
      return result
    }
    const state=await call({action:'load'})
    await call({action:'edit',revision:state.revision,operations:[
      {kind:'params',id:'source',values:{source:scene}},
      {kind:'params',id:'output',values:{directory:out,name:'ui'}},
      ...(workspace==='blender-transforms'?[{kind:'params',id:'selection',values:{targets:['ReportMesh']}},{kind:'params',id:'frames',values:{frames:[101,103]}}]:[])
    ]})
  },{scene,out,workspace})
  await page.locator('.topbar').getByRole('combobox').first().click()
  await page.getByRole('option',{name:'Blender',exact:true}).click()
  await page.waitForFunction(()=>document.querySelector('.canvas-toolbar small')?.textContent==='BLENDER')
  await page.locator('.templates').getByRole('button',{name:transform?'对象变换采样':timing?'动画范围检查':'场景检查报告'}).click()
  await page.getByRole('button',{name:'后台运行',exact:true}).click()
  await page.getByTestId('run-prepare').click()
  await page.getByTestId('run-start').waitFor()
  assert.deepEqual(await readdir(out),[],'Previewing must not write JSON')
  assert.match(await page.locator('.local-run .confirm').innerText(),/\.json/)
  let starts=0
  page.on('request',r=>{if(r.url().endsWith('/api/execution')&&r.postDataJSON()?.action==='start')starts++})
  assert.equal(starts,0)
  await page.getByRole('button',{name:'放弃',exact:true}).click()
  await page.getByTestId('run-start').waitFor({state:'detached'})
  assert.deepEqual(await readdir(out),[],'Abandoning approval must not write report')
  assert.equal(starts,0)
  if(native){
    await page.getByTestId('run-prepare').click()
    await page.getByTestId('run-start').click()
    await page.getByRole('button',{name:'返回画布',exact:true}).click()
    await page.getByRole('button',{name:'后台运行',exact:true}).click()
    await page.locator('[data-testid="run-status"][data-state="succeeded"]').waitFor({timeout:100000})
    assert.equal(starts,1)
    const files=await readdir(out)
    assert.equal(files.length,1)
    assert.match(files[0],/\.json$/)
    assert.ok((await page.getByTestId('run-output').allTextContents()).some(t=>t.includes(files[0])))
    const report=JSON.parse(await readFile(join(out,files[0]),'utf8'))
    if(!transform)assert.equal(report.fps,30)
    if(transform){
      assert.deepEqual(report.targets,['ReportMesh'])
      assert.deepEqual([report.first_frame,report.last_frame],[101,103])
      assert.equal(report.samples.length,3)
      for(const row of report.samples){assert.equal(row.length,1);assert.deepEqual(row[0].channels.translate,[0,0,0])}
    }else if(timing){
      assert.deepEqual(report.playback_range,[101,104])
      assert.equal(report.requested_range,null)
      assert.equal(report.animation_extent,null)
      assert.equal(report.advisory_only,true)
    }else{
    assert.deepEqual(report.timeline.saved,{minTime:101,maxTime:104})
    assert.deepEqual(report.meshes.names,['ReportMesh'])
    assert.deepEqual(report.cameras.names,['ReportCamera'])
    }
    const artifact=join(out,files[0])
    const original=await readFile(artifact)
    const expected=transform ? {'采样范围':'101 至 103','对象数':'1','对象帧样本':'3'}
      : timing ? {'帧率（FPS）':'30','播放范围':'101 至 104','Action 局部范围（非 NLA 场景时间）':'未确定','动画源数量':String(report.animation_sources)}
      : {'帧率（FPS）':'30','已保存播放范围':'101 至 104','网格数量':'1','相机数量':'1'}
    const checkSummary=async scope=>{
      await scope.getByTestId('report-preview').click()
      const summary=scope.getByTestId('report-summary')
      await summary.waitFor()
      const rows=await summary.evaluate(el=>Object.fromEntries(
        Array.from(el.querySelectorAll('dt'),dt=>[dt.textContent,dt.nextElementSibling.textContent])))
      for(const [label,value] of Object.entries(expected))assert.equal(rows[label],value,label)
    }
    await checkSummary(page)
    await page.getByTestId('run-history-toggle').click()
    const item=page.getByTestId('run-history-item')
    await item.waitFor()
    assert.equal(await item.count(),1)
    const runId=await item.getAttribute('data-run-id')
    await item.click()
    const detail=page.getByTestId('run-history-detail')
    await checkSummary(detail)
    assert.deepEqual(await readFile(artifact),original)
    const proof=join(drafts,'.execution',runId,'report-preview.json')
    const savedProof=await readFile(proof)
    await rm(proof)
    await detail.getByTestId('report-preview').click()
    await detail.getByRole('alert').waitFor()
    assert.equal(await detail.getByTestId('report-summary').count(),0)
    await writeFile(proof,savedProof)
    await checkSummary(detail)
    await writeFile(artifact,Buffer.concat([original,Buffer.from(' ')]))
    await detail.getByTestId('report-preview').click()
    await detail.getByRole('alert').waitFor()
    assert.equal(await detail.getByTestId('report-summary').count(),0)
    assert.equal(starts,1)
    assert.equal(await item.count(),1)
    assert.deepEqual(await readFile(artifact),Buffer.concat([original,Buffer.from(' ')]))
  }
  assert.equal(await hash(scene),before)
  assert.deepEqual(errors,[])
  console.log(workspace,native?'PASS Chromium + actual Blender: verified report, explicit start, no replay, source unchanged':'PASS Chromium: report JSON preview and abandoned approval; native export not tested')
} finally {
  if(browser)await browser.close()
  if(server && server.exitCode===null && server.signalCode===null){
    const exit=once(server,'exit');server.kill();await exit
  }
  await rm(tmp,{recursive:true,force:true})
}
