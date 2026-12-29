# -*- coding: utf-8 -*-
"""模拟 Maya 真实 worker 调用链及后台取消/续传边界。"""
import os
import pathlib
import tempfile
import subprocess
import sys
import types
import unittest
from unittest.mock import patch
import test_exporter as fixture
from test_exporter import exp
from abc_hair_exporter import resume
from abc_hair_exporter.batch_queue import Queue, Entry

class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.BackgroundTests('test_worker_result_and_original_name')
        self.fixture.setUp()
        self.d = self.fixture.d
        self.f = self.fixture.f
        self.config = self.fixture.config
        original = self.f.file
        self.f.file = lambda *a, **kw: [] if kw.get('reference') and kw.get('query') else original(*a, **kw)
        self.job = resume.assign(exp._prepare_background_job(self.config, str(self.d)))
        self.path = str(self.d/'job.json')
        exp._write_job_json(self.path,self.job)
    def tearDown(self):
        self.fixture.tearDown()
    def run_worker(self):
        return exp._background_worker(self.path)
    def test_reuse_abc_after_failure(self):
        # Fail after actual ABC export, before info write / publication.
        with patch.object(exp,'_write_info',side_effect=RuntimeError('模拟中断')):
            self.assertEqual(self.run_worker(),1)
        self.assertFalse((self.d/'shot.abc').exists())
        self.assertEqual(sum(e[0]=='abc' for e in self.f.events),1)
        self.assertEqual(self.run_worker(),0)
        self.assertEqual(sum(e[0]=='abc' for e in self.f.events),1)
        result=exp._read_job_json(str(self.d/'result.json'))
        self.assertTrue(result['complete'])
        self.assertEqual(pathlib.Path(result['result'][1]).read_bytes(),b'ABC')
        self.assertEqual(pathlib.Path(result['result'][1]).parent,self.d)
    def test_all_three_completed_artifacts_skipped(self):
        self.job["config"].update(enable_csv=True,csv_node="ctrl",csv_step=1,
                                  enable_hair_ctrl=True,hair_target="FKHead_M",controllers=["ctrl"])
        exp._write_job_json(self.path,self.job)
        counts={"csv":0,"hair":0}
        def csv_writer(cmds,path,node,start,end,step):
            counts["csv"]+=1
            pathlib.Path(path).write_bytes(b'CSV')
            return 1,120
        def hair_writer(**kwargs):
            counts["hair"]+=1
            path=pathlib.Path(kwargs["output_dir"])/(kwargs["base_name"]+"_hair_contrl.fbx")
            path.write_bytes(b'FBX')
            return str(path)
        with patch.object(exp.extra_csv,'resolve_node',return_value="ctrl"),patch.object(exp.extra_csv,'write_csv',side_effect=csv_writer),patch.object(exp,'run_hair_ctrl_workflow',side_effect=hair_writer):
            with patch.object(exp,'_write_info',side_effect=RuntimeError('模拟中断')):
                self.assertEqual(self.run_worker(),1)
            self.assertEqual(self.run_worker(),0)
        self.assertEqual(counts,{"csv":1,"hair":1})
        self.assertEqual(sum(e[0]=='abc' for e in self.f.events),1)
        result=exp._read_job_json(str(self.d/'result.json'))
        self.assertTrue(result['complete'])
        self.assertEqual(len(result['result']),5)
        for i,data in ((1,b'ABC'),(3,b'FBX'),(4,b'CSV')):
            self.assertEqual(pathlib.Path(result['result'][i]).read_bytes(),data)

    def test_changed_snapshot_refuses_resume(self):
        with patch.object(exp,'_write_info',side_effect=RuntimeError('模拟中断')):
            self.assertEqual(self.run_worker(),1)
        pathlib.Path(self.job["snapshot"]).write_bytes(b'new snapshot')
        self.assertEqual(self.run_worker(),1)
        self.assertIn('变化',exp._read_job_json(str(self.d/'result.json'))['error'])
        self.assertEqual(sum(e[0]=='abc' for e in self.f.events),1)
    def test_corrupt_completed_file_refuses_resume(self):
        with patch.object(exp,'_write_info',side_effect=RuntimeError('模拟中断')):
            self.assertEqual(self.run_worker(),1)
        stage=self.d/'.abcExp_resume'/self.job['resume_id']/'shot.abc'
        stage.write_bytes(b'bad')
        self.assertEqual(self.run_worker(),1)
        self.assertIn('变更',exp._read_job_json(str(self.d/'result.json'))['error'])
        self.assertEqual(sum(e[0]=='abc' for e in self.f.events),1)
    def test_cancel_monitor_preserves_snapshot_and_calls_once(self):
        results=[]
        class Process:
            returncode=None
            def poll(self): return self.returncode
            def terminate(self): self.returncode=-15
        job=exp._BackgroundJob(self.config,lambda *r:results.append(r))
        job.directory=str(self.d);job.log_path=str(self.d/'export.log')
        job.process=Process();job.timer=types.SimpleNamespace(stop=lambda:None)
        job.resumable=True
        self.assertTrue(job.cancel())
        self.assertFalse(job.cancel())
        job.poll();job.poll()
        self.assertEqual(len(results),1)
        self.assertIn('已取消',results[0][1])
        self.assertTrue((self.d/'scene.mb').exists())
        self.assertTrue((self.d/'job.json').exists())
    def test_real_process_cancel_does_not_remove_snapshot(self):
        results=[]
        job=exp._BackgroundJob(self.config,lambda *a:results.append(a))
        job.directory=str(self.d);job.log_path=str(self.d/'export.log')
        job.timer=types.SimpleNamespace(stop=lambda:None)
        job.resumable=True
        proc=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'])
        try:
            job.process=proc
            self.assertTrue(job.cancel())
            proc.wait(timeout=5)
            job.poll()
            self.assertIsNotNone(proc.returncode)
            self.assertIn("已取消",results[0][1])
            self.assertTrue((self.d/'scene.mb').exists())
        finally:
            if proc.poll() is None:
                proc.kill();proc.wait(timeout=5)

    def test_fresh_abc_publish_one_standalone_full_hash(self):
        c=resume.Checkpoint(str(self.d),self.job,[])
        path=pathlib.Path(c.stage)/'example.abc';path.write_bytes(b'ABC'*1024)
        with patch.object(resume,'digest',wraps=resume.digest) as full_hash:
            c.record('ABC',str(path))
            c.publish([str(path)],True)
        scanned = [call for call in full_hash.call_args_list if call.args[0]==str(path)]
        self.assertEqual(len(scanned),1,"publish redundantly rereads the recorded artifact")
        self.assertEqual((self.d/'example.abc').read_bytes(),path.read_bytes())
        self.assertFalse(os.path.samefile(path,self.d/'example.abc'))

    def test_publish_rejects_modified_stage_after_record(self):
        c=resume.Checkpoint(str(self.d),self.job,[])
        path=pathlib.Path(c.stage)/'example.abc';path.write_bytes(b'ABC')
        c.record('ABC',str(path))
        path.write_bytes(b'BAD')
        with self.assertRaises(RuntimeError):
            c.publish([str(path)],True)
        self.assertFalse((self.d/'example.abc').exists())

    def test_resume_hashes_completed_artifact_once_again_then_copy_checks(self):
        first=resume.Checkpoint(str(self.d),self.job,[])
        path=pathlib.Path(first.stage)/'example.abc';path.write_bytes(b'ABC')
        first.record('ABC',str(path))
        fresh=resume.Checkpoint(str(self.d),self.job,[])
        with patch.object(resume,'digest',wraps=resume.digest) as full_hash:
            self.assertTrue(fresh.reuse('ABC',str(path)))
            fresh.publish([str(path)],True)
        self.assertEqual(sum(call.args[0]==str(path) for call in full_hash.call_args_list),1)
        destination=self.d/'example.abc'
        self.assertEqual(destination.read_bytes(),b'ABC')
        self.assertFalse(os.path.samefile(path,destination))

    def test_copy_hash_catches_change_after_fast_preflight(self):
        c=resume.Checkpoint(str(self.d),self.job,[])
        path=pathlib.Path(c.stage)/'example.abc';path.write_bytes(b'ABC')
        c.record('ABC',str(path))
        destination=self.d/'example.abc'
        destination.write_bytes(b'previous')
        original=resume.disk_space.check
        def change_after_precheck(where,additional=0,purpose='导出'):
            if purpose=="发布实际容量预检":
                timestamp=path.stat()
                path.write_bytes(b'BAD')
                os.utime(path,ns=(timestamp.st_atime_ns,timestamp.st_mtime_ns))
            return original(where,additional,purpose)
        with patch.object(resume.disk_space,'check',side_effect=change_after_precheck):
            with self.assertRaisesRegex(RuntimeError,"校验失败"):
                c.publish([str(path)],False)
        self.assertEqual(destination.read_bytes(),b'previous')
        self.assertFalse(any(p.name.startswith('.abcExp_publish_') for p in path.parent.iterdir()))

    def test_uncached_publish_must_verify_persisted_digest(self):
        initial=resume.Checkpoint(str(self.d),self.job,[])
        path=pathlib.Path(initial.stage)/'example.abc';path.write_bytes(b'ABC')
        initial.record('ABC',str(path))
        fresh=resume.Checkpoint(str(self.d),self.job,[])
        path.write_bytes(b'BAD')
        with self.assertRaises(RuntimeError):
            fresh.publish([str(path)],True)
        self.assertFalse((self.d/'example.abc').exists())

    def test_publish_refuses_unowned_overwrite(self):
        c=resume.Checkpoint(str(self.d),self.job,[])
        path=pathlib.Path(c.stage)/'example.abc';path.write_bytes(b'ABC')
        c.record('ABC',str(path))
        destination=self.d/'example.abc';destination.write_bytes(b'foreign')
        with self.assertRaises(FileExistsError):
            c.publish([str(path)],True)
        self.assertEqual(destination.read_bytes(),b'foreign')
    def test_partial_publication_can_replace_own_info_not_foreign(self):
        c=resume.Checkpoint(str(self.d),self.job,[])
        path=pathlib.Path(c.stage)/'shot_info.txt';path.write_bytes(b'partial')
        destination=self.d/'shot_info.txt'
        c.publish([str(path)],True)
        path.write_bytes(b'complete')
        c.publish([str(path)],True)
        self.assertEqual(destination.read_bytes(),b'complete')
        destination.write_bytes(b'foreign edit')
        path.write_bytes(b'next')
        with self.assertRaises(RuntimeError):c.publish([str(path)],True)
    def test_publish_intent_recovers_atomic_rename_before_checkpoint(self):
        c=resume.Checkpoint(str(self.d),self.job,[])
        path=pathlib.Path(c.stage)/"shot_info.txt";path.write_bytes(b"old")
        destination=self.d/"shot_info.txt"
        original=c.save
        def interrupted_save():
            if destination.exists() and not c.data["publishing"]:
                raise RuntimeError("模拟原子发布后退出")
            original()
        with patch.object(c,"save",side_effect=interrupted_save):
            with self.assertRaises(RuntimeError):
                c.publish([str(path)],True)
        self.assertEqual(destination.read_bytes(),b"old")
        c=resume.Checkpoint(str(self.d),self.job,[])
        path.write_bytes(b"new")
        c.publish([str(path)],True)
        self.assertEqual(destination.read_bytes(),b"new")

    def test_queue_cancel_retry_uses_original_job(self):
        project=str(self.d/'project');q=Queue(project)
        directory=q.new_directory()
        j=dict(self.job,queued=True,snapshot=os.path.join(directory,"scene.mb"))
        pathlib.Path(j['snapshot']).write_bytes(b'SCENE')
        exp._write_job_json(os.path.join(directory,'job.json'),j)
        item=Entry('shot','key',directory,self.config,j)
        q.add(item);self.assertTrue(q.begin());self.assertIs(q.next(),item)
        q.request_pause();q.finish(item,None,'cancelled',False,'',cancelled=True)
        self.assertEqual(item.state,'中断')
        q=Queue(project);self.assertTrue(q.retry(0))
        self.assertEqual(q.entries[0].job['resume_id'],j['resume_id'])
        self.assertEqual(q.entries[0].state,'等待')
