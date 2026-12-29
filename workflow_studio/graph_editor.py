"""Qt graphics canvas for typed graph editing. No host SDK import."""
import json,copy
from pathlib import Path
from zgy_ui.qt import QtCore as c, QtGui as g, QtWidgets as w
from .dialogs import confirm,inform
from .compact_status import CompactStatusLabel,ActivePageStack
from .workflow_shelf import WorkflowShelf
from .bounded_scroll import BoundedScrollArea
from .version import __version__
from .menu_button import menu_button
from .studio_icons import bind as icon_button,refresh_buttons
from zgy_ui.widgets import GlassCard,label,button
from zgy_ui.theme import apply_theme,theme_for
from zgy_ui.liquid import LiquidComboBox
from .editor import MIME
from .module_gallery import ModuleGallery,item_for
from .catalog import ModuleSpec,legacy_spec
from .graph import GraphWorkflow,GraphNode,Edge,ports,load_document,migrate_workflow,save_graph
from .model import Registry,ModuleInstance,Workflow,Composite
from .compiler import compile_workflow
from . import live_ui
from .storage import ModuleLibrary
from .graph_storage import GraphStore
from .host_context import require_host
from .process import WorkflowProcess
from .status_text import workflow_status
from .paths import PROJECT_ROOT as ROOT
from .runtime.task_profile import host_specs

from .graph_canvas import GraphScene, GraphView, NodeItem, PortItem, wire_path
from .parameter_ui import FrameRangeEditor,HostOptionsEditor,host_options,bound_option_spec,node_help,number_bounds,parameter_title,parameter_help,parameter_placeholder,downstream_refs,validate_frame_value

