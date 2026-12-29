# -*- coding: utf-8 -*-
"""在 Maya Script Editor 中通过 exec(compile(...)) 启动。"""
import os
import importlib
import sys

# 使用说明中的启动代码会传入真实 launch.py 路径。
# 如直接粘贴本文件，请先把 TOOL_DIR 改为解压后的工具目录。
TOOL_DIR = r""
if not TOOL_DIR:
    source = globals().get("__file__", "")
    if source and os.path.basename(source) == "launch.py":
        TOOL_DIR = os.path.dirname(os.path.abspath(source))
if not TOOL_DIR or not os.path.isfile(os.path.join(TOOL_DIR, "abc_hair_exporter", "core.py")):
    raise RuntimeError("请将 TOOL_DIR 设置为包含 abc_hair_exporter 文件夹的解压目录。")
TOOL_DIR = os.path.realpath(os.path.abspath(TOOL_DIR))
_target = os.path.normcase(os.path.join(TOOL_DIR, "abc_hair_exporter", "__init__.py"))
_loaded = sys.modules.get("abc_hair_exporter")
_loaded_file = getattr(_loaded, "__file__", None)
_expected = globals().get("ABC_EXPECT_VERSION")
_stale = _expected is not None and getattr(_loaded, "__version__", None) != _expected
if _loaded and (not _loaded_file or os.path.normcase(os.path.realpath(_loaded_file)) != _target or _stale):
    from maya import cmds
    _old_core = sys.modules.get("abc_hair_exporter.core")
    if (getattr(_old_core, "_EXPORT_RUNNING", False) or getattr(_old_core, "_PIPELINE_RUNNING", False)
            or getattr(_old_core, "_BACKGROUND_JOB", None) is not None
            or cmds.window("abcExportWin", exists=True)):
        raise RuntimeError("请先结束导出并关闭旧版 ABC Hair Exporter，再打开此版本。")
    for _module_name in tuple(sys.modules):
        if _module_name == "abc_hair_exporter" or _module_name.startswith("abc_hair_exporter."):
            del sys.modules[_module_name]

# Ensure a second unpacked copy or current working directory cannot shadow the launcher.
if TOOL_DIR in sys.path:
    sys.path.remove(TOOL_DIR)
sys.path.insert(0, TOOL_DIR)
importlib.invalidate_caches()
import abc_hair_exporter
if os.path.normcase(os.path.realpath(abc_hair_exporter.__file__)) != _target:
    raise RuntimeError("加载到的 ABC Hair Exporter 路径与工具架记录不一致，请重新安装工具架按钮。")
if _expected is not None and getattr(abc_hair_exporter, "__version__", None) != _expected:
    raise RuntimeError("当前加载的导出器不是 V{}，没有打开旧窗口或更新工具架。请重启 Maya 后拖入新版安装脚本。".format(_expected))
if globals().get("ABC_RESET_PREFERENCES") is True:
    from maya import cmds
    from abc_hair_exporter import preferences
    if not preferences.reset(cmds):
        raise RuntimeError("未能重置导出器设置，请检查 Maya 用户设置目录。")
elif globals().get("ABC_IMPORT_PREFERENCES"):
    from maya import cmds
    from abc_hair_exporter import preferences
    if not preferences.import_portable(cmds, globals()["ABC_IMPORT_PREFERENCES"]):
        raise RuntimeError("未能导入项目 config，请检查文件访问权限。")
abc_hair_exporter.show()
