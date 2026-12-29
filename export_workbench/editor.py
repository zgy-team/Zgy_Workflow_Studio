"""Standalone capability-driven export job editor, not the original Maya GUI."""
from pathlib import Path
import os
from zgy_ui.qt import QtCore as c, QtGui as g, QtWidgets as w
from zgy_ui.theme import THEME_IDS, THEMES, apply_theme
from zgy_ui.widgets import GlassCard, GlassCheckBox, role, label, button, scroll_page
from zgy_ui.liquid import LiquidComboBox
from zgy_ui.components import CollapsiblePanel
from .editor_model import (EditorStore, host_specs, new_draft, validate_draft, read_draft,
                           write_draft, preflight, prepare_run, command_text)
from .process import TaskProcess

FORMAT_LABELS = {"abc":"Alembic / ABC", "fbx":"动画 FBX", "hair-fbx":"Hair Ctrl / FBX", "csv":"逐帧 CSV", "zip":"ZIP 打包"}


def _lines(value):
    return [line for line in value.splitlines() if line.strip()]


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        child = item.widget()
        if child is not None:
            child.hide()
            child.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())
            item.layout().deleteLater()


def _form(parent):
    form = w.QFormLayout(parent)
    form.setContentsMargins(0,0,0,0)
    form.setSpacing(8)
    form.setFieldGrowthPolicy(w.QFormLayout.AllNonFixedFieldsGrow)
    form.setRowWrapPolicy(w.QFormLayout.WrapLongRows)
    return form


