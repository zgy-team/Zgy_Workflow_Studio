import sys, types, importlib.util, tempfile, pathlib, re, fnmatch, zipfile, unittest
from unittest.mock import patch
maya=types.ModuleType('maya'); maya.cmds=types.ModuleType('maya.cmds'); maya.mel=types.ModuleType('maya.mel'); maya.mel.eval=lambda s:24
sys.modules.update({'maya':maya,'maya.cmds':maya.cmds,'maya.mel':maya.mel})
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from abc_hair_exporter import core as exp
class Fake:
 def __init__(self):
  self.nodes={}; self.meta={};self.layers={};self.events=[];self.keys=[];self.t=7;self.min=1;self.max=120;self.ast=1;self.aet=120;self.fbx_start=1;self.fbx_end=120;self.i=0;self.fail_abc=False;self.fail_bake=False;self.fail_prepare=False;self.empty_abc=False;self.sel=[]
  for n,kind in [('Geometry','transform'),('FKHead_M','joint'),('ctrl','transform'),('BaseAnimation','animLayer')]:self.add(n,kind)
 def add(self,n,k):
  self.i+=1;self.nodes[n]=(k,'uid'+str(self.i));
  if k=='animLayer':self.layers[n]={'selected':n=='BaseAnimation','preferred':n=='BaseAnimation','attrs':[], 'mute':False, 'override':False, 'values':{}}
  return n
 def ls(self,*a,**kw):
  if kw.get('selection'):return self.sel[:]
  names=list(self.nodes)
  if a: names=[n for n in names if fnmatch.fnmatch(n,a[0]) or self.nodes[n][1]==a[0]]
  if kw.get('type'):names=[n for n in names if self.nodes[n][0]==kw['type']]
  return [self.nodes[n][1] for n in names] if kw.get('uuid') else names
 def objExists(self,n):return n.split('.')[0] in self.nodes
 def nodeType(self,n):return self.nodes[n][0]
 def referenceQuery(self,*a,**kw):return False
 def fileInfo(self,*a,**kw):
  if kw.get('query'):return [self.meta[a[0]]] if a[0] in self.meta else []
  if 'remove' in kw:self.meta.pop(kw['remove'],None)
  else:self.meta[a[0]]=a[1]
 def delete(self,n):
  self.events.append(('delete',n));self.nodes.pop(n);self.layers.pop(n,None)
  if n+'Shape' in self.nodes:self.nodes.pop(n+'Shape')
 def animLayer(self,n,**kw):
  if kw.get('query'):
   if kw.get('children'):return []
   return self.layers[n][next(k for k in ('selected','preferred','mute') if k in kw)]
  if kw.get('edit'):
   if 'attribute' in kw:self.layers[n]['attrs'].append(kw['attribute'])
   for k in ('selected','preferred','mute'):
    if k in kw:self.layers[n][k]=kw[k]
   return n
  self.add(n,'animLayer');self.layers[n]['override']=kw.get('override',False);return n
 def listAttr(self,n,**kw):return ['translateX','scaleX','visibility','customSpace']
 def connectionInfo(self,plug,**kw):return False
 def dgdirty(self,*nodes,**kw):pass
 def getAttr(self,plug,**kw):
  if kw.get('lock'):return False
  if kw.get('settable'):return True
  for layer in reversed(list(self.layers.values())):
   if layer['override'] and not layer['mute'] and plug in layer['values'] and not getattr(self,'ignore_pose',False):return layer['values'][plug]
  return 5
 def attributeQuery(self,attr,**kw):return [3 if attr=='customSpace' else 1 if attr in ('scaleX','visibility') else 0] if kw.get('listDefault') else 'double'
 def setKeyframe(self,plug,**kw):
  if kw.get('animLayer'):assert plug in self.layers[kw['animLayer']]['attrs']
  if kw.get('animLayer'):self.layers[kw['animLayer']]['values'][plug]=kw['value']
  self.keys.append((plug,kw));return 1
 def keyTangent(self,*a,**kw):pass
 def currentTime(self,*a,**kw):
  if kw.get('query'):return self.t
  self.t=a[0]
  if self.fail_prepare and self.t== -19:raise RuntimeError('prep fail')
 def playbackOptions(self,**kw):
  fields={'minTime':'min','maxTime':'max','animationStartTime':'ast','animationEndTime':'aet'}
  if kw.get('query'):return next(getattr(self,v) for k,v in fields.items() if kw.get(k))
  for k,v in fields.items():
   if k in kw:setattr(self,v,kw[k])
 def mel_eval(self,command):
  if command=='currentTimeUnitToFPS':return 24
  name,flag,*args=command.rstrip(';').split()
  attr={'FBXExportBakeComplexStart':'fbx_start','FBXExportBakeComplexEnd':'fbx_end'}[name]
  if flag=='-q':return getattr(self,attr)
  assert flag=='-v';setattr(self,attr,int(args[0]))
 def pluginInfo(self,*a,**kw):return True
 def loadPlugin(self,*a,**kw):pass
 def refresh(self,**kw):self.events.append(('refresh',self.t))
 def AbcExport(self,**kw):
  self.events.append(('abc',kw['j']))
  if self.fail_abc:raise RuntimeError('abc fail')
  if not self.empty_abc:pathlib.Path(re.search(r'-file "([^"]+)"',kw['j'])[1]).write_bytes(b'ABC')
 def file(self,*a,**kw):
  if kw.get('query'):return '/scene/shot.ma'
  self.events.append(('fbx',kw,(self.min,self.max,self.ast,self.aet,self.fbx_start,self.fbx_end)));pathlib.Path(a[0]).write_bytes(b'FBX')
 def warning(self,s):self.events.append(('warning',s))
 def polyCube(self,**kw):
  n=kw['name'];self.events.append(('create_pose',self.t,self.getAttr('ctrl.translateX'),self.getAttr('ctrl.customSpace')));self.add(n,'transform');self.add(n+'Shape','mesh');return [n,'history']
 def listRelatives(self,n,**kw):return [n+'Shape'] if kw.get('shapes') and n+'Shape' in self.nodes else []
 def listConnections(self,*a,**kw):return []
 def setAttr(self,*a,**kw):pass
 def makeIdentity(self,*a,**kw):self.events.append(('freeze',a,self.getAttr('ctrl.translateX')))
 def parentConstraint(self,*a,**kw):
  n='constraint'+str(self.i+1);self.add(n,'parentConstraint');self.events.append(('constraint',kw['mo'],self.getAttr('ctrl.translateX')));return [n]
 def rename(self,n,new):
  new=new.replace('#','1');self.nodes[new]=self.nodes.pop(n)
  if n+'Shape' in self.nodes:self.nodes[new+'Shape']=self.nodes.pop(n+'Shape')
  return new
 def select(self,n,**kw):self.sel=[n]
 def bakeResults(self,*a,**kw):
  self.events.append(('bake',kw,self.getAttr('ctrl.translateX'),self.layers.get('_PreRoll_Temp',{}).get('mute')))
  if self.fail_bake:raise RuntimeError('bake fail')
