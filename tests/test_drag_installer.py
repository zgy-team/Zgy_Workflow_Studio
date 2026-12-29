# -*- coding: utf-8 -*-
"""Drag callback uses synthetic Maya UI. No production Maya files."""
import contextlib
import importlib
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
installer_globals = runpy.run_path(str(PROJECT / "install_abc_hair_exporter_v1_13_0.py"))
drop = installer_globals["onMayaDroppedPythonFile"]
state = drop.__globals__


class MayaFixture:
    def __init__(self, root):
        self.scripts = root / "Maya 脚本"
        self.prefs = root / "设置"
        self.open = False
        self.legacy = False
        self.choice = state["KEEP"]
        self.warning_messages = []
        self.prompts = 0
        self.shelf_count = 0
        self.reset_count = 0
        self.shelf_ok = True

    def about(self, **kwargs):
        return False

    def internalVar(self, **kwargs):
        return str(self.scripts if kwargs.get("userScriptDir") else self.prefs)

    def window(self, *_args, **_kwargs):
        return self.open

    def confirmDialog(self, **kwargs):
        self.prompts += 1
        assert kwargs["defaultButton"] == state["KEEP"]
        return self.choice

    def optionVar(self, **kwargs):
        return ["otherTool"] + (["abcExp_csvOn"] if self.legacy else [])

    def warning(self, text):
        self.warning_messages.append(text)


@contextlib.contextmanager
def fixture():
    with tempfile.TemporaryDirectory(prefix="路径 with spaces ") as temporary:
        root = Path(temporary)
        source = root / "解压 archive"
        source.mkdir()
        for rel in state["FILES"]:
            file = source / rel
            file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(PROJECT / rel, file)
        # Test real launch.py import and callable handoff without real Maya UI.
        package = source / "abc_hair_exporter"
        (package / "__init__.py").write_text(
            "__version__ = {!r}\nfrom maya import cmds\ndef show(): cmds.open = True\n".format(state["VERSION"][1:]), encoding="utf-8")
        (package / "shelf.py").write_text(
            "from maya import cmds\ndef install_shelf():\n    cmds.shelf_count += 1\n    return cmds.shelf_ok\n",
            encoding="utf-8")
        (package / "preferences.py").write_text(
            "def reset(cmds):\n    assert not cmds.open\n    cmds.reset_count += 1\n    return True\n",
            encoding="utf-8")
        cfg = MayaFixture(root)
        maya = types.ModuleType("maya")
        maya.cmds = cfg
        old_path = list(sys.path)
        with patch.dict(sys.modules, {"maya": maya}), patch.dict(state, {"__file__": str(source / "install_abc_hair_exporter_v1_13_0.py")}):
            for name in list(sys.modules):
                if name == "abc_hair_exporter" or name.startswith("abc_hair_exporter."):
                    del sys.modules[name]
            try:
                yield source, cfg, cfg.scripts / "ABC_Hair_Exporter" / state["VERSION"]
            finally:
                sys.path[:] = old_path


