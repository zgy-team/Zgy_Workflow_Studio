# -*- coding: utf-8 -*-
"""测试拖拽安装所用的显式重置，不依赖 Maya。"""
import runpy
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from test_preferences_shelf import PreferencesMock, maya
import abc_hair_exporter
from abc_hair_exporter import preferences


class ResetTests(unittest.TestCase):
    def test_reset_defaults_do_not_reimport_old_preferences(self):
        with tempfile.TemporaryDirectory() as root, patch.object(preferences, "_project_root", return_value=root):
            maya = PreferencesMock(root)
            maya.old.update(abcExp_outputDir="旧设置", abcExp_csvStep=5, otherTool=True)
            self.assertEqual(preferences.load(maya, "outputDir", ""), "旧设置")
            self.assertTrue(preferences.save(maya, {"customName":"固定名", "csvOn":True}))
            self.assertTrue(preferences.reset(maya))
            self.assertEqual(preferences.load(maya, "outputDir", ""), "")
            self.assertEqual(preferences.load(maya, "customName", ""), "")
            self.assertEqual(preferences.load(maya, "csvStep", 1), 1)
            self.assertIs(preferences.load(maya, "csvOn", False), False)
            self.assertTrue(preferences.save(maya, {"outputDir":"新设置"}))
            self.assertEqual(preferences.load(maya, "outputDir", ""), "新设置")
            self.assertEqual(preferences.load(maya, "csvStep", 1), 1)
            self.assertIs(maya.old["otherTool"], True)

    def test_failure_preserves_settings_and_unknown_schema_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as root, patch.object(preferences, "_project_root", return_value=root):
            maya = PreferencesMock(root)
            self.assertTrue(preferences.save(maya, {"csvStep":3}))
            with patch.object(preferences.os, "replace", side_effect=PermissionError("fixture")):
                self.assertFalse(preferences.reset(maya))
            self.assertIn("无法重置", maya.warnings[-1])
            self.assertEqual(preferences.load(maya, "csvStep", 1), 3)
            path = Path(root) / "config" / preferences._FILENAME
            path.write_text('{"schema":999}', encoding="utf-8")
            self.assertFalse(preferences.reset(maya))
            self.assertEqual(path.read_text(encoding="utf-8"), '{"schema":999}')

    def test_launcher_reset_is_explicit_and_happens_before_show(self):
        with tempfile.TemporaryDirectory() as root, patch.object(preferences, "_project_root", return_value=root):
            cmds = PreferencesMock(root)
            script = Path(__file__).resolve().parents[1] / "launch.py"
            before_show = []
            def show():
                before_show.append(preferences.load(cmds, "csvStep", 1))
            self.assertTrue(preferences.save(cmds, {"csvStep":4}))
            with patch.object(maya, "cmds", cmds), patch.object(abc_hair_exporter, "show", show):
                runpy.run_path(str(script))
                runpy.run_path(str(script), init_globals={"ABC_RESET_PREFERENCES":True})
            self.assertEqual(before_show, [4, 1])
            self.assertEqual(preferences.load(cmds, "outputDir", ""), "")
