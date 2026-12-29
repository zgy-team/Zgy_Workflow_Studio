# -*- coding: utf-8 -*-
"""PySide widget adapter for the shared Maya UI controller."""
from . import __version__, core
from .ui import ABCExporterWindow, install_shelf, window_size
from .ui_kit_boundary import kit as _kit
from ._zgy_ui.theme import THEME_IDS, theme, theme_for, status_colors


def create_modern_window():
    from maya.OpenMayaUI import MQtUtil
    from .qt_layout import QtCore, QtGui, QtWidgets, build_window, sync_timeline_readout
    if QtWidgets.__name__.startswith("PySide2."):
        import shiboken2 as shiboken
    else:
        import shiboken6 as shiboken

    class QtExporterWindow(ABCExporterWindow, QtWidgets.QWidget):
        def __init__(self):
            QtWidgets.QWidget.__init__(self)
            ABCExporterWindow.__init__(self)
            self._qt_controls = {}
            self._native_wrappers = []
            self.setObjectName("abcHairExporterModernBody")

        def _install_shelf_button(self):
            return install_shelf()

        @staticmethod
        def _csv_default_node():
            return core.extra_csv.DEFAULT_NODE

        def bind(self, key, widget, default, callback=None):
            """Register a Qt editor against the shared controller's settings map."""
            if isinstance(widget, QtWidgets.QLineEdit):
                get, set_value, changed = widget.text, widget.setText, widget.editingFinished
            elif isinstance(widget, QtWidgets.QCheckBox):
                get, set_value, changed = widget.isChecked, widget.setChecked, widget.toggled
            elif isinstance(widget, QtWidgets.QComboBox):
                get, set_value, changed = widget.currentIndex, widget.setCurrentIndex, widget.currentIndexChanged
            elif isinstance(widget, (QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox, QtWidgets.QSlider)):
                get, set_value, changed = widget.value, widget.setValue, widget.valueChanged
            else:
                raise TypeError("不支持当前 Qt 设置控件：{}".format(key))
            self.controls[key] = widget
            self.defaults[key] = default
            self.settings[key] = (None, None)
            self._qt_controls[key] = (get, set_value)
            if isinstance(widget,QtWidgets.QLineEdit):
                widget.textChanged.connect(widget.setToolTip)
            value = core._opt_load(key, default)
            if key == "uiTheme" and (type(value) is not int or not 0 <= value < len(THEME_IDS)):
                value = 0
            self._set_quiet(key, value)

            def edited(*_args):
                if self.reloading_scene:
                    return
                if key != "outputDir":
                    self._save_key(key)
                (callback or self._update_preview)()
            changed.connect(edited)
            return widget

        def _set_quiet(self, key, value):
            widget = self.controls[key]
            old = widget.blockSignals(True)
            try:
                self._qt_controls[key][1](value)
                if isinstance(widget,QtWidgets.QLineEdit):
                    widget.setToolTip(widget.text())
            finally:
                widget.blockSignals(old)

        def _get(self, key):
            widget = self.controls[key]
            if isinstance(widget, (QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox)):
                previous = widget.blockSignals(True)
                try:
                    widget.interpretText()
                finally:
                    widget.blockSignals(previous)
            return self._qt_controls[key][0]()

        def _set(self, key, value):
            self._set_quiet(key, value)
            self._save_key(key)

        def _control(self, command, widget, **kwargs):
            if kwargs.get("query"):
                if command == "textScrollList" and kwargs.get("selectIndexedItem"):
                    return sorted({index.row() + 1 for index in widget.selectedIndexes()})
                raise TypeError("不支持当前 Qt 控件查询")
            if kwargs.get("removeAll"):
                widget.clear()
            if "append" in kwargs:
                widget.addItem(kwargs["append"])
            if command == "textScrollList" and "selectIndexedItem" in kwargs:
                indexes = kwargs["selectIndexedItem"]
                if isinstance(indexes,int):
                    indexes = [indexes]
                for index in indexes:
                    item = widget.item(int(index)-1)
                    if item is not None:
                        item.setSelected(True)
            if "enable" in kwargs:
                widget.setEnabled(bool(kwargs["enable"]))
            if "manage" in kwargs:
                widget.setVisible(bool(kwargs["manage"]))
            if "label" in kwargs:
                widget.setText(kwargs["label"])
            if "text" in kwargs:
                if hasattr(widget, "setPlainText"):
                    widget.setPlainText(kwargs["text"])
                else:
                    widget.setText(kwargs["text"])

        def _queue_decorate_row(self, widget, index, entry):
            item = widget.item(index)
            if item is None:
                return
            item.setForeground(QtGui.QColor(status_colors(theme_for(self),entry.state)[1]))
            scene = entry.job.get("source_scene") or entry.job.get("source_file") or entry.label
            cfg = entry.config
            bounds = "各场景播放范围" if cfg.get("use_auto_timeline") else "{} ~ {}".format(cfg.get("manual_start"),cfg.get("manual_end"))
            title = entry.label
            for suffix in (" [文件]"," [快照]"):
                if title.endswith(suffix):
                    title=title[:-len(suffix)]
            kinds="/".join(name for key,name in (("enable_abc","ABC"),("enable_hair_ctrl","FBX"),("enable_csv","CSV")) if cfg.get(key))
            if cfg.get("enable_abc") and cfg.get("abc_exact"):
                kinds += " 精确{}".format(len(cfg.get("abc_models") or []))
            detail=" · ".join(filter(None,(kinds,bounds,"磁盘" if entry.job.get("source_file") else "快照")))
            if entry.error and entry.state in ("失败","中断","部分完成"):
                detail=entry.error.strip().splitlines()[-1] if entry.error.strip() else detail
            item.setData(QtCore.Qt.UserRole,{"title":"{:02d}  {}".format(index+1,title),
                                             "subtitle":detail,"status":entry.state})
            tooltip = ["状态：" + entry.state, "源场景：" + scene,
                       "输出目录：" + str(cfg.get("output_dir","")), "帧范围：" + bounds,
                       "文件名：" + str(cfg.get("custom_name") or "场景名称")]
            if cfg.get("reference_replace"):
                tooltip.append("替换引用：" + str(cfg["reference_replace"].get("path","")))
            if entry.error:
                tooltip.append("错误：" + entry.error)
            if entry.log:
                tooltip.append("日志：" + entry.log)
            item.setToolTip("\n".join(tooltip))

        def _queue_summary(self, counts, total, processed):
            for key,value in (("queueStatWait",counts["等待"]),("queueStatActive",counts["导出中"]),
                              ("queueStatDone",counts["完成"]),
                              ("queueStatIssue",counts["部分完成"]+counts["失败"]+counts["中断"])):
                self.controls[key].setText(str(value))
            msg="共 {} 项".format(total) if total else "队列为空"
            if self.batch.pause_requested and self.batch.active:
                msg += " · 本项完成后暂停"
            elif self.batch.active:
                msg += " · 正在导出"
            if self.batch.error:
                msg += " · " + self.batch.error
            self.controls["queueStatus"].setText(msg)

        def _queue_paint_progress(self, processed, total):
            bar = self.controls["queueProgress"]
            bar.setRange(0,max(1,total))
            bar.setValue(processed)
            bar.setFormat("已处理 {} / {} 项".format(processed,total) if total else "等待添加任务")

        def _progress_paint(self, fraction, label):
            if "progress" not in self.controls:
                return
            text, bar = self.controls["progressLabel"], self.controls["progress"]
            text.setText(label)
            text.show()
            bar.show()
            if fraction is None:
                bar.setRange(0, 0)
            else:
                bar.setRange(0, 1000)
                bar.setValue(round(fraction * 1000))
            # Paint only the affected widgets; do not process input or evaluate Maya.
            text.repaint()
            bar.repaint()

        def _sync_enabled(self,*args):
            super(QtExporterWindow,self)._sync_enabled(*args)
            if "preOptionsPanel" in self.controls:
                enabled=self._get("abcOn") and self._get("preRollOn")
                self.controls["preOptionsPanel"].setVisible(bool(enabled))
                self.controls["preDisabledHint"].setVisible(not enabled)

        def _set_range_preview(self, key, title, value):
            # Qt 已在左栏显示列名，避免右栏重复前缀和挤占宽度。
            self._control("text", self.controls[key], edit=True, label=value)

        def _display_timeline(self, start, end):
            sync_timeline_readout(self, (start, end))

        @staticmethod
        def _paint_canvas(widget, styled=False, color=None):
            if widget is None:
                return
            color = color or theme()["canvas"]
            palette = widget.palette()
            palette.setColor(QtGui.QPalette.Window, QtGui.QColor(color))
            widget.setPalette(palette)
            widget.setAutoFillBackground(True)
            widget.setAttribute(QtCore.Qt.WA_StyledBackground, True)
            if not styled:
                # Keep the host's original scoped stylesheet, never append a
                # growing chain on repeated theme changes.
                base = widget.property("dqNativeBaseStyle")
                if base is None:
                    base = widget.styleSheet()
                    widget.setProperty("dqNativeBaseStyle", base)
                widget.setProperty("abcHairNativeCanvas", True)
                widget.setStyleSheet(base+
                    '\nQWidget[abcHairNativeCanvas="true"]{background-color:' + color + ';}')

        def _theme_changed(self, index):
            tokens = theme(index)
            for widget in self._native_wrappers:
                self._paint_canvas(widget, color=tokens["canvas"])
            self._paint_canvas(self, styled=True, color=tokens["canvas"])
            if "queueList" in self.controls:
                self.controls["queueList"].viewport().update()

        def _build(self):
            self.window = core.cmds.window(
                self.WINDOW, title="Zgy Export Workbench  |  V" + __version__,
                widthHeight=window_size((core._opt_load("windowWidth", 760),
                                         core._opt_load("windowHeight", 760))),
                sizeable=True, closeCommand=self._queue_window_closed,
            )
            # The top-level Maya layout may be represented by the window itself,
            # so give the plugin a separate placeholder with its own form constraints.
            form = core.cmds.formLayout(parent=self.window)
            host = core.cmds.formLayout(parent=form)
            edges = ("left", "top", "right", "bottom")
            core.cmds.formLayout(form, edit=True, attachForm=[(host, side, 0) for side in edges])
            pointer = MQtUtil.findLayout(host)
            if not pointer:
                raise RuntimeError("找不到 Maya 原生 Qt 宿主布局")
            host_widget = shiboken.wrapInstance(int(pointer), QtWidgets.QWidget)
            self._native_wrappers = [host_widget]
            get_window = getattr(MQtUtil, "findWindow", None)
            window_ptr = get_window(self.window) if get_window else None
            if window_ptr:
                self._native_wrappers.append(shiboken.wrapInstance(int(window_ptr), QtWidgets.QWidget))
            build_window(self)
            self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
            required = ("body", "status", "export", "result", "close", "openDirectory",
                        "backgroundLog", "progress", "progressLabel", "controllerList", "controllerCount", "hairWarning",
                        "abcPreview", "hairPreview", "fbxPreview", "fbxNotes", "csvPreview",
                        "outputDirStatus", "filePreview")
            if not all(key in self.controls for key in required):
                raise RuntimeError("新版布局未完整登记控件")
            body_ptr = int(shiboken.getCppPointer(self)[0])
            self.setParent(host_widget)
            child = MQtUtil.addWidgetToMayaLayout(body_ptr, int(pointer))
            if not child:
                full_name = getattr(MQtUtil, "fullName", None)
                child = full_name(body_ptr) if full_name else None
            if not child or not host_widget.isAncestorOf(self):
                raise RuntimeError("新版布局无法注册到 Maya 窗口")
            # Maya now knows the custom widget as a real UI control. Attaching
            # all edges prevents columnLayout from holding it at its size hint.
            core.cmds.formLayout(host, edit=True, attachForm=[(child, side, 0) for side in edges])
            self._refresh_controllers()
            self._refresh_abc_models()
            self._sync_enabled()
            self._queue_refresh()
            self._refresh_resume_controls()
            self._attach_scene_events()
            core.cmds.showWindow(self.window)
            self.show()
            return self.window

    return QtExporterWindow()
