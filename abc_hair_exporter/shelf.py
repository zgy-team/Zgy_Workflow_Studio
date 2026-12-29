# -*- coding: utf-8 -*-
"""Install the exporter on Maya's currently selected shelf."""
import base64
import os
import re

from maya import cmds, mel

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_MARKER = "abc_hair_exporter.launcher"


def _launch_command(launcher):
    # Keep the MEL-serialized Python callback ASCII regardless of installation path.
    token = base64.b64encode(launcher.encode("utf-8")).decode("ascii")
    return (
        "import os, base64, runpy\n"
        "from maya import cmds\n"
        "_launcher = base64.b64decode({!r}).decode('utf-8')\n"
        "if os.path.isfile(_launcher):\n"
        "    runpy.run_path(_launcher, run_name='__main__')\n"
        "else:\n"
        "    cmds.warning('ABC Hair Exporter: tool moved or missing. Reinstall the shelf button.')\n"
    ).format(token)


def _stamp(filename):
    try:
        info = os.stat(filename)
        return info.st_ino, info.st_size, info.st_mtime_ns
    except OSError:
        return None


def _has_button(filename, cookie):
    try:
        with open(filename, "rb") as stream:
            data = stream.read()
        return _MARKER.encode("ascii") in data and cookie in data
    except OSError:
        return False


def install_shelf(*_args):
    """Create/update this tool in the selected shelf; verify the native save."""
    try:
        launcher = os.path.join(_ROOT, "launch.py")
        if not os.path.isfile(launcher):
            raise RuntimeError("找不到启动文件，请完整解压后重试")
        tabs = mel.eval("global string $gShelfTopLevel; string $abcHairShelfRoot = $gShelfTopLevel;")
        selected = cmds.shelfTabLayout(tabs, query=True, selectTab=True) if tabs else None
        if selected and "|" not in selected and cmds.shelfLayout(tabs + "|" + selected, exists=True):
            selected = tabs + "|" + selected
        if not selected or not cmds.shelfLayout(selected, exists=True):
            raise RuntimeError("找不到当前工具架，请先选中一个工具架标签")
        name = selected.rsplit("|", 1)[-1]
        if not re.fullmatch(r"[^|/\\:\x00-\x1f]+", name) or name in (".", ".."):
            raise RuntimeError("当前工具架名称不可保存")
        icon = os.path.join(os.path.dirname(__file__), "resources", "icons", "abc_hair_exporter.png")
        icon = icon.replace("\\", "/") if os.path.isfile(icon) else "commandButton.png"
        annotation = "ABC Hair Exporter [" + _MARKER + "]"
        def matching_button(child):
            return cmds.shelfButton(child, exists=True) and (
                cmds.shelfButton(child, query=True, docTag=True) == _MARKER or
                cmds.shelfButton(child, query=True, annotation=True) == annotation
            )
        children = cmds.shelfLayout(selected, query=True, childArray=True) or []
        paths = [child if "|" in child else selected + "|" + child for child in children]
        existing = next((child for child in paths if matching_button(child)), None)
        values = dict(label="ABC Hair", annotation=annotation, docTag=_MARKER,
                      image1=icon, sourceType="python", command=_launch_command(launcher))
        if existing:
            cmds.shelfButton(existing, edit=True, **values)
        else:
            cmds.shelfButton(parent=selected, **values)
    except Exception as exc:
        cmds.warning("ABC Hair Exporter：未能添加到工具架：{}".format(exc))
        return False
    try:
        directory = cmds.internalVar(userShelfDir=True)
        if not isinstance(directory, str) or not os.path.isabs(directory):
            raise RuntimeError("Maya 用户工具架目录不可用")
        stem = os.path.join(directory, "shelf_" + name)
        mel_file = stem + ".mel"
        previous_exact = _stamp(stem)
        if not cmds.saveShelf(selected, stem):
            raise RuntimeError("Maya 未确认保存")
        cookie = base64.b64encode(launcher.encode("utf-8"))
        if not _has_button(mel_file, cookie):
            # Normally Maya appends .mel. If this build wrote the exact provided
            # filename, accept only its newly updated, verified shelf content.
            if _stamp(stem) != previous_exact and _has_button(stem, cookie):
                os.replace(stem, mel_file)
            if not _has_button(mel_file, cookie):
                raise RuntimeError("工具架文件未包含新的导出器按钮")
    except Exception as exc:
        cmds.warning("ABC Hair Exporter：按钮已放到当前工具架，但未确认写入磁盘，重启后可能丢失：{}".format(exc))
        return False
    try:
        cmds.inViewMessage(amg="ABC Hair Exporter 已保存到当前工具架", pos="midCenter", fade=True)
    except Exception:
        print("ABC Hair Exporter 已保存到当前工具架")
    return True