class Tests(unittest.TestCase):
 def setUp(self):self.f=Fake();exp.cmds=self.f;exp.mel.eval=self.f.mel_eval;self.tmp=tempfile.TemporaryDirectory();self.d=pathlib.Path(self.tmp.name)
 def tearDown(self):self.tmp.cleanup()
 def run_exp(self,**kw):
  if kw.get('enable_hair_ctrl'):kw.setdefault('controllers',['ctrl'])
  return exp.export_group_to_abc(group_name='Geometry',output_dir=str(self.d),add_timestamp=False,**kw)
 def test_basic(self):
  result=self.run_exp();self.assertEqual([pathlib.Path(p).name if p else None for p in result],['shot.zip','shot.abc','shot_info.txt',None]);self.assertIn('-frameRange 1 120',self.f.events[1][1]);self.assertTrue((self.d/'shot.abc').is_file())
 def test_full(self):
  result=self.run_exp(enable_pre_roll=True,controllers=['ctrl'],enable_hair_ctrl=True,hair_cleanup=True,hair_zero_preframe=True,restore_timeline_after=True)
  self.assertEqual([pathlib.Path(p).name for p in result],['shot.zip','shot.abc','shot_info.txt','shot_hair_contrl.fbx']);events=self.f.events;abc=next(i for i,e in enumerate(events) if e[0]=='abc');bake=next(i for i,e in enumerate(events) if e[0]=='bake');fbx=next(i for i,e in enumerate(events) if e[0]=='fbx');self.assertLess(abc,bake);self.assertLess(bake,fbx);self.assertIn('-frameRange -19 120',events[abc][1]);self.assertEqual(events[bake][1]['time'],(1,120));self.assertTrue(all(k[1].get('animLayer') in ('_PreRoll_Temp','_HairPose_Temp') for k in self.f.keys if k[0].startswith('ctrl.')));self.assertTrue(any(k[1]['time']==0 and k[0]=='hair_contrl.scaleX' and k[1]['value']==1 for k in self.f.keys));self.assertNotIn('_PreRoll_Temp',self.f.nodes);self.assertNotIn('hair_contrl',self.f.nodes);self.assertEqual((self.f.min,self.f.max,self.f.t),(1,120,7));self.assertEqual(zipfile.ZipFile(result[0]).namelist(),['shot.abc','shot_info.txt','shot_hair_contrl.fbx'])
 def test_abc_failure(self):
  (self.d/'shot.abc').write_bytes(b'old');self.f.fail_abc=True;self.assertIsNone(self.run_exp(enable_pre_roll=True,controllers=['ctrl']));self.assertEqual((self.d/'shot.abc').read_bytes(),b'old');self.assertNotIn('_PreRoll_Temp',self.f.nodes);self.assertEqual(self.f.min,1);self.assertFalse(exp._PIPELINE_RUNNING)
 def test_missing_new_file(self):
  (self.d/'shot.abc').write_bytes(b'old');self.f.empty_abc=True;self.assertIsNone(self.run_exp());self.assertEqual((self.d/'shot.abc').read_bytes(),b'old')
 def test_hair_failure(self):
  self.f.fail_bake=True;r=self.run_exp(enable_hair_ctrl=True);self.assertIsNotNone(r[1]);self.assertIsNone(r[3]);self.assertFalse(any(k=='parentConstraint' for k,_ in self.f.nodes.values()));self.assertNotIn('hair_contrl',self.f.nodes)
 def test_collisions(self):
  self.f.add('hair_contrl','transform');self.f.add('_PreRoll_Temp','animLayer');r=self.run_exp(enable_pre_roll=True,controllers=['ctrl'],enable_hair_ctrl=True);self.assertIsNone(r[3]);self.assertIn('_PreRoll_Temp',self.f.nodes);self.assertIn('hair_contrl',self.f.nodes);self.assertNotIn('_PreRoll_Temp1',self.f.nodes)
 def test_prepare_failure(self):
  self.f.fail_prepare=True;self.assertIsNone(self.run_exp(enable_pre_roll=True,controllers=['ctrl']));self.assertNotIn('_PreRoll_Temp',self.f.nodes);self.assertEqual((self.f.min,self.f.t),(1,7))
 def test_keep_then_replace(self):
  self.run_exp(enable_pre_roll=True,controllers=['ctrl'],keep_pre_roll_layer=True,restore_timeline_after=True);uid=self.f.nodes['_PreRoll_Temp'][1];self.run_exp(enable_pre_roll=True,controllers=['ctrl'],keep_pre_roll_layer=True,restore_timeline_after=True);self.assertNotEqual(uid,self.f.nodes['_PreRoll_Temp'][1]);self.assertEqual(len([n for n in self.f.nodes if n.startswith('_PreRoll_Temp')]),1)
 def test_no_zip(self):self.assertIsNone(self.run_exp(enable_zip=False)[0]);self.assertFalse((self.d/'shot.zip').exists())
 def test_invalid_range(self):self.assertIsNone(self.run_exp(use_auto_timeline=False,manual_start=10,manual_end=5));self.assertFalse(exp._PIPELINE_RUNNING)