class ResumeUITests(unittest.TestCase):
    def test_resume_uses_persisted_settings_not_current_scene(self):
        from test_ui_workflow import UICommands
        from abc_hair_exporter import ui
        with tempfile.TemporaryDirectory() as project:
            commands=UICommands(project)
            commands.confirmDialog=lambda **kw:"继续"
            directory=resume.new_directory(project)
            snapshot=os.path.join(directory,"scene.mb")
            pathlib.Path(snapshot).write_bytes(b"original")
            saved=resume.assign({"snapshot":snapshot,"source_scene":"旧场景.ma",
                               "config":{"output_dir":project,"custom_name":"旧名称"}})
            exp._write_job_json(os.path.join(directory,"job.json"),saved)
            jobs=[]
            class Job:
                def __init__(self,config,callback):
                    self.config=config;self.callback=callback;self.process=object()
                    self.log_path=os.path.join(directory,"export.log");self.cancel_requested=False
                def start(self): jobs.append(self)
                def cancel(self): self.cancel_requested=True;return True
            with patch.object(ui.core,"cmds",commands),patch.object(ui.core.preferences,"_project_root",return_value=project),patch.object(ui.core,"_BackgroundJob",Job),patch.object(ui.core,"_BACKGROUND_JOB",None),patch.object(ui.core,"_EXPORT_RUNNING",False),patch.object(ui.core,"_PIPELINE_RUNNING",False):
                view=ui.ABCExporterWindow();view._build()
                self.assertTrue(commands.values[view.controls["resumeExport"]]["enable"])
                view._resume_export()
                self.assertTrue(view.running)
                self.assertEqual(jobs[0].config["custom_name"],"旧名称")
                self.assertEqual(jobs[0].directory,directory)
                self.assertTrue(jobs[0].resuming)
                view._cancel_export()
                self.assertTrue(jobs[0].cancel_requested)
                self.assertFalse(commands.values[view.controls["cancelExport"]]["enable"])
                jobs[0].callback(None,"cancelled",jobs[0].log_path)
                self.assertFalse(view.running)
                self.assertTrue(commands.values[view.controls["resumeExport"]]["enable"])

if __name__=='__main__': unittest.main()