class GraphWindow(w.QWidget):
    workflowSaved=c.Signal(str)
    moduleSaved=c.Signal(str)
    def __init__(self,config_directory=None,parent=None,host_filter=None,embedded=False,workspace_mode="workflow"):
        super().__init__(parent)
        self.embedded_view=bool(embedded)
        if workspace_mode not in ("workflow","module"):raise ValueError("Invalid workspace mode")
        self.workspace_mode=workspace_mode
        self.config=Path(config_directory) if config_directory else ROOT/"config"/"workflow_studio"
        self.host_filter=host_filter;self.library=ModuleLibrary(self.config)
        self.modules=self.library.load();self.embedded=[];self.nodes={};self.edges=[];self.current=None;self.pending=False
        self._catalog_worker=None;self._connection_picker=None;self.path=None;self._loading=True;self.restored=False;self.last_document=None
        self._canvas_drag=False;self._deferred_save=False;self._fit_pending=False;self._fitting=False
        self._undo=[];self._redo=[];self._drag_before=None;self._selection_guard=False
        self._form_change=False;self._raw_pending=False
        self.store=GraphStore(self.config/("module_drafts" if workspace_mode=="module" else "graph")/(host_filter or "standalone"))
        from .workflow_library import WorkflowLibrary
        self.saved_workflows=WorkflowLibrary(self.config,host_filter)
        self.setWindowTitle("Zgy Workflow Studio · v"+__version__+" · "+("模块封装" if workspace_mode=="module" else "工作流编排"))
        if not embedded:self.resize(1180,760)
        root_layout=w.QVBoxLayout(self);root_layout.setSizeConstraint(w.QLayout.SetNoConstraint);root_layout.setContentsMargins(0,0,0,0)
        self.editor_stack=ActivePageStack();self.editor_stack.setFrameShape(w.QFrame.NoFrame);root_layout.addWidget(self.editor_stack,1)
        self.editor_page=w.QWidget();self.editor_stack.addWidget(self.editor_page);self.composite_browser=None
        outer=w.QVBoxLayout(self.editor_page);outer.setSizeConstraint(w.QLayout.SetNoConstraint);outer.setContentsMargins(0 if embedded else 9,0 if embedded else 8,0 if embedded else 9,0 if embedded else 8);outer.setSpacing(5)
        top=w.QHBoxLayout();outer.addLayout(top);top.setSpacing(5)
        if not embedded:top.addWidget(label("节点画布","heading"))
        self.name=w.QLineEdit("新建模块" if workspace_mode=="module" else "新建工作流");top.addWidget(self.name,1)
        self.name.setPlaceholderText("模块名称" if workspace_mode=="module" else "工作流名称")
        self.save_button=button("封装为模块" if workspace_mode=="module" else "保存工作流",self.compose_dialog if workspace_mode=="module" else self.save_to_library,"primary" if workspace_mode=="module" else None)
        top.addWidget(icon_button(self.save_button,"layers" if workspace_mode=="module" else "save"))
        more,menu=menu_button("更多")
        for title,callback in (("新建空白",self.new_draft),("导入 JSON",self.open_dialog),("导出 JSON",self.save_dialog),("刷新模块",self.refresh_library),("UI Kit 更新",self.open_kit_manager)):
            menu.addAction(title,callback)
        if workspace_mode=="workflow":menu.addAction("导入 AI 草稿",self.open_ai_draft)
        if not embedded:menu.addAction("批量队列",self.open_batch)
        top.addWidget(more)
        self.live_toggle=live_ui.mode_toggle(host_filter,self,self._live_mode_changed);top.addWidget(self.live_toggle)
        if workspace_mode=="module":self.live_toggle.hide()
        self.preview_button=button("预检",self.preview);self.run_button=button("运行",self.run,"primary");self.cancel_button=button("停止",self.cancel)
        for b,kind in zip((self.preview_button,self.run_button,self.cancel_button),("check","play","stop")):
            top.addWidget(icon_button(b,kind))
            if workspace_mode=="module":b.hide()
        self.cancel_button.setEnabled(False)
        self.split=w.QSplitter();outer.addWidget(self.split,1)
        left=GlassCard("资源库" if workspace_mode=="workflow" else "命令与模块库");self.left_card=left;self.split.addWidget(left)
        node_body=w.QWidget();node_layout=w.QVBoxLayout(node_body);node_layout.setContentsMargins(0,0,0,0);node_layout.setSpacing(5)
        self.workflow_shelf=None
        if workspace_mode=="workflow":
            switch=w.QHBoxLayout();switch.setSpacing(4);left.content.addLayout(switch)
            self.node_tab=button("节点库",lambda:self.show_library("nodes"))
            self.workflow_tab=button("工作流库",lambda:self.show_library("workflows"))
            self.library_group=w.QButtonGroup(self);self.library_group.setExclusive(True)
            for b,kind in zip((self.node_tab,self.workflow_tab),("layers","library")):
                icon_button(b,kind);b.setCheckable(True);self.library_group.addButton(b);switch.addWidget(b,1)
            self.library_stack=ActivePageStack();left.content.addWidget(self.library_stack,1)
            self.library_stack.addWidget(node_body);self.node_tab.setChecked(True)
            wf_body=w.QWidget();wf_layout=w.QVBoxLayout(wf_body);wf_layout.setContentsMargins(0,0,0,0);wf_layout.setSpacing(4)
            self.workflow_shelf=WorkflowShelf(self.config,self.host_filter);wf_layout.addWidget(self.workflow_shelf,1)
            self.open_workflow_button=button("打开",lambda:self.workflow_action(False),"primary");self.open_workflow_button.setToolTip("打开所选工作流到画布（替换草稿前确认）")
            self.append_workflow_button=button("追加",lambda:self.workflow_action(True));self.append_workflow_button.setToolTip("复制所选工作流节点与连线，追加到当前画布")
            actions=w.QHBoxLayout();actions.setSpacing(4);wf_layout.addLayout(actions);actions.addWidget(self.open_workflow_button,1);actions.addWidget(self.append_workflow_button,1)
            self.workflow_shelf.changed.connect(self._workflow_selection)
            self.workflow_shelf.activated.connect(lambda kind,ident:self.workflow_action(False,kind,ident))
            self.library_stack.addWidget(wf_body)
        else:left.content.addWidget(node_body,1)
        self.scope=LiquidComboBox()
        for title,value in (("全部 DCC","all"),("Maya","maya"),("Blender","blender"),("通用","common")):self.scope.addItem(title,value)
        if host_filter:self.scope.setCurrentIndex(self.scope.findData(host_filter));self.scope.setEnabled(False)
        node_layout.addWidget(self.scope)
        self.search=w.QLineEdit();self.search.setPlaceholderText("搜索模块名称");node_layout.addWidget(self.search)
        self.shelf=ModuleGallery();node_layout.addWidget(self.shelf,1)
        if embedded:self.shelf.set_grouping("kind",module_first=workspace_mode=="workflow")
        manager,registry_menu=menu_button("模块管理")
        manager.setSizePolicy(w.QSizePolicy.Expanding,w.QSizePolicy.Fixed)
        for title,callback in (("浏览官方目录",self.open_graph_catalog),("链接安装",self.import_share_dialog),("复制分享链接",self.copy_share_dialog),("发布准备",self.prepare_publish_dialog)):
            registry_menu.addAction(title,callback)
        if workspace_mode=="module":registry_menu.addAction("打开组合模块内部",self.edit_installed_module)
        node_layout.addWidget(manager)
        self.scope.currentIndexChanged.connect(lambda *_:self.refresh_shelf());self.search.textChanged.connect(lambda *_:self.refresh_shelf())
        self.shelf.itemDoubleClicked.connect(lambda item:self.add_module(item.data(c.Qt.UserRole),self.view.mapToScene(self.view.viewport().rect().center())))
        mid=GlassCard("模块内部画布" if workspace_mode=="module" else "工作流画布");self.split.addWidget(mid)
        self.scene=GraphScene(self);self.view=GraphView(self.scene)
        self.fit_timer=c.QTimer(self);self.fit_timer.setSingleShot(True);self.fit_timer.timeout.connect(self._finish_pending_fit)
        row=w.QHBoxLayout();mid.content.addLayout(row);row.setSpacing(4)
        self.resource_toggle=button("资源",lambda:None);icon_button(self.resource_toggle,"library");self.resource_toggle.setCheckable(True);self.resource_toggle.setChecked(True)
        self.resource_toggle.toggled.connect(left.setVisible);row.addWidget(self.resource_toggle)
        self.add_node_button=button("节点",lambda:self.search_node_at(self.view.mapToScene(self.view.viewport().rect().center())))
        self.add_node_button.setToolTip("双击画布空白处也可搜索节点");row.addWidget(icon_button(self.add_node_button,"add"))
        if workspace_mode=="workflow":
            compose_button=button("封装节点",self.compose_dialog);compose_button.setToolTip("选中多个节点，将其封装为可复用的单个模块节点");row.addWidget(compose_button)
        row.addWidget(icon_button(button("自动排列",self.auto_layout),"layout"));row.addWidget(icon_button(button("适应视图",self.fit),"fit"))
        row.addStretch(1)
        self.undo_button=icon_button(button("",self.undo_edit),"undo")
        self.redo_button=icon_button(button("",self.redo_edit),"redo")
        for b,title in ((self.undo_button,"撤销画布编辑 · Ctrl+Z"),(self.redo_button,"重做画布编辑 · Ctrl+Y / Ctrl+Shift+Z")):
            b.setFixedWidth(32);b.setToolTip(title);b.setAccessibleName(title);b.setEnabled(False);row.addWidget(b)
        self.inspect_toggle=button("属性",lambda:None);icon_button(self.inspect_toggle,"sliders");self.inspect_toggle.setCheckable(True);row.addWidget(self.inspect_toggle)
        tools,tools_menu=menu_button("编辑")
        for text,callback in (("复制所选节点 · Ctrl+D",self.duplicate_selected),("删除所选",self.delete_selected),("取消连线",self.scene.cancel_wire),("更新模块版本",self.upgrade_dialog)):
            tools_menu.addAction(text,callback)
        row.addWidget(tools)
        mid.content.addWidget(self.view,1)
        canvas_footer=w.QHBoxLayout();canvas_footer.setSpacing(5);mid.content.addLayout(canvas_footer)
        self.canvas_info=CompactStatusLabel("0 节点 · 0 连线  |  中键平移 · 滚轮缩放");canvas_footer.addWidget(self.canvas_info,1)
        self.canvas_info.setToolTip("左键拖动节点或框选；从任一端口拖向匹配端口；金色提示替换；中键平移；滚轮缩放；Esc 取消；Delete 删除；Ctrl+D 复制；Ctrl+Z/Y 撤销/重做")
        self.zoom_out=button("−",lambda:self.view.set_zoom(self.view.transform().m11()/1.15))
        self.zoom_in=button("+",lambda:self.view.set_zoom(self.view.transform().m11()*1.15))
        self.zoom_label=button("100%",lambda:self.view.set_zoom(1.0))
        for control in (self.zoom_out,self.zoom_label,self.zoom_in):canvas_footer.addWidget(control)
        self.zoom_out.setToolTip("缩小画布");self.zoom_in.setToolTip("放大画布");self.zoom_label.setToolTip("恢复为 100%")
        self.view.zoomChanged.connect(lambda value:self.zoom_label.setText("%d%%"%round(value*100)))
        right=GlassCard("属性检查器");self.right_card=right;self.split.addWidget(right)
        self.inspect_toggle.toggled.connect(right.setVisible)
        self.form_scroll=BoundedScrollArea(preferred=(240,220),minimum=(48,48));self.form_body=w.QWidget();self.form=w.QFormLayout(self.form_body);self.form.setFormAlignment(c.Qt.AlignTop|c.Qt.AlignLeft);self.form.setVerticalSpacing(6);self.form.setContentsMargins(3,3,3,3);self.form.setRowWrapPolicy(w.QFormLayout.WrapLongRows);self.form_scroll.setWidget(self.form_body);right.content.addWidget(self.form_scroll,2)
        self.advanced_toggle=button("高级 JSON",lambda:None);self.advanced_toggle.setCheckable(True);right.content.addWidget(self.advanced_toggle)
        self.props=w.QPlainTextEdit();self.props.setPlaceholderText("高级参数（JSON 键名用于模块协议）");self.props.setMaximumHeight(140);right.content.addWidget(self.props);self.props.hide()
        self.advanced_toggle.toggled.connect(self.props.setVisible)
        self.props.textChanged.connect(self._dirty)
        self.parameter_timer=c.QTimer(self);self.parameter_timer.setSingleShot(True);self.parameter_timer.setInterval(250)
        self.parameter_timer.timeout.connect(self.finish_parameter_edit)
        property_actions=w.QHBoxLayout();right.content.addLayout(property_actions)
        self.parameter_status=CompactStatusLabel("属性自动保存");property_actions.addWidget(self.parameter_status,1)
        self.parameter_status.setToolTip("有效参数自动应用到当前草稿；保存工作流仍用于更新工作流库。")
        self.discard_button=button("恢复有效值",self.discard_pending);property_actions.addWidget(self.discard_button)
        self.discard_button.setToolTip("仅恢复当前节点最后一次有效参数，不改变其他节点。");self.discard_button.hide()
        self.split.setSizes([215,780,265]);self.scene.selectionChanged.connect(self.selection);right.hide()
        bottom=GlassCard("");bottom.content.itemAt(0).widget().hide();outer.addWidget(bottom)
        row=w.QHBoxLayout();bottom.content.addLayout(row);row.setSpacing(5)
        self.status=CompactStatusLabel("连接命令后点击封装为模块" if workspace_mode=="module" else "就绪 · 双击空白添加节点");row.addWidget(self.status,1)
        self.progress=label("","muted",False);self.progress.setSizePolicy(w.QSizePolicy.Fixed,w.QSizePolicy.Fixed);row.addWidget(self.progress);self.progress.hide()
        self.settings_toggle=button("宿主设置",lambda:None);self.settings_toggle.setCheckable(True);row.addWidget(self.settings_toggle)
        self.log_toggle=button("日志",lambda:None);icon_button(self.log_toggle,"log");self.log_toggle.setCheckable(True);row.addWidget(self.log_toggle)
        self.settings=w.QWidget();settings_row=w.QHBoxLayout(self.settings);settings_row.setContentsMargins(0,0,0,0);bottom.content.addWidget(self.settings)
        self.executables={}
        for host in host_specs():
            if host_filter and host!=host_filter:continue
            host_label=label(host,"muted");settings_row.addWidget(host_label);field=w.QLineEdit();field.setPlaceholderText(host+" executable");settings_row.addWidget(field,1);self.executables[host]=field
            def choose(f=field):
                path,_=w.QFileDialog.getOpenFileName(self,"选择宿主程序",f.text())
                if path:f.setText(path)
            settings_row.addWidget(button("…",choose))
        self.settings.hide();self.settings_toggle.toggled.connect(self.settings.setVisible)
        if workspace_mode=="module":self.settings_toggle.hide()
        self.log=w.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumHeight(120);self.log.setMaximumBlockCount(800);bottom.content.addWidget(self.log);self.log.hide()
        self.log_toggle.toggled.connect(self.log.setVisible)
        for card in (left,mid,right,bottom):card.content.setContentsMargins(10,8,10,8);card.content.setSpacing(5);card.radius=10
        self.process=WorkflowProcess(self,self.config/"graph_runs")
        self.process.statusChanged.connect(self._process_status);self.process.busyChanged.connect(self.busy)
        self.process.logReceived.connect(lambda msg:self._log(msg));self.process.nodeChanged.connect(self._node_progress)
        if not embedded:apply_theme(self,"liquid-dark")
        self.refresh_theme();self.refresh_shelf();self.rebuild_form()
        if self.workflow_shelf:self._workflow_selection(*self.workflow_shelf.current())
        self.save_timer=c.QTimer(self);self.save_timer.setSingleShot(True);self.save_timer.setInterval(600);self.save_timer.timeout.connect(self.save_workspace)
        self.name.textChanged.connect(self.queue_save)
        for field in self.executables.values():field.textChanged.connect(self.queue_save)
        try:
            state=self.store.load()
            if state is not None:
                self.load_value(GraphWorkflow.parse(state["graph"]));self.restored=True;self.last_document=None
                for key,value in state["executables"].items():
                    if key in self.executables:self.executables[key].setText(value)
                draft=state["pending"]
                if draft:
                    self.scene.items_by_id[draft["id"]].setSelected(True);self.current=draft["id"]
                    self.props.setPlainText(draft["text"]);self.advanced_toggle.setChecked(True)
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
        finally:self._loading=False
        if self.pending:self.finish_parameter_edit()

    def refresh_theme(self):
        refresh_buttons(self)
        t=theme_for(self);self.scene.setBackgroundBrush(g.QColor(t["input"]))
        for item in self.scene.items_by_id.values():item.refresh_theme()
        if self.workflow_shelf:self.workflow_shelf.refresh_theme()
        self.scene.invalidate();self.view.resetCachedContent();self.view.viewport().update()
        if self.composite_browser is not None and self.composite_browser.frames:self.composite_browser.refresh_theme()

    def update_canvas_info(self):
        if hasattr(self,"canvas_info"):self.canvas_info.setText("%d 节点 · %d 连线  |  中键平移 · 滚轮缩放"%(len(self.nodes),len(self.edges)));self.canvas_info.setToolTip("左键拖动节点或框选；双向拖线；金色提示替换已有连线；中键平移；滚轮缩放；Esc 取消；Delete 删除；Ctrl+D 复制；Ctrl+Z/Y 撤销/重做")

    def begin_canvas_drag(self):
        if not self._canvas_drag:self._drag_before=self._edit_snapshot()
        self._canvas_drag=True;self._refresh_history()
        if hasattr(self,"save_timer") and self.save_timer.isActive():
            self.save_timer.stop();self._deferred_save=True

    def end_canvas_drag(self):
        self._canvas_drag=False
        if self._drag_before is not None:self._remember_edit(self._drag_before);self._drag_before=None
        self._refresh_history()
        if self._deferred_save:
            self._deferred_save=False;self.queue_save()

    def queue_save(self,*_):
        if not self._loading:
            if self._canvas_drag:self._deferred_save=True
            else:self.save_timer.start()

    def save_workspace(self):
        if self._loading:return True
        if self.parameter_timer.isActive():self.finish_parameter_edit()
        try:
            self.store.save(dict(schema=1,graph=self.document(allow_pending=True).document(),executables={k:f.text() for k,f in self.executables.items()},
                                 pending=dict(id=self.current,text=self.props.toPlainText()) if self.pending else None))
            return True
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc);return False


    def _node_progress(self,path,state,message):
        self._log(path+" · "+state+" · "+message+"\n")
        item=self.scene.items_by_id.get(path.split("/",1)[0])
        if item is not None:item.set_execution_state(state)
        if self.process.ledger:
            nodes=self.process.ledger["nodes"]
            done=sum(x["state"] in {"validated","succeeded","failed","cancelled","unknown","skipped"} for x in nodes)
            self.progress.setText("%d/%d 节点"%(done,len(nodes)));self.progress.show()

    def _process_status(self,state,message):
        self.status.setText(workflow_status(state,message))
        if state in ("failed","unknown"):self.log_toggle.setChecked(True)

    def search_node_at(self,pos):
        if self.process.busy or not self.finish_parameter_edit():
            return
        from .node_search import NodeSearch
        picker=NodeSearch(self.registry(),self.host_filter,self)
        try:
            if (getattr(picker,"exec",None) or picker.exec_)()==w.QDialog.Accepted and picker.choice:self.add_module(picker.choice,pos)
        finally:picker.deleteLater()

    def search_connected_node(self,anchor,previous,pos,global_pos):
        """A blank wire drop offers exact compatible ports, without graph edits."""
        if self.process.busy or self._connection_picker is not None or not self.finish_parameter_edit():return False
        ident,port,output=anchor
        if ident not in self.nodes:return False
        from .connection_choices import compatible_connections
        from .node_search import NodeSearch
        try:
            reg=self.registry();ref=self.nodes[ident]["ref"]
            choices=compatible_connections(reg,ref,port,output,self.host_filter)
            if not choices:self.error("没有兼容的可执行节点");return False
            picker=NodeSearch(reg,self.host_filter,self,connections=choices);self._connection_picker=picker
            screen=w.QApplication.screenAt(global_pos) if hasattr(w.QApplication,"screenAt") else w.QApplication.primaryScreen()
            if screen is not None:
                area=screen.availableGeometry()
                picker.move(max(area.left(),min(global_pos.x(),area.right()-picker.width())),max(area.top(),min(global_pos.y(),area.bottom()-picker.height())))
            else:picker.move(global_pos)
            picker.finished.connect(lambda result:self._finish_connection_picker(picker,result,anchor,ref,previous,pos))
            picker.open()
            return True
        except (ValueError,RuntimeError) as exc:self.error(exc);return False

    def _finish_connection_picker(self,picker,result,anchor,ref,previous,pos):
        if picker is not self._connection_picker:return
        self._connection_picker=None
        try:
            if result==w.QDialog.Accepted and picker.choice and picker.choice_port:
                self.add_connected_module(anchor,ref,previous,picker.choice,picker.choice_port,pos)
        finally:picker.deleteLater()

    def cancel_connection_picker(self):
        if self._connection_picker is not None:self._connection_picker.reject()

    def add_connected_module(self,anchor,anchor_ref,previous,ref,port,pos):
        """Create node + edge atomically, including rewire of a connected input."""
        if self.process.busy or not self.finish_parameter_edit():return False
        ident,origin_port,output=anchor
        if ident not in self.nodes or self.nodes[ident]["ref"]!=anchor_ref:
            self.error("起始端口已变化，取消添加");return False
        from .connection_choices import compatible_connections
        reg=self.registry()
        if not any(choice.ref==ref and choice.port==port for choice in compatible_connections(reg,anchor_ref,origin_port,output,self.host_filter)):
            self.error("节点端口不兼容，取消添加");return False
        old_input=next((e for e in self.edges if e["target"]==ident and e["input"]==origin_port),None) if not output else None
        if old_input!=previous:self.error("原连线已变化，取消添加");return False
        before=self._edit_snapshot()
        try:
            instance=reg.instance(ref);spec=reg.get(ref);from .graph_canvas import ordered_ports
            candidates=ordered_ports(ports(spec)[int(not output)]);offset=next(i for i,p in enumerate(candidates) if p.name==port)
            x=pos.x()+(24 if output else -NodeItem.WIDTH-24);y=pos.y()-(58+offset*25)
            self.nodes[instance.id]=GraphNode(instance,x,y).document()
            edge=(dict(source=ident,output=origin_port,target=instance.id,input=port) if output
                  else dict(source=instance.id,output=port,target=ident,input=origin_port))
            self.edges=([edge if row==previous else row for row in self.edges] if previous is not None else self.edges+[edge])
            self.document()
        except (ValueError,RuntimeError,StopIteration) as exc:
            self.nodes,self.edges=before;self.error(exc);return False
        self.scene.sync_nodes(reg,notify=False);self._select_nodes([instance.id]);self.show_inspector()
        self._remember_edit(before);self.queue_save();self.status.setText("节点已创建并连接 · Ctrl+Z 撤销")
        return True

    def show_inspector(self):
        self.inspect_toggle.setChecked(True)

    def open_node(self,ident):
        """Double-click a primitive to edit, a graph module to drill down."""
        if ident not in self.nodes:return False
        if self.process.busy or not self.finish_parameter_edit():return False
        row=self.nodes[ident];reg=self.registry();spec=reg.get(row["ref"])
        if not isinstance(spec,Composite) or not spec.graph:
            self._select_nodes([ident]);self.show_inspector();return True
        try:
            from .composite_browser import CompositeBrowser
            if self.composite_browser is None:
                self.composite_browser=CompositeBrowser(self);self.editor_stack.addWidget(self.composite_browser)
            self.cancel_pending_fit();self.view._cancel_gesture()
            self.composite_browser.open_root(reg,ModuleInstance.parse({k:row[k] for k in ("id","ref","params")}),self.name.text())
            self.editor_stack.setCurrentWidget(self.composite_browser)
            self.composite_browser.request_fit()
            return True
        except (ValueError,RuntimeError) as exc:
            self.close_composite_browser();self.error(exc);return False

    def close_composite_browser(self):
        if self.composite_browser is not None:
            self.editor_stack.setCurrentWidget(self.editor_page);self.composite_browser.reset()

    def can_edit_composite_version(self,spec):
        # Only the local module workshop is allowed to write immutable
        # private versions; an imported/public module can be copied as new.
        return self.workspace_mode=="module" or callable(getattr(self.window(),"edit_composite_module",None))

    def edit_composite_version(self,reg,spec):
        if self.workspace_mode=="module":
            if self.open_module_template(reg,spec):self.close_composite_browser()
        else:
            callback=getattr(self.window(),"edit_composite_module",None)
            if callable(callback) and callback(reg,spec):self.close_composite_browser()

    def open_module_template(self,reg,spec):
        if self.workspace_mode!="module" or not isinstance(spec,Composite) or not spec.graph:return False
        if not self._may_replace_draft():return False
        try:
            nodes=[dict(step.document(),x=0,y=0) for step in spec.steps]
            draft=GraphWorkflow.parse(dict(schema=2,name=spec.label,nodes=nodes,edges=spec.raw["edges"],composites=reg.manifests_for(spec.steps)))
            if self.host_filter:require_host(draft,self.host_filter)
            self.close_composite_browser()
            self.load_value(draft);self.auto_layout()
            self._editing_module_id=spec.raw["module_id"] if spec.raw["module_id"].startswith("local.") and any(m["module_id"]==spec.raw["module_id"] and m["visibility"]=="private" for m in self.modules) else None
            self.status.setText("模块结构副本已打开；保存新版本不会自动更新其他实例。")
            return True
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc);return False

    def _log(self,msg):
        self.log.moveCursor(g.QTextCursor.End);self.log.insertPlainText(msg)
    def error(self,exc):self.status.setText(str(exc))
    def registry(self):
        merged={}
        for raw in self.modules+self.embedded:
            ref=raw["module_id"]+"@"+raw["version"]
            if ref in merged and raw["sha256"]!=merged[ref]["sha256"]:raise ValueError("Module version conflict")
            merged[ref]=raw
        from .sample_composites import authoring_registry
        return authoring_registry(list(merged.values()))
    def refresh_library(self):
        if self.process.busy:return
        try:self.modules=self.library.load();self.refresh_shelf();self.workflow_shelf.refresh() if self.workflow_shelf else None
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def open_batch(self):
        try:
            from .batch.qt_window import open_queue
            return open_queue(self)
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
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
        self.shelf.clear();reg=self.registry()
        for ref,spec in reg.entries.items():
            if not reg.visible(ref):continue
            tags=reg.dcc_tags(ref)
            if self.host_filter and not (tags<={self.host_filter,"common"}):continue
            scope=self.scope.currentData()
            if scope!="all" and scope not in tags and not (self.host_filter and tags=={"common"}):continue
            query=self.search.text().strip().casefold()
            if query and query not in (reg.dcc_label(ref)+" "+spec.label+" "+spec.description+" "+ref).casefold():continue
            item=item_for(reg,ref)
            self.shelf.addItem(item)
    def document(self,allow_pending=False):
        if not allow_pending and not self.finish_parameter_edit():raise ValueError("节点参数无效，请修正后重试")
        instances=[ModuleInstance.parse({k:n[k] for k in ("id","ref","params")}) for n in self.nodes.values()]
        return GraphWorkflow.parse(dict(schema=2,name=self.name.text(),nodes=list(self.nodes.values()),edges=self.edges,composites=self.registry().manifests_for(instances)))
    def _edit_snapshot(self):
        return copy.deepcopy((self.nodes,self.edges))

    def _refresh_history(self):
        if not hasattr(self,"undo_button"):return
        allowed=not ((self.pending and not self.parameter_timer.isActive()) or self._canvas_drag or getattr(getattr(self,"process",None),"busy",False))
        self.undo_button.setEnabled(allowed and bool(self._undo or self.pending))
        self.redo_button.setEnabled(allowed and bool(self._redo))

    def _remember_edit(self,before):
        if before!=(self.nodes,self.edges):
            self._undo.append(before);self._undo=self._undo[-40:];self._redo.clear()
        self._refresh_history()

    def _restore_edit(self,source,destination,message):
        if self.process.busy or self._canvas_drag or not self.finish_parameter_edit():return False
        if not source:return False
        self.view._cancel_gesture()
        destination.append(self._edit_snapshot())
        self.nodes,self.edges=source.pop()
        self.current=None
        self.scene.sync_nodes(self.registry());self._refresh_history();self.queue_save();self.status.setText(message)
        return True

    def undo_edit(self):
        return self._restore_edit(self._undo,self._redo,"已撤销画布编辑")

    def redo_edit(self):
        return self._restore_edit(self._redo,self._undo,"已重做画布编辑")

    def _select_nodes(self,ids):
        blocked=self.scene.blockSignals(True)
        try:
            self.scene.clearSelection()
            for ident in ids:self.scene.items_by_id[ident].setSelected(True)
        finally:self.scene.blockSignals(blocked)
        if not blocked:self.selection()

    def add_module(self,ref,pos):
        if self.process.busy or not self.finish_parameter_edit():return
        try:
            reg=self.registry()
            if not reg.enabled(ref):raise ValueError("Module unavailable")
            if self.host_filter and not reg.dcc_tags(ref)<={self.host_filter,"common"}:raise ValueError("Module belongs to another DCC")
            instance=reg.instance(ref);before=self._edit_snapshot()
            self.nodes[instance.id]=GraphNode(instance,pos.x(),pos.y()).document()
            try:self.document()
            except (ValueError,RuntimeError):self.nodes,self.edges=before;raise
            self.scene.sync_nodes(reg,notify=False);self._select_nodes([instance.id]);self.show_inspector()
            self._remember_edit(before);self.queue_save()
        except (ValueError,RuntimeError) as exc:self.error(exc)

    def connect_edge(self,edge,replace_edge=None):
        if self.process.busy or not self.finish_parameter_edit():return False
        before=self._edit_snapshot();old=self.edges
        if replace_edge is not None:
            # The gesture captures the exact prior edge. Never unplug a
            # different connection if the model changed before release.
            if replace_edge not in old or any(replace_edge[k]!=edge[k] for k in ("target","input")):
                self.error("原连线已变化，取消替换");return False
            if replace_edge==edge:return False
            self.edges=[edge if row==replace_edge else row for row in old]
        else:self.edges=old+[edge]
        try:self.document()
        except (ValueError,RuntimeError) as exc:self.edges=old;self.error(exc);return False
        self.scene.update_wires()
        for field in getattr(self,"_frame_editors",[]):field.set_consumers(downstream_refs(self.nodes,self.edges,self.current))
        self._remember_edit(before);self.queue_save()
        if replace_edge is not None:self.status.setText("已替换连线 · Ctrl+Z 撤销")
        return True

    def delete_selected(self):
        if self.process.busy or not self.finish_parameter_edit():return
        ids={i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem)}
        selected=[i.data(0) for i in self.scene.selectedItems() if i in self.scene.wires]
        if not ids and not selected:return
        before=self._edit_snapshot()
        self.edges=[e for e in self.edges if e not in selected and e["source"] not in ids and e["target"] not in ids]
        for ident in ids:self.nodes.pop(ident)
        self.scene.sync_nodes(self.registry());self._remember_edit(before);self.queue_save()

    def duplicate_selected(self):
        if self.process.busy or not self.finish_parameter_edit():return False
        ids={i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem)}
        if not ids:return False
        before=self._edit_snapshot()
        try:
            reg=self.registry();mapping={}
            for ident,raw in before[0].items():
                if ident not in ids:continue
                instance=reg.instance(raw["ref"])
                copy_raw=copy.deepcopy(raw);copy_raw.update(id=instance.id,x=raw["x"]+36,y=raw["y"]+36)
                self.nodes[instance.id]=copy_raw;mapping[ident]=instance.id
            self.edges.extend(dict(raw,source=mapping[raw["source"]],target=mapping[raw["target"]])
                              for raw in before[1] if raw["source"] in mapping and raw["target"] in mapping)
            self.document()
        except (ValueError,RuntimeError) as exc:
            self.nodes,self.edges=before;self.error(exc);return False
        self.scene.sync_nodes(reg,notify=False);self._select_nodes(mapping.values())
        self._remember_edit(before);self.queue_save();return True

    def _catalog_action(self,action,done):
        if self.process.busy or self._catalog_worker is not None:return
        from .module_center import CatalogWorker
        worker=CatalogWorker(action,self);self._catalog_worker=worker;self._catalog_done=done
        worker.result.connect(self._catalog_result,c.Qt.QueuedConnection);worker.finished.connect(self._catalog_finished)
        self.status.setText("Checking reviewed catalog…");worker.start()
    @c.Slot(object,str)
    def _catalog_result(self,value,error):
        if error:self.error(error)
        else:
            try:self._catalog_done(value)
            except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    @c.Slot()
    def _catalog_finished(self):
        worker=self._catalog_worker;self._catalog_worker=None
        if worker is not None:worker.deleteLater()
    def import_share_dialog(self):
        if self.process.busy or self._catalog_worker is not None:return
        from .registry import CatalogClient,install_share_link,parse_share_link
        link,ok=w.QInputDialog.getText(self,"安装已审核模块","官方 GitHub 分享链接")
        if not ok:return
        try:ref,_=parse_share_link(link)
        except ValueError as exc:self.error(exc);return
        directory=self.config
        def action():return install_share_link(CatalogClient(),link,ModuleLibrary(directory),self.host_filter)
        def done(_):
            self.modules=self.library.load();self.reveal_module(ref);self.status.setText("Installed exact catalog version; existing nodes unchanged")
        self._catalog_action(action,done)
    def reveal_module(self,ref):
        self.search.clear()
        if not self.host_filter:self.scope.setCurrentIndex(self.scope.findData("all"))
        self.refresh_shelf()
        spec=self.registry().get(ref)
        if self.embedded_view:self.shelf.set_kind("module" if isinstance(spec,Composite) else "atomic")
        self.shelf.set_category("all" if self.embedded_view else getattr(spec,"category","组合"))
        for row in range(self.shelf.count()):
            if self.shelf.item(row).data(c.Qt.UserRole)==ref:self.shelf.setCurrentRow(row);break
    def open_graph_catalog(self):
        if self.process.busy or self._catalog_worker is not None:return
        try:
            from .graph_catalog import GraphCatalog
            dialog=GraphCatalog(self.config,self.host_filter,parent=self)
            (getattr(dialog,"exec",None) or dialog.exec_)()
            self.modules=self.library.load()
            if dialog.last_installed:self.reveal_module(dialog.last_installed)
            else:self.refresh_shelf()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def prepare_publish_dialog(self):
        if self.process.busy or self._catalog_worker is not None:return
        item=self.shelf.currentItem()
        if item is None:self.error("请先选择需要发布的图式组合模块");return
        ref=item.data(c.Qt.UserRole);reg=self.registry();spec=reg.get(ref)
        if not isinstance(spec,Composite) or not spec.graph:self.error("只能准备图式组合模块，内置执行器不能发布");return
        dialog=w.QDialog(self);dialog.setWindowTitle("准备 GitHub 模块审核")
        form=w.QFormLayout(dialog)
        intro=w.QLabel("无需服务器。只生成净化后的公开模板与索引候选，不上传、不提交 PR。审核通过后才能分享安装链接。");intro.setWordWrap(True);form.addRow(intro)
        name=w.QLineEdit(spec.label);author=w.QLineEdit();identifier=w.QLineEdit()
        identifier.setPlaceholderText("namespace.module@1.0.0")
        desc=w.QLineEdit();form.addRow("公开名称",name);form.addRow("作者",author);form.addRow("公开模块 ID 与版本",identifier);form.addRow("简介",desc)
        from .model import GRAPH_LICENSES
        license_box=LiquidComboBox();license_box.addItem("请选择模板许可证",None)
        for license_id in GRAPH_LICENSES:license_box.addItem(license_id,license_id)
        form.addRow("公开模板许可",license_box)
        buttons=w.QDialogButtonBox(w.QDialogButtonBox.Ok|w.QDialogButtonBox.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
        if (getattr(dialog,"exec",None) or dialog.exec_)()!=w.QDialog.Accepted:return
        try:
            from .graph_catalog import write_submission
            from .registry import prepare_graph_submission
            manifest,entry=prepare_graph_submission(reg,ref,identifier.text().strip(),author.text().strip(),name.text().strip(),desc.text().strip(),license_box.currentData())
            destination=w.QFileDialog.getExistingDirectory(self,"选择审核草稿保存目录")
            if not destination:return
            from pathlib import Path
            root=Path(destination)/("module-review-"+entry.ref.replace("@","-"))
            write_submission(root,manifest,entry)
            inform(self,"审核草稿已保存","已净化模板参数并保存到："+str(root)+"\n通过 GitHub 仓库 PR 审核加入官方目录后，可复制可安装分享链接。")
            self.status.setText("审核草稿已保存；尚未公开。")
        except (ValueError,OSError,RuntimeError,TypeError) as exc:self.error(exc)
    def copy_share_dialog(self):
        if self.process.busy or self._catalog_worker is not None:return
        from .registry import CatalogClient,share_link
        item=self.shelf.currentItem()
        if item is None:self.error("Select an installed reviewed module");return
        ref=item.data(c.Qt.UserRole);spec=self.registry().get(ref)
        if not isinstance(spec,Composite) or spec.raw["visibility"]!="public" or ref.startswith("local."):
            self.error("Local modules must go through GitHub PR review before sharing");return
        sha=spec.sha256
        def action():
            client=CatalogClient();client.refresh()
            entry=client.entries.get(ref)
            if entry is None or entry.sha256!=sha:raise ValueError("Version not in reviewed catalog")
            return share_link(entry)
        def done(link):
            w.QApplication.clipboard().setText(link);self.status.setText("Copied exact version + digest share link")
        self._catalog_action(action,done)
    def compose_selected(self,name,module_id=None,version="1.0.0"):
        from .graph_composite import compose_graph
        if self.process.busy or not self.finish_parameter_edit():raise ValueError("请修正节点参数或等待运行结束")
        selected={i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem)}
        if self.workspace_mode=="module" and not selected:selected=set(self.nodes)
        manifest,graph=compose_graph(self.document(),selected,name,module_id,version)
        if self.host_filter:require_host(graph,self.host_filter)
        # Verify immutable library merge before changing the live canvas.
        merged={}
        for raw in self.modules+list(graph.composites):
            ref=raw["module_id"]+"@"+raw["version"]
            if ref in merged and merged[ref]["sha256"]!=raw["sha256"]:raise ValueError("Immutable version exists")
            merged[ref]=raw
        library=list(merged.values());self.library.save(library);self.modules=library
        if self.workspace_mode!="module":
            before=self._edit_snapshot();old_ids=set(self.nodes)
            self.embedded=list(graph.composites);self.nodes={n.id:n.document() for n in graph.nodes};self.edges=[e.document() for e in graph.edges]
            self.scene.sync_nodes(self.registry(),notify=False)
            self._select_nodes([ident for ident in self.nodes if ident not in old_ids]);self.show_inspector()
            self._remember_edit(before);self.last_document=None
        else:self._editing_module_id=manifest["module_id"]
        ref=manifest["module_id"]+"@"+manifest["version"]
        self.reveal_module(ref);self.queue_save();self.moduleSaved.emit(ref)
        self.status.setText("模块已保存，数据留在本地；可在工作流画布拖入使用。")
        return manifest
    def edit_installed_module(self):
        try:
            item=self.shelf.currentItem()
            if item is None:raise ValueError("请先选择一个已封装模块")
            ref=item.data(c.Qt.UserRole);reg=self.registry();spec=reg.get(ref)
            if not isinstance(spec,Composite) or not spec.graph:raise ValueError("请选择图式组合模块")
            self.open_module_template(reg,spec)
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)

    def compose_dialog(self):
        if self.process.busy or not self.finish_parameter_edit():return
        try:
            name,ok=w.QInputDialog.getText(self,"封装图式模块","模块名称",w.QLineEdit.Normal,self.name.text() if self.workspace_mode=="module" else "")
            if not ok:return
            existing={raw["module_id"]:raw for raw in self.modules if raw["schema"]==2 and raw["visibility"]=="private" and raw["module_id"].startswith("local.")}
            choices=["创建独立模块"]+[raw["name"]+" · "+ident for ident,raw in existing.items()]
            previous=getattr(self,"_editing_module_id",None)
            preferred=next((i for i,x in enumerate(choices) if previous and x.endswith(previous)),0)
            choice,ok=w.QInputDialog.getItem(self,"模块版本","选择新模块或现有模块的新版本",choices,preferred,False)
            if not ok:return
            module_id=None;version="1.0.0"
            if choice!=choices[0]:
                module_id=next(k for k in existing if choice.endswith(k))
                version,ok=w.QInputDialog.getText(self,"新版本","版本号 (例如 1.1.0)")
                if not ok:return
            self.compose_selected(name,module_id,version)
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def upgrade_dialog(self):
        if self.process.busy or not self.finish_parameter_edit():return
        try:
            from .graph_composite import upgrade_graph_instance
            selected=[i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem)]
            if len(selected)!=1:raise ValueError("选择一个图式组合节点")
            node=self.nodes[selected[0]]
            spec=self.registry().get(node["ref"])
            if not getattr(spec,"graph",False):raise ValueError("选择图式组合节点")
            versions=[r["module_id"]+"@"+r["version"] for r in self.modules if r["schema"]==2 and r["module_id"]==spec.raw["module_id"] and r["version"]!=spec.raw["version"]]
            if not versions:raise ValueError("没有其他已安装版本")
            value,ok=w.QInputDialog.getItem(self,"显式更新版本","只更新选中节点",versions,0,False)
            if ok:self.load_value(upgrade_graph_instance(self.document(),node["id"],value,self.modules));self.last_document=None;self.queue_save()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def selection(self):
        if self._selection_guard:return
        selected=[i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem) and i.ident in self.nodes]
        if self.pending:
            if selected==[self.current]:return
            if not self.finish_parameter_edit(refresh_form=False):
                self._selection_guard=True
                try:self._select_nodes([self.current] if self.current in self.scene.items_by_id else [])
                finally:self._selection_guard=False
                return
        self.current=selected[0] if len(selected)==1 else None
        self.props.blockSignals(True);self.props.setPlainText(json.dumps(self.nodes[self.current]["params"],ensure_ascii=False,indent=2) if self.current else "");self.props.blockSignals(False)
        self.pending=False;self.rebuild_form()
    def rebuild_form(self):
        while self.form.rowCount():self.form.removeRow(0)
        self.parameter_status.setText("属性自动保存" if self.current else "未选择节点");self.discard_button.hide()
        self.parameter_status.setToolTip("有效参数自动应用到当前草稿；保存工作流仍用于更新工作流库。")
        self._frame_editor=None;self._frame_editors=[];self._host_option_editors=[]
        if not self.current:
            self.form.addRow(label("选择画布中的节点以编辑参数","muted"));return
        raw=self.nodes[self.current];reg=self.registry();spec=reg.get(raw["ref"])
        self.form.addRow(label(spec.label,"heading"))
        if isinstance(spec,Composite) and spec.graph:
            self.form.addRow(button("进入模块内部",lambda:self.open_node(raw["id"]),"primary"))
            self.form.addRow(label("可逐层查看内部节点；外层参数仅影响当前实例。","muted"))
        if node_help(spec):self.form.addRow(label(node_help(spec),"muted"))
        if isinstance(spec,ModuleSpec) and spec.executor=="context.reference" and self.host_filter=="maya":
            self.form.addRow(button("从 Maya 当前选择拾取源引用",self.pick_reference))
        if self.host_filter=="maya":
            from .graph_composite import parameter_leaves
            targets=[p for p in spec.parameters if p.kind=="strings" and any(leaf.module_id=="builtin.maya.context.selection" and field.key=="targets" for leaf,field in parameter_leaves(reg,spec.ref,p.key))]
            for parameter in targets:
                row=w.QWidget();layout=w.QHBoxLayout(row);layout.setContentsMargins(0,0,0,0)
                layout.addWidget(button("拾取模型",lambda k=parameter.key:self.pick_models(False,k)))
                layout.addWidget(button("追加模型",lambda k=parameter.key:self.pick_models(True,k)));self.form.addRow(row)
        for parameter in spec.parameters:
            key=parameter.key;value=raw["params"][key];kind=parameter.kind
            if kind=="host":
                field=LiquidComboBox()
                available=spec.hosts if isinstance(spec,ModuleSpec) else tuple(host_specs())
                for host in available:field.addItem(host,host)
                field.setCurrentIndex(field.findData(value));field.currentIndexChanged.connect(lambda _,f=field,k=key:self.edit_field(k,f.currentData()))
            elif kind=="boolean":
                field=w.QCheckBox();field.setChecked(value);field.toggled.connect(lambda v,k=key:self.edit_field(k,v))
            elif kind=="strings":
                field=w.QPlainTextEdit("\n".join(value));field.setMaximumHeight(75)
                field.textChanged.connect(lambda f=field,k=key:self.edit_field(k,[line.strip() for line in f.toPlainText().splitlines() if line.strip()]))
            elif kind=="frames":
                field=FrameRangeEditor(value,downstream_refs(self.nodes,self.edges,self.current),live_ui.enabled(self.live_toggle))
                self._frame_editor=field;self._frame_editors.append(field)
                field.valueChanged.connect(lambda v,k=key:self.edit_field(k,v))
            elif kind in ("integer","number"):
                field=w.QDoubleSpinBox() if kind=="number" else w.QSpinBox()
                field.setRange(*number_bounds(spec,key))
                if isinstance(spec,ModuleSpec) and spec.executor=="capture.cli" and key in ("width","height","fps"):
                    if key=="fps":field.setSpecialValueText("跟随场景")
                    else:field.setSuffix(" px")
                field.setValue(value)
                field.valueChanged.connect(lambda v,k=key:self.edit_field(k,v))
            elif kind=="options":
                target=bound_option_spec(reg,spec,parameter)
                if target is not None:
                    field=HostOptionsEditor(target,value,live_ui.enabled(self.live_toggle))
                    self._host_option_editors.append(field)
                    field.optionEdited.connect(lambda opt,v,on,k=key:self.edit_option(k,opt,v,on))
                else:field=label("通常留空；在「高级 JSON」中编辑。","muted")
            else:
                edit=w.QLineEdit(value);edit.setCursorPosition(0);edit.setPlaceholderText(parameter_placeholder(spec,parameter));edit.textChanged.connect(lambda v,k=key:self.edit_field(k,v))
                if key=="camera" and isinstance(spec,ModuleSpec) and spec.executor=="capture.cli" and self.host_filter=="maya":
                    field=w.QWidget();row=w.QHBoxLayout(field);row.setContentsMargins(0,0,0,0);row.addWidget(edit,1)
                    def choose_camera(f=edit):
                        try:
                            from maya import cmds
                            if cmds.about(batch=True):raise RuntimeError("相机拾取仅在 Maya 界面可用")
                            name=cmds.file(query=True,sceneName=True)
                            incoming=next((edge for edge in self.edges if edge["target"]==self.current and edge["input"]=="scene"),None)
                            raw=self.nodes.get(incoming["source"],{}) if incoming else {}
                            bound=raw.get("params",{}).get("source","")
                            if not name or not bound or cmds.file(query=True,modified=True) or Path(bound).resolve()!=Path(name).resolve():
                                raise RuntimeError("请先保存并将镜头节点连接至当前源场景，再拾取相机")
                            cameras=sorted({p for shape in cmds.ls(type="camera",long=True) or [] for p in cmds.listRelatives(shape,parent=True,fullPath=True) or []})
                            if not cameras:raise RuntimeError("当前场景没有相机")
                            selected,ok=w.QInputDialog.getItem(self,"选择相机","当前已保存源场景相机",cameras,0,False)
                            if ok:f.setText(selected)
                        except (ImportError,RuntimeError,ValueError) as exc:self.error(exc)
                    row.addWidget(button("拾取",choose_camera))
                    self._parameter_row(spec,parameter,field);continue

                if kind in ("source","directory") or key=="ffmpeg":
                    field=w.QWidget();row=w.QHBoxLayout(field);row.setContentsMargins(0,0,0,0);row.addWidget(edit,1)
                    def choose(f=edit,k=kind,key_name=key):
                        path=w.QFileDialog.getExistingDirectory(self,"选择输出目录",f.text()) if k=="directory" else w.QFileDialog.getOpenFileName(self,"选择 FFmpeg" if key_name=="ffmpeg" else "选择场景文件",f.text(),"FFmpeg (ffmpeg.exe ffmpeg)" if key_name=="ffmpeg" else ("Maya 场景 (*.ma *.mb)" if isinstance(spec,ModuleSpec) and spec.executor=="context.reference" else "场景文件 (*.ma *.mb *.blend)"))[0]
                        if path:f.setText(path)
                    row.addWidget(button("…",choose))
                else:field=edit
            self._parameter_row(spec,parameter,field)
    def _parameter_row(self,spec,parameter,field):
        title=label(parameter_title(spec,parameter),"fieldLabel")
        help_text=parameter_help(spec,parameter)
        title.setToolTip(help_text);field.setToolTip(help_text)
        if parameter.kind in ("frames","options","strings"):
            self.form.addRow(title);self.form.addRow(field)
        else:self.form.addRow(title,field)
    def pick_reference(self):
        try:
            from .reference_pick import pick_current
            values=pick_current()
            from workflow_studio.runtime.model import _pairs
            params=json.loads(self.props.toPlainText(),object_pairs_hook=_pairs,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("Invalid JSON constant")))
            if not isinstance(params,dict):raise ValueError("Invalid parameter JSON")
            params.update(values)
            self.props.setPlainText(json.dumps(params,ensure_ascii=False,indent=2))
            self.apply()
        except (ValueError,RuntimeError,ImportError,TypeError) as exc:self.error(exc)
    def pick_models(self,append,key="targets"):
        try:
            from .reference_pick import pick_models
            from workflow_studio.runtime.model import _pairs
            params=json.loads(self.props.toPlainText(),object_pairs_hook=_pairs,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("Invalid JSON constant")))
            if not isinstance(params,dict) or not isinstance(params.get(key),list):raise ValueError("Invalid model list")
            picked=pick_models()
            params[key]=list(dict.fromkeys((params[key] if append else [])+picked))
            self.props.setPlainText(json.dumps(params,ensure_ascii=False,indent=2));self.apply()
        except (ValueError,RuntimeError,ImportError,TypeError) as exc:self.error(exc)
    def edit_option(self,param,key,value,present):
        try:
            from workflow_studio.runtime.model import _pairs
            params=json.loads(self.props.toPlainText(),object_pairs_hook=_pairs,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("Invalid JSON constant")))
            if not isinstance(params,dict) or not isinstance(params.get(param),dict):raise ValueError("高级参数必须为 JSON 对象")
            if present:params[param][key]=value
            else:params[param].pop(key,None)
            self._set_form_params(params)
        except (ValueError,TypeError) as exc:self.error("请先修正高级 JSON："+str(exc))
    def edit_field(self,key,value):
        try:
            from workflow_studio.runtime.model import _pairs
            params=json.loads(self.props.toPlainText(),object_pairs_hook=_pairs,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("Invalid JSON constant")))
            if not isinstance(params,dict):raise ValueError("JSON must be an object")
            params[key]=value
            self._set_form_params(params)
        except (ValueError,TypeError) as exc:self.error("请先修正高级 JSON，再编辑表单："+str(exc))
    def _set_form_params(self,params):
        self._form_change=True
        try:self.props.setPlainText(json.dumps(params,ensure_ascii=False,indent=2))
        finally:self._form_change=False

    def _dirty(self):
        if not self.current:return
        self.pending=True
        if not self._form_change:self._raw_pending=True
        self.parameter_status.setText("正在编辑…")
        self.discard_button.hide()
        self.parameter_timer.start()
        self._refresh_history();self.queue_save()

    def finish_parameter_edit(self,refresh_form=True):
        """Commit one edit burst, or retain the invalid draft on its own node.

        Canvas actions flush synchronously; ordinary field commits never replace
        the focused editor or rebuild the scene. Disk writes remain coalesced.
        """
        if not self.pending:return True
        self.parameter_timer.stop()
        try:
            from workflow_studio.runtime.model import _pairs
            params=json.loads(self.props.toPlainText(),object_pairs_hook=_pairs,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("Invalid JSON constant")))
            if not isinstance(params,dict):raise ValueError("参数必须是 JSON 对象")
            row=self.nodes[self.current]
            reg=self.registry()
            instance=reg.normalize(ModuleInstance(row["id"],row["ref"],params))
            for parameter in reg.get(row["ref"]).parameters:
                if parameter.kind=="frames":validate_frame_value(instance.params[parameter.key])
            raw_changed=self._raw_pending
            if row["params"]!=instance.params:
                before=self._edit_snapshot();row["params"]=instance.params
                self.scene.items_by_id[self.current].set_parameter_summary(instance.params)
                self.pending=False;self._remember_edit(before)
            else:self.pending=False;self._refresh_history()
            self._raw_pending=False
            # Advanced JSON can alter fields/defaults unseen in the form. Only
            # rebuild the form for raw edits, leaving the JSON editor/caret alone.
            if raw_changed and refresh_form:self.rebuild_form()
            if params!=instance.params:
                self.props.blockSignals(True)
                try:self.props.setPlainText(json.dumps(instance.params,ensure_ascii=False,indent=2))
                finally:self.props.blockSignals(False)
            self.parameter_status.setText("已应用 · 自动保存")
            self.status.setText("节点参数已自动应用")
            self.parameter_status.setToolTip("有效参数已应用；草稿会自动写入本地。保存工作流用于更新工作流库。")
            self.discard_button.hide()
            self.queue_save()
            return True
        except (ValueError,TypeError,RuntimeError) as exc:
            message=("高级 JSON 格式有误（第 %d 行，第 %d 列）"%(exc.lineno,exc.colno)
                     if isinstance(exc,json.JSONDecodeError) else str(exc))
            self.parameter_status.setText("参数无效 · 请修正")
            self.parameter_status.setToolTip(message)
            self.discard_button.show();self.error(message);self._refresh_history();self.queue_save()
            return False

    def apply(self):
        """Explicit flush for picker operations; no confirmation button needed."""
        return self.finish_parameter_edit()

    def discard_pending(self):
        self.parameter_timer.stop();self.pending=False;self._raw_pending=False
        self.selection();self._refresh_history();self.queue_save();self.status.setText("已恢复当前节点最后一次有效参数")
    def load(self,path):
        if not self.finish_parameter_edit():raise ValueError("节点参数无效，请修正后重试")
        value=load_document(path);self.load_value(value)
        self.path=Path(path) if isinstance(value,GraphWorkflow) else None
    def load_value(self,value):
        if not self.finish_parameter_edit():raise ValueError("节点参数无效，请修正后重试")
        graph=migrate_workflow(value) if isinstance(value,Workflow) else value
        if self.host_filter:require_host(graph,self.host_filter)
        self.cancel_connection_picker();self.close_composite_browser()
        old=self.embedded;self.embedded=list(graph.composites)
        try:self.registry()
        except BaseException:self.embedded=old;raise
        self._undo.clear();self._redo.clear();self._drag_before=None;self._refresh_history()
        self.nodes={n.id:n.document() for n in graph.nodes};self.edges=[e.document() for e in graph.edges];self.path=None
        self.current=None;self.name.setText(graph.name);self.scene.rebuild();self.request_fit()
        self.last_document=graph.document()
        self.status.setText("已生成节点流程副本，原顺序流程未改动" if isinstance(value,Workflow) else "节点流程已加载");self.queue_save()
    def _may_replace_draft(self):
        if self.process.busy or not self.finish_parameter_edit():
            return False
        if self.nodes and self.document().document()!=self.last_document:
            return confirm(self,"当前草稿未保存","切换将替换当前画布草稿；已保存的工作流和模块不会改变。继续？")
        return True

    def show_library(self,kind):
        if self.workflow_shelf is None:return
        if kind=="workflows":
            self.workflow_shelf.refresh();self.library_stack.setCurrentIndex(1);self.workflow_tab.setChecked(True)
        else:self.library_stack.setCurrentIndex(0);self.node_tab.setChecked(True)

    def _workflow_selection(self,kind,ident):
        for button_ in (self.open_workflow_button,self.append_workflow_button):button_.setEnabled(bool(ident))

    def workflow_action(self,append=False,kind=None,ident=None):
        if self.workspace_mode!="workflow" or self.process.busy:return False
        if not self.finish_parameter_edit():return False
        if kind is None:kind,ident=self.workflow_shelf.current()
        if not ident:return False
        try:
            if kind=="builtin":return self.load_template(ident,append)
            if kind!="saved":return False
            saved=self.workflow_shelf.resolve_saved(ident)
            if append:return self.append_snapshot(saved.graph)
            return self.open_saved_snapshot(saved.graph)
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc);return False

    def load_template(self,template_id,append=False):
        from .templates import build,available,current_maya_context
        if self.workspace_mode!="workflow" or template_id not in {t.id for t in available(self.host_filter)} or self.process.busy or not self.finish_parameter_edit():return False
        if not append and not self._may_replace_draft():return False
        try:
            context,message=current_maya_context(template_id) if self.host_filter=="maya" else ({},"请填写源场景、输出路径和必要参数后预检。")
            graph=build(template_id,context)
            if append:return self.append_snapshot(graph)
            self.load_value(graph);self.auto_layout()
            self.last_document=None;self.status.setText(message);self.queue_save();self.request_fit()
            return True
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc);return False

    def append_snapshot(self,graph):
        if self.workspace_mode!="workflow" or self.process.busy or not self.finish_parameter_edit():return False
        from .workflow_library import append_workflow
        original=self.document();old_last=self.last_document
        merged=append_workflow(original,graph,self.host_filter)
        self.load_value(merged);self.last_document=old_last
        self.status.setText("已追加独立节点子图，原工作流和已保存快照不变。")
        self.queue_save();self.request_fit();return True

    def new_draft(self):
        try:
            if not self._may_replace_draft():return
            self.load_value(GraphWorkflow.parse(dict(schema=2,name="新建模块" if self.workspace_mode=="module" else "新建工作流",nodes=[],edges=[],composites=[])))
            self._editing_module_id=None
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)

    def open_runtime_snapshot(self,graph,saved=False):
        if not self._may_replace_draft():return False
        self.load_value(graph)
        if not saved:self.last_document=None
        self.request_fit();return True

    def open_saved_snapshot(self,graph):
        if not self._may_replace_draft():return False
        self.load_value(graph);return True

    def save_to_library(self):
        if self.workspace_mode!="workflow" or self.process.busy:return
        try:
            graph=self.document();ident=self.saved_workflows.identity(graph.name)
            try:old=self.saved_workflows.load(ident)
            except FileNotFoundError:old=None
            if old is not None and old.graph.document()==graph.document():entry=old
            else:
                if old is not None and confirm(self,"更新已保存工作流","更新“"+graph.name+"”的本地运行快照？") is False:return
                entry=self.saved_workflows.save(graph,old.digest if old else None)
            self.last_document=graph.document();self.status.setText("已保存到工作流库");self.workflow_shelf.refresh(entry.ident);self.workflowSaved.emit(entry.ident)
            return entry
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)

    def auto_layout(self):
        if self.process.busy or not self.finish_parameter_edit():return
        try:
            graph=self.document();before=self._edit_snapshot();depth={n.id:0 for n in graph.nodes};rows={}
            outgoing={}
            for edge in graph.edges:outgoing.setdefault(edge.source,[]).append(edge.target)
            for ident in graph.order():
                x=depth[ident]*310;y=rows.get(depth[ident],0)
                node=self.scene.items_by_id[ident];node.setPos(x,y)
                rows[depth[ident]]=y+max(120,node.rect().height())+40
                for target in outgoing.get(ident,[]):depth[target]=max(depth[target],depth[ident]+1)
            self.fit();self._remember_edit(before);self.queue_save()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)

    def open_ai_draft(self):
        from .mcp.tools import INBOX
        if not INBOX.is_dir():self.error("AI 草稿收件箱为空；先在 MCP 生成并暂存工作流。");return
        self.open_dialog(INBOX)

    def open_dialog(self,directory=None):
        if self.process.busy:return
        if not self.finish_parameter_edit():return
        if self.nodes and self.document().document()!=self.last_document:
            if confirm(self,"当前草稿未保存","打开其他文件将替换当前草稿；如需保留，请先保存。继续？") is False:return
        path,_=w.QFileDialog.getOpenFileName(self,"导入工作流",str(directory or ""),"JSON (*.json)")
        if path:
            try:self.load(path)
            except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def save_dialog(self):
        if self.process.busy:return
        path,_=w.QFileDialog.getSaveFileName(self,"Save graph",str(self.path or ""),"JSON (*.json)")
        if not path:return
        try:
            target=Path(path);exists=target.exists()
            if exists and confirm(self,"替换工作流","覆盖已有 JSON 文件？") is False:return
            save_graph(target,self.document(),replace=exists);self.path=target;self.last_document=self.document().document()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def request_fit(self):
        # Opening or appending a graph may resize the embedded viewport after
        # its first layout pass. Fit immediately, then cover that bounded
        # layout transition; never zoom later once the user begins navigating.
        self._fit_pending=True
        if self.view.isVisible():self.fit();self.fit_timer.start(60)

    def cancel_pending_fit(self):
        self._fit_pending=False
        if hasattr(self,"fit_timer"):self.fit_timer.stop()

    def _finish_pending_fit(self):
        if self._fit_pending and self.view.isVisible():
            self._fit_pending=False;self.fit()

    def fit(self,selected=False):
        if self._fitting:return
        self._fitting=True
        try:
            if self.scene.items_by_id:
                nodes=[item for item in self.scene.selectedItems() if isinstance(item,NodeItem)] if selected else []
                if nodes:
                    rect=nodes[0].sceneBoundingRect()
                    for item in nodes[1:]:rect=rect.united(item.sceneBoundingRect())
                else:rect=self.scene.itemsBoundingRect()
                rect=rect.adjusted(-30,-30,30,30)
                vp=self.view.viewport().size()
                zoom=max(.01,min(1.,max(1,vp.width()-8)/rect.width(),max(1,vp.height()-8)/rect.height()))
                self.view.setTransformationAnchor(w.QGraphicsView.NoAnchor)
                self.view.resetTransform();self.view.scale(zoom,zoom)
                self.view.centerOn(rect.center())
                self.view.setTransformationAnchor(w.QGraphicsView.AnchorUnderMouse)
                self.view.zoomChanged.emit(zoom)
            else:self.view.set_zoom(1.0);self.view.centerOn(350,200)
        finally:self._fitting=False
    def _live_mode_changed(self,on):
        self.run_button.setText("运行当前场景" if on else "运行")
        for field in getattr(self,"_frame_editors",[]):field.set_live_mode(on)
        for field in getattr(self,"_host_option_editors",[]):field.set_live_mode(on)
        self.status.setText("当前场景模式：忽略源文件路径；空选择/单帧使用当前场景值" if on else "后台模式：读取已保存场景")

    def preview(self):
        try:
            graph=self.document()
            if self.host_filter:require_host(graph,self.host_filter)
            if live_ui.enabled(self.live_toggle):
                plan=live_ui.compile_live(graph,self.host_filter);self.log.setPlainText(live_ui.plan_text(plan));self.log_toggle.setChecked(True)
                self.status.setText("当前场景预检：输出冲突" if plan.conflicts else "当前场景预检通过")
                return plan
            plan=compile_workflow(graph)
            self.log.setPlainText("\n".join(str(a.path) for a in plan.outputs))
            self.status.setText("Output conflict" if plan.conflicts else "Preflight passed")
            return plan
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def run(self):
        if self.workspace_mode=="module":return
        try:
            from .batch.qt_window import busy
            if busy(self.config,self.host_filter):raise RuntimeError("批量队列正在执行；请先暂停")
            active=getattr(self.window(),"_active_run",None)
            if callable(active) and active() not in (None,self):raise RuntimeError("已有工作流正在执行")
            graph=self.document()
            if self.host_filter:require_host(graph,self.host_filter)
            for item in self.scene.items_by_id.values():item.set_execution_state("")
            if live_ui.enabled(self.live_toggle):
                plan=live_ui.compile_live(graph,self.host_filter)
                if plan.conflicts:raise FileExistsError("输出已存在，请更换基名")
                if not live_ui.confirm_plan(self,plan):return
                self.busy(True);self.cancel_button.setEnabled(False);self.live_toggle.setEnabled(False)
                try:
                    outputs=live_ui.execute(self,graph,plan)
                    for task in plan.tasks:
                        item=self.scene.items_by_id.get(task.node_id)
                        if item:item.set_execution_state("succeeded")
                    self.log.setPlainText("\n".join(str(p) for p in outputs));self.log_toggle.setChecked(True);self.status.setText("当前场景执行完成 · %d 个文件"%len(outputs))
                finally:self.busy(False);self.live_toggle.setEnabled(True)
                return
            self.process.start(graph,{k:v.text() for k,v in self.executables.items()})
        except (ValueError,OSError,RuntimeError) as exc:self.error("无法运行："+str(exc));self._log(str(exc)+"\n");self.log_toggle.setChecked(True)
    def cancel(self):self.process.cancel()
    def busy(self,busy):
        self.split.setEnabled(not busy);self.name.setEnabled(not busy);self.preview_button.setEnabled(not busy);self.run_button.setEnabled(not busy);self.cancel_button.setEnabled(busy)
        self.live_toggle.setEnabled(not busy)
        self._refresh_history()
        for field in self.executables.values():field.setEnabled(not busy)
    def closeEvent(self,event):
        from .batch.qt_window import busy
        if busy(self.config,self.host_filter):self.error("请暂停批量队列后再关闭画布");event.ignore();return
        if self.process.busy or self._catalog_worker is not None:self.error("Finish active run/catalog check first");event.ignore();return
        self.cancel_connection_picker();self.finish_parameter_edit();self.save_timer.stop();self.cancel_pending_fit();self.close_composite_browser()
        if not self.save_workspace() and confirm(self,"草稿保存失败","不保存草稿并关闭？") is False:event.ignore();return
        super().closeEvent(event)
