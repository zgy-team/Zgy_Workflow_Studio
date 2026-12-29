# -*- coding: utf-8 -*-
"""Drag-and-drop and file picker share one durable queue transaction."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_ui_workflow import UICommands
from abc_hair_exporter import ui, core
from abc_hair_exporter.batch_queue import Queue, Entry
from abc_hair_exporter.batch_ui import collect_scene_paths


class QueueDropTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.host = UICommands(str(self.root))
        stack = [
            patch.object(core, "cmds", self.host),
            patch.object(core.preferences, "_project_root", return_value=str(self.root)),
            patch.object(core, "_BACKGROUND_JOB", None),
            patch.object(core, "_EXPORT_RUNNING", False),
            patch.object(core, "_PIPELINE_RUNNING", False),
        ]
        for p in stack:
            p.start()
            self.addCleanup(p.stop)
        self.window = ui.ABCExporterWindow()
        self.window._build()
        self.addCleanup(self.window.batch._release)
        self.window._set("outputDir", str(self.root))
        self.window._set("abcOn", False)
        self.window._set("hairOn", False)
        self.window._set("csvOn", True)
        self.window._set("csvStep", 2)
        self.window._set("customName", "")
        p = patch.object(core, "_prepare_file_job", side_effect=self.prepare)
        self.prepare_mock = p.start()
        self.addCleanup(p.stop)

    @staticmethod
    def prepare(config, source, directory):
        return {"source_file":source, "source_scene":source, "config":dict(config),
                "snapshot":str(Path(directory)/"scene.mb")}

    def make(self, name):
        path = self.root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture")
        return str(path)

    def test_mixed_drop_folder_dedup_and_nonrecursive(self):
        a = self.make("folder/a.MA")
        b = self.make("folder/b.mb")
        self.make("folder/nested/c.ma")
        bad = self.make("folder/readme.txt")
        paths, skipped = collect_scene_paths([str(self.root/"folder"),a,bad,"",str(self.root/"missing.ma")])
        self.assertEqual(paths,[a,b])
        self.assertEqual(len(skipped),4)
        with patch.object(self.window.batch,"_commit",wraps=self.window.batch._commit) as write:
            self.assertEqual(self.window._queue_add_paths([str(self.root/"folder"),a,bad]),2)
            write.assert_called_once()
        self.assertEqual([v.job["source_file"] for v in Queue(str(self.root)).entries],[a,b])
        self.assertEqual(self.prepare_mock.call_count,2)
        self.assertIn("跳过 2", self.host.values[self.window.controls["queueAddFeedback"]]["label"])
        self.assertEqual(self.host.scene, str(self.root/"角色 A.ma"))

    def test_output_conflict_and_fixed_name_refuse_without_overwriting(self):
        a = self.make("one/shot.ma")
        b = self.make("two/shot.mb")
        self.assertEqual(self.window._queue_add_paths([a,b]),1)
        self.assertEqual(self.window._queue_add_paths([a]),0)
        self.window._set("customName","fixed")
        self.assertEqual(self.window._queue_add_paths([a,b]),0)
        self.assertEqual(len(self.window.batch.entries),1)
        self.assertEqual(self.prepare_mock.call_count,1)

    def test_append_to_running_queue_preserves_active_config_and_lock(self):
        a,b,c = [self.make(n+".ma") for n in "abc"]
        self.window._queue_add_paths([a])
        q = self.window.batch
        self.assertTrue(q.begin())
        current = q.next()
        self.window.running = core._EXPORT_RUNNING = True
        self.window._set("csvStep",5)
        self.assertEqual(self.window._queue_add_paths([b,c]),2)
        self.assertIs(q.active,current)
        self.assertEqual([e.config["csv_step"] for e in q.entries],[2,5,5])
        other = Queue(str(self.root))
        self.addCleanup(other._release)
        with self.assertRaises((OSError,RuntimeError)):
            other.remove([1])
        q.finish(current,["done"],"",False,"")
        self.assertEqual(q.next().job["source_file"],b)
        q.request_pause()
        q.finish(q.active,["done"],"",False,"")
        self.assertEqual([e.state for e in Queue(str(self.root)).entries],["完成","完成","等待"])

    def test_persistence_failure_rolls_back_all_directories(self):
        a,b = [self.make(n+".ma") for n in "ab"]
        with patch.object(self.window.batch,"_commit",side_effect=PermissionError("fixture")):
            self.assertEqual(self.window._queue_add_paths([a,b]),0)
        self.assertEqual(self.window.batch.entries,[])
        self.assertFalse(list(Path(self.window.batch.jobs_root).glob("abcExp_queue_*")))

    def test_standalone_export_rejects_drop(self):
        core._EXPORT_RUNNING = self.window.running = True
        self.assertEqual(self.window._queue_add_paths([self.make("a.ma")]),0)
        self.prepare_mock.assert_not_called()
        self.assertEqual(self.window.batch.entries,[])

    def test_clear_completed_keeps_outputs_and_logs(self):
        a,b = [self.make(n+".ma") for n in "ab"]
        self.window._queue_add_paths([a,b])
        q = self.window.batch
        q.begin()
        current=q.next()
        log=Path(current.directory)/"export.log"
        log.write_text("done",encoding="utf8")
        output=Path(self.make("result.abc"))
        q.finish(current,[str(output)],"",False,str(log))
        q.request_pause()
        self.window._queue_clear_completed()
        self.assertEqual([e.job["source_file"] for e in q.entries],[b])
        self.assertTrue(output.is_file() and log.is_file())

    def test_running_append_failure_keeps_active_and_lock(self):
        a,b = [self.make(n+".ma") for n in "ab"]
        self.window._queue_add_paths([a])
        q=self.window.batch
        q.begin()
        current=q.next()
        self.window.running=core._EXPORT_RUNNING=True
        with patch.object(q,"_commit",side_effect=PermissionError("disk full")):
            self.assertEqual(self.window._queue_add_paths([b]),0)
        self.assertIs(q.active,current)
        self.assertTrue(q.running)
        self.assertEqual(q.entries,[current])
        other = Queue(str(self.root))
        self.addCleanup(other._release)
        with self.assertRaises((OSError,RuntimeError)):
            other.remove([0])
        q.finish(current,["done"],"",False,"")

    def test_running_queue_cannot_add_snapshot(self):
        self.window._queue_add_paths([self.make("a.ma")])
        q=self.window.batch
        q.begin()
        current=q.next()
        with self.assertRaisesRegex(RuntimeError,"磁盘场景"):
            q.add_many([Entry("snapshot","snapshot","snapshot",{}, {})],allow_running=True)
        q.finish(current,["done"],"",False,"")


if __name__ == "__main__":
    unittest.main()
