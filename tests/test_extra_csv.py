# -*- coding: utf-8 -*-
"""CSV 导出模拟回归；真实 Maya 验证入口另见 maya_csv_smoke.py。"""
import csv
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from test_exporter import Fake, exp
from abc_hair_exporter import extra_csv
from abc_hair_exporter.ui import ABCExporterWindow


class CsvMaya(Fake):
    default = "|角色|rig:FRM_WMmultipliers"
    specs = {
        "strength": {"type": "double"},
        "vector": {"type": "double3", "children": ["ax", "ay"]},
        "ax": {"type": "doubleLinear", "parent": "vector"},
        "ay": {"type": "float", "parent": "vector"},
        "enabled": {"type": "bool"},
        "mode": {"type": "enum"},
        "label": {"type": "typed"},
        "links": {"type": "message"},
        "matrixValue": {"type": "matrix"},
        "samples": {"type": "compound", "multi": True, "children": ["weight"]},
        "weight": {"type": "double", "parent": "samples"},
        "unreadable": {"type": "double", "readable": False},
    }

    def __init__(self):
        super().__init__()
        self.add(self.default, "transform")
        self.fallback = None
        self.fail_frame = None
        self.scene = "/scenes/发型动效.ma"

    def ls(self, *args, **kw):
        if args and args[0].startswith("::"):
            return [name for name in self.nodes if name.rsplit("|", 1)[-1].rsplit(":", 1)[-1] == args[0][2:]]
        if args and args[0].startswith("|") and not kw.get("uuid"):
            return [args[0]] if args[0] in self.nodes else []
        return super().ls(*args, **kw)

    def file(self, *args, **kw):
        if kw.get("query"):
            return self.scene
        if kw.get("open"):
            self.scene = args[0]
            self.events.append(("open", self.scene))
            return
        return super().file(*args, **kw)

    def listAttr(self, node, **kw):
        if node.endswith("FRM_WMmultipliers") and kw.get("userDefined"):
            return list(self.specs)
        return super().listAttr(node, **kw)

    def attributeQuery(self, attr, node, **kw):
        if node == self.default:
            spec = self.specs[attr]
            key = next(iter(kw))
            return {
                "exists": True, "multi": spec.get("multi", False),
                "listParent": [spec["parent"]] if "parent" in spec else None,
                "listChildren": spec.get("children"),
                "attributeType": spec["type"], "readable": spec.get("readable", True),
            }[key]
        return super().attributeQuery(attr, node=node, **kw)

    def getAttr(self, plug, **kw):
        if plug.startswith(self.default + "."):
            attr = plug.rsplit(".", 1)[-1]
            if kw.get("type"):
                return "string"
            frame = kw.get("time", self.t)
            self.events.append(("csv", frame, attr, "time" in kw, len(self.layers)))
            if "time" in kw and frame == self.fallback:
                raise RuntimeError("context not available")
            if frame == self.fail_frame:
                raise RuntimeError("unreadable")
            return {"strength": frame / 3.0, "ax": frame * 1.5, "ay": -0.5,
                    "enabled": frame >= 0, "mode": 1, "label": "中文,引号\""}[attr]
        return super().getAttr(plug, **kw)


class CsvPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.output = Path(self.temp.name)
        self.fake = CsvMaya()
        self.patch = patch.multiple(exp, cmds=self.fake, _SOURCE_SCENE_NAME=None, _SOURCE_FPS=None,
                                    _BACKGROUND_JOB=None, _BACKGROUND_FBX_SETTINGS=None)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.temp.cleanup)
        self.mel = patch.object(exp.mel, "eval", self.fake.mel_eval)
        self.mel.start()
        self.addCleanup(self.mel.stop)

    def run_export(self, **changes):
        config = dict(group_name="Geometry", use_auto_timeline=False, manual_start=-2, manual_end=3,
                      output_dir=str(self.output), add_timestamp=False, enable_abc=False, enable_csv=True)
        config.update(changes)
        return exp.export_group_to_abc(**config)

    def read(self, path):
        with open(path, newline="", encoding="utf-8-sig") as file:
            return list(csv.reader(file))

    def test_csv_only_bom_columns_step_zip_info_and_no_timeline_change(self):
        result = self.run_export(csv_step=2, enable_pre_roll=True)
        bundle, abc, info, fbx, csv_path = result
        self.assertIsNone(abc)
        self.assertIsNone(fbx)
        self.assertEqual(Path(csv_path).name, "发型动效.csv")
        self.assertTrue(Path(csv_path).read_bytes().startswith(b"\xef\xbb\xbf"))
        rows = self.read(csv_path)
        self.assertEqual(rows[0], ["frame", "strength", "ax", "ay", "enabled", "mode", "label"])
        self.assertEqual([row[0] for row in rows[1:]], ["-2", "0", "2"])
        self.assertEqual(rows[1], ["-2", "-0.666667", "-3.0", "-0.5", "0", "1", "中文,引号\""])
        self.assertEqual(rows[2][4], "1")
        self.assertEqual(self.fake.t, 7)
        self.assertFalse(any(event[0] in {"abc", "fbx", "bake"} for event in self.fake.events))
        with zipfile.ZipFile(bundle) as archive:
            self.assertEqual(archive.namelist(), ["发型动效_info.txt", "发型动效.csv"])
            self.assertEqual(archive.read("发型动效.csv"), Path(csv_path).read_bytes())
        self.assertIn("发型动效.csv", Path(info).read_text(encoding="utf8"))

    def test_csv_sample_before_preroll_and_hair(self):
        result = self.run_export(enable_abc=True, enable_hair_ctrl=True, enable_pre_roll=True,
                                 pre_roll_frames=3, controllers=["ctrl"], hair_zero_preframe=True)
        self.assertTrue(all(result))
        names = [evt[0] for evt in self.fake.events]
        self.assertLess(max(i for i, name in enumerate(names) if name == "csv"), names.index("abc"))
        self.assertLess(names.index("abc"), names.index("fbx"))
        self.assertEqual({evt[-1] for evt in self.fake.events if evt[0]=="csv"}, {1})
        self.assertIn("-frameRange -5 3", next(evt[1] for evt in self.fake.events if evt[0]=="abc"))
        self.assertEqual([row[0] for row in self.read(result[4])[1:]], ["-2", "-1", "0", "1", "2", "3"])
        with zipfile.ZipFile(result[0]) as archive:
            self.assertEqual(len(archive.namelist()), 4)

    def test_fallback_restarts_from_first_frame_and_restores_time(self):
        self.fake.fallback = 1
        result = self.run_export()
        self.assertEqual(self.fake.t, 7)
        sampled = [evt[1] for evt in self.fake.events if evt[0]=="csv" and evt[2]=="strength" and not evt[3]]
        self.assertEqual(sampled, [-2, -1, 0, 1, 2, 3])
        self.assertEqual(len(self.read(result[4])), 7)

    def test_failed_fallback_preserves_previous_output_and_other_formats(self):
        old_csv = self.output / "发型动效.csv"
        old_csv.write_bytes(b"old csv")
        self.fake.fail_frame = 2
        original_abc = exp._export_alembic
        timeline_on_entry = []
        def export_abc(*args):
            timeline_on_entry.append(self.fake.t)
            return original_abc(*args)
        with patch.object(exp, "_export_alembic", side_effect=export_abc):
            result = self.run_export(enable_abc=True)
        self.assertTrue(result[1])
        self.assertIsNone(result[4])
        self.assertEqual(timeline_on_entry, [7])
        self.assertEqual(old_csv.read_bytes(), b"old csv")
        self.assertFalse(list(self.output.glob(".abcExp_*")))
        with zipfile.ZipFile(result[0]) as archive:
            self.assertNotIn(old_csv.name, archive.namelist())
        self.assertTrue(any("第 2 帧" in evt[1] for evt in self.fake.events if evt[0]=="warning"))

    def test_csv_survives_later_abc_exception(self):
        self.fake.fail_abc = True
        result = self.run_export(enable_abc=True)
        self.assertEqual(result[:4], (None,None,None,None))
        self.assertTrue(Path(result[4]).is_file())

    def test_namespace_ambiguous_requires_explicit_path(self):
        self.fake.add("|另一角色|rig2:FRM_WMmultipliers", "transform")
        self.assertIsNone(self.run_export())
        self.assertFalse(list(self.output.iterdir()))
        result = self.run_export(csv_node=self.fake.default)
        self.assertTrue(Path(result[4]).is_file())
        self.assertIn("不唯一", next(evt[1] for evt in self.fake.events if evt[0]=="warning"))

    def test_invalid_target_step_and_empty_attrs(self):
        self.assertIsNone(self.run_export(csv_node="缺失的节点"))
        self.assertIsNone(self.run_export(csv_step=0))
        with patch.object(extra_csv, "extra_columns", return_value=[]):
            self.assertIsNone(self.run_export())
        self.assertEqual(list(self.output.iterdir()), [])

    def test_blank_custom_name_follows_scene_on_next_export(self):
        first = self.run_export(enable_zip=False)
        self.fake.scene = "/scenes/发型测试B.ma"
        second = self.run_export(enable_zip=False)
        third = self.run_export(enable_zip=False, custom_name="明确指定")
        self.assertEqual([Path(a[4]).name for a in [first, second, third]],
                         ["发型动效.csv", "发型测试B.csv", "明确指定.csv"])

    def test_worker_snapshot_uses_source_name_without_abc_and_fbx_plugins(self):
        self.fake.workspace = lambda *args, **kwargs: str(self.output)
        self.fake.evaluationManager = lambda *args, **kwargs: ["parallel"]
        worker_dir = self.output / "worker"
        worker_dir.mkdir()
        config = dict(group_name="", use_auto_timeline=True, manual_start=None,
                      manual_end=None, output_dir=str(self.output), add_timestamp=False,
                      enable_abc=False, enable_csv=True, enable_hair_ctrl=False,
                      enable_pre_roll=False, csv_step=10, enable_zip=False)
        self.fake.min, self.fake.max = 1001, 1021
        with patch.object(exp, "_capture_fbx_settings", side_effect=AssertionError("不应访问 FBX 设置")):
            job = exp._prepare_background_job(config, str(worker_dir))
        self.assertFalse(job["config"]["use_auto_timeline"])
        request = str(worker_dir / "job.json")
        exp._write_job_json(request, job)
        self.assertEqual(exp._background_worker(request), 0)
        self.assertEqual(Path(self.fake.scene), worker_dir / "scene.mb")
        saved = exp._read_job_json(str(worker_dir / "result.json"))
        self.assertEqual(Path(saved["result"][4]).name, "发型动效.csv")
        self.assertEqual([row[0] for row in self.read(saved["result"][4])[1:]], ["1001", "1011", "1021"])

    def test_result_panel_handles_legacy_tuple_success_and_partial(self):
        cfg = {"enable_csv":True, "enable_abc":False, "enable_hair_ctrl":False, "enable_zip":False}
        lines, partial = ABCExporterWindow._result_lines([None,None,"report",None,"a.csv"], cfg)
        self.assertIn("[CSV] a.csv", lines)
        self.assertFalse(partial)
        self.assertTrue(ABCExporterWindow._result_lines([None,None,"report",None,None],cfg)[1])
        self.assertFalse(ABCExporterWindow._result_lines([None,None,"report",None],dict(cfg,enable_csv=False))[1])

    def test_text_formula_protection_does_not_change_numeric_values(self):
        self.assertEqual(extra_csv._cell("  =1+1"), "'  =1+1")
        self.assertEqual(extra_csv._cell(-2), -2)
        self.assertEqual(extra_csv._cell("007"), "007")


if __name__ == "__main__":
    unittest.main()
