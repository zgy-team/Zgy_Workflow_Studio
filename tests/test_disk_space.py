import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from collections import namedtuple
from unittest.mock import patch

from test_exporter import Fake, exp
from workflow_studio.runtime.adapters.maya.engine import disk_space as ds, resume

Disk=namedtuple('Disk','total used free')

def disk(free,total=200*ds.GiB):
    return Disk(total,total-free,free)

class Mesh(Fake):
    def __init__(self):
        super().__init__()
        self.add('|Geometry|bigShape','mesh')
    def ls(self,*a,**kw):
        if kw.get('shapes'):
            return ['|Geometry|bigShape']
        return super().ls(*a,**kw)
    def polyEvaluate(self,*a,**kw):
        return dict(vertex=1000000,face=1000000,triangle=2000000,uvcoord=1000000)[next(iter(kw))]
    def polyUVSet(self,*a,**kw):
        return ['map1','uv2']
    def polyColorSet(self,*a,**kw):
        return ['one']

class SpaceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=pathlib.Path(self.temp.name)
        self.config=dict(enable_abc=True,enable_zip=False,enable_csv=False,enable_hair_ctrl=False)
    def tearDown(self):
        self.temp.cleanup()

    def test_large_estimate_and_background_copies(self):
        f=Mesh()
        bare=ds.estimate(f,self.config,1,1000,'Geometry',background=False)
        bg=ds.estimate(f,self.config,1,1000,'Geometry',background=True)
        self.assertGreater(bare['parts']['ABC'][1],40*ds.GiB)
        self.assertEqual(bg['peak'][1],2*bare['final'][1])
        self.assertLess(bare['peak'][0],bare['peak'][1])
        self.assertEqual(f.t,7)
        self.assertEqual(f.events,[])
        self.assertEqual(bg['shapes'],1)

    def test_pre_roll_and_step_and_zip(self):
        f=Mesh()
        config=dict(self.config,enable_zip=True,enable_hair_ctrl=True,enable_csv=True,csv_step=2,enable_pre_roll=True,pre_roll_frames=20)
        plan=ds.estimate(f,config,1,100,'Geometry',csv_columns=50,background=True)
        self.assertEqual(plan['frames'],120)
        data=sum(v[1] for k,v in plan['parts'].items() if k!='ZIP')
        self.assertGreater(plan['parts']['ZIP'][1],data)
        self.assertEqual(plan['peak'][1],2*plan['final'][1]+plan['parts']['FBX'][1])
        no_zip=ds.estimate(f,dict(config,enable_zip=False),1,100,'Geometry',csv_columns=50)
        self.assertGreater(plan['peak'][1],no_zip['peak'][1])

    def test_resume_actual_40gb_stage_not_reallocated(self):
        size=40*ds.GiB
        p=ds.estimate(Mesh(),self.config,1,200,'Geometry',background=True,reuse={'ABC':size})
        self.assertEqual(p['parts']['ABC'],(size,size))
        self.assertEqual(p['peak'][1],size+2*p['parts']['TXT'][1])
        published=ds.estimate(Mesh(),self.config,1,200,'Geometry',background=True,reuse={'ABC':size},published={'ABC':size})
        self.assertEqual(published['peak'][1],2*p['parts']['TXT'][1])
        self.assertTrue(p['peak'][0]<=p['peak'][1])

    def test_unknown_geometry_not_zero_claim(self):
        p=ds.estimate(Fake(),self.config,1,100,'Geometry',background=True)
        self.assertGreater(p['unknown'],0)
        self.assertIn('ABC 未知',ds.describe(p,None))
        self.assertIn('仅为已知部分',ds.describe(p,None))

    def test_40gb_available_is_insufficient_for_copies(self):
        with patch.object(ds,'usage',return_value=disk(65*ds.GiB)):
            with self.assertRaises(ds.SpaceError):
                ds.check(self.temp.name,80*ds.GiB)
            ds.check(self.temp.name,40*ds.GiB)

    def test_only_explicit_relaxation_uses_lower_estimate(self):
        plan={'peak':(40*ds.GiB,80*ds.GiB)}
        with patch.object(ds,'usage',return_value=disk(65*ds.GiB)):
            with self.assertRaises(ds.SpaceError):
                ds.preflight(self.temp.name,plan)
            self.assertTrue(ds.preflight(self.temp.name,plan,allow_risk=True))
            # Real required bytes remain enforced.
            with self.assertRaises(ds.SpaceError):
                ds.check(self.temp.name,80*ds.GiB,'实际发布')
        with patch.object(ds,'usage',return_value=disk(30*ds.GiB)):
            with self.assertRaises(ds.SpaceError):
                ds.preflight(self.temp.name,plan,allow_risk=True)

    def test_staged_output_refuses_low_space_without_overwriting_old(self):
        output=self.path/'out.abc'
        output.write_bytes(b'prior')
        with patch.object(ds,'usage',side_effect=[disk(100*ds.GiB),disk(0)]):
            with self.assertRaises(ds.SpaceError):
                with exp._staged_output(str(output)) as tmp:
                    pathlib.Path(tmp).write_bytes(b'new')
        self.assertEqual(output.read_bytes(),b'prior')
        self.assertEqual(list(self.path.iterdir()),[output])

    def test_pipeline_blocks_before_native_export_or_scene_mutation(self):
        f=Mesh()
        params=dict(group_name='Geometry',use_auto_timeline=False,manual_start=1,manual_end=1000,output_dir=self.temp.name,add_timestamp=False,enable_zip=True)
        with patch.object(exp,'cmds',f),patch.object(ds,'usage',return_value=disk(40*ds.GiB)):
            self.assertIsNone(exp.export_group_to_abc(**params))
        self.assertTrue(all(e[0]=="warning" for e in f.events))
        self.assertTrue(any("空间不足" in e[1] for e in f.events))
        self.assertEqual(f.t,7)
        self.assertEqual(list(self.path.iterdir()),[])

    def test_zip_checks_exact_size_before_creating_output(self):
        source=self.path/'a.abc'
        source.write_bytes(b'abc')
        target=self.path/'a.zip'
        with patch.object(ds,'usage',return_value=disk(100*ds.MiB)):
            with self.assertRaises(ds.SpaceError):
                exp._write_zip(str(target),str(source),None,None)
        self.assertFalse(target.exists())
        self.assertEqual(source.read_bytes(),b'abc')

    def test_publish_requires_actual_extra_bytes_and_keeps_artifacts(self):
        job=resume.assign({'config':{'output_dir':self.temp.name},'snapshot':str(self.path/'scene.mb')})
        (self.path/'scene.mb').write_bytes(b'scene')
        cp=resume.Checkpoint(self.temp.name,job,[])
        artifact=pathlib.Path(cp.stage)/'out.abc'
        artifact.write_bytes(b'valid')
        cp.record('ABC',str(artifact))
        with patch.object(ds,'usage',return_value=disk(ds.reserve(200*ds.GiB))):
            with self.assertRaises(ds.SpaceError):
                cp.publish([str(artifact)])
        self.assertTrue(artifact.is_file())
        self.assertFalse((self.path/'out.abc').exists())
        self.assertTrue(cp.reuse('ABC',str(artifact)))

    def test_watchdog_stops_only_owned_process(self):
        process=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])
        unrelated=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])
        try:
            with patch.object(ds,'usage',return_value=disk(0)):
                guard=ds.Watchdog(process,[self.temp.name],interval=0.01)
                guard.start()
                guard.thread.join(5)
            self.assertIsNotNone(process.poll())
            self.assertIsNone(unrelated.poll())
            self.assertIn('空间不足',guard.reason)
        finally:
            for proc in (process,unrelated):
                if proc.poll() is None: proc.kill()
                proc.wait()



    def test_cleanup_incomplete_preserves_valid_files_and_neighbors(self):
        job=resume.assign({'config':{'output_dir':self.temp.name}})
        stage=self.path/'.abcExp_resume'/job['resume_id']
        stage.mkdir(parents=True)
        for name in ('out.abc','.abcExp_partial.abc','.abcExp_publish_1.zip'):
            (stage/name).write_bytes(b'data')
        (self.path/'outside.abc').write_bytes(b'outside')
        if os.name!='nt':
            (stage/'.abcExp_link').symlink_to(self.path/'outside.abc')
        resume.cleanup_incomplete(job)
        self.assertEqual((stage/'out.abc').read_bytes(),b'data')
        self.assertFalse((stage/'.abcExp_partial.abc').exists())
        self.assertFalse((stage/'.abcExp_publish_1.zip').exists())
        self.assertEqual((self.path/'outside.abc').read_bytes(),b'outside')
