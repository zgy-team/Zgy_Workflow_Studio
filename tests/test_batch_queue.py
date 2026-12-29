# -*- coding: utf-8 -*-
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from abc_hair_exporter.batch_queue import Queue,Entry,acquire_file_lock
from test_reference_swap import RefFake
from abc_hair_exporter import core

class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.root=Path(tmp.name)
        self.addCleanup(tmp.cleanup)
        self.q=Queue(str(self.root))
        self.addCleanup(self.q._release)

    def add(self,name):
        directory=self.q.new_directory()
        snapshot=Path(directory)/"scene.mb";snapshot.write_bytes(b"snapshot")
        item=Entry(name,name,directory,{"custom_name":name},{"snapshot":str(snapshot)})
        self.q.add(item)
        return item

    def test_fifo_pause_continue_reject_late_callbacks(self):
        a,b,c=[self.add(n) for n in "abc"]
        self.assertTrue(self.q.begin())
        self.assertIs(self.q.next(),a)
        self.assertIsNone(self.q.next())
        self.assertFalse(self.q.begin())
        self.q.finish(a,["a"],"",False,"")
        self.assertIs(self.q.next(),b)
        self.assertFalse(self.q.finish(a,["a"],"",False,""))
        self.q.request_pause()
        self.q.finish(b,["b"],"",False,"")
        self.assertIsNone(self.q.next())
        reopened=Queue(str(self.root))
        self.addCleanup(reopened._release)
        self.assertEqual([e.state for e in reopened.entries],["完成","完成","等待"])
        self.assertTrue(reopened.begin())
        item=reopened.next()
        self.assertEqual(item.label,c.label)
        reopened.finish(item,["c"],"",False,"")
        self.assertFalse(reopened.running)

    def test_fail_pause_and_optional_continue(self):
        a,b,c=[self.add(n) for n in "abc"]
        self.q.begin()
        self.q.next()
        self.q.finish(a,None,"failure",False,"")
        self.assertFalse(self.q.running)
        self.q.begin(True)
        self.assertIs(self.q.next(),b)
        self.q.finish(b,["partial"],"",True,"")
        self.assertIs(self.q.next(),c)
        self.q.finish(c,["done"],"",False,"")
        self.assertEqual([e.state for e in self.q.entries],["失败","部分完成","完成"])

    def test_lock_interrupted_state_and_worker_guard(self):
        a,b=[self.add(n) for n in "ab"]
        self.q.begin()
        self.q.next()
        other=Queue(str(self.root))
        with self.assertRaises(Exception):
            other.begin()
        self.q._release()  # Simulate GUI exiting before worker receipt.
        worker=acquire_file_lock(str(Path(self.q.jobs_root)/"worker.lock"))
        try:
            fresh=Queue(str(self.root))
            self.assertEqual([e.state for e in fresh.entries],["中断","等待"])
            with self.assertRaisesRegex(RuntimeError,"仍在运行"):
                fresh.begin()
        finally:
            worker.close()
        self.assertTrue(fresh.begin())
        self.assertEqual(fresh.next().label,"b")
        fresh.finish(fresh.active,None,"failed",False,"")

    def test_move_pending_order_persists(self):
        for n in "abc":
            self.add(n)
        self.assertTrue(self.q.move(2,-1))
        self.assertEqual([e.label for e in Queue(str(self.root)).entries],["a","c","b"])
        self.q.begin()
        self.assertEqual(self.q.next().label,"a")
        with self.assertRaises(RuntimeError):
            self.q.move(1,1)
        self.q.finish(self.q.active,None,"failure",False,"")

    def test_duplicate_and_remove_pending_snapshot_only(self):
        a=self.add("a")
        with self.assertRaises(ValueError):
            self.q.add(Entry("same","a",a.directory,{},{}))
        self.q.remove([0])
        self.assertFalse(Path(a.directory).exists())
        self.assertEqual(Queue(str(self.root)).entries,[])

    def test_save_failure_does_not_start_or_drop_task(self):
        a=self.add("a")
        self.q.begin()
        with patch.object(self.q,"_commit",side_effect=PermissionError("fixture")):
            self.assertIsNone(self.q.next())
        self.assertEqual(a.state,"等待")
        self.assertFalse(self.q.running)
        self.assertIn("未启动",self.q.error)

class FileJobTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.f=RefFake(self.root)
        # Fake saved disk scene with its own state; GUI source remains a different scene.
        self.source=self.root/"shot B.ma";self.source.write_bytes(b"disk source")
        self.directory=self.root/"job";self.directory.mkdir()
        self.config=dict(group_name="Geometry",use_auto_timeline=True,manual_start=None,manual_end=None,
                         custom_name="",output_dir=str(self.root),add_timestamp=False,enable_zip=False,
                         enable_abc=True,enable_hair_ctrl=False,enable_pre_roll=False,enable_csv=False,controllers=[])
        for key in ("_SOURCE_SCENE_NAME","_SOURCE_FPS","_BACKGROUND_FBX_SETTINGS"):
            self.addCleanup(setattr,core,key,None)
        self.addCleanup(setattr,core,"_QUEUE_NO_OVERWRITE",False)

    def run_job(self,change=False,overwrite=False,exists=False):
        with patch.object(core,"cmds",self.f),patch.object(core.mel,"eval",self.f.mel_eval):
            job=core._prepare_file_job(self.config,str(self.source),str(self.directory))
            self.assertFalse(self.f.events)  # only reads on GUI while queue is prepared
            job.update(queued=True,queue_allow_overwrite=overwrite)
            if change:
                self.source.write_bytes(b"changed file content")
            if exists:
                (self.root/"shot B.abc").write_bytes(b"old output")
            original=self.f.file
            def file(*args,**kw):
                if kw.get("open") and Path(args[0])==self.source:
                    self.f.min,self.f.max=11,33
                return original(*args,**kw)
            self.f.file=file
            path=str(self.directory/"job.json")
            core._write_job_json(path,job)
            return core._background_worker(path),core._read_job_json(str(self.directory/"result.json"))

    def test_saved_scene_uses_its_own_range_and_original_name(self):
        status,res=self.run_job()
        self.assertEqual(status,0,res)
        self.assertEqual(Path(res["result"][1]).name,"shot B.abc")
        self.assertEqual(self.source.read_bytes(),b"disk source")
        self.assertIn("-frameRange 11 33",next(e[1] for e in self.f.events if e[0]=="abc"))

    def test_changed_disk_source_fails_before_export(self):
        status,res=self.run_job(change=True)
        self.assertEqual(status,1)
        self.assertIn("发生变化",res["error"])
        self.assertFalse(any(e[0]=="abc" for e in self.f.events))

    def test_existing_output_refused_before_any_write(self):
        status,res=self.run_job(exists=True)
        self.assertEqual(status,1)
        self.assertIn("默认不覆盖",res["error"])
        self.assertEqual((self.root/"shot B.abc").read_bytes(),b"old output")
        self.assertFalse(any(e[0]=="abc" for e in self.f.events))

    def test_opt_in_overwrite(self):
        status,res=self.run_job(overwrite=True,exists=True)
        self.assertEqual(status,0,res)
        self.assertEqual((self.root/"shot B.abc").read_bytes(),b"ABC")

    def test_atomic_no_overwrite_even_if_target_appears_after_precheck(self):
        target=self.root/"race.abc"
        with patch.object(core,"_QUEUE_NO_OVERWRITE",True),patch.object(core,"cmds",self.f):
            with self.assertRaises(FileExistsError):
                with core._staged_output(str(target)) as staged:
                    Path(staged).write_bytes(b"new")
                    target.write_bytes(b"existing")
        self.assertEqual(target.read_bytes(),b"existing")