class FbxPathTests(unittest.TestCase):
 setUp=Tests.setUp
 tearDown=Tests.tearDown
 run_exp=Tests.run_exp
 def test_fbx_normal_filename(self):
  seen=[]
  original=self.f.file
  def file(*a,**kw):
   if kw.get('query'):return original(*a,**kw)
   seen.append(pathlib.Path(a[0]));return original(*a,**kw)
  self.f.file=file
  self.f.add('hair_contrl','transform')
  out=exp.export_hair_contrl_fbx('hair_contrl',str(self.d),'开心.010')
  self.assertEqual(pathlib.Path(out).name,'开心.010_hair_contrl.fbx')
  self.assertEqual(seen[0].name,'hair_contrl.fbx')
  self.assertFalse(seen[0].parent.name.startswith('.'))
  self.assertFalse(seen[0].parent.exists())
 def test_fbx_fallback(self):
  seen=[];original=self.f.file
  def file(*a,**kw):
   if kw.get('query'):return original(*a,**kw)
   seen.append(pathlib.Path(a[0]))
   if len(seen)==1:return None
   return original(*a,**kw)
  self.f.file=file
  self.f.add('hair_contrl','transform')
  target=self.d/'开心.010_hair_contrl.fbx';target.write_bytes(b'old')
  out=exp.export_hair_contrl_fbx('hair_contrl',str(self.d),'开心.010')
  self.assertEqual(pathlib.Path(out),target)
  self.assertEqual(target.read_bytes(),b'FBX')
  self.assertEqual(len(seen),2)
  self.assertEqual(seen[0].parent.parent,self.d)
  self.assertNotEqual(seen[1].parent.parent,self.d)
  self.assertTrue(all(not p.parent.exists() for p in seen))
 def test_fbx_total_failure_preserves_cube_and_old_file(self):
  original=self.f.file
  def file(*a,**kw):
   if kw.get('query'):return original(*a,**kw)
   pathlib.Path(a[0]).write_bytes(b'')
  self.f.file=file
  target=self.d/'shot_hair_contrl.fbx';target.write_bytes(b'old')
  result=self.run_exp(enable_hair_ctrl=True,hair_cleanup=True)
  self.assertIsNone(result[3]);self.assertTrue(pathlib.Path(result[1]).exists())
  self.assertEqual(target.read_bytes(),b'old')
  self.assertIn('hair_contrl',self.f.nodes)
  self.assertFalse(any(k=='parentConstraint' for k,_ in self.f.nodes.values()))
  self.assertEqual(len(list(self.d.glob('abcExp_fbx_*'))),0)

