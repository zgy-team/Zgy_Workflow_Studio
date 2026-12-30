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
const meshBudget=process.argv.includes('--mesh-budget')
const meshTopology=process.argv.includes('--mesh-topology')
const meshMaterial=process.argv.includes('--mesh-material')
const skinCoverage=process.argv.includes('--skin-coverage')
const armatureAction=process.argv.includes('--armature-action')
const meshReport=meshBudget||meshTopology||meshMaterial||skinCoverage||armatureAction
assert.ok([transform,timing,meshBudget,meshTopology,meshMaterial,skinCoverage,armatureAction].filter(Boolean).length<=1,'Select only one report')
const workspace=transform||meshReport?'blender-transforms':timing?'blender-timing':'blender-report'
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
    armatureAction?"import bpy,sys;assert bpy.app.version[:2]==(4,3),'Legacy Action fixture requires Blender 4.3';sys.path.insert(0,sys.argv[-2]);from armature_action_native_smoke import make_fixture;make_fixture();bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])":
    skinCoverage?"import bpy,sys;sys.path.insert(0,sys.argv[-2]);from skin_coverage_native_smoke import make_fixture;make_fixture();bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])":
    "import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True); " + (meshMaterial?
        "bpy.ops.mesh.primitive_cube_add();a=bpy.context.object;a.name='ReportMesh';m=a.data;m.materials.append(bpy.data.materials.new('Base'));m.materials.append(None);m.materials.append(bpy.data.materials.new('Unused'));[setattr(p,'material_index',i) for p,i in zip(m.polygons,(0,0,1,1,7,0))];"
        : meshTopology?
        "m=bpy.data.meshes.new('CornerIncidence');m.from_pydata([(0,0,0),(1,0,0),(0,1,0),(0,-1,0),(0,0,1),(2,0,0),(3,0,0),(4,0,0)],[(0,1),(1,2),(2,0),(0,3),(3,1),(1,4),(4,0),(5,6)],[(0,1,2),(1,0,3),(0,1,4)]);m.update();a=bpy.data.objects.new('ReportMesh',m);bpy.context.scene.collection.objects.link(a);"
        : "bpy.ops.mesh.primitive_cube_add(); a=bpy.context.object; a.name='ReportMesh'; ") +
        (meshReport?"a.modifiers.new('Subdiv','SUBSURF');b=a.copy();b.name='ReportMeshShared';bpy.context.scene.collection.objects.link(b); ":"")+
        (meshMaterial?"b.material_slots[0].link='OBJECT';b.material_slots[0].material=None;b.material_slots[1].link='OBJECT';b.material_slots[1].material=bpy.data.materials.new('Override');bpy.ops.mesh.primitive_cube_add();c=bpy.context.object;c.name='NoMaterial';c.data.polygons[0].material_index=2;":"")+
        " bpy.ops.object.camera_add(); bpy.context.object.name='ReportCamera'; s=bpy.context.scene; s.frame_start=101; s.frame_end=104; s.render.fps=30; bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])",
    '--',...(skinCoverage||armatureAction?[join(root,'tests')]:[]),scene],{cwd:tmp,env:{...process.env,BLENDER_USER_CONFIG:join(tmp,'cfg'),BLENDER_USER_SCRIPTS:join(tmp,'scripts'),BLENDER_USER_DATAFILES:join(tmp,'data')},encoding:'utf8',timeout:90000})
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
  await page.evaluate(async ({scene,out,workspace,meshReport,meshTopology,meshMaterial,skinCoverage,armatureAction})=>{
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
      ...(workspace==='blender-transforms'?[{kind:'params',id:'selection',values:{targets:armatureAction?['RigA','RigB','NoAnimation','NoAction','EmptyAction']:skinCoverage?['SkinA','SkinB','Unskinned','Multi','Disabled','Missing','Envelope','MaskBinding','NoDeform']:meshMaterial?['ReportMesh','ReportMeshShared','NoMaterial']:meshReport?['ReportMesh','ReportMeshShared']:['ReportMesh']}},...(meshReport?[
        {kind:'remove',id:'result'},{kind:'remove',id:'frames'},
        {kind:'add',id:'result',ref:armatureAction?'builtin.blender.inspect.armature-action@1.0.0':skinCoverage?'builtin.blender.inspect.skin-coverage@1.0.0':meshMaterial?'builtin.blender.inspect.mesh-material@1.0.0':meshTopology?'builtin.blender.inspect.mesh-topology@1.0.0':'builtin.blender.inspect.mesh-budget@1.0.0',params:{},x:630,y:80},
        ...[['source','scene'],['output','destination'],['selection','selection']].map(([source,port])=>({kind:'connect',source,target:'result',output:port,input:port,replace:false}))
      ]:[{kind:'params',id:'frames',values:{frames:[101,103]}}])]:[])
    ]})
  },{scene,out,workspace,meshReport,meshTopology,meshMaterial,skinCoverage,armatureAction})
  await page.locator('.topbar').getByRole('combobox').first().click()
  await page.getByRole('option',{name:'Blender',exact:true}).click()
  await page.waitForFunction(()=>document.querySelector('.canvas-toolbar small')?.textContent==='BLENDER')
  await page.locator('.templates').getByRole('button',{name:transform||meshReport?'对象变换采样':timing?'动画范围检查':'场景检查报告'}).click()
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
    if(!transform&&!meshReport)assert.equal(report.fps,30)
    if(armatureAction){
      assert.equal(report.armature_object_count,5);assert.equal(report.applicable_objects,3);assert.equal(report.advisory_only,true)
      assert.deepEqual(report.status_counts,{applicable:3,no_animation_data:1,no_active_action:1,unsupported_action_model:0})
      assert.deepEqual(report.applicable_totals,{action_curves:18,action_points:28,other_curves:6,invalid_index_curves:2,keyed_bones:3,keyed_deform_bones:2,transform_keyframes:13,transform_samples:3})
      assert.equal(report.objects[0].action,report.objects[1].action)
      assert.notEqual(report.objects[0].armature,report.objects[1].armature)
    }else if(skinCoverage){
      assert.equal(report.mesh_object_count,9);assert.equal(report.applicable_objects,2);assert.equal(report.advisory_only,true)
      assert.deepEqual(report.status_counts,{applicable:2,no_armature_modifier:1,multiple_armature_modifiers:1,disabled_armature_modifier:1,missing_armature_target:1,unsupported_binding_mode:2,no_deform_bones:1})
      assert.deepEqual(report.applicable_totals,{vertices:12,armature_bones:8,deform_bones:6,vertex_groups:12,matched_deform_groups:6,weight_entries:22,positive_deform_entries:10,zero_positive_vertices:7,sum_outside_tolerance_vertices:2,over_four_vertices:1})
      assert.equal(report.objects[0].mesh,report.objects[1].mesh)
      assert.notEqual(report.objects[0].armature,report.objects[1].armature)
    }else if(meshMaterial){
      assert.equal(report.mesh_object_count,3);assert.equal(report.advisory_only,true)
      assert.deepEqual(report.object_material_totals,{polygons:18,assigned_faces:5,empty_slot_faces:5,no_slot_faces:5,out_of_range_faces:3,slots:6,empty_slots:2,unused_slots:2,object_link_slots:2})
      assert.equal(report.objects[0].mesh,report.objects[1].mesh)
      assert.deepEqual(report.objects[1].slots[0],{link:'OBJECT',material:null,faces:3})
    }else if(meshTopology){
      assert.equal(report.mesh_object_count,2);assert.equal(report.unique_mesh_count,1);assert.equal(report.advisory_only,true)
      assert.deepEqual(report.unique_topology_totals,{vertices:8,edges:8,face_corners:9,isolated_vertices:1,unused_edges:1,one_corner_edges:6,two_corner_edges:0,excess_corner_edges:1})
    }else if(meshBudget){
      assert.equal(report.mesh_object_count,2);assert.equal(report.unique_mesh_count,1)
      assert.equal(report.object_geometry_totals.vertices,16);assert.equal(report.unique_geometry_totals.vertices,8)
      assert.equal(report.object_geometry_totals.polygons,12);assert.equal(report.unique_geometry_totals.polygons,6)
    }else if(transform){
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
    const expected=armatureAction ? {'统计范围':'Blender 4.3 活动 Action 已存骨骼变换键（非求值）','骨架对象数':'5','适用对象数':'3','无动画数据对象数':'1','无活动 Action 对象数':'1','不支持的 Action 模式对象数':'0','有变换键骨骼数（按对象）':'3','有变换键变形骨骼数（按对象）':'2','变换关键帧点数':'13','变换采样点数（非关键帧）':'3','其他路径曲线数':'6','无效分量索引曲线数':'2','NLA 轨道数（不求值）':'1','驱动数（不求值）':'1','约束数（不求值）':'1','位置有键骨骼数':'2','欧拉旋转有键骨骼数':'1','四元数旋转有键骨骼数':'2','轴角旋转有键骨骼数':'0','缩放有键骨骼数':'0'}
      : skinCoverage ? {'统计范围':'基础顶点变形骨骼正权重（非求值）','网格对象数':'9','适用对象数':'2','不适用对象数':'7','适用对象顶点数':'12','零正权重覆盖顶点数':'7','权重和偏离 1 的已覆盖顶点数（待检查）':'2','超过 4 个正权重影响的顶点数（参考）':'1','无骨架修改器对象数':'1','多骨架修改器对象数':'1','骨架修改器未同时启用对象数':'1','缺失骨架目标对象数':'1','其他绑定模式对象数':'2','无变形骨骼对象数':'1'}
      : meshMaterial ? {'统计范围':'基础面、按对象有效材质槽（非求值）','网格对象数':'3','对象多边形总数':'18','有效非空材质面数':'5','指向空槽的面数':'5','无槽默认索引的面数（可合法）':'5','越界索引面数（待检查）':'3','空材质槽数':'2','未使用槽数':'2','对象级材质槽数':'2'}
      : meshTopology ? {'统计范围':'基础网格，仅连接参考（非完整流形）','网格对象数':'2','独立网格数据数':'1','孤立顶点数':'1','未被面角引用的边':'1','单面角引用的边（边界）':'6','双面角引用的边':'0','三次及以上面角引用的边（待检查）':'1'}
      : meshBudget ? {'统计范围':'基础网格（非求值或实际导出）','网格对象数':'2','独立网格数据数':'1','对象顶点总数':'16','共享数据去重后顶点数':'8','对象多边形总数':'12','共享数据去重后多边形数':'6'}
      : transform ? {'采样范围':'101 至 103','对象数':'1','对象帧样本':'3'}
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
    if(meshReport){
      for(const data of [Buffer.alloc(0),Buffer.alloc(256*1024+1,32)]){
        await writeFile(artifact,data)
        await detail.getByTestId('report-preview').click()
        await detail.getByRole('alert').waitFor()
        assert.equal(await detail.getByTestId('report-summary').count(),0)
        assert.deepEqual(await readFile(artifact),data)
      }
      await writeFile(artifact,Buffer.concat([original,Buffer.from(' ')]))
    }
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
