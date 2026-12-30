"""Local module-flow editor with explicit versioned module center."""
from pathlib import Path
import copy
import json
from zgy_ui.qt import QtCore as c, QtGui as g, QtWidgets as w
from .dialogs import confirm,inform
from .compact_status import CompactStatusLabel,ActivePageStack
from .bounded_scroll import BoundedScrollArea
from .window_geometry import WindowGeometryGuard
from .version import __version__
from .menu_button import menu_button
from zgy_ui.widgets import GlassCard, label, button as kit_button
from zgy_ui.theme import apply_theme
from zgy_ui.liquid import LiquidComboBox
from .paths import PROJECT_ROOT as ROOT
from .runtime.task_profile import host_specs,default_host_executable
from .model import Registry, ModuleInstance, Workflow, compose, load_workflow
from .compiler import compile_workflow
from .storage import ModuleLibrary, WorkspaceStore, save_workflow
from .process import WorkflowProcess
from .catalog import ModuleSpec
from .module_gallery import ModuleGallery,item_for

MIME="application/x-zgy-workflow-module-ref"

def button(text,kind=None):
    return kit_button(text,lambda:None,kind)


class ModuleShelf(w.QListWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setDragEnabled(True)
    def startDrag(self, actions):
        item=self.currentItem()
        if not item or not (item.flags()&c.Qt.ItemIsEnabled):return
        mime=c.QMimeData();mime.setData(MIME,item.data(c.Qt.UserRole).encode("utf-8"))
        drag=g.QDrag(self);drag.setMimeData(mime)
        (getattr(drag,"exec",None) or drag.exec_)(c.Qt.CopyAction)


class FlowList(w.QListWidget):
    addRequested=c.Signal(str,int)
    reordered=c.Signal()
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setDragDropMode(w.QAbstractItemView.InternalMove)
        self.setAcceptDrops(True)
        self.setSelectionMode(w.QAbstractItemView.ExtendedSelection)
        self.setDropIndicatorShown(True)
    def dragEnterEvent(self,event):
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction();return
        super().dragEnterEvent(event)
    def dragMoveEvent(self,event):
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction();return
        super().dragMoveEvent(event)
    def dropEvent(self,event):
        if event.mimeData().hasFormat(MIME):
            try:ref=bytes(event.mimeData().data(MIME)).decode("utf-8")
            except UnicodeError:event.ignore();return
            point=event.position().toPoint() if hasattr(event,"position") else event.pos()
            row=self.indexAt(point).row()
            if row<0:row=self.count()
            else:
                rect=self.visualItemRect(self.item(row))
                if point.y()>rect.center().y():row+=1
            self.addRequested.emit(ref,row)
            event.acceptProposedAction();return
        super().dropEvent(event)
        self.reordered.emit()


class StudioWindow(w.QWidget):
    def __init__(self,config_directory=None,parent=None,host_filter=None):
        super().__init__(parent)
        if host_filter not in (None,"maya","blender"):raise ValueError("Unsupported host filter")
        self.host_filter=host_filter
        self.config=Path(config_directory) if config_directory is not None else ROOT/"config"/"workflow_studio"
        self.library=ModuleLibrary(self.config)
        self.workspace=WorkspaceStore(self.config)
        self._restoring=True
        self.modules=[];self.embedded=[];self.steps={};self.errors={};self.raw_fields={}
        self.profile=None;self.current=None;self._building=False
        self.setWindowTitle("Zgy Workflow Studio · v"+__version__+(" · "+host_filter.capitalize() if host_filter else ""))
        self.resize(1180,760);self.setMinimumSize(700,440)
        self.geometry_guard=WindowGeometryGuard(self)
        shell=w.QVBoxLayout(self);shell.setSizeConstraint(w.QLayout.SetNoConstraint);shell.setContentsMargins(9,8,9,8);shell.setSpacing(6)
        header=w.QHBoxLayout();shell.addLayout(header);header.setSpacing(5)
        header.addWidget(label("Zgy Workflow Studio","heading",False))
        self.version_label=CompactStatusLabel("v"+__version__);self.version_label.setMinimumWidth(66);header.addWidget(self.version_label)
        header.addStretch(1)
        self.sequence_button=button("顺序草稿");self.graph_button=button("工作流编排")
        self.module_button=button("模块封装");self.quick_button=button("快速运行")
        self.mode_group=w.QButtonGroup(self);self.mode_group.setExclusive(True)
        for b in (self.sequence_button,self.graph_button,self.module_button,self.quick_button):
            b.setCheckable(True);self.mode_group.addButton(b)
            if b is not self.sequence_button:header.addWidget(b)
        self.sequence_button.hide();self.sequence_button.setChecked(True)
        self.graph_button.setToolTip("连接命令与封装模块，保存可运行的工作流快照")
        self.module_button.setToolTip("组合基础命令，封装为可复用、可分享的模块")
        self.quick_button.setToolTip("配置内置或已保存工作流的本次参数并运行")
        self.sequence_button.clicked.connect(self.open_sequence);self.graph_button.clicked.connect(self.open_graph)
        self.module_button.clicked.connect(self.open_module);self.quick_button.clicked.connect(self.open_quick)
        self.tools_button,menu=menu_button("工具");tools=self.tools_button
        menu.addAction("恢复窗口大小",self.geometry_guard.restore);menu.addAction("复制窗口诊断",self.geometry_guard.copy_diagnostics);menu.addSeparator();menu.addAction("打开顺序草稿",self.open_sequence);menu.addAction("UI Kit 更新",self.open_kit_manager);menu.addAction("AI / MCP 接入",self.open_mcp_setup)
        if not self.host_filter:menu.addAction("宿主连接",self.open_host_connections)
        self._bridge_hub=None
        header.addWidget(tools)
        self.pages=ActivePageStack();self.pages.setFrameShape(w.QFrame.NoFrame);self.pages.setProperty("dqRole","pageStack")
        shell.addWidget(self.pages,1)
        self.sequence_page=w.QWidget();self.pages.addWidget(self.sequence_page)
        outer=w.QVBoxLayout(self.sequence_page);outer.setContentsMargins(0,0,0,0);outer.setSpacing(5)
        top=w.QHBoxLayout();outer.addLayout(top);top.setSpacing(5)
        self.name=w.QLineEdit("新建工作流");top.addWidget(self.name,1)
        self.open_button=button("打开");self.save_button=button("保存")
        for b in (self.open_button,self.save_button):top.addWidget(b)
        self.open_button.clicked.connect(self.open_dialog);self.save_button.clicked.connect(self.save_dialog)
        self.batch_button=button("批量队列");header.addWidget(self.batch_button);self.batch_button.clicked.connect(self.open_active_batch)
        self.split=w.QSplitter(c.Qt.Horizontal);outer.addWidget(self.split,1)
        left=GlassCard("模块库");self.split.addWidget(left)
        self.dcc_filter=LiquidComboBox()
        for label_,value in (("全部 DCC","all"),("Maya 模块","maya"),("Blender 模块","blender"),("通用模块","common"),("组合模块","composite")):
            self.dcc_filter.addItem(label_,value)
        if host_filter:self.dcc_filter.setCurrentIndex(self.dcc_filter.findData(host_filter));self.dcc_filter.setEnabled(False)
        left.content.addWidget(self.dcc_filter)
        self.dcc_filter.currentIndexChanged.connect(lambda *_:self.refresh_shelf())
        self.center_button=button("模块中心");left.content.addWidget(self.center_button)
        self.center_button.clicked.connect(self.open_module_center)
        kit_button_=button("UI Kit 更新");left.content.addWidget(kit_button_);kit_button_.clicked.connect(self.open_kit_manager)
        self.shelf=ModuleGallery();left.content.addWidget(self.shelf,1)
        self.add_button=button("添加到流程");left.content.addWidget(self.add_button)
        self.add_button.clicked.connect(self.add_selected)
        self.shelf.itemDoubleClicked.connect(lambda _:self.add_selected())
        mid=GlassCard("执行流程 · 可拖拽排序");self.split.addWidget(mid)
        self.flow=FlowList();mid.content.addWidget(self.flow,1)
        self.flow.addRequested.connect(self.add_module)
        self.flow.reordered.connect(self._queue_save)
        self.flow.currentItemChanged.connect(lambda current,previous:self.show_properties(current))
        row=w.QHBoxLayout();mid.content.addLayout(row)
        self.up=button("↑");self.down=button("↓");self.remove=button("删除")
        for b in (self.up,self.down,self.remove):row.addWidget(b)
        self.up.clicked.connect(lambda:self.move_step(-1));self.down.clicked.connect(lambda:self.move_step(1));self.remove.clicked.connect(self.delete_selected)
        self.composite=button("封装选中步骤");mid.content.addWidget(self.composite)
        self.composite.clicked.connect(self.compose_dialog)
        right=GlassCard("模块属性");self.split.addWidget(right)
        self.properties=BoundedScrollArea(preferred=(240,220),minimum=(48,48))
        self.property_body=w.QWidget();self.form=w.QFormLayout(self.property_body)
        self.form.setFormAlignment(c.Qt.AlignTop|c.Qt.AlignLeft);self.form.setVerticalSpacing(6);self.form.setContentsMargins(3,3,3,3)
        self.form.setRowWrapPolicy(w.QFormLayout.WrapLongRows);self.properties.setWidget(self.property_body)
        right.content.addWidget(self.properties,1)
        self.split.setSizes([215,650,270])
        self.split.setChildrenCollapsible(False)
        launch=GlassCard("宿主与执行");outer.addWidget(launch)
        exe=w.QHBoxLayout();launch.content.addLayout(exe)
        self.executables={}
        for host,cap in host_specs().items():
            host_label=label(host.capitalize(),"muted");exe.addWidget(host_label)
            field=w.QLineEdit();field.setPlaceholderText("mayapy.exe" if host=="maya" else "blender.exe")
            self.executables[host]=field;exe.addWidget(field,1)
            pick=button("…");exe.addWidget(pick);pick.clicked.connect(lambda _,h=host:self.pick_executable(h))
            if host_filter and host_filter!=host:
                for hidden in (host_label,field,pick):hidden.hide()
        actions=w.QHBoxLayout();launch.content.addLayout(actions)
        self.preview_button=button("预检");self.run_button=button("执行流程","primary");self.cancel_button=button("取消")
        for b in (self.preview_button,self.run_button,self.cancel_button):actions.addWidget(b)
        self.cancel_button.setEnabled(False)
        self.preview_button.clicked.connect(self.preview);self.run_button.clicked.connect(self.run);self.cancel_button.clicked.connect(lambda:self.process.cancel())
        self.status=CompactStatusLabel("未执行");actions.addWidget(self.status,1)
        self.log_toggle=button("日志");self.log_toggle.setCheckable(True);actions.addWidget(self.log_toggle)
        self.log=w.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumBlockCount(800);self.log.setMaximumHeight(112)
        launch.content.addWidget(self.log);self.log.hide()
        self.log_toggle.toggled.connect(self.log.setVisible)
        for card in (left,mid,right,launch):card.content.setContentsMargins(10,8,10,8);card.content.setSpacing(5);card.radius=10
        self.process=WorkflowProcess(self,self.config/"runs")
        self.process.statusChanged.connect(self._status)
        self.process.logReceived.connect(self._log)
        self.process.nodeChanged.connect(self._node_status)
        self.process.busyChanged.connect(self._busy)
        self.theme_box=LiquidComboBox()
        from zgy_ui.theme import THEME_IDS, THEMES
        for key in ("daiqing-dark","heritage","liquid-dark"):
            if key in THEME_IDS:self.theme_box.addItem(THEMES[key]["label"],key)
        header.addWidget(self.theme_box)
        self.theme_box.currentIndexChanged.connect(self._theme_changed)
        self.save_timer=c.QTimer(self);self.save_timer.setSingleShot(True);self.save_timer.setInterval(600);self.save_timer.timeout.connect(self._save_workspace)
        self.name.textChanged.connect(self._queue_save)
        for field in self.executables.values():field.textChanged.connect(self._queue_save)
        apply_theme(self,"liquid-dark")
        try:self.modules=self.library.load()
        except (OSError,ValueError,KeyError,TypeError) as exc:self.error("模块库读取失败: "+str(exc))
        self.refresh_shelf()
        try:
            state=self.workspace.load()
            active={"daiqing-light":"daiqing-dark","liquid-light":"liquid-dark"}.get(state["theme"],state["theme"])
            self.theme_box.setCurrentIndex(max(0,self.theme_box.findData(active)))
            apply_theme(self,active)
            for host,path in state["executables"].items():self.executables[host].setText(path)
            self._load_document(Workflow.parse(state["workflow"]))
            self.raw_fields=copy.deepcopy(state["raw_fields"])
            for ident,fields in self.raw_fields.items():
                for key,raw in fields.items():self.change_json(ident,key,raw)
            self.show_properties(self.flow.currentItem())
        except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:self.error("Workspace retained: "+str(exc))
        finally:self._restoring=False
        if self.host_filter and not self.executables[self.host_filter].text():
            auto=default_host_executable(self.host_filter)
            if auto:self.executables[self.host_filter].setText(auto)

    def _theme_changed(self,*_):
        apply_theme(self,self.theme_box.currentData())
        for view in (getattr(self,"_graph_window",None),getattr(self,"_module_window",None),getattr(self,"_quick_window",None)):
            if view is not None:view.refresh_theme()
        self._queue_save()

    def _queue_save(self,*_):
        if not self._restoring:self.save_timer.start()

    def _save_workspace(self):
        if self._restoring:return True
        try:
            self.workspace.save(dict(schema=1,theme=self.theme_box.currentData(),executables={k:f.text() for k,f in self.executables.items()},workflow=self.document(allow_invalid=True).document(),raw_fields=self.raw_fields))
            return True
        except (ValueError,OSError,RuntimeError,TypeError) as exc:self.error("Workspace not saved: "+str(exc));return False

    def registry(self):
        merged={}
        for raw in self.modules+self.embedded:
            ref=raw["module_id"]+"@"+raw["version"]
            if ref in merged and raw["sha256"]!=merged[ref]["sha256"]:
                raise ValueError("模块版本摘要冲突")
            merged[ref]=raw
        return Registry(list(merged.values()))

    def open_batch(self):
        try:
            from .batch.qt_window import open_queue
            return open_queue(self)
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))
    def open_kit_manager(self):
        from .batch.qt_window import busy
        active=getattr(self.window(),"_active_run",None)
        if self.process.busy or (callable(active) and active() is not None) or busy(self.config,self.host_filter):
            self.error("请先等待流程或批量队列结束，再更新 UI Kit");return
        try:
            from .kit_manager import KitManager
            dialog=KitManager(self.config,self)
            (getattr(dialog,"exec",None) or dialog.exec_)()
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))

    def refresh_shelf(self):
        self.shelf.clear()
        reg=self.registry()
        scope=self.dcc_filter.currentData()
        for ref,spec in reg.entries.items():
            if not reg.visible(ref) or getattr(spec,"graph",False):continue
            tags=reg.dcc_tags(ref)
            if self.host_filter and not tags<={self.host_filter,"common"}:continue
            if scope in ("maya","blender") and scope not in tags and tags!={"common"}:continue
            if scope=="common" and tags!={"common"}:continue
            if scope=="composite" and ref not in reg.composites:continue
            item=item_for(reg,ref)
            self.shelf.addItem(item)

    def _insert(self,step,index):
        reg=self.registry();spec=reg.get(step.ref)
        item=w.QListWidgetItem("["+reg.dcc_label(step.ref)+"] "+spec.label)
        item.setData(c.Qt.UserRole,step.id);item.setToolTip(step.ref)
        self.steps[step.id]=step
        self.flow.insertItem(index,item)
        return item

    def add_selected(self):
        item=self.shelf.currentItem()
        if item:self.add_module(item.data(c.Qt.UserRole),self.flow.count())

    def add_module(self,ref,index):
        if self.process.busy:return
        try:
            reg=self.registry()
            if getattr(reg.get(ref),"graph",False):raise ValueError("Graph composite requires graph canvas")
            tags=reg.dcc_tags(ref)
            if self.host_filter and reg.visible(ref) and not tags<={self.host_filter,"common"}:
                raise ValueError("该模块不属于当前DCC")
            if not reg.enabled(ref):raise ValueError("该模块尚未开放执行")
            item=self._insert(reg.instance(ref),max(0,min(index,self.flow.count())))
            self.flow.setCurrentItem(item);self._queue_save()
        except (ValueError,TypeError,KeyError) as exc:self.error(str(exc))

    def ordered(self):
        return [self.steps[self.flow.item(i).data(c.Qt.UserRole)] for i in range(self.flow.count())]

    def move_step(self,delta):
        row=self.flow.currentRow();target=row+delta
        if 0<=row<self.flow.count() and 0<=target<self.flow.count() and not self.process.busy:
            item=self.flow.takeItem(row);self.flow.insertItem(target,item);self.flow.setCurrentItem(item);self._queue_save()

    def delete_selected(self):
        if self.process.busy:return
        for item in sorted(self.flow.selectedItems(),key=self.flow.row,reverse=True):
            ident=item.data(c.Qt.UserRole);self.steps.pop(ident,None);self.errors.pop(ident,None)
            self.raw_fields.pop(ident,None);self.flow.takeItem(self.flow.row(item))
        self.show_properties(self.flow.currentItem());self._queue_save()

    def _clear_form(self):
        while self.form.rowCount():self.form.removeRow(0)

    def show_properties(self,item):
        self._building=True
        self._clear_form()
        try:
            if not item:return
            ident=item.data(c.Qt.UserRole);step=self.steps.get(ident)
            if step is None:return
            spec=self.registry().get(step.ref)
            title=label(spec.label,"title");self.form.addRow(title)
            desc=label(spec.description,"muted");desc.setWordWrap(True);self.form.addRow(desc)
            if isinstance(spec,ModuleSpec) and spec.executor=="context.reference" and self.host_filter=="maya":
                pick_ref=button("从 Maya 当前选择拾取源引用");pick_ref.clicked.connect(lambda _=False:self.pick_reference(ident));self.form.addRow(pick_ref)
            if isinstance(spec,ModuleSpec) and spec.module_id=="builtin.maya.context.selection" and self.host_filter=="maya":
                row=w.QWidget();layout=w.QHBoxLayout(row);layout.setContentsMargins(0,0,0,0)
                for name,append in (("拾取模型",False),("追加模型",True)):
                    b=button(name);b.clicked.connect(lambda _=False,a=append:self.pick_models(ident,a));layout.addWidget(b)
                self.form.addRow(row)
            for p in spec.parameters:
                val=step.params[p.key]
                if p.kind=="host":
                    field=LiquidComboBox()
                    hosts=spec.hosts if isinstance(spec,ModuleSpec) and spec.executor=="context.scene" else tuple(host_specs())
                    if self.host_filter:hosts=tuple(h for h in hosts if h==self.host_filter)
                    for host in hosts:field.addItem(host.capitalize(),host)
                    field.setCurrentIndex(field.findData(val))
                    field.currentIndexChanged.connect(lambda _,f=field,i=ident,k=p.key:self.change(i,k,f.currentData()))
                elif p.kind=="boolean":
                    field=w.QCheckBox();field.setChecked(val)
                    field.toggled.connect(lambda v,i=ident,k=p.key:self.change(i,k,v))
                elif isinstance(spec,ModuleSpec) and spec.executor=="capture.cli" and p.key in ("width","height","fps"):
                    from workflow_studio.runtime.capture import OPTIONS
                    option=next(o for o in OPTIONS if o.key=="capture_"+p.key)
                    field=w.QSpinBox();field.setRange(int(option.minimum),int(option.maximum))
                    if p.key=="fps":field.setSpecialValueText("跟随场景")
                    else:field.setSuffix(" px")
                    field.setValue(val);field.valueChanged.connect(lambda v,i=ident,k=p.key:self.change(i,k,v))
                elif p.kind in ("strings","frames","options","integer","number"):
                    field=w.QPlainTextEdit();field.setMaximumHeight(68)
                    raw=self.raw_fields.get(ident,{}).get(p.key,json.dumps(val,ensure_ascii=False))
                    field.setPlainText(raw)
                    field.textChanged.connect(lambda f=field,i=ident,k=p.key:self.change_json(i,k,f.toPlainText()))
                else:
                    field=w.QLineEdit(val);field.setCursorPosition(0)
                    if p.key=="ffmpeg":field.setPlaceholderText("留空使用 PATH")
                    field.textChanged.connect(lambda v,i=ident,k=p.key:self.change(i,k,v))
                if p.kind in ("source","directory") or (isinstance(spec,ModuleSpec) and spec.executor=="capture.cli" and p.key=="ffmpeg"):
                    row=w.QWidget();layout=w.QHBoxLayout(row);layout.setContentsMargins(0,0,0,0)
                    layout.addWidget(field,1);pick=button("…");layout.addWidget(pick)
                    pick.clicked.connect(lambda _=False,f=field,k=("ffmpeg" if p.key=="ffmpeg" else "maya_source" if isinstance(spec,ModuleSpec) and spec.executor=="context.reference" else p.kind):self.pick_path(f,k))
                    self.form.addRow(p.label,row)
                else:self.form.addRow(p.label,field)
        finally:self._building=False

    def pick_reference(self,ident):
        try:
            from .reference_pick import pick_current
            values=pick_current()
            for key,value in values.items():self.change(ident,key,value)
            self.show_properties(self.flow.currentItem())
        except (ValueError,RuntimeError,ImportError) as exc:self.error(str(exc))
    def pick_models(self,ident,append):
        try:
            from .reference_pick import pick_models
            picked=pick_models()
            old=self.steps[ident].params["targets"] if append else []
            self.change(ident,"targets",list(dict.fromkeys(old+picked)))
            self.raw_fields.setdefault(ident,{}).pop("targets",None)
            self.show_properties(self.flow.currentItem())
        except (ValueError,RuntimeError,ImportError,TypeError) as exc:self.error(str(exc))
    def pick_path(self,field,kind):
        if kind=="maya_source":value,_=w.QFileDialog.getOpenFileName(self,"选择 Maya Rig",field.text(),"Maya 场景 (*.ma *.mb)")
        elif kind=="source":value,_=w.QFileDialog.getOpenFileName(self,"选择场景",field.text(),"Scene (*.ma *.mb *.blend)")
        elif kind=="ffmpeg":value,_=w.QFileDialog.getOpenFileName(self,"选择 FFmpeg",field.text(),"FFmpeg (ffmpeg.exe ffmpeg)")
        else:value=w.QFileDialog.getExistingDirectory(self,"选择目录",field.text())
        if value:field.setText(value)

    def pick_executable(self,host):
        field=self.executables[host]
        value,_=w.QFileDialog.getOpenFileName(self,"选择宿主程序",field.text(),"Executable (*.exe);;All files (*)")
        if value:field.setText(value)

    def change_json(self,ident,key,raw):
        if self._building:return
        self.raw_fields.setdefault(ident,{})[key]=raw
        self._queue_save()
        try:
            from workflow_studio.runtime.model import _pairs
            value=json.loads(raw,object_pairs_hook=_pairs,parse_constant=lambda v: (_ for _ in ()).throw(ValueError("Invalid JSON constant: "+v)))
            self.change(ident,key,value)
        except (ValueError,TypeError) as exc:
            self.errors.setdefault(ident,{})[key]=str(exc)
            self.error("参数 JSON 未完成: "+key)

    def change(self,ident,key,value):
        if self._building or self.process.busy:return
        try:
            step=self.steps[ident];params=copy.deepcopy(step.params);params[key]=value
            self.steps[ident]=self.registry().normalize(ModuleInstance(step.id,step.ref,params))
            self.errors.setdefault(ident,{}).pop(key,None);self._queue_save()
        except (ValueError,TypeError) as exc:
            self.errors.setdefault(ident,{})[key]=str(exc);self.error(str(exc))

    def document(self,allow_invalid=False):
        if not allow_invalid and any(self.errors.values()):raise ValueError("请先修复未完成的模块参数")
        steps=self.ordered();reg=self.registry()
        return Workflow.parse(dict(schema=1,name=self.name.text(),steps=[x.document() for x in steps],
                                   composites=reg.manifests_for(steps)))

    def _active_run(self):
        for editor in (self,getattr(self,"_graph_window",None),getattr(self,"_module_window",None),getattr(self,"_quick_window",None)):
            if editor is not None and editor.process.busy:return editor
        return None

    def _switch(self,page,button):
        active=self._active_run()
        if active is not None and active is not page and not (active is self and page is self.sequence_page):return False
        self.pages.setCurrentWidget(page);button.setChecked(True)
        self.batch_button.setEnabled(page is not getattr(self,"_module_window",None))
        return True

    def open_host_connections(self):
        from .runtime.bridge.connections import ConnectionHub
        from .bridge_ui import BridgeMonitor
        if self._bridge_hub is None:self._bridge_hub=ConnectionHub()
        graph=getattr(self,"_graph_window",None)
        def read_graph():
            if graph.pending:raise ValueError("节点属性尚未应用，请先完成编辑再预览。")
            return graph.document(allow_pending=True)
        provider=read_graph if graph is not None and self.pages.currentWidget() is graph else None
        dialog=BridgeMonitor(self._bridge_hub,self,graph_provider=provider)
        try:(getattr(dialog,"exec",None) or dialog.exec_)()
        finally:dialog.deleteLater()

    def open_mcp_setup(self):
        from .mcp_setup import MCPSetup
        dialog=MCPSetup(self)
        try:(getattr(dialog,"exec",None) or dialog.exec_)()
        finally:dialog.deleteLater()

    def open_sequence(self):
        self._switch(self.sequence_page,self.sequence_button)

    def _ensure_workflow(self):
        window=getattr(self,"_graph_window",None)
        if window is None:
            from .graph_editor import GraphWindow
            window=GraphWindow(self.config,self.pages,self.host_filter,embedded=True)
            # The old ordered document is a private migration source; never
            # overwrite a separately saved graph or an installed module.
            if not window.restored and self.flow.count():
                try:window.load_value(self.document())
                except (ValueError,OSError,RuntimeError) as exc:window.error("顺序草稿未迁移："+str(exc))
            for host,field in window.executables.items():
                if not window.restored or not field.text():field.setText(self.executables[host].text())
            self.pages.addWidget(window);self._graph_window=window
            window.process.busyChanged.connect(self._sync_modes)
            window.workflowSaved.connect(self._saved_workflow)
            window.moduleSaved.connect(self._saved_module)
            window.destroyed.connect(lambda *_:setattr(self,"_graph_window",None))
        return window

    def open_graph(self):
        try:
            window=self._ensure_workflow()
            if self._switch(window,self.graph_button):
                if not window.process.busy:window.refresh_library()
                window.refresh_theme()
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))

    def _ensure_module(self):
        window=getattr(self,"_module_window",None)
        if window is None:
            from .graph_editor import GraphWindow
            window=GraphWindow(self.config,self.pages,self.host_filter,embedded=True,workspace_mode="module")
            self.pages.addWidget(window);self._module_window=window
            window.moduleSaved.connect(self._saved_module)
            window.destroyed.connect(lambda *_:setattr(self,"_module_window",None))
        return window

    def open_module(self):
        try:
            window=self._ensure_module()
            if self._switch(window,self.module_button):window.refresh_library();window.refresh_theme()
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))

    def edit_composite_module(self,reg,spec):
        if self._active_run() is not None:return False
        try:
            window=self._ensure_module();window.refresh_library()
            if not window.open_module_template(reg,spec):return False
            if self._switch(window,self.module_button):window.refresh_theme();return True
            return False
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc));return False

    def open_quick(self):
        try:
            editor=self._ensure_workflow()
            window=getattr(self,"_quick_window",None)
            if window is None:
                from .run_center import RunCenter
                window=RunCenter(editor,self.open_graph,self.pages)
                self.pages.addWidget(window);self._quick_window=window
                window.process.busyChanged.connect(self._sync_modes)
                window.destroyed.connect(lambda *_:setattr(self,"_quick_window",None))
            if self._switch(window,self.quick_button) and not window.process.busy:window.refresh_theme();window.refresh(getattr(self,"_last_saved_workflow",None));self._last_saved_workflow=None
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))

    def _saved_workflow(self,ident):
        center=getattr(self,"_quick_window",None)
        if center is not None and not center.process.busy:center.refresh(ident)
        else:self._last_saved_workflow=ident

    def _saved_module(self,ref):
        for editor in (getattr(self,"_graph_window",None),getattr(self,"_module_window",None)):
            if editor is not None and not editor.process.busy:
                editor.refresh_library()

    def open_active_batch(self):
        page=self.pages.currentWidget()
        if page is self.sequence_page:return self.open_batch()
        if page is getattr(self,"_module_window",None):return
        return page.open_batch()

    def open_module_center(self):
        if self.process.busy:return
        try:
            from .module_center import ModuleCenter
            dialog=ModuleCenter(self)
            (getattr(dialog,"exec",None) or dialog.exec_)()
            self.modules=self.library.load()
            if dialog.upgraded is not None:self._load_document(dialog.upgraded);self._queue_save()
            self.refresh_shelf()
        except (ValueError,OSError,RuntimeError,TypeError) as exc:self.error(str(exc))

    def compose_dialog(self):
        if self.process.busy:return
        try:
            if any(self.errors.values()):raise ValueError("请先修复参数")
            selected={item.data(c.Qt.UserRole) for item in self.flow.selectedItems()}
            steps=[s for s in self.ordered() if s.id in selected]
            if not steps:raise ValueError("请选择要封装的步骤")
            name,ok=w.QInputDialog.getText(self,"封装为本地模块","模块名称")
            if not ok:return
            self.create_composite(name,steps)
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))

    def create_composite(self,name,steps):
        reg=self.registry()
        module=compose(steps,reg,name)
        deps=reg.manifests_for(steps)
        merged={raw["module_id"]+"@"+raw["version"]:raw for raw in self.modules+deps+[module]}
        candidates=list(merged.values())
        self.library.save(candidates);self.modules=candidates
        self.refresh_shelf()
        self._status("saved","本地组合模块已保存，路径等参数需在实例中重新指定")
        return module

    def load(self,path):
        if self.process.busy:return
        wf=load_workflow(path)
        self._load_document(wf);self.profile=Path(path);self._queue_save()
        self._status("loaded","已载入；未打开源场景")

    def _load_document(self,wf):
        old=self.embedded;self.embedded=list(wf.composites)
        try:self.registry()
        except BaseException:self.embedded=old;raise
        self._building=True
        self.flow.clear();self.steps={};self.errors={};self.raw_fields={}
        self.name.setText(wf.name)
        for step in wf.steps:self._insert(step,self.flow.count())
        self.refresh_shelf();self._building=False
        if self.flow.count():self.flow.setCurrentRow(0)

    def open_dialog(self):
        value,_=w.QFileDialog.getOpenFileName(self,"打开工作流","","Workflow (*.json)")
        if not value:return
        try:self.load(value)
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))

    def save_dialog(self):
        value,_=w.QFileDialog.getSaveFileName(self,"保存工作流",str(self.profile or ""),"Workflow (*.json)")
        if not value:return
        try:
            path=Path(value)
            replace=path.exists()
            if replace and confirm(self,"替换工作流","覆盖已有工作流文件？") is False:return
            save_workflow(path,self.document().document(),replace=replace)
            self.profile=path;self._status("saved","已保存本地工作流备份")
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))

    def preview(self):
        try:
            plan=compile_workflow(self.document())
            self._require_host_plan(plan)
            self.log.clear()
            self._log("\n".join(a.type+"  "+str(a.path) for a in plan.outputs))
            self._status("preview","预检完成；"+("存在输出冲突" if plan.conflicts else "未发现输出冲突"))
            return plan
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc));return None

    def _require_host_plan(self,plan):
        if self.host_filter and any(node.draft["host"]!=self.host_filter for node in plan.tasks):
            raise ValueError("当前 DCC 入口只允许运行 "+self.host_filter.capitalize()+" 工作流；跨DCC流程请用独立工作台")
        return plan

    def run(self):
        try:
            from .batch.qt_window import busy
            if busy(self.config,self.host_filter):raise RuntimeError("批量队列正在执行；请先暂停")
            if self._active_run() not in (None,self):raise RuntimeError("已有工作流正在执行")
            workflow=self.document()
            self._require_host_plan(compile_workflow(workflow))
            self.process.start(workflow,{key:v.text() for key,v in self.executables.items()})
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))

    def error(self,message):self._status("error",message)
    def _status(self,state,message):self.status.setText(state+" · "+message)
    def _log(self,text):
        self.log.moveCursor(g.QTextCursor.End);self.log.insertPlainText(text);self.log.ensureCursorVisible()
    def _node_status(self,path,state,message):
        self._log("\n["+path+"] "+state+" · "+message+"\n")
    def _sync_modes(self,*_):
        running=self._active_run() is not None
        for mode in (self.sequence_button,self.graph_button,self.module_button,self.quick_button):mode.setEnabled(not running)
        self.batch_button.setEnabled(not running and self.pages.currentWidget() is not getattr(self,"_module_window",None))
    def _busy(self,busy):
        self._sync_modes()
        self.split.setEnabled(not busy)
        for widget in (self.open_button,self.save_button,self.name,self.preview_button,self.run_button,*self.executables.values()):widget.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)
    def closeEvent(self,event):
        from .batch.qt_window import busy
        if busy(self.config,self.host_filter):self.error("请暂停批量队列后再关闭工作台");event.ignore();return
        graph=getattr(self,"_graph_window",None);module=getattr(self,"_module_window",None)
        if self._active_run() or any(x is not None and x._catalog_worker is not None for x in (graph,module)):
            self.error("请先取消或等待当前流程完成")
            event.ignore();return
        self.save_timer.stop()
        if not self._save_workspace() and confirm(self,"工作区保存失败","不保存当前工作区并关闭？") is False:
            event.ignore();return
        for view in (graph,module):
            if view is not None and not view.close():event.ignore();return
        if self._bridge_hub:self._bridge_hub.close()
        super().closeEvent(event)
