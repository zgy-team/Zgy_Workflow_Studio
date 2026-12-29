# -*- coding: utf-8 -*-
"""Tests with no Maya process / authentic user preference files touched."""
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
maya = sys.modules.setdefault("maya", types.ModuleType("maya"))
maya.cmds = sys.modules.setdefault("maya.cmds", types.ModuleType("maya.cmds"))
maya.mel = sys.modules.setdefault("maya.mel", types.ModuleType("maya.mel"))
from abc_hair_exporter import preferences, shelf


class PreferencesMock:
    def __init__(self, path):
        self.path = path
        self.scene = str(Path(path) / "新的 A.ma")
        self.old = {"abcExp_csvOn": "0", "abcExp_csvStep": 0, "abcExp_outputDir": "已有路径",
                    "abcExp_groupPath": "|sameNode", "abcExp_customName": "上个场景", "abcExp_hairResetCurves": 1}
        self.warnings = []

    def internalVar(self, **kw):
        return self.path

    def file(self, **kw):
        return self.scene

    def optionVar(self, **kw):
        return kw["exists"] in self.old if "exists" in kw else self.old[kw["q"]]

    def warning(self, value):
        self.warnings.append(value)


class ShelfMock:
    def __init__(self, path):
        self.path = path
        self.items = {"Top|Custom|Unrelated": {"docTag": "", "annotation": "ABC Hair"}}
        self.warnings = []
        self.messages = []
        self.write = True
        self.exact = False
        self.saved = []

    def shelfTabLayout(self, name, **kw):
        assert name == "Top" and kw["selectTab"]
        return "Custom"

    def shelfLayout(self, name, **kw):
        assert name == "Top|Custom"
        if kw.get("exists"):
            return True
        return [child.rsplit("|", 1)[-1] for child in self.items]

    def shelfButton(self, name=None, **kw):
        if kw.get("exists"):
            return name in self.items
        if kw.pop("query", False):
            return self.items[name][next(iter(kw))]
        if kw.pop("edit", False):
            self.items[name].update(kw)
            return name
        assert kw.pop("parent") == "Top|Custom"
        self.items["Top|Custom|OurTool"] = kw
        return "Top|Custom|OurTool"

    def internalVar(self, **kw):
        assert kw.get("userShelfDir")
        return self.path

    def saveShelf(self, selected, stem):
        assert selected == "Top|Custom"
        self.saved.append(stem)
        if not self.write:
            return False
        Path(stem if self.exact else stem + ".mel").write_text(json.dumps(self.items), encoding="utf-8")
        return True

    def inViewMessage(self, **kw):
        self.messages.append(kw["amg"])

    def warning(self, text):
        self.warnings.append(text)


