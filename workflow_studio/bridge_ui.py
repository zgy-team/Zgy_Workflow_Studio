"""Temporary Qt client for the pure local bridge; no direct DCC API calls."""
from zgy_ui.qt import QtCore as c,QtWidgets as w
from zgy_ui.widgets import label,button
from zgy_ui.theme import apply_theme
from .runtime.bridge.protocol import BridgeError
from .compact_status import CompactStatusLabel

def _error_text(exc):
    if isinstance(exc,BridgeError):
        return {"disconnected":"宿主连接已断开或不可用，请重新配对。",
                "busy":"宿主暂未响应，请在空闲时重试。",
                "session":"配对会话已失效，请重新配对。",
                "protocol":"宿主类型或连接协议不兼容。",
                "bad_request":"配对码或请求格式无效。",
                "host_read":"当前场景暂不可读取，请检查宿主状态。",
                "auth":"本机配对验证失败。","closed":"宿主连接已停止。"}.get(exc.code,str(exc))
    return str(exc)


class _BridgeWorker(c.QThread):
    result=c.Signal(object,object)
    def __init__(self,action,parent=None):super().__init__(parent);self.action=action
    def run(self):
        try:self.result.emit(self.action(),None)
        except (BridgeError,OSError,ValueError,RuntimeError) as exc:self.result.emit(None,_error_text(exc))

class BridgeMonitor(w.QDialog):
    def __init__(self,hub,parent=None):
        super().__init__(parent);self.hub=hub;self.worker=None;self._callback=None
        self.setWindowTitle("本机宿主连接 · 只读");self.resize(670,510)
        layout=w.QVBoxLayout(self);layout.setContentsMargins(14,14,14,14);layout.setSpacing(7)
        layout.addWidget(label("Maya / Blender 本机连接","heading"))
        layout.addWidget(label("在目标宿主启用只读连接并复制配对码。连接只读取场景状态，不修改或保存场景。","muted"))
        row=w.QHBoxLayout();layout.addLayout(row)
        self.code=w.QLineEdit();self.code.setPlaceholderText("粘贴宿主配对码");self.code.setEchoMode(w.QLineEdit.Password);row.addWidget(self.code,1)
        self.attach_button=button("连接宿主",self.attach,"primary");row.addWidget(self.attach_button)
        self.code.returnPressed.connect(self.attach)
        split=w.QSplitter();layout.addWidget(split,1)
        left=w.QWidget();v=w.QVBoxLayout(left);v.setContentsMargins(0,0,0,0);v.addWidget(label("已连接宿主","heading"))
        self.hosts=w.QListWidget();v.addWidget(self.hosts,1)
        self.refresh_button=button("读取当前场景",self.refresh);v.addWidget(self.refresh_button)
        self.disconnect_button=button("断开所选连接",self.disconnect);v.addWidget(self.disconnect_button)
        split.addWidget(left)
        right=w.QWidget();v=w.QVBoxLayout(right);v.setContentsMargins(0,0,0,0);v.addWidget(label("场景状态","heading"))
        self.snapshot=w.QPlainTextEdit();self.snapshot.setReadOnly(True);self.snapshot.setPlaceholderText("连接宿主后读取场景")
        v.addWidget(self.snapshot,1);split.addWidget(right);split.setSizes([235,420])
        row=w.QHBoxLayout();layout.addLayout(row)
        self.status=CompactStatusLabel("就绪");row.addWidget(self.status,1)
        self.close_button=button("关闭",self.close);row.addWidget(self.close_button)
        self.hosts.currentItemChanged.connect(self._selection_changed)
        apply_theme(self,parent.window().property("dqTheme") or "liquid-dark" if parent else "liquid-dark")
        self._list()
    def _current(self):
        item=self.hosts.currentItem();return item.data(c.Qt.UserRole) if item else None
    def _list(self,selected=None):
        selected=selected or self._current();self.hosts.blockSignals(True);self.hosts.clear()
        for record in self.hub.list_connections():
            state={"paired":"已配对","busy":"宿主忙","disconnected":"已断开"}.get(record["state"],"未知")
            item=w.QListWidgetItem(record["host"].capitalize()+" "+record["dcc_version"]+" · "+state)
            item.setData(c.Qt.UserRole,record["id"]);self.hosts.addItem(item)
            if record["id"]==selected:self.hosts.setCurrentItem(item)
        if self.hosts.count() and self.hosts.currentRow()<0:self.hosts.setCurrentRow(0)
        self.hosts.blockSignals(False);self._enabled()
    def _selection_changed(self,*_):
        self.snapshot.clear();self.snapshot.setPlaceholderText("点击「读取当前场景」获取选中宿主的实时状态");self._enabled()
    def _enabled(self):
        busy=self.worker is not None;selected=self._current() is not None
        self.attach_button.setEnabled(not busy);self.code.setEnabled(not busy);self.hosts.setEnabled(not busy)
        self.refresh_button.setEnabled(not busy and selected);self.disconnect_button.setEnabled(not busy and selected);self.close_button.setEnabled(not busy)
    def _start(self,action,callback):
        if self.worker is not None:return
        self._callback=callback;self.worker=_BridgeWorker(action,self)
        self.worker.result.connect(self._result);self.worker.finished.connect(self._finished)
        self.status.setText("正在连接或读取宿主…");self._enabled();self.worker.start()
    def _result(self,value,error):
        if error:self.snapshot.clear();self.status.setText(error);self._list()
        elif self._callback:self._callback(value)
    def _finished(self):
        worker=self.worker;self.worker=None;self._callback=None
        if worker:worker.deleteLater()
        self._enabled()
    def attach(self):
        code=self.code.text().strip()
        if not code:self.status.setText("请粘贴宿主配对码");return
        self.code.clear()
        def action():
            ident=self.hub.attach(code)
            try:return ident,self.hub.snapshot(ident),None
            except BridgeError as exc:return ident,None,_error_text(exc)
        def done(value):
            ident,snapshot,error=value;self._list(ident)
            if error:self.snapshot.clear();self.status.setText("已配对；"+error)
            else:self._show_snapshot(snapshot)
        self._start(action,done)
    def refresh(self):
        ident=self._current()
        if not ident:return
        self._start(lambda:self.hub.snapshot(ident),lambda value:(self._list(ident),self._show_snapshot(value)))
    def disconnect(self):
        ident=self._current()
        if ident:self.hub.disconnect(ident);self.snapshot.clear();self._list();self.status.setText("已断开此客户端连接")
    def _show_snapshot(self,snapshot):
        dirty="未保存修改" if snapshot.dirty is True else "无修改" if snapshot.dirty is False else "未知"
        lines=["场景："+snapshot.name,"文件："+(snapshot.path or "未保存场景"),"状态："+dirty,"模式："+snapshot.mode,
               "当前帧：%g"%snapshot.frame,"播放范围：%g – %g"%snapshot.playback,"帧率：%g FPS"%snapshot.fps,
               "", "选中对象：%d"%snapshot.selection_count]
        lines.extend(snapshot.selection)
        if snapshot.selection_truncated:lines.append("（仅显示部分精确名称）")
        self.snapshot.setPlainText("\n".join(lines));self.status.setText("已读取当前场景 · 只读")
    def reject(self):
        if self.worker is None:super().reject()
    def closeEvent(self,event):
        if self.worker is not None:self.status.setText("请等待本次读取结束");event.ignore();return
        super().closeEvent(event)