class IndependentExportTests(unittest.TestCase):
 setUp=Tests.setUp
 tearDown=Tests.tearDown
 run_exp=Tests.run_exp
 def test_fbx_only_no_abc_dependency(self):
  self.f.nodes.pop('Geometry'); self.f.fail_abc=True
  r=self.run_exp(enable_abc=False,enable_hair_ctrl=True,enable_pre_roll=True,hair_zero_preframe=True,hair_cleanup=True)
  self.assertIsNotNone(r); self.assertIsNone(r[1]); self.assertTrue(pathlib.Path(r[3]).exists())
  self.assertFalse(any(e[0]=='abc' for e in self.f.events))
  self.assertFalse(any(k.startswith('_PreRoll_Temp') for k in self.f.nodes))
  self.assertEqual(zipfile.ZipFile(r[0]).namelist(),['shot_info.txt','shot_hair_contrl.fbx'])
  txt=pathlib.Path(r[2]).read_text(encoding='utf-8'); self.assertRegex(txt,r'初始姿势\s*: 未开启'); self.assertRegex(txt,r'ABC 文件\s*: 未启用')
 def test_both_off(self):
  self.assertIsNone(self.run_exp(enable_abc=False));self.assertEqual(list(self.d.iterdir()),[])
 def test_no_preroll_range(self):
  self.f.fbx_start=5;self.f.fbx_end=88;self.f.ast=-50;self.f.aet=200
  r=self.run_exp(enable_hair_ctrl=True,hair_zero_preframe=True)
  self.assertTrue(r[3]);self.assertEqual(next(e for e in self.f.events if e[0]=='fbx')[2],(0,120,0,120,0,120))
  self.assertEqual(next(e for e in self.f.events if e[0]=='bake')[1]['time'],(1,120))
  self.assertIn('-frameRange 1 120',next(e for e in self.f.events if e[0]=='abc')[1])
  self.assertTrue(any(k[0]=='hair_contrl.scaleX' and k[1]['time']==0 and k[1]['value']==1 for k in self.f.keys))
  self.assertEqual((self.f.min,self.f.max,self.f.ast,self.f.aet,self.f.fbx_start,self.f.fbx_end),(1,120,-50,200,5,88))
  txt=pathlib.Path(r[2]).read_text(encoding='utf-8');self.assertRegex(txt,r'初始姿势\s*: 未开启');self.assertRegex(txt,r'FBX 导出范围\s*: 0 ~ 120')
 def test_preroll_range_unchanged(self):
  r=self.run_exp(enable_hair_ctrl=True,enable_pre_roll=True,controllers=['ctrl'],hair_zero_preframe=True)
  self.assertTrue(r[3]);self.assertEqual(next(e for e in self.f.events if e[0]=='fbx')[2],(-19,120,-19,120,-19,120))
  self.assertRegex(pathlib.Path(r[2]).read_text(encoding='utf-8'),r'初始姿势\s*: -19')
 def test_fbx_failure_restore(self):
  self.f.fbx_start=2;self.f.fbx_end=77
  original=self.f.file
  def file(*a,**kw):
   if kw.get('query'):return original(*a,**kw)
   raise IOError('write failure')
  self.f.file=file
  self.assertIsNone(self.run_exp(enable_abc=False,enable_hair_ctrl=True,hair_cleanup=True))
  self.assertEqual((self.f.min,self.f.max,self.f.ast,self.f.aet,self.f.fbx_start,self.f.fbx_end),(1,120,1,120,2,77))
  self.assertIn('hair_contrl',self.f.nodes);self.assertEqual(list(self.d.iterdir()),[])
 def test_abc_only_info(self):
  r=self.run_exp();self.assertRegex(pathlib.Path(r[2]).read_text(encoding='utf-8'),r'初始姿势\s*: 未开启')
  self.assertFalse(any(e[0]=='fbx' for e in self.f.events))
 def test_manual_negative_range(self):
  r=self.run_exp(enable_abc=False,enable_hair_ctrl=True,use_auto_timeline=False,manual_start=-10,manual_end=10,hair_zero_preframe=True)
  self.assertTrue(r[3]);self.assertEqual(next(e for e in self.f.events if e[0]=='fbx')[2],(-11,10,-11,10,-11,10))


class BackgroundTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)
        self.f = Fake()
        exp.cmds = self.f
        exp.mel.eval = self.f.mel_eval
        self.f.workspace = lambda *a, **kw: str(self.d)
        self.f.evaluationManager = lambda *a, **kw: ['parallel']
        original_file = self.f.file
        def file(*a, **kw):
            if kw.get('exportAll'):
                self.f.events.append(('snapshot', kw))
                pathlib.Path(a[0]).write_bytes(b'SCENE')
            elif kw.get('open'):
                self.f.events.append(('open', a[0]))
            else:
                return original_file(*a, **kw)
        self.f.file = file
        self.config = dict(group_name='Geometry', use_auto_timeline=True,
            manual_start=None, manual_end=None, output_dir=str(self.d),
            add_timestamp=False, enable_zip=False, enable_abc=True,
            enable_hair_ctrl=False, enable_pre_roll=False, controllers=[])

    def tearDown(self):
        exp._SOURCE_SCENE_NAME = None
        exp._SOURCE_FPS = None
        exp._BACKGROUND_FBX_SETTINGS = None
        exp._BACKGROUND_JOB = None
        self.tmp.cleanup()

    def test_worker_shared_core(self):
        from abc_hair_exporter import worker, core
        import maya
        standalone = types.ModuleType('maya.standalone')
        calls = []
        standalone.initialize = lambda **kw: calls.append('initialize')
        standalone.uninitialize = lambda: calls.append('uninitialize')
        with patch.dict(sys.modules, {'maya.standalone': standalone}), patch.object(maya, 'standalone', standalone, create=True), patch.object(core, '_background_worker', return_value=0) as run:
            self.assertEqual(worker.main([str(self.d/'job.json')]), 0)
            run.assert_called_once_with(str(self.d/'job.json'))
        self.assertEqual(calls, ['initialize', 'uninitialize'])
        self.assertFalse(hasattr(core, '_WORKER_SOURCE'))

    def test_fixed_abc_flags_front_and_worker(self):
        import shlex
        from abc_hair_exporter.abc_config import ABC_JOB_FLAGS
        expected = {'-uvWrite', '-writeColorSets', '-writeFaceSets', '-worldSpace', '-writeUVSets'}
        self.assertEqual(set(ABC_JOB_FLAGS), expected)
        original = self.f.AbcExport
        with patch.object(self.f, 'AbcExport', wraps=original) as command:
            self.assertTrue(exp.export_group_to_abc(**self.config)[1])
            job = exp._prepare_background_job(self.config, str(self.d))
            path = str(self.d/'job.json')
            exp._write_job_json(path, job)
            self.assertEqual(exp._background_worker(path), 0)
            self.assertEqual(command.call_count, 2)
            for call in command.call_args_list:
                self.assertIs(call.kwargs['verbose'], True)
                flags = {v for v in shlex.split(call.kwargs['j']) if v.startswith('-')}
                self.assertEqual(flags, expected | {'-frameRange','-root','-file'})

    def test_ui_uses_shared_core(self):
        from abc_hair_exporter import ui, core
        self.assertIs(ui.core, core)
        with patch.object(core, '_BACKGROUND_JOB', object()):
            self.assertIsNone(ui.show_export_ui())

    def test_background_start_uses_installed_worker(self):
        class Timer:
            def __init__(self):
                self.timeout = types.SimpleNamespace(connect=lambda callback: None)
            def setInterval(self, interval): self.interval = interval
            def start(self): self.started = True
            def stop(self): pass
        qt = types.ModuleType('PySide2')
        qt.QtCore = types.SimpleNamespace(QTimer=Timer)
        fake_proc = types.SimpleNamespace(poll=lambda: None)
        with patch.dict(sys.modules, {'PySide2': qt}), patch.object(exp, '_find_mayapy', return_value='/fake/mayapy'), patch.object(exp.subprocess, 'Popen', return_value=fake_proc) as popen:
            job = exp._BackgroundJob(self.config, lambda *a: None)
            try:
                job.start()
                args = popen.call_args.args[0]
                self.assertEqual(args[:2], ['/fake/mayapy', '-u'])
                self.assertEqual(pathlib.Path(args[2]), pathlib.Path(exp.__file__).with_name('worker.py'))
                self.assertTrue(pathlib.Path(args[2]).is_file())
                self.assertTrue(pathlib.Path(args[3]).is_file())
                self.assertFalse((pathlib.Path(job.directory)/'worker.py').exists())
                self.assertTrue(job.timer.started)
            finally:
                if job.directory:
                    exp.shutil.rmtree(job.directory, ignore_errors=True)

    def test_launcher_calls_package_ui(self):
        import runpy
        import abc_hair_exporter
        launcher = pathlib.Path(exp.__file__).resolve().parents[1]/'launch.py'
        with patch.object(abc_hair_exporter, 'show') as show:
            runpy.run_path(str(launcher))
            show.assert_called_once_with()

    def test_snapshot_and_auto_range(self):
        job = exp._prepare_background_job(self.config, str(self.d))
        self.assertEqual(job['config']['manual_start'], 1)
        self.assertEqual(job['config']['manual_end'], 120)
        self.assertFalse(job['config']['use_auto_timeline'])
        self.assertEqual(job['source_scene'], '/scene/shot.ma')
        self.assertEqual(job['current_time'], 7)
        self.assertTrue(pathlib.Path(job['snapshot']).is_file())
        self.assertTrue(next(e[1] for e in self.f.events if e[0]=='snapshot')['preserveReferences'])
        self.assertEqual(self.f.t, 7)

    def test_worker_result_and_original_name(self):
        job = exp._prepare_background_job(self.config, str(self.d))
        path = str(self.d/'job.json')
        exp._write_job_json(path, job)
        self.assertEqual(exp._background_worker(path), 0)
        result = exp._read_job_json(str(self.d/'result.json'))['result']
        self.assertEqual(pathlib.Path(result[1]).name, 'shot.abc')
        self.assertIn('shot.ma', pathlib.Path(result[2]).read_text(encoding='utf-8'))

    def test_worker_failure(self):
        job = exp._prepare_background_job(self.config, str(self.d))
        path = str(self.d/'job.json')
        exp._write_job_json(path, job)
        self.f.fail_abc = True
        self.assertEqual(exp._background_worker(path), 1)
        self.assertIsNone(exp._read_job_json(str(self.d/'result.json'))['result'])

    def test_poll_success_and_cleanup(self):
        results = []
        job = exp._BackgroundJob(self.config, lambda *a: results.append(a))
        job.directory = str(self.d)
        job.log_path = str(self.d/'export.log')
        job.process = types.SimpleNamespace(poll=lambda: 0, returncode=0)
        job.timer = types.SimpleNamespace(stop=lambda: None)
        for name in ('scene.mb', 'worker.py', 'job.json', 'a.abc', 'export.log'):
            (self.d/name).write_bytes(b'data')
        exp._write_job_json(str(self.d/'result.json'), {'result': [None, str(self.d/'a.abc'), None, None], 'error': ''})
        job.poll()
        self.assertEqual(results[0][0][1], str(self.d/'a.abc'))
        self.assertFalse((self.d/'scene.mb').exists())
        self.assertTrue((self.d/'export.log').exists())


    def test_poll_five_item_csv_result_and_missing_output(self):
        results = []
        job = exp._BackgroundJob(self.config, lambda *a: results.append(a))
        job.directory = str(self.d)
        job.log_path = str(self.d/'export.log')
        job.process = types.SimpleNamespace(poll=lambda: 0, returncode=0)
        job.timer = types.SimpleNamespace(stop=lambda: None)
        names = ('a.abc','a_info.txt','a.fbx','a.csv')
        for name in names:
            (self.d/name).write_bytes(b'data')
        payload = [None] + [str(self.d/name) for name in names]
        exp._write_job_json(str(self.d/'result.json'), {'result':payload,'error':''})
        job.poll()
        self.assertEqual(results[-1][0],payload)
        # Completed monitor callbacks must not fire twice. Validate a separate run.
        job.poll()
        self.assertEqual(len(results),1)
        (self.d/'a.csv').unlink()
        job.finished = False
        job.poll()
        self.assertIsNone(results[-1][0])
        self.assertIn('a.csv',results[-1][1])

    def test_poll_crash(self):
        results = []
        job = exp._BackgroundJob(self.config, lambda *a: results.append(a))
        job.directory = str(self.d)
        job.log_path = str(self.d/'export.log')
        job.process = types.SimpleNamespace(poll=lambda: 9, returncode=9)
        job.timer = types.SimpleNamespace(stop=lambda: None)
        job.poll()
        self.assertIsNone(results[0][0])
        self.assertIn('9', results[0][1])

    def test_running_job_blocks_foreground(self):
        exp._BACKGROUND_JOB = object()
        self.assertIsNone(exp.export_group_to_abc(**self.config))
        self.assertFalse(any(e[0]=='abc' for e in self.f.events))

    def test_fbx_only_snapshot(self):
        config = dict(self.config, enable_abc=False, group_name='', enable_hair_ctrl=True, hair_target='FKHead_M', controllers=['ctrl'])
        with patch.object(exp, '_capture_fbx_settings', return_value={'FBXExportBakeComplexStart': 1}):
            job = exp._prepare_background_job(config, str(self.d))
        self.assertEqual(job['config']['hair_target'], 'FKHead_M')
        self.assertEqual(job['fbx_settings']['FBXExportBakeComplexStart'], 1)



