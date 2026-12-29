# -*- coding: utf-8 -*-
"""原生 Maya UI 替身烟测，复用持续维护的测试，不需要 Maya 许可证。"""
import unittest
from test_ui_workflow import WorkflowTests
from test_abc_selection import ModelUITests

if __name__ == "__main__":
    suite = unittest.TestSuite([
        WorkflowTests("test_settings_shelf_and_cross_scene_restore"),
        WorkflowTests("test_all_registered_settings_roundtrip_local_file"),
        ModelUITests("test_pick_persist_reopen_new_scene_and_clear"),
        ModelUITests("test_old_config_remains_root_mode"),
    ])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
