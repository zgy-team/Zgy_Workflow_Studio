"""Focused quick-run workspace: copied inputs, validated execution, clear status."""
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from .compact_status import CompactStatusLabel
from zgy_ui.widgets import GlassCard,label,button
from .workflow_library import WorkflowLibrary
from .workflow_shelf import WorkflowShelf
from .quick_parameters import QuickParameters
from .templates import build,current_maya_context
from .process import WorkflowProcess
from .status_text import workflow_status
from .compiler import compile_workflow
from . import live_ui
from .runtime.task_profile import host_specs,resolve_program,default_host_executable

class RunCenter(w.QWidget):
    def __init__(self,editor,open_editor,parent=None):
        super().__init__(parent)
        self.editor=editor;self.open_editor=open_editor;self.config=editor.config;self.host_filter=editor.host_filter
        self.library=WorkflowLibrary(self.config,self.host_filter)
        self.selected_id=None;self.builtin_id=None;self.items={};self._input_key=None
        outer=w.QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(6)
        split=w.QSplitter();split.setChildrenCollapsible(False);outer.addWidget(split,1)
        left=GlassCard("工作流库");split.addWidget(left)
        self.shelf=WorkflowShelf(self.config,self.host_filter);left.content.addWidget(self.shelf,1);self.list=self.shelf.saved_list
        self.shelf.changed.connect(self.selection_entry);self.shelf.activated.connect(lambda *_:self.edit())
        right=GlassCard("");right.content.itemAt(0).widget().hide();split.addWidget(right)
        heading=w.QHBoxLayout();right.content.addLayout(heading)
        self.title=label("选择一份工作流","heading");self.title.setSizePolicy(w.QSizePolicy.Ignored,w.QSizePolicy.Preferred);heading.addWidget(self.title,1)
        self.live_toggle=live_ui.mode_toggle(self.host_filter,self,self._live_mode_changed);heading.addWidget(self.live_toggle)
        self.edit_button=button("打开画布",self.edit);self.preview_button=button("预检",self.preview)
        self.run_button=button("运行",self.run,"primary");self.cancel_button=button("停止",self.cancel);self.batch_button=button("批量队列",self.open_batch)
        for b in (self.edit_button,self.preview_button,self.run_button,self.cancel_button):heading.addWidget(b)
        self.batch_button.hide() # The main workspace header is the single batch entry.
        self.description=label("本次运行参数是临时副本，不会覆盖工作流。","muted")
        self.description.setWordWrap(True);right.content.addWidget(self.description)
        self.params=QuickParameters(self.host_filter,self.error);right.content.addWidget(self.params,1)
        self.settings_toggle=button("宿主设置",lambda:None);self.settings_toggle.setCheckable(True)
        self.log_toggle=button("日志",lambda:None);self.log_toggle.setCheckable(True)
        bottom=w.QHBoxLayout();right.content.addLayout(bottom)
        self.status=CompactStatusLabel("请选择工作流");bottom.addWidget(self.status,1)
        self.progress_text=label("","muted",False);self.progress_text.setSizePolicy(w.QSizePolicy.Fixed,w.QSizePolicy.Fixed);bottom.addWidget(self.progress_text);self.progress_text.hide();bottom.addWidget(self.settings_toggle);bottom.addWidget(self.log_toggle)
        self.settings=w.QWidget();row=w.QFormLayout(self.settings);row.setContentsMargins(0,0,0,0);right.content.addWidget(self.settings)
        self.executables={}
        for host in host_specs():
            if host not in editor.executables:continue
            src=editor.executables[host];field=w.QLineEdit(src.text() or default_host_executable(host))
            field.setPlaceholderText(host+" executable")
            if field.text() and not src.text():src.setText(field.text())
            field.textChanged.connect(src.setText);src.textChanged.connect(field.setText);self.executables[host]=field
            wrapper=w.QWidget();layout=w.QHBoxLayout(wrapper);layout.setContentsMargins(0,0,0,0)
            layout.addWidget(field,1);layout.addWidget(button("…",lambda _=False,h=host:self.pick_executable(h)))
            row.addRow(host.capitalize(),wrapper)
        self.settings.hide();self.settings_toggle.toggled.connect(self.settings.setVisible)
        self.progress=w.QProgressBar();self.progress.setRange(0,1);self.progress.setValue(0);self.progress.setTextVisible(False);self.progress.setMaximumHeight(10);self.progress.hide();right.content.addWidget(self.progress)
        self.log=w.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumBlockCount(800);self.log.setMaximumHeight(155);self.log.hide();right.content.addWidget(self.log);self.log_toggle.toggled.connect(self.log.setVisible)
        for card in (left,right):card.radius=10;card.content.setContentsMargins(10,8,10,8);card.content.setSpacing(6)
        split.setSizes([225,700])
        self.process=WorkflowProcess(self,self.config/"quick_runs")
        self.process.statusChanged.connect(self._process_status);self.process.logReceived.connect(self._log);self.process.nodeChanged.connect(self._node_progress);self.process.busyChanged.connect(self.set_busy)
        self.refresh_theme();self.refresh()

    def refresh_theme(self):self.shelf.refresh_theme()

    def _process_status(self,state,message):
        self.status.setText(workflow_status(state,message))
        if state in ("failed","unknown"):self.log_toggle.setChecked(True)
        elif state=="succeeded":self.progress.show()

    def _node_progress(self,a,b,d):
        self._log(a+" · "+b+" · "+d+"\n")
        ledger=self.process.ledger
        if ledger and ledger.get("nodes"):
            nodes=ledger["nodes"];done=sum(x["state"] in {"validated","succeeded","failed","cancelled","unknown","skipped"} for x in nodes)
            self.progress.setRange(0,len(nodes));self.progress.setValue(done);self.progress_text.setText("节点 %d/%d"%(done,len(nodes)))

    def pick_executable(self,host):
        field=self.executables[host];path,_=w.QFileDialog.getOpenFileName(self,"选择宿主程序",field.text())
        if path:field.setText(path)

    def _log(self,message):
        self.log.moveCursor(g.QTextCursor.End);self.log.insertPlainText(str(message))

    def error(self,exc):
        self.status.setText(str(exc))
        self._log(str(exc)+"\n");self.log_toggle.setChecked(True)

    def refresh(self,select=None):
        if self.process.busy:return
        self.shelf.refresh(select);self.items=self.shelf.saved
        if not getattr(self,"_initialized_shelf",False):
            self._initialized_shelf=True
            if self.items:self.shelf.switch("saved")
        self.selection_entry(*self.shelf.current())

    def selection_entry(self,kind,ident):
        if not hasattr(self,"process") or self.process.busy:return
        self.items=self.shelf.saved
        self.selected_id=ident if kind=="saved" and ident else None
        self.builtin_id=ident if kind=="builtin" and ident else None
        entry=self.items.get(self.selected_id);builtin=self.shelf.builtins.get(self.builtin_id)
        key=("saved",entry.ident,entry.digest) if entry else ("builtin",builtin.id,builtin.version) if builtin else None
        self.title.setText(entry.name if entry else builtin.name if builtin else "选择一份工作流")
        self.description.setText(("%d 个节点 · %d 条连线 · 本次参数不覆盖保存的工作流"%(len(entry.graph.nodes),len(entry.graph.edges))) if entry else builtin.description+" · 可直接配置并运行，不必先保存。" if builtin else "选择内置或已保存工作流")
        if key!=self._input_key:
            self._input_key=key
            self.log.clear();self.progress.hide();self.progress_text.hide()
            try:
                if entry:graph=entry.graph
                elif builtin:
                    context,message=current_maya_context(builtin.id) if self.host_filter=="maya" else ({},"请填写源场景和输出位置")
                    graph=build(builtin.id,context);self.status.setText(message)
                else:graph=None
                self.params.set_graph(graph)
                if entry:self.status.setText("请核对本次运行参数")
                if not (entry or builtin):self.status.setText("请选择工作流")
            except (ValueError,RuntimeError,OSError) as exc:self.params.set_graph(None);self.error(exc)
        self.set_busy(False)

    def set_busy(self,busy):
        self.shelf.setEnabled(not busy);self.params.setEnabled(not busy)
        selected=self.params.base is not None
        for widget in (self.edit_button,self.preview_button,self.run_button,self.batch_button):widget.setEnabled(selected and not busy)
        for field in self.executables.values():field.setEnabled(not busy)
        self.live_toggle.setEnabled(not busy);self.batch_button.setEnabled(selected and not busy and not live_ui.enabled(self.live_toggle))
        self.cancel_button.setEnabled(busy)
        if busy:
            if live_ui.enabled(self.live_toggle):
                self.progress.setRange(0,0);self.progress.show();self.progress_text.setText("当前场景原生执行中");self.progress_text.show()
            elif self.process.ledger:
                self.progress.setRange(0,max(1,len(self.process.ledger["nodes"])));self.progress.setValue(0);self.progress.show();self.progress_text.setText("节点 0/%d"%len(self.process.ledger["nodes"]));self.progress_text.show()
        elif live_ui.enabled(self.live_toggle):
            self.progress.hide();self.progress_text.hide()

    def document(self):
        if self.selected_id:
            entry=self.library.load(self.selected_id);saved=self.items.get(self.selected_id)
            if saved is None or saved.digest!=entry.digest:raise RuntimeError("工作流已在另一窗口更新；请刷新并核对")
        return self.params.graph()

    def _live_mode_changed(self,on):
        self.params.set_live_mode(on);self.run_button.setText("运行当前场景" if on else "运行");self.batch_button.setEnabled(not on and self.params.base is not None and not self.process.busy)
        self.status.setText("当前场景模式：空选择/单帧使用当前场景值" if on else "后台模式读取已保存文件")

    def _plan(self,require_program=True):
        graph=self.document();self.params.check_required(graph);plan=compile_workflow(graph)
        missing=[]
        for host in {n.draft["host"] for n in plan.tasks}:
            field=self.executables.get(host)
            try:resolve_program(host,field.text() if field else "")
            except ValueError:missing.append(host)
        if missing:
            self.settings_toggle.setChecked(True)
            if require_program:raise ValueError("请在宿主设置中选择有效的 "+", ".join(missing)+" 可执行程序")
        return graph,plan,missing

    def preview(self):
        try:
            if live_ui.enabled(self.live_toggle):
                plan=live_ui.compile_live(self.document(),self.host_filter);self.log.setPlainText(live_ui.plan_text(plan));self.log_toggle.setChecked(True)
                self.status.setText("当前场景预检：输出冲突" if plan.conflicts else "当前场景预检通过");return plan
            _,plan,missing=self._plan(require_program=False)
            self.log.setPlainText("\n".join(str(x.path) for x in plan.outputs));self.log_toggle.setChecked(True)
            if plan.conflicts:self.status.setText("存在输出冲突，不能运行")
            elif missing:self.status.setText("流程预检通过 · 运行前请配置宿主 "+", ".join(missing))
            else:self.status.setText("预检通过 · %d 个待生成文件"%len(plan.outputs))
            return plan
        except (ValueError,OSError,RuntimeError) as exc:self.error("预检未通过："+str(exc));return None

    def run(self):
        try:
            from .batch.qt_window import busy
            if busy(self.config,self.host_filter):raise RuntimeError("批量队列正在执行；请先暂停")
            active=getattr(self.window(),"_active_run",None)
            if callable(active) and active() not in (None,self):raise RuntimeError("已有工作流正在执行")
            if live_ui.enabled(self.live_toggle):
                graph=self.document();plan=live_ui.compile_live(graph,self.host_filter)
                if plan.conflicts:raise FileExistsError("输出已存在，请更换基名")
                if not live_ui.confirm_plan(self,plan):return
                self.set_busy(True);self.cancel_button.setEnabled(False)
                try:
                    outputs=live_ui.execute(self,graph,plan);self.log.setPlainText("\n".join(str(p) for p in outputs));self.log_toggle.setChecked(True);self.status.setText("当前场景执行完成 · %d 个文件"%len(outputs))
                finally:self.set_busy(False)
                return
            graph,plan,_=self._plan()
            if plan.conflicts:raise FileExistsError("输出已存在，请更换输出目录或基名")
            self.log.clear();self.process.start(graph,{k:f.text() for k,f in self.executables.items()})
        except (ValueError,OSError,RuntimeError) as exc:self.error("无法运行："+str(exc))
    def cancel(self):self.process.cancel()
    def open_batch(self):
        try:self.document();from .batch.qt_window import open_queue;return open_queue(self)
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def edit(self):
        try:
            graph=self.document();saved=bool(self.selected_id and graph.document()==self.items[self.selected_id].graph.document())
            if self.editor.open_runtime_snapshot(graph,saved=saved):self.open_editor()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