class HairReferencePoseTests(unittest.TestCase):
 setUp=Tests.setUp
 tearDown=Tests.tearDown
 run_exp=Tests.run_exp
 def test_default_pose_before_cube_and_constraints(self):
  r=self.run_exp(enable_abc=False,enable_hair_ctrl=True,hair_zero_preframe=True,hair_cleanup=True)
  self.assertTrue(r[3]); self.assertIn(('create_pose',0,0,3),self.f.events)
  self.assertEqual([e[2] for e in self.f.events if e[0]=='constraint'],[0,0])
  self.assertEqual([e[2] for e in self.f.events if e[0]=='freeze'],[0,0])
  self.assertEqual(next(e for e in self.f.events if e[0]=='bake')[2],5)
  self.assertNotIn('_HairPose_Temp',self.f.nodes)
  self.assertTrue(all(k[1].get('animLayer')=='_HairPose_Temp' for k in self.f.keys if k[0].startswith('ctrl.')))
  self.assertIn('角色属性默认值 (第 0 帧)',pathlib.Path(r[2]).read_text(encoding="utf-8"))
 def test_pre_roll_muted_during_bake_restored_after(self):
  r=self.run_exp(enable_hair_ctrl=True,enable_pre_roll=True,controllers=['ctrl'],keep_pre_roll_layer=True)
  self.assertTrue(r[3]);self.assertTrue(next(e for e in self.f.events if e[0]=='bake')[3]);self.assertFalse(self.f.layers['_PreRoll_Temp']['mute'])
 def test_default_pose_mismatch_stops_before_creation(self):
  self.f.ignore_pose=True
  self.assertIsNone(self.run_exp(enable_abc=False,enable_hair_ctrl=True))
  self.assertFalse(any(e[0] in ('create_pose','bake','fbx') for e in self.f.events));self.assertNotIn('_HairPose_Temp',self.f.nodes);self.assertEqual(self.f.t,7)
 def test_no_controllers_stops_before_abc(self):
  self.assertIsNone(self.run_exp(enable_hair_ctrl=True,controllers=[]))
  self.assertFalse(any(e[0]=='abc' for e in self.f.events))
 def test_failure_after_alignment_cleans_pose_and_constraint(self):
  old=self.f.parentConstraint
  def constraint(*a,**kw):
   if kw['mo']:raise RuntimeError('align failed')
   return old(*a,**kw)
  self.f.parentConstraint=constraint
  self.assertIsNone(self.run_exp(enable_abc=False,enable_hair_ctrl=True))
  self.assertFalse(any(n.startswith('_HairPose_Temp') or k=='parentConstraint' for n,(k,uid) in self.f.nodes.items()));self.assertNotIn('hair_contrl',self.f.nodes)
 def test_repeated_export_rebuilds_cube(self):
  self.assertTrue(self.run_exp(enable_abc=False,enable_hair_ctrl=True)[3]);uid=self.f.nodes['hair_contrl'][1]
  self.assertTrue(self.run_exp(enable_abc=False,enable_hair_ctrl=True)[3]);self.assertNotEqual(uid,self.f.nodes['hair_contrl'][1]);self.assertFalse(any('_Previous' in n for n in self.f.nodes))
 def test_manual_initial_frame(self):
  self.assertTrue(self.run_exp(enable_abc=False,enable_hair_ctrl=True,use_auto_timeline=False,manual_start=101,manual_end=200)[3]);self.assertIn(('create_pose',100,0,3),self.f.events)
 def test_existing_pose_layer_not_deleted(self):
  self.f.add('_HairPose_Temp','animLayer');uid=self.f.nodes['_HairPose_Temp'][1]
  self.assertTrue(self.run_exp(enable_abc=False,enable_hair_ctrl=True)[3]);self.assertEqual(self.f.nodes['_HairPose_Temp'][1],uid);self.assertNotIn('_HairPose_Temp1',self.f.nodes)