class PreferenceAndShelfTests(unittest.TestCase):
    def test_migrate_str_bool_zero_and_scope_scene_fields(self):
        with tempfile.TemporaryDirectory() as td, patch.object(preferences, "_project_root", return_value=td):
            c = PreferencesMock(td)
            self.assertIs(preferences.load(c, "csvOn", True), False)
            self.assertEqual(preferences.load(c, "csvStep", 1), 0)
            self.assertEqual(preferences.load(c, "outputDir", ""), "已有路径")
            self.assertEqual(preferences.load(c, "groupPath", ""), "")
            self.assertEqual(preferences.load(c, "customName", ""), "")
            self.assertFalse(preferences.load(c, "hairResetCurves", False))
            old = c.scene
            self.assertTrue(preferences.save(c, {"customName": "", "groupPath": "|本场景", "controllers": ["|控制"],
                                                  "startFrame": 0, "timelineMode": 1, "hairResetCurves": True,
                                                  "windowSize": [650, 800]}))
            self.assertTrue(preferences.load(c, "hairResetCurves", False))
            self.assertEqual(preferences.load(c, "customName", "default"), "")
            self.assertEqual(preferences.load(c, "startFrame", 1), 0)
            c.scene = str(Path(td) / "另一个.ma")
            self.assertEqual(preferences.load(c, "groupPath", ""), "|本场景")
            self.assertEqual(preferences.load(c, "controllers", []), ["|控制"])
            self.assertEqual(preferences.load(c, "timelineMode", 0), 0)
            self.assertEqual(preferences.load(c, "windowSize", (500, 680)), (650, 800))
            self.assertFalse(preferences.load(c, "hairResetCurves", False))
            self.assertEqual(preferences.load(c, "outputDir", ""), "已有路径")
            c.scene = old
            self.assertEqual(preferences.load(c, "controllers", []), ["|控制"])
            self.assertEqual(set((Path(td) / "config").iterdir()), {Path(td) / "config" / preferences._FILENAME})
            self.assertNotIn(old, (Path(td) / "config" / preferences._FILENAME).read_text(encoding="utf-8"))

    def test_malformed_legacy_inputs_do_not_replace_valid_typed_defaults(self):
        with tempfile.TemporaryDirectory() as td, patch.object(preferences, "_project_root", return_value=td):
            c = PreferencesMock(td)
            c.old.update(abcExp_csvOn="false", abcExp_csvStep="invalid", abcExp_outputDir=67)
            self.assertIs(preferences.load(c, "csvOn", False), False)
            self.assertEqual(preferences.load(c, "csvStep", 1), 1)
            self.assertEqual(preferences.load(c, "outputDir", ""), "")
            self.assertFalse((Path(td) / "config" / preferences._FILENAME).exists())
            c.scene = ""
            self.assertTrue(preferences.save(c, {"customName": "无法确定场景"}))
            self.assertEqual(preferences.load(c,"customName",""),"无法确定场景")
            self.assertTrue((Path(td) / "config" / preferences._FILENAME).exists())

    def test_atomic_failure_keeps_old_preferences_and_reports(self):
        with tempfile.TemporaryDirectory() as td, patch.object(preferences, "_project_root", return_value=td):
            c = PreferencesMock(td)
            self.assertTrue(preferences.save(c, {"csvOn": False}))
            with patch.object(preferences.os, "replace", side_effect=PermissionError("fixture")):
                self.assertFalse(preferences.save(c, {"csvOn": True}))
            self.assertFalse(preferences.load(c, "csvOn", True))
            self.assertIn("未能写入磁盘", c.warnings[-1])
            self.assertEqual(len(list(Path(td).iterdir())), 1)

    def test_current_shelf_save_idempotent_and_reports_failure(self):
        with tempfile.TemporaryDirectory(prefix="路径 空格 ") as td:
            Path(td, "launch.py").touch()
            c = ShelfMock(td)
            with patch.object(shelf, "_ROOT", td), patch.object(shelf, "cmds", c), \
                    patch.object(shelf.mel, "eval", return_value="Top", create=True):
                self.assertTrue(shelf.install_shelf())
                self.assertTrue(shelf.install_shelf())
                self.assertEqual(len(c.items), 2, "similarly named unrelated button must not be edited")
                self.assertEqual(len(c.messages), 2)
                selected = c.items["Top|Custom|OurTool"]
                self.assertEqual(selected["sourceType"], "python")
                resource = Path(shelf.__file__).parent / "resources" / "icons" / "abc_hair_exporter.png"
                self.assertTrue(resource.is_file())
                self.assertEqual(selected["image1"], resource.as_posix())
                real_isfile = shelf.os.path.isfile
                with patch.object(shelf.os.path, "isfile", side_effect=lambda p: False if str(p).endswith("abc_hair_exporter.png") else real_isfile(p)):
                    self.assertTrue(shelf.install_shelf())
                    self.assertEqual(c.items["Top|Custom|OurTool"]["image1"], "commandButton.png")
                self.assertTrue(selected["command"].isascii())
                namespace = {}
                exec(selected["command"], namespace)
                self.assertEqual(namespace["_launcher"], str(Path(td, "launch.py")))
                c.write = False
                self.assertFalse(shelf.install_shelf())
                self.assertEqual(len(c.messages), 3)
                self.assertIn("未确认写入磁盘", c.warnings[-1])

    def test_native_exact_filename_is_moved_only_if_it_matches(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, "launch.py").touch()
            c = ShelfMock(td)
            c.exact = True
            with patch.object(shelf, "_ROOT", td), patch.object(shelf, "cmds", c), \
                    patch.object(shelf.mel, "eval", return_value="Top", create=True):
                self.assertTrue(shelf.install_shelf())
            self.assertTrue(Path(td, "shelf_Custom.mel").is_file())
            self.assertFalse(Path(td, "shelf_Custom").exists())

    def test_launcher_uses_its_archive_from_other_cwd_and_replaces_only_old_package(self):
        with tempfile.TemporaryDirectory(prefix="路径 空格 ") as td:
            directory = Path(td)
            new = directory / "新目录"
            old = directory / "老目录"
            unrelated = directory / "其他目录"
            unrelated.mkdir()
            for path, label in ((new, "new"), (old, "old")):
                p = path / "abc_hair_exporter"
                p.mkdir(parents=True)
                (p / "core.py").touch()
                (p / "__init__.py").write_text("def show(): print({!r})\n".format(label), encoding="utf-8")
            shutil.copy(Path(__file__).resolve().parents[1] / "launch.py", new / "launch.py")
            bootstrap = (
                "import sys,types,runpy; "
                "maya=types.ModuleType('maya'); maya.cmds=types.SimpleNamespace(window=lambda *a,**k:False); "
                "sys.modules['maya']=maya; "
                "sys.path.insert(0,{old!a}); import abc_hair_exporter; "
                "runpy.run_path({new!a},run_name='__main__')"
            ).format(old=str(old), new=str(new / "launch.py"))
            result = subprocess.run([sys.executable, "-c", bootstrap], cwd=str(unrelated),
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "new")
            blocked_code = "try:\n    " + bootstrap.replace("**k:False", "**k:True") + "\nexcept RuntimeError as exc:\n    print(ascii(str(exc)), flush=True)\n    sys.exit(31)"
            blocked = subprocess.run([sys.executable, "-c", blocked_code],
                                     cwd=str(unrelated),capture_output=True,text=True)
            self.assertEqual(blocked.returncode, 31, (blocked.stdout, blocked.stderr))
            self.assertIn(ascii("关闭旧版")[1:-1], blocked.stdout)



if __name__ == "__main__":
    unittest.main()