class DropTests(unittest.TestCase):
    def test_missing_or_wrong_ui_kit_blocks_install(self):
        with fixture() as (source,cfg,_):
            missing=source/"zgy_ui"/"resources"/"glass.qss"
            contents=missing.read_bytes()
            missing.unlink()
            self.assertFalse(drop())
            self.assertFalse(cfg.open)
            missing.write_bytes(contents)
            init=source/"zgy_ui"/"__init__.py"
            init.write_text('__version__ = "0.9.0"\n',encoding="utf-8")
            self.assertFalse(drop())
            self.assertFalse(cfg.open)
            self.assertIn("UI Kit",cfg.warning_messages[-1])

    def test_import_and_drop_run_in_place_without_copy(self):
        with fixture() as (source, cfg, _installed):
            self.assertFalse(cfg.scripts.exists())
            self.assertTrue(drop("unused", event=3))
            self.assertTrue(cfg.open)
            self.assertEqual(cfg.prompts, 0)
            self.assertEqual(cfg.shelf_count, 1)
            self.assertEqual(Path(sys.modules["abc_hair_exporter"].__file__).parent.parent, source)
            original = (source / "launch.py").read_bytes()
            cfg.open = False
            self.assertTrue(drop())
            self.assertEqual((source / "launch.py").read_bytes(), original)
            self.assertEqual(cfg.prompts, 1)
            self.assertEqual(cfg.reset_count, 0)
            self.assertFalse(cfg.scripts.exists())

    def test_reset_runs_after_old_ui_closed_and_cancel_does_not_install(self):
        with fixture() as (_, cfg, installed):
            cfg.legacy = True
            cfg.choice = state["CANCEL"]
            self.assertFalse(drop())
            self.assertFalse(installed.exists())
            cfg.open = True
            fake = types.SimpleNamespace(running=False, close=lambda: setattr(cfg, "open", False))
            with patch.dict(sys.modules, {"abc_hair_exporter.ui": types.SimpleNamespace(_UI_INSTANCE=fake)}):
                cfg.choice = state["RESET"]
                self.assertTrue(drop())
            self.assertEqual(cfg.reset_count, 1)

    def test_busy_and_missing_payload_do_not_write(self):
        with fixture() as (source, cfg, installed):
            with patch.dict(sys.modules, {"abc_hair_exporter.core": types.SimpleNamespace(_BACKGROUND_JOB=object())}):
                self.assertFalse(drop())
            self.assertFalse(cfg.scripts.exists())
            (source / "abc_hair_exporter" / "worker.py").unlink()
            self.assertFalse(drop())
            self.assertFalse(installed.exists())
            self.assertIn("完整解压", cfg.warning_messages[-1])

    def test_complete_old_package_is_rejected_without_writes(self):
        with fixture() as (source, cfg, installed):
            old_init = source / "abc_hair_exporter" / "__init__.py"
            old_init.write_text('__version__ = "1.8.6"\n', encoding="utf-8")
            self.assertFalse(drop())
            self.assertFalse(installed.exists())
            self.assertFalse(cfg.scripts.exists())
            self.assertIn("版本不匹配", cfg.warning_messages[-1])

    def test_same_name_stays_cached_but_versioned_drag_loads_new_package(self):
        with fixture() as (source, cfg, installed):
            # 模拟 Maya 按 py 文件的模块名导入。更换目录不会清掉同名模块缓存。
            old = source.parent / "Earlier 1.8.7"
            old.mkdir()
            (old / "install_drag_to_maya.py").write_text(
                'VERSION = "V1.8.7"\ndef onMayaDroppedPythonFile(): return VERSION\n', encoding="utf-8")
            (source / "install_drag_to_maya.py").write_text(
                'VERSION = "V1.8.8"\ndef onMayaDroppedPythonFile(): return VERSION\n', encoding="utf-8")
            shutil.copyfile(PROJECT / "install_abc_hair_exporter_v1_13_0.py",
                            source / "install_abc_hair_exporter_v1_13_0.py")
            sys.path.insert(0, str(old))
            cached = importlib.import_module("install_drag_to_maya")
            self.assertEqual(cached.onMayaDroppedPythonFile(), "V1.8.7")
            sys.path.insert(0, str(source))
            old_import = importlib.import_module("install_drag_to_maya")
            self.assertIs(old_import, cached)
            self.assertEqual(old_import.onMayaDroppedPythonFile(), "V1.8.7")
            # 连旧导出器也保留在同一 Maya 会话里，不能只测试干净会话。
            previous = types.ModuleType("abc_hair_exporter")
            previous.__file__ = str(old / "abc_hair_exporter" / "__init__.py")
            previous.__version__ = "1.8.7"
            sys.modules["abc_hair_exporter"] = previous
            new = importlib.import_module("install_abc_hair_exporter_v1_13_0")
            self.assertTrue(new.onMayaDroppedPythonFile())
            self.assertEqual(sys.modules["abc_hair_exporter"].__version__, "1.13.0")
            self.assertEqual(Path(sys.modules["abc_hair_exporter"].__file__).parent.parent, source)
            self.assertEqual(cfg.shelf_count, 1)

    def test_launcher_refreshes_stale_memory_same_path(self):
        with fixture() as (source, cfg, installed):
            self.assertTrue(drop())
            cfg.open = False
            old = sys.modules["abc_hair_exporter"]
            old.__version__ = "1.8.7"
            self.assertTrue(drop())
            self.assertIsNot(sys.modules["abc_hair_exporter"], old)
            self.assertEqual(sys.modules["abc_hair_exporter"].__version__, "1.13.0")
            self.assertEqual(cfg.shelf_count, 2)
            self.assertTrue(cfg.open)
            self.assertFalse(installed.exists())

    def test_fresh_version_mismatch_still_prevents_show_or_shelf(self):
        with fixture() as (source, cfg, installed):
            init = source / "abc_hair_exporter" / "__init__.py"
            original = init.read_text(encoding="utf-8")
            init.write_text(original + '\nglobals()["__version__"] = "1.8.7"\n', encoding="utf-8")
            self.assertFalse(drop())
            self.assertEqual(cfg.shelf_count, 0)
            self.assertFalse(cfg.open)
            self.assertIn("不是 V1.13.0", cfg.warning_messages[-1])
            self.assertFalse(cfg.scripts.exists())

    def test_portable_copy_priority_and_old_install_never_modified(self):
        with fixture() as (source, cfg, installed):
            shutil.copyfile(PROJECT / "abc_hair_exporter" / "preferences.py",
                            source / "abc_hair_exporter" / "preferences.py")
            name = "abc_hair_exporter_preferences.json"
            local = source / "config" / name
            shared = installed.parent / "config" / name
            shared.parent.mkdir(parents=True)
            old = '{"schema":1,"general":{"csvStep":4},"scenes":{}}'
            shared.write_text(old, encoding="utf-8")
            self.assertTrue(drop())
            self.assertIn('"csvStep": 4', local.read_text(encoding="utf-8"))
            self.assertFalse(installed.exists())
            local_bytes = local.read_bytes()
            self.assertEqual(shared.read_text(encoding="utf-8"), old)
            cfg.open = False
            self.assertTrue(drop())
            self.assertEqual(local.read_bytes(), local_bytes)
            self.assertEqual(shared.read_text(encoding="utf-8"), old)


    def test_import_from_previously_loaded_portable_project(self):
        with fixture() as (source, cfg, _):
            shutil.copyfile(PROJECT / "abc_hair_exporter" / "preferences.py",
                            source / "abc_hair_exporter" / "preferences.py")
            old = source.parent / "previous portable"
            old_file = old / "abc_hair_exporter" / "__init__.py"
            old_file.parent.mkdir(parents=True)
            old_file.touch()
            prev = types.ModuleType("abc_hair_exporter")
            prev.__file__ = str(old_file)
            prev.__version__ = "1.9.3"
            sys.modules["abc_hair_exporter"] = prev
            prior = old / "config" / state["PREF_FILE"]
            prior.parent.mkdir()
            prior.write_text('{"schema":1,"general":{"controllers":["|rig:ctrl"]},"scenes":{}}', encoding="utf-8")
            before = prior.read_bytes()
            self.assertTrue(drop())
            self.assertIn("|rig:ctrl",(source / "config" / state["PREF_FILE"]).read_text(encoding="utf-8"))
            self.assertEqual(prior.read_bytes(),before)

    def test_unowned_old_directory_untouched_and_shelf_failure_is_partial(self):
        with fixture() as (source, cfg, installed):
            installed.mkdir(parents=True)
            keep = installed / "user-file.txt"
            keep.write_text("do not touch", encoding="utf-8")
            cfg.shelf_ok = False
            self.assertFalse(drop())
            self.assertTrue(cfg.open)
            self.assertEqual(Path(sys.modules["abc_hair_exporter"].__file__).parent.parent, source)
            self.assertEqual(keep.read_text(encoding="utf-8"), "do not touch")
            self.assertIn("工具架未确认保存", cfg.warning_messages[-1])


if __name__ == "__main__":
    unittest.main()
