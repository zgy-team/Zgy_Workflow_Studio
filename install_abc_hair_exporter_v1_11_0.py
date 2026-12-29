# -*- coding: utf-8 -*-
"""完整解压后拖到 Maya 视口。普通 import 不安装。"""
import ast
import os
from pathlib import Path
import runpy
import sys

VERSION = "V1.11.0"
PREF_FILE = "abc_hair_exporter_preferences.json"
KEEP, RESET, CANCEL = "保留我的设置", "重置本工具设置", "取消"
FILES = ("launch.py", "run_export_job.py") + tuple("export_workbench/" + part for part in ("__init__.py", "model.py", "runner.py", "receipt.py", "adapters/__init__.py", "adapters/maya.py", "adapters/blender.py")) + tuple("abc_hair_exporter/" + part for part in (
    "__init__.py", "abc_config.py", "abc_selection.py", "core.py", "extra_csv.py", "preferences.py",
    "progress.py", "eta.py", "disk_space.py", "resume.py", "reference_swap.py", "batch_queue.py", "batch_ui.py", "shelf.py", "ui.py", "ui_style.py", "qt_controller.py", "qt_layout.py", "ui_kit_boundary.py", "kit_update.py", "kit_update_panel.py", "worker.py",
    "resources/dark.qss", "resources/qt-dark.qss",
    "resources/icons/abc_hair_exporter.png", "resources/icons/abc_hair_exporter.svg",
    "resources/icons/checkbox-check.svg", "resources/icons/chevron-down.svg",
)) + tuple("zgy_ui/" + part for part in (
    "__init__.py","theme.py","qt.py","widgets.py","components.py","liquid.py", "interaction.py","material.py","motion.py",
    "resources/daiqing_palette.json","resources/glass.qss","resources/check-dark.svg",
    "resources/check-light.svg","resources/arrow-dark.svg","resources/arrow-light.svg",
))


def _file(root, relative):
    path = root
    for part in relative.split("/"):
        path = path / part
        if path.is_symlink():
            raise RuntimeError("拒绝加载链接：{}".format(relative))
    if not path.is_file():
        raise RuntimeError("缺少 {}。请完整解压，再拖入。".format(relative))
    return path


def _validate_source(root):
    # 不执行源包即可识别版本，避免把安装脚本单独拷进旧包后误装旧代码。
    init = _file(root, "abc_hair_exporter/__init__.py")
    tree = ast.parse(init.read_text(encoding="utf-8-sig"))
    versions = [stmt.value.value for stmt in tree.body if isinstance(stmt, ast.Assign)
                and isinstance(stmt.value, ast.Constant)
                and any(isinstance(target, ast.Name) and target.id == "__version__"
                        for target in stmt.targets)]
    if versions != [VERSION[1:]]:
        raise RuntimeError("安装脚本与工具包版本不匹配。请完整解压 {}，不要混用旧版文件。".format(VERSION))
    for relative in FILES:
        _file(root, relative)
    kit_init = _file(root,"zgy_ui/__init__.py")
    kit_tree = ast.parse(kit_init.read_text(encoding="utf-8-sig"))
    kit_versions = [stmt.value.value for stmt in kit_tree.body if isinstance(stmt, ast.Assign)
                    and isinstance(stmt.value, ast.Constant)
                    and any(isinstance(target,ast.Name) and target.id=="__version__" for target in stmt.targets)]
    if kit_versions != ["1.5.4"]:
        raise RuntimeError("Zgy UI Kit 版本不符，请完整解压当前工具包。")


def _old_window():
    return getattr(sys.modules.get("abc_hair_exporter.ui"), "_UI_INSTANCE", None)


def _tasks_busy():
    core = sys.modules.get("abc_hair_exporter.core")
    return (getattr(core, "_EXPORT_RUNNING", False) or getattr(core, "_PIPELINE_RUNNING", False)
            or getattr(core, "_BACKGROUND_JOB", None) is not None
            or getattr(_old_window(), "running", False))