class HairRestoreRegressionTests(unittest.TestCase):
 setUp=Tests.setUp
 tearDown=Tests.tearDown
 run_exp=Tests.run_exp
 def simulate_layer_delete(self, connected=False, newly_connected=False, stale=False):
  f=self.f
  original_delete=f.delete
  original_get=f.getAttr
  original_set=f.setAttr
  state={'deleted':False,'value':5,'dirty':False,'writes':[]}
  plug='ctrl.translateX'
  def delete(n):
   if n.startswith('_HairPose_Temp'):
    self.assertTrue(f.layers[n]['mute'])
    state.update(deleted=True,value=0)
   return original_delete(n)
  def get(p,**kw):
   if p==plug and state['deleted'] and not kw:
    return state['value']
   return original_get(p,**kw)
  def set_attr(p,*v,**kw):
   if p==plug:
    state['writes'].append(v[0])
    state['value']=v[0]
   return original_set(p,*v,**kw)
  def dirty(*a,**kw):
   if stale and state['deleted']:
    state['dirty']=True
    state['value']=5
  f.delete=delete
  f.getAttr=get
  f.setAttr=set_attr
  f.dgdirty=dirty
  f.connectionInfo=lambda p,**kw: p==plug and (connected or (newly_connected and state['deleted']))
  return state
 def test_static_channel_restored_after_muted_delete(self):
  state=self.simulate_layer_delete()
  result=self.run_exp(enable_abc=False,enable_hair_ctrl=True)
  self.assertTrue(result[3])
  self.assertEqual(state['writes'],[5])
  self.assertEqual(next(e for e in self.f.events if e[0]=='bake')[2],5)
 def test_stale_evaluation_recovered_without_writing(self):
  state=self.simulate_layer_delete(stale=True,connected=True)
  self.assertTrue(self.run_exp(enable_abc=False,enable_hair_ctrl=True)[3])
  self.assertTrue(state['dirty'])
  self.assertEqual(state['writes'],[])
 def test_connected_mismatch_still_stops(self):
  state=self.simulate_layer_delete(connected=True)
  self.assertIsNone(self.run_exp(enable_abc=False,enable_hair_ctrl=True))
  self.assertEqual(state['writes'],[])
  self.assertFalse(any(e[0] in ('bake','fbx') for e in self.f.events))
  self.assertNotIn('_HairPose_Temp',self.f.nodes)
 def test_new_connection_never_overwritten(self):
  state=self.simulate_layer_delete(newly_connected=True)
  self.assertIsNone(self.run_exp(enable_abc=False,enable_hair_ctrl=True))
  self.assertEqual(state['writes'],[])
  self.assertFalse(any(e[0]=='bake' for e in self.f.events))