class EditorWindow(w.QWidget):
    """Independent UI; capability metadata determines options and format controls."""
    def __init__(self, config_directory=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Zgy Export Workbench · 通用任务")
        self.resize(820,760)
        self.setMinimumSize(360,420)
        self.store = EditorStore(config_directory)
        self.specs = host_specs()
        self._loading = True
        self._preview = None
        self._saved_draft = None
        self._profile = ""
        self._executables = {}
        self._host_cache = {}
        self._host = ""
        self._format_checks = {}
        self._option_fields = {}
        try:
            state = self.store.load()
            startup_warning = ""
        except (OSError,ValueError,TypeError,KeyError) as exc:
            state = self.store.defaults()
            startup_warning = "配置读取失败，已保护原配置: " + str(exc)
        self._executables.update(state["executables"])
        self._host_cache.update(state.get("drafts",{}))
        self._profile = state["last_profile"]
        outer = w.QVBoxLayout(self)
        outer.setContentsMargins(12,10,12,10)
        outer.setSpacing(8)
        header = w.QHBoxLayout()
        header.addWidget(label("导出工作台 · 通用任务","title"),1)
        self.theme_box = LiquidComboBox()
        for name in THEME_IDS:
            self.theme_box.addItem(THEMES[name]["label"], name)
        self.theme_box.setMinimumContentsLength(7)
        self.theme_box.setSizeAdjustPolicy(w.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.theme_box.setCurrentIndex(THEME_IDS.index(state["theme"]))
        self.theme_box.currentIndexChanged.connect(self._theme_changed)
        header.addWidget(self.theme_box)
        outer.addLayout(header)
        outer.addWidget(label("按宿主能力定义任务 · 预检后在独立后台宿主执行 · 不保存源场景","subtitle"))
        self.scroll, content = scroll_page()
        outer.addWidget(self.scroll,1)

        primary=w.QWidget()
        self.primary_layout=w.QBoxLayout(w.QBoxLayout.LeftToRight,primary)
        self.primary_layout.setContentsMargins(0,0,0,0);self.primary_layout.setSpacing(8)
        content.addWidget(primary)
        setup=GlassCard("01  宿主与路径")
        self.primary_layout.addWidget(setup,1)
        form_widget=w.QWidget()
        setup.content.addWidget(form_widget)
        form=_form(form_widget)
        self.host_box=LiquidComboBox()
        for host in self.specs:
            self.host_box.addItem(host.capitalize(),host)
        self.host_box.currentIndexChanged.connect(self._host_changed)
        form.addRow("执行宿主",self.host_box)
        self.capability_note=label("","muted")
        form.addRow("能力边界",self.capability_note)
        self.source=w.QLineEdit()
        form.addRow("源场景",self._browse_row(self.source,self._browse_source))
        self.output=w.QLineEdit()
        form.addRow("输出目录",self._browse_row(self.output,self._browse_output))
        self.name=w.QLineEdit()
        self.name.setPlaceholderText("如 shot01")
        form.addRow("输出基名",self.name)
        self.executable=w.QLineEdit()
        self.executable.setPlaceholderText("留空尝试 PATH，或选择宿主程序")
        form.addRow("宿主程序",self._browse_row(self.executable,self._browse_executable))
        setup.content.addStretch(1)

        selection=GlassCard("02  格式与目标")
        self.primary_layout.addWidget(selection,1)
        self.format_holder=w.QWidget()
        self.format_grid=w.QGridLayout(self.format_holder)
        self.format_grid.setContentsMargins(0,0,0,0)
        self.format_grid.setSpacing(5)
        selection.content.addWidget(self.format_holder)
        self.target_note=label("","subtitle")
        selection.content.addWidget(self.target_note)
        self.targets=w.QPlainTextEdit()
        self.targets.setPlaceholderText("一个对象名一行")
        self.targets.setMinimumHeight(72)
        self.targets.setMaximumHeight(110)
        selection.content.addWidget(self.targets)
        self.manual=GlassCheckBox("指定导出帧范围（不勾选使用源场景时间轴）")
        selection.content.addWidget(self.manual)
        frames=w.QHBoxLayout()
        self.start_frame=w.QSpinBox();self.end_frame=w.QSpinBox()
        for spin in (self.start_frame,self.end_frame):
            spin.setRange(-1000000,1000000);spin.setButtonSymbols(w.QAbstractSpinBox.NoButtons)
        frames.addWidget(label("开始"));frames.addWidget(self.start_frame,1)
        frames.addWidget(label("结束"));frames.addWidget(self.end_frame,1)
        selection.content.addLayout(frames)
        selection.content.addStretch(1)
        self.manual.toggled.connect(self._frames_changed)

        self.option_holder=w.QWidget()
        self.option_form=_form(self.option_holder)
        self.option_panel=CollapsiblePanel("03  宿主专用选项",self.option_holder,expanded=False)
        content.addWidget(self.option_panel)
        content.addWidget(label("未勾选的选项使用宿主默认值。切换格式不会悄悄丢弃已经填写的参数。","muted"))

        preview=GlassCard("04  输出计划")
        content.addWidget(preview)
        self.plan_text=w.QPlainTextEdit()
        self.plan_text.setReadOnly(True);self.plan_text.setMinimumHeight(75);self.plan_text.setMaximumHeight(148)
        self.plan_text.setPlaceholderText("点击预检，不打开场景")
        preview.content.addWidget(self.plan_text)
        self.command=w.QPlainTextEdit()
        self.command.setReadOnly(True);self.command.setMaximumHeight(75)
        self.command.setPlaceholderText("保存 JSON 且预检通过后可复制独立命令")
        preview.content.addWidget(self.command)
        content.addStretch(1)

        footer=GlassCard("运行状态")
        outer.addWidget(footer)
        self.status=label("","preview")
        status_row=w.QHBoxLayout()
        status_row.addWidget(self.status,1)
        self.log_toggle=button("展开日志",self.toggle_log,"ghost")
        status_row.addWidget(self.log_toggle)
        footer.content.addLayout(status_row)
        self.log=w.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMinimumHeight(60);self.log.setMaximumHeight(100)
        self.log.document().setMaximumBlockCount(2000)
        self.log.setPlaceholderText("后台宿主日志仅保留在本次编辑器窗口")
        footer.content.addWidget(self.log)
        self.log.hide()
        self.actions=w.QGridLayout();self.actions.setSpacing(6)
        self.load_button=button("加载 JSON",self.load_dialog)
        self.save_button=button("保存 JSON",self.save_dialog)
        self.plan_button=button("预检",self.preview)
        self.copy_button=button("复制命令",self.copy_command)
        self.run_button=button("运行后台",self.run_task,"primary")
        self.cancel_button=button("取消",self.cancel_task,"danger")
        self.action_buttons=(self.load_button,self.save_button,self.plan_button,self.copy_button,self.run_button,self.cancel_button)
        footer.content.addLayout(self.actions)
        self._wide=None
        self._responsive()
        self.copy_button.setEnabled(False)
        self.run_button.setEnabled(False)
        self.cancel_button.setEnabled(False)

        self.process=TaskProcess(self)
        self.process.statusChanged.connect(self._process_status)
        self.process.logReceived.connect(self._append_log)
        self.process.busyChanged.connect(self._busy_changed)
        self.timer=c.QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(600)
        self.timer.timeout.connect(self._persist)
        for widget in (self.source,self.output,self.name,self.executable):
            widget.textChanged.connect(self._changed)
        self.targets.textChanged.connect(self._changed)
        self.start_frame.valueChanged.connect(self._changed)
        self.end_frame.valueChanged.connect(self._changed)
        self._set_draft(state["draft"])
        apply_theme(self,state["theme"])
        self._loading=False
        self.status.setText(startup_warning or "填写任务后预检；不会自动运行或访问网络")

    def _browse_row(self, edit, callback):
        holder=w.QWidget()
        row=w.QHBoxLayout(holder);row.setContentsMargins(0,0,0,0);row.setSpacing(6)
        row.addWidget(edit,1);row.addWidget(button("浏览",callback,"ghost"))
        return holder

    def _browse_source(self):
        patterns=" ".join("*"+ext for ext in self.specs[self._host]["scene_extensions"])
        value,_=w.QFileDialog.getOpenFileName(self,"选择可信源场景",self.source.text(),"场景 ("+patterns+")")
        if value:self.source.setText(value)

    def _browse_output(self):
        value=w.QFileDialog.getExistingDirectory(self,"选择已存在的输出目录",self.output.text())
        if value:self.output.setText(value)

    def _browse_executable(self):
        value,_=w.QFileDialog.getOpenFileName(self,"选择宿主可执行程序",self.executable.text(),"可执行程序 (*)")
        if value:self.executable.setText(value)

    def _make_option(self, spec):
        kind=spec["kind"]
        if kind=="string":widget=w.QLineEdit()
        elif kind=="strings":
            widget=w.QPlainTextEdit();widget.setMaximumHeight(70);widget.setPlaceholderText("一行一个节点")
        elif kind=="boolean":
            widget=LiquidComboBox();widget.addItem("关闭",False);widget.addItem("开启",True)
        elif kind=="integer":
            widget=w.QSpinBox();widget.setRange(int(spec["minimum"]),int(spec["maximum"]))
        elif kind=="number":
            widget=w.QDoubleSpinBox();widget.setDecimals(12);widget.setRange(spec["minimum"],spec["maximum"]);widget.setSingleStep(.1)
        else:
            raise ValueError("Unknown option kind: "+kind)
        if isinstance(widget,w.QLineEdit):widget.textChanged.connect(self._changed)
        elif isinstance(widget,w.QPlainTextEdit):widget.textChanged.connect(self._changed)
        elif isinstance(widget,w.QComboBox):widget.currentIndexChanged.connect(self._changed)
        else:widget.valueChanged.connect(self._changed)
        if isinstance(widget,w.QAbstractSpinBox):widget.setButtonSymbols(w.QAbstractSpinBox.NoButtons)
        widget.setToolTip(spec["description"])
        widget.setAccessibleName(spec["label"])
        return widget

    def _assign_option(self,spec,widget,value):
        if value is None:value=spec["default"]
        kind=spec["kind"]
        if kind=="string":widget.setText(value or "")
        elif kind=="strings":widget.setPlainText("\n".join(value or []))
        elif kind=="boolean":widget.setCurrentIndex(1 if value else 0)
        else:widget.setValue(value if value is not None else spec["minimum"])

    @staticmethod
    def _read_option(spec,widget):
        kind=spec["kind"]
        if kind=="string":return widget.text()
        if kind=="strings":return _lines(widget.toPlainText())
        if kind=="boolean":return bool(widget.currentData())
        return widget.value()

    def _build_host(self,draft):
        caps=self.specs[self._host]
        self.capability_note.setText(caps["notes"])
        self.target_note.setText("对象名单 · "+"、".join(FORMAT_LABELS.get(x,x) for x in caps["target_formats"])+" 格式需要明确目标")
        _clear_layout(self.format_grid)
        _clear_layout(self.option_form)
        self._format_checks={}
        self._option_fields={}
        self._last_required=set()
        for i,fmt in enumerate(caps["formats"]):
            check=role(GlassCheckBox(FORMAT_LABELS.get(fmt,fmt)),"task")
            check.setChecked(fmt in draft["formats"])
            self.format_grid.addWidget(check,i//2,i%2)
            self._format_checks[fmt]=check
            check.toggled.connect(self._formats_changed)
        for spec in caps["options"]:
            use=GlassCheckBox("设置")
            use.setAccessibleName("设置 "+spec["label"])
            widget=self._make_option(spec)
            holder=w.QWidget()
            row=w.QHBoxLayout(holder);row.setContentsMargins(0,0,0,0);row.setSpacing(5)
            row.addWidget(use);row.addWidget(widget,1)
            field_label=label(spec["label"],"fieldLabel")
            field_label.setToolTip(spec["description"])
            self.option_form.addRow(field_label,holder)
            use.setChecked(spec["key"] in draft["options"])
            self._assign_option(spec,widget,draft["options"].get(spec["key"]))
            self._option_fields[spec["key"]]=(spec,use,widget,field_label,holder)
            use.toggled.connect(self._formats_changed)
        self._formats_changed()

    def _formats_changed(self,*_args):
        selected={fmt for fmt,check in self._format_checks.items() if check.isChecked()}
        required_names=set()
        for spec,use,widget,field_label,holder in self._option_fields.values():
            required=bool(selected.intersection(spec["required_for"]))
            if required:required_names.add(spec["key"])
            applicable=not spec["formats"] or bool(selected.intersection(spec["formats"]))
            if required and not use.isChecked():
                use.blockSignals(True);use.setChecked(True);use.blockSignals(False)
            use.setEnabled(not required)
            widget.setEnabled(use.isChecked() and applicable)
            use.setToolTip("当前格式需要此项" if required else spec["description"])
            field_label.setVisible(applicable or use.isChecked())
            holder.setVisible(applicable or use.isChecked())
        if required_names-self._last_required:
            self.option_panel.setExpanded(True)
        self._last_required=required_names
        self._changed()

    def _frames_changed(self,*_args):
        self.start_frame.setEnabled(self.manual.isChecked())
        self.end_frame.setEnabled(self.manual.isChecked())
        self._changed()

    def _set_draft(self,draft):
        draft=validate_draft(draft)
        previous=self._loading;self._loading=True
        try:
            self._host=draft["host"]
            self.host_box.setCurrentIndex(self.host_box.findData(self._host))
            self.source.setText(draft["source"]);self.output.setText(draft["output_dir"]);self.name.setText(draft["name"])
            self.targets.setPlainText("\n".join(draft["targets"]))
            self.manual.setChecked(draft["frames"] is not None)
            frames=draft["frames"] or [1,120]
            self.end_frame.setValue(frames[1]);self.start_frame.setValue(frames[0])
            self.executable.setText(self._executables.get(self._host,""))
            self._build_host(draft)
            self._frames_changed()
        finally:
            self._loading=previous

    def collect(self):
        options={key:self._read_option(spec,widget) for key,(spec,use,widget,_,_) in self._option_fields.items() if use.isChecked()}
        return validate_draft(dict(schema=1,host=self._host,source=self.source.text(),output_dir=self.output.text(),
                                   name=self.name.text(),formats=[f for f,x in self._format_checks.items() if x.isChecked()],
                                   targets=_lines(self.targets.toPlainText()),
                                   frames=[self.start_frame.value(),self.end_frame.value()] if self.manual.isChecked() else None,
                                   options=options))

    def _host_changed(self,*_):
        if self._loading:return
        host=self.host_box.currentData()
        if host==self._host:return
        old=self.collect()
        self._host_cache[self._host]=old
        self._executables[self._host]=self.executable.text()
        target=self._host_cache.get(host)
        if target is None:
            target=new_draft(host)
            target["output_dir"]=old["output_dir"];target["name"]=old["name"]
        self._set_draft(target)
        self._changed()

    def _theme_changed(self,*_):
        apply_theme(self,self.theme_box.currentData())
        if not self._loading:self.timer.start()

    def _changed(self,*_):
        if self._loading:return
        self._preview=None
        self.plan_text.clear()
        self.command.clear()
        self.run_button.setEnabled(False)
        self.copy_button.setEnabled(False)
        self.status.setText("草稿已修改，需要重新预检")
        self.timer.start()

    def _persist(self):
        try:
            self._executables[self._host]=self.executable.text()
            self.store.save(dict(schema=1, theme=self.theme_box.currentData(), executables=dict(self._executables),
                                 draft=self.collect(), drafts=dict(self._host_cache), last_profile=self._profile))
        except (OSError,ValueError,RuntimeError,TypeError) as exc:
            self.status.setText("编辑器配置未保存: "+str(exc))

    def load_from(self,path):
        draft=read_draft(path)
        self._host_cache[self._host]=self.collect()
        self._executables[self._host]=self.executable.text()
        self._profile=str(Path(path).resolve())
        self._saved_draft=draft
        self._set_draft(draft)
        self._changed()
        self.status.setText("已加载任务。路径可能来自其他设备，请预检后运行。")

    def save_to(self,path,allow_replace=False):
        draft=self.collect()
        write_draft(path,draft,allow_replace)
        self._profile=str(Path(path).resolve())
        self._saved_draft=draft
        self.status.setText("任务 JSON 已保存；预检通过后可以运行或复制命令")
        self._refresh_command()
        self._persist()

    def load_dialog(self):
        path,_=w.QFileDialog.getOpenFileName(self,"加载任务 JSON",self._profile,"任务 (*.json)")
        if path:
            try:self.load_from(path)
            except (OSError,ValueError,RuntimeError,TypeError) as exc:self.status.setText("加载失败: "+str(exc))

    def save_dialog(self):
        path,_=w.QFileDialog.getSaveFileName(self,"保存任务 JSON",self._profile,"任务 (*.json)",options=w.QFileDialog.DontConfirmOverwrite)
        if not path:return
        p=Path(path)
        if p.suffix.lower()!=".json":p=p.with_suffix(".json")
        exists=os.path.lexists(p)
        if exists and w.QMessageBox.question(self,"覆盖任务 JSON？","仅替换此任务 JSON，不会写入源场景或导出文件。")!=w.QMessageBox.Yes:return
        try:self.save_to(p,exists)
        except (OSError,ValueError,RuntimeError,TypeError) as exc:self.status.setText("保存失败: "+str(exc))

    def preview(self):
        try:
            self._preview=preflight(self.collect())
            lines=[str(p)+("   [已存在，拒绝覆盖]" if p in self._preview.conflicts else "") for p in self._preview.outputs]
            self.plan_text.setPlainText("\n".join(lines))
            self.status.setText("输出已存在，请更改名称或目录" if self._preview.conflicts else "预检通过；点击运行才启动后台宿主")
            self.run_button.setEnabled(not self._preview.conflicts and not self.process.busy)
            self._refresh_command()
            return self._preview
        except (OSError,ValueError,RuntimeError,TypeError) as exc:
            self._preview=None
            self.plan_text.setPlainText("预检失败: "+str(exc))
            self.status.setText("请修正任务参数")
            self.run_button.setEnabled(False);self.copy_button.setEnabled(False);self.command.clear()
            return None

    def _refresh_command(self):
        valid=bool(self._preview and not self._preview.conflicts and self._profile and self._saved_draft==self.collect())
        self.copy_button.setEnabled(valid and not self.process.busy)
        self.command.setPlainText(command_text(self._host,self._profile,self.executable.text()) if valid else "")

    def copy_command(self):
        if self.copy_button.isEnabled() and self.command.toPlainText():
            w.QApplication.clipboard().setText(self.command.toPlainText())
            self.status.setText("已复制命令（仅文本，不执行）")

    def run_task(self):
        if self.process.busy:return
        preview=self.preview()
        if not preview or preview.conflicts:return
        request=None
        try:
            request=prepare_run(self.collect(),self.executable.text())
            self.log.clear()
            self.log.show();self.log_toggle.setText("收起日志")
            self.process.start(request)
        except (OSError,ValueError,RuntimeError,TypeError) as exc:
            if request is not None and not self.process.busy:request.close()
            self.status.setText("无法启动: "+str(exc))

    def cancel_task(self):
        self.process.cancel()

    def _append_log(self,text):
        cursor=self.log.textCursor()
        cursor.movePosition(g.QTextCursor.End);cursor.insertText(text)
        self.log.setTextCursor(cursor);self.log.ensureCursorVisible()

    def _process_status(self,state,message):
        self.status.setText(message)

    def _busy_changed(self,busy):
        self.scroll.setEnabled(not busy)
        self.theme_box.setEnabled(not busy)
        self.load_button.setEnabled(not busy);self.save_button.setEnabled(not busy);self.plan_button.setEnabled(not busy)
        self.run_button.setEnabled(False);self.copy_button.setEnabled(False);self.cancel_button.setEnabled(busy)
        if not busy:
            self._preview=None
            self.command.clear()
            # Keep result/log visible; a fresh plan is required before another run.
            self.timer.start()

    def toggle_log(self):
        visible=self.log.isHidden()
        self.log.setVisible(visible)
        self.log_toggle.setText("收起日志" if visible else "展开日志")

    def _responsive(self):
        if not hasattr(self,"action_buttons"):return
        wide=self.width()>=760
        if wide==self._wide:return
        self._wide=wide
        self.primary_layout.setDirection(w.QBoxLayout.LeftToRight if wide else w.QBoxLayout.TopToBottom)
        # Reflow existing buttons, never rebuild their signals or state.
        for obj in self.action_buttons:self.actions.removeWidget(obj)
        columns=6 if wide else 3
        for i,obj in enumerate(self.action_buttons):self.actions.addWidget(obj,i//columns,i%columns)
        self.primary_layout.invalidate();self.primary_layout.activate()
        self.scroll.widget().layout().invalidate();self.scroll.widget().layout().activate()
        self.scroll.widget().updateGeometry()
        self.actions.invalidate();self.actions.activate()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._responsive()

    def closeEvent(self,event):
        if self.process.busy:
            self.status.setText("后台仍在运行，请等待完成或点击取消。关闭未执行。")
            event.ignore();return
        self.timer.stop()
        self._persist()
        super().closeEvent(event)
