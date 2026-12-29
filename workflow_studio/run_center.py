"""Saved-workflow launcher; delegates all execution to the existing engine."""
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from .compact_status import CompactStatusLabel
from zgy_ui.widgets import GlassCard,label,button
from .workflow_library import WorkflowLibrary
from .workflow_shelf import WorkflowShelf
from .process import WorkflowProcess
from .compiler import compile_workflow
from .runtime.task_profile import host_specs

class RunCenter(w.QWidget):
    def __init__(self,editor,open_editor,parent=None):
        super().__init__(parent)
        self.editor=editor;self.open_editor=open_editor;self.config=editor.config;self.host_filter=editor.host_filter
        self.library=WorkflowLibrary(self.config,self.host_filter)
        self.selected_id=None;self.builtin_id=None;self.items={}
        outer=w.QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(6)
        split=w.QSplitter();split.setChildrenCollapsible(False);outer.addWidget(split,1)
        left=GlassCard("工作流库");split.addWidget(left)
        left.content.addWidget(label("内置工作流先配置再保存，已保存快照可直接运行。","muted"))
        self.shelf=WorkflowShelf(self.config,self.host_filter);left.content.addWidget(self.shelf,1)
        self.list=self.shelf.saved_list
        self.shelf.changed.connect(self.selection_entry)
        self.shelf.activated.connect(lambda *_:self.edit())
        right=GlassCard("运行工作流");split.addWidget(right)
        self.title=label("选择一份工作流","heading");self.title.setSizePolicy(w.QSizePolicy.Ignored,w.QSizePolicy.Preferred);right.content.addWidget(self.title)
        self.description=label("运行的是最后一次明确保存的快照，而不是未保存的编辑内容。","muted");right.content.addWidget(self.description)
        self.executables={}
        row=w.QFormLayout();right.content.addLayout(row)
        for host in host_specs():
            if host not in editor.executables:continue
            src=editor.executables[host];field=w.QLineEdit(src.text())
            field.setPlaceholderText(host+" executable")
            field.textChanged.connect(src.setText);src.textChanged.connect(field.setText)
            self.executables[host]=field
            wrapper=w.QWidget();layout=w.QHBoxLayout(wrapper);layout.setContentsMargins(0,0,0,0);layout.addWidget(field,1)
            layout.addWidget(button("…",lambda _=False,h=host:self.pick_executable(h)))
            row.addRow(host.capitalize(),wrapper)
        actions=w.QHBoxLayout();right.content.addLayout(actions)
        self.edit_button=button("在画布打开",self.edit);self.preview_button=button("预检",self.preview)
        self.run_button=button("立即运行",self.run,"primary");self.cancel_button=button("停止",self.cancel)
        self.batch_button=button("批量队列",self.open_batch)
        for b in (self.edit_button,self.preview_button,self.run_button,self.cancel_button):actions.addWidget(b)
        self.status=CompactStatusLabel("请选择工作流");right.content.addWidget(self.status)
        self.progress=w.QProgressBar();self.progress.setRange(0,1);self.progress.setValue(0);self.progress.setFormat("节点 %v / %m");self.progress.hide();right.content.addWidget(self.progress)
        self.log=w.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumBlockCount(800);right.content.addWidget(self.log,1)
        for card in (left,right):card.radius=10;card.content.setContentsMargins(10,8,10,8);card.content.setSpacing(6)
        split.setSizes([260,620])
        self.process=WorkflowProcess(self,self.config/"quick_runs")
        self.process.statusChanged.connect(lambda state,message:self.status.setText(state+" · "+message))
        self.process.logReceived.connect(self._log);self.process.nodeChanged.connect(self._node_progress)
        self.process.busyChanged.connect(self.set_busy)
        self.refresh_theme();self.refresh()
    def refresh_theme(self):
        self.shelf.refresh_theme()
    def _node_progress(self,a,b,d):
        self._log(a+" · "+b+" · "+d+"\n")
        ledger=self.process.ledger
        if ledger and ledger.get("nodes"):
            nodes=ledger["nodes"];done=sum(x["state"] in {"validated","succeeded","failed","cancelled","unknown","skipped"} for x in nodes)
            self.progress.setRange(0,len(nodes));self.progress.setValue(done)
    def pick_executable(self,host):
        field=self.executables[host];path,_=w.QFileDialog.getOpenFileName(self,"选择宿主程序",field.text())
        if path:field.setText(path)
    def _log(self,message):
        self.log.moveCursor(g.QTextCursor.End);self.log.insertPlainText(message)
    def error(self,exc):self.status.setText(str(exc))
    def refresh(self,select=None):
        if self.process.busy:return
        self.shelf.refresh(select)
        self.items=self.shelf.saved
        if not getattr(self,"_initialized_shelf",False):
            self._initialized_shelf=True
            if self.items:self.shelf.switch("saved")
        self.selection_entry(*self.shelf.current())

    def selection_entry(self,kind,ident):
        if not hasattr(self,"process"):return
        self.items=self.shelf.saved
        self.selected_id=ident if kind=="saved" and ident else None
        self.builtin_id=ident if kind=="builtin" and ident else None
        entry=self.items.get(self.selected_id)
        builtin=self.shelf.builtins.get(self.builtin_id)
        self.title.setText(entry.name if entry else builtin.name if builtin else "选择一份工作流")
        self.description.setText(("%d 个节点 · %d 条连线 · 保存快照"%(len(entry.graph.nodes),len(entry.graph.edges))) if entry else builtin.description+"\n内置工作流只读，请打开到画布配置后保存。" if builtin else "在画布保存工作流后会自动显示。")
        self.log.clear();self.progress.hide();self.status.setText("就绪" if entry else "请先在画布配置" if builtin else "暂无已保存工作流");self.set_busy(False)

    def set_busy(self,busy):
        self.shelf.setEnabled(not busy)
        selected=bool(self.selected_id)
        self.edit_button.setEnabled(bool(self.selected_id or self.builtin_id) and not busy)
        self.edit_button.setText("配置内置工作流" if self.builtin_id else "在画布打开")
        for widget in (self.preview_button,self.run_button,self.batch_button):widget.setEnabled(selected and not busy)
        for field in self.executables.values():field.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)
        if busy:
            self.progress.setRange(0,max(1,len(self.process.ledger["nodes"])));self.progress.setValue(0);self.progress.show()
    def document(self):
        if not self.selected_id:raise ValueError("请选择已保存工作流")
        entry=self.library.load(self.selected_id)
        saved=self.items.get(self.selected_id)
        if saved is None or saved.digest!=entry.digest:raise RuntimeError("工作流已在另一窗口更新；请刷新并核对")
        return entry.graph
    def preview(self):
        try:
            plan=compile_workflow(self.document())
            self.log.setPlainText("\n".join(str(x.path) for x in plan.outputs))
            self.status.setText("存在输出冲突，不能运行" if plan.conflicts else "预检通过")
            return plan
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def run(self):
        try:
            from .batch.qt_window import busy
            if busy(self.config,self.host_filter):raise RuntimeError("批量队列正在执行；请先暂停")
            active=getattr(self.window(),"_active_run",None)
            if callable(active) and active() not in (None,self):raise RuntimeError("已有工作流正在执行")
            self.process.start(self.document(),{k:f.text() for k,f in self.executables.items()})
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def cancel(self):self.process.cancel()
    def open_batch(self):
        try:self.document();from .batch.qt_window import open_queue;return open_queue(self)
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def edit(self):
        try:
            if self.builtin_id:
                if self.editor.load_template(self.builtin_id):self.open_editor()
                return
            graph=self.document()
            if self.editor.open_saved_snapshot(graph):self.open_editor()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
