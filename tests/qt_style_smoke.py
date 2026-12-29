# -*- coding: utf-8 -*-
"""Qt 窗体样式 / 图标烟测。不启动 Maya。"""
import sys
import types
try:
    from PySide6 import QtWidgets
    from shiboken6 import getCppPointer
except ImportError:
    from PySide2 import QtWidgets
    from shiboken2 import getCppPointer
from abc_hair_exporter.ui_style import resource_icon_path, style_native, window_size, PALETTE

app = QtWidgets.QApplication([])
window = QtWidgets.QWidget()
window.resize(500, 680)
title = QtWidgets.QLabel("动画缓存导出", window)
button = QtWidgets.QPushButton("开始导出", window)
untouched = QtWidgets.QWidget()
maya = types.ModuleType("maya")
maya.OpenMayaUI = types.SimpleNamespace(MQtUtil=types.SimpleNamespace(
    findWindow=lambda name: getCppPointer(window)[0],
    findControl=lambda name: getCppPointer({"title":title, "export":button}[name])[0],
))
sys.modules["maya"] = maya
style_native("abcExportWin", {"hero":"title","export":"export"})
assert not window.windowIcon().isNull(), resource_icon_path()
assert window.minimumWidth() == 350 and window.minimumHeight() == 320
assert title.property("abcRole") == "hero" and button.property("abcRole") == "primary"
assert all(value in window.styleSheet() for value in PALETTE.values())
assert untouched.styleSheet() == "" and app.styleSheet() == ""
assert window_size(None) == (500, 680) and window_size([10, 9999]) == (350, 900)
print("Qt scoped style, 64px icon, control roles and window size passed")