def _close_open_window(cmds):
    if not cmds.window("abcExportWin", exists=True):
        return
    close = getattr(_old_window(), "close", None)
    if callable(close):
        close()
    if cmds.window("abcExportWin", exists=True):
        raise RuntimeError("请先结束导出、关闭旧版窗口，再重新拖入。")


def _old_shared_config(cmds):
    # Read only from the previous installer location; do not create it.
    try:
        directory = cmds.internalVar(userScriptDir=True)
    except (ValueError, RuntimeError, AttributeError):
        return None
    if isinstance(directory, str) and os.path.isabs(directory):
        return Path(directory) / "ABC_Hair_Exporter" / "config" / PREF_FILE
    return None


def _previous_portable_config(source):
    # The previous tool in this same Maya session is an exact, known project.
    filename = getattr(sys.modules.get("abc_hair_exporter"), "__file__", None)
    if not filename:
        return None
    root = Path(filename).resolve().parent.parent
    if root == source:
        return None
    return root / "config" / PREF_FILE


def _has_previous(cmds, local, shared):
    if (sys.modules.get("abc_hair_exporter") or os.path.lexists(local)
            or shared is not None and shared.is_file() or cmds.window("abcExportWin", exists=True)):
        return True
    try:
        pref = cmds.internalVar(userPrefDir=True)
        if pref and (Path(pref) / PREF_FILE).is_file():
            return True
        return any(isinstance(name, str) and name.startswith("abcExp_")
                   for name in (cmds.optionVar(list=True) or []))
    except (ValueError, RuntimeError, AttributeError):
        return False


def onMayaDroppedPythonFile(*_args, **_kwargs):
    from maya import cmds
    opened = False
    try:
        if cmds.about(batch=True):
            raise RuntimeError("请在 Maya 图形界面的视口里拖入。")
        if _tasks_busy():
            raise RuntimeError("正在导出，请等任务结束再拖入。")
        source = Path(__file__).resolve().parent
        _validate_source(source)
        local = source / "config" / PREF_FILE
        shared = _old_shared_config(cmds)
        previous = _previous_portable_config(source)
        choice = KEEP
        if _has_previous(cmds, local, shared):
            choice = cmds.confirmDialog(title="ABC Hair Exporter 便携启动",
                message="从当前脚本目录打开，并更新当前工具架入口。不复制程序。\n"
                        "是否保留已有设置？重置仅作用于当前目录的本工具设置。",
                button=[KEEP, RESET, CANCEL], defaultButton=KEEP,
                cancelButton=CANCEL, dismissString=CANCEL)
            if choice not in (KEEP, RESET):
                return False
        if _tasks_busy():
            raise RuntimeError("已有任务开始执行，本次未打开。")
        writable = local.parent if local.parent.is_dir() else source
        if not os.access(str(writable), os.W_OK):
            cmds.warning("当前脚本目录可能不可写，设置将无法保存。请将完整目录放到可写位置后重新添加工具架。")
        _close_open_window(cmds)
        # Recheck after closing the old tool: it may have just flushed config.
        import_file = None
        if choice == KEEP and not os.path.lexists(local):
            import_file = next((path for path in (previous, shared)
                                if path is not None and path.is_file()), None)
        runpy.run_path(str(source / "launch.py"), run_name="__main__",
                       init_globals={"ABC_RESET_PREFERENCES": choice == RESET,
                                     "ABC_EXPECT_VERSION": VERSION[1:],
                                     "ABC_IMPORT_PREFERENCES": str(import_file) if import_file else None})
        opened = cmds.window("abcExportWin", exists=True)
        if not opened:
            raise RuntimeError("未能确认导出窗口已打开。")
        from abc_hair_exporter.shelf import install_shelf
        if not install_shelf():
            cmds.warning("已从当前目录打开，但工具架未确认保存。请点窗口中的「添加到工具架」重试。")
            return False
        print("[ABC Hair Exporter] 已从当前目录打开 {}，当前工具架已保存：{}".format(VERSION, source))
        return True
    except Exception as error:
        status = "已打开，未完成工具架设置" if opened else "未能打开本目录的导出器"
        cmds.warning("ABC Hair Exporter：{}。{}".format(status, error))
        return False
