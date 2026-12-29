# -*- coding: utf-8 -*-
"""仅给导出器窗口加样式，不改 Maya 全局主题。"""
import io
import os
import sys

_RESOURCES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources")


# 国风色板：源色不变，深浅派生只用于保证文字对比度和界面层次。
PALETTE = {
    "cinnabar": "#9D2933",  # 绛红 · 危险/失败
    "gold": "#D4AF37",      # 鎏金 · 主操作/选中
    "green": "#4A5F44",     # 黛绿 · 成功
    "navy": "#2C3E50",      # 藏青 · 主工作区
    "tea": "#C8A276",       # 茶褐 · 辅助信息
    "moon": "#F2E8D5",      # 月白 · 正文
}
CANVAS = "#17242E"
SURFACE = "#22323F"
INPUT = "#192934"
BORDER = "#415361"
MUTED = "#B7BCC0"
SELECTED = "#38434A"
DANGER_TEXT = "#F5B6BA"
WARN_TEXT = "#E6BD8D"

STATE_STYLE = {
    "等待": ("#354653", PALETTE["moon"]),
    "导出中": (PALETTE["gold"], CANVAS),
    "完成": (PALETTE["green"], PALETTE["moon"]),
    "部分完成": ("#5B4937", WARN_TEXT),
    "失败": (PALETTE["cinnabar"], PALETTE["moon"]),
    "中断": ("#5B4937", WARN_TEXT),
}


def rgb(color):
    return tuple(int(color[i:i+2],16)/255.0 for i in (1,3,5))


def resource_icon_path():
    return os.path.join(_RESOURCES, "icons", "abc_hair_exporter.png")


def window_size(value):
    try:
        width, height = value
        return max(350, min(1200, int(width))), max(320, min(900, int(height)))
    except (ValueError, TypeError, OverflowError):
        return 500, 680


def style_native(window_name, controls):
    try:
        from maya import OpenMayaUI
        if "PySide6.QtWidgets" in sys.modules and "PySide2.QtWidgets" not in sys.modules:
            from PySide6 import QtGui, QtWidgets
            from shiboken6 import wrapInstance
        else:
            try:
                from PySide2 import QtGui, QtWidgets
                from shiboken2 import wrapInstance
            except ImportError:
                from PySide6 import QtGui, QtWidgets
                from shiboken6 import wrapInstance
        pointer = OpenMayaUI.MQtUtil.findWindow(window_name)
        if not pointer:
            return
        window = wrapInstance(int(pointer), QtWidgets.QWidget)
        window.setProperty("abcExporterRoot", True)
        window.setMinimumSize(350, 320)
        screen = window.screen() if hasattr(window, "screen") else QtWidgets.QApplication.primaryScreen()
        if screen:
            room = screen.availableGeometry()
            width, height = window_size((window.width(), window.height()))
            width = min(width, max(350, room.width() - 24))
            height = min(height, max(320, room.height() - 56))
            if (window.width(), window.height()) != (width, height):
                window.resize(width, height)
        icon = resource_icon_path()
        if os.path.isfile(icon):
            window.setWindowIcon(QtGui.QIcon(icon))
        for key, role in (("hero", "hero"), ("subtitle", "subtle"),
                          ("status", "subtle"), ("hairWarning", "warning"),
                          ("export", "primary"), ("queueStart", "primary"),
                          ("queueCancelCurrent", "danger"), ("cancelExport", "danger")):
            path = controls.get(key)
            pointer = OpenMayaUI.MQtUtil.findControl(path) if path else None
            if pointer:
                wrapInstance(int(pointer), QtWidgets.QWidget).setProperty("abcRole", role)
        with io.open(os.path.join(_RESOURCES, "dark.qss"), encoding="utf-8") as style:
            window.setStyleSheet(style.read())
    except (ImportError, AttributeError, IOError, RuntimeError, TypeError, ValueError):
        # Qt 不可用时仍保留 Maya 原生控件和现有导出回调。
        return