class FBXSyncTests(unittest.TestCase):
    flag = "FBXExportBakeComplexAnimation"
    prop = 'FBXProperty "Export|IncludeGrp|Animation|BakeComplexAnimation"'

    def setUp(self):
        exp.cmds = Fake()
        self.state = True
        self.commands = []

    def test_normalize_booleans(self):
        for raw in (True, 1, 1.0, "true", "on", ["1"], (True,)):
            self.assertIs(exp._normalize_fbx_value(self.flag, raw), True)
        for raw in (False, 0, "false", "OFF", [0], ("0",)):
            self.assertIs(exp._normalize_fbx_value(self.flag, raw), False)

    def test_reject_ambiguous_values(self):
        for raw in (None, [], [0, 1], "unknown", 2, float("nan")):
            with self.assertRaises(ValueError):
                exp._normalize_fbx_value(self.flag, raw)

    def test_normalize_numeric_parameters(self):
        self.assertEqual(exp._normalize_fbx_value("FBXExportBakeComplexStart", ["-19"]), -19)
        self.assertEqual(exp._normalize_fbx_value("FBXExportScaleFactor", ("0.01",)), 0.01)
        with self.assertRaises(ValueError):
            exp._normalize_fbx_value("FBXExportBakeComplexEnd", 1.5)

    def test_capture_property_fallback(self):
        def evaluate(command):
            self.commands.append(command)
            if command == self.flag + " -q;": return None
            if command == self.prop + " -q;": return ["false"]
            return 1
        exp.mel.eval = evaluate
        values = exp._capture_fbx_settings()
        self.assertIs(values[self.flag], False)
        self.assertIn(self.prop + " -q;", self.commands)
        self.assertTrue(all(" -q;" in c for c in self.commands))

    def test_apply_property_fallback_readback(self):
        def evaluate(command):
            self.commands.append(command)
            if command == self.flag + " -q;": return None
            if command == self.prop + " -q;": return [self.state]
            if command == self.flag + " -v false;": raise RuntimeError("unsupported setter")
            if command == self.prop + " -v 0;": self.state = False; return None
            raise AssertionError(command)
        exp.mel.eval = evaluate
        exp._apply_fbx_settings({self.flag: False})
        self.assertIs(self.state, False)
        self.assertIn(self.prop + " -v 0;", self.commands)

    def test_readback_mismatch_fails(self):
        exp.mel.eval = lambda command: True if " -q;" in command else None
        with self.assertRaisesRegex(RuntimeError, "回读不一致"):
            exp._apply_fbx_settings({self.flag: False})

    def test_capture_unreadable_does_not_guess(self):
        exp.mel.eval = lambda command: None if "BakeComplexAnimation" in command else 1
        values = exp._capture_fbx_settings()
        self.assertNotIn(self.flag, values)

    def test_validate_before_any_write(self):
        exp.mel.eval = lambda command: self.commands.append(command)
        with self.assertRaises(ValueError):
            exp._apply_fbx_settings({self.flag: True, "FBXExportBakeComplexStart": "bad"})
        self.assertEqual(self.commands, [])


class FBXCommandSyntaxTests(unittest.TestCase):
    """Strict MEL stub: rejects wrong command arity instead of accepting any setter."""
    def setUp(self):
        self.fake = Fake()
        exp.cmds = self.fake
        self.commands = []
        self.state = {flag: False for flag in exp._FBX_TRANSFER_FLAGS}
        self.state.update({"FBXExportScaleFactor": 1.0,
                           "FBXExportBakeComplexStart": 1,
                           "FBXExportBakeComplexEnd": 179,
                           "FBXExportBakeComplexStep": 1})
        exp.mel.eval = self.evaluate

    def tearDown(self):
        exp._BACKGROUND_FBX_SETTINGS = None

    def evaluate(self, command):
        self.commands.append(command)
        name, *args = command.rstrip(";").split()
        if name == "currentTimeUnitToFPS":
            return 24
        if args == ["-q"]:
            return self.state[name]
        if name == "FBXExportScaleFactor":
            if len(args) != 1:
                raise RuntimeError("Use syntax: FBXExportScaleFactor float or FBXExportScaleFactor -q")
            self.state[name] = float(args[0])
        elif name in exp._FBX_INT_FLAGS:
            if len(args) != 2 or args[0] != "-v":
                raise RuntimeError("Expected -v int")
            self.state[name] = int(args[1])
        else:
            if len(args) != 2 or args[0] != "-v" or args[1] not in ("true", "false"):
                raise RuntimeError("Expected -v true|false")
            self.state[name] = args[1] == "true"

    def test_scale_factor_positional_setter(self):
        exp._apply_fbx_settings({"FBXExportScaleFactor": 0.01})
        self.assertEqual(self.state["FBXExportScaleFactor"], 0.01)
        self.assertEqual(self.commands, ["FBXExportScaleFactor 0.01;", "FBXExportScaleFactor -q;"])

    def test_all_transfer_flags_with_strict_syntax(self):
        values = {flag: True for flag in self.state}
        values.update({"FBXExportScaleFactor": 0.1,
                       "FBXExportBakeComplexAnimation": False,
                       "FBXExportBakeComplexStart": 0,
                       "FBXExportBakeComplexEnd": 179,
                       "FBXExportBakeComplexStep": 1})
        exp._apply_fbx_settings(values)
        self.assertEqual(self.state, values)
        self.assertEqual(exp._capture_fbx_settings(), values)

    def test_background_fbx_reaches_file_write(self):
        self.fake.add("hair_contrl", "transform")
        exp._BACKGROUND_FBX_SETTINGS = {"FBXExportBakeComplexAnimation": False,
                                        "FBXExportScaleFactor": 1.0}
        with tempfile.TemporaryDirectory() as directory:
            output = exp.export_hair_contrl_fbx("hair_contrl", directory, "shot", (0, 179))
            self.assertTrue(output)
            self.assertEqual(pathlib.Path(output).read_bytes(), b"FBX")
            self.assertTrue(any(e[0] == "fbx" for e in self.fake.events))
            self.assertIn("FBXExportScaleFactor 1.0;", self.commands)
            self.assertEqual(self.state["FBXExportBakeComplexStart"], 1)
            self.assertEqual(self.state["FBXExportBakeComplexEnd"], 179)
            self.assertEqual((self.fake.min, self.fake.max), (1, 120))


if __name__=='__main__':unittest.main()
