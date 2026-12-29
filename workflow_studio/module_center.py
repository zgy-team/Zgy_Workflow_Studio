"""Explicit version browsing/install; network never runs on startup or GUI thread."""
from zgy_ui.qt import QtCore as c, QtWidgets as w
from .registry import CatalogClient, upgrade_instance

class CatalogWorker(c.QThread):
    result=c.Signal(object,str)
    def __init__(self, action, parent):
        super().__init__(parent);self.action=action
    def run(self):
        try:self.result.emit(self.action(),"")
        except Exception as exc:self.result.emit(None,str(exc))

class ModuleCenter(w.QDialog):
    def __init__(self,studio,client=None):
        super().__init__(studio)
        self.studio=studio;self.client=client or CatalogClient()
        self.worker=None;self.entries=[];self.upgraded=None;self._completion_callback=None
        self.setWindowTitle("Module Center / 模块中心");self.resize(680,420)
        layout=w.QVBoxLayout(self)
        layout.addWidget(w.QLabel("官方模块 · 按 DCC 分类 · 安装固定版本，不自动改变已有流程"))
        self.list=w.QListWidget();layout.addWidget(self.list,1)
        self.info=w.QLabel("点击检查目录。离线时已安装模块仍可使用。");self.info.setWordWrap(True);layout.addWidget(self.info)
        row=w.QHBoxLayout();layout.addLayout(row)
        self.check=w.QPushButton("检查目录");self.install=w.QPushButton("安装选定版本")
        self.upgrade=w.QPushButton("升级选中流程步骤");self.close_btn=w.QPushButton("关闭")
        for b in (self.check,self.install,self.upgrade,self.close_btn):row.addWidget(b)
        self.check.clicked.connect(self.refresh);self.install.clicked.connect(self.install_selected)
        self.upgrade.clicked.connect(self.upgrade_selected);self.close_btn.clicked.connect(self.accept)
        self.list.currentItemChanged.connect(lambda *_:self.buttons())
        self.buttons()
    def selected(self):
        item=self.list.currentItem()
        return item.data(c.Qt.UserRole) if item else None
    def buttons(self):
        busy=self.worker is not None
        self.check.setEnabled(not busy);self.close_btn.setEnabled(not busy)
        self.install.setEnabled(not busy and bool(self.selected()))
        self.upgrade.setEnabled(not busy and bool(self.selected()) and self.studio.flow.currentItem() is not None)
    def _start(self,action,done):
        if self.worker is not None:return
        self.info.setText("正在处理…")
        self.worker=CatalogWorker(action,self)
        # QDialog.done(int) is a native close hook; never shadow it with a worker callback.
        self._completion_callback=done
        self.worker.result.connect(self._result,c.Qt.QueuedConnection)
        self.worker.finished.connect(self._finished)
        self.buttons();self.worker.start()
    @c.Slot(object,str)
    def _result(self,value,error):
        if error:self.info.setText(error)
        else:
            try:self._completion_callback(value)
            except Exception as exc:self.info.setText(str(exc))
    @c.Slot()
    def _finished(self):
        worker=self.worker;self.worker=None;self._completion_callback=None;worker.deleteLater();self.buttons()
    def refresh(self):
        self._start(self.client.refresh,self._display)
    def _display(self,entries):
        self.entries=entries;self.list.clear()
        installed=self.studio.library.load()
        refs={m["module_id"]+"@"+m["version"] for m in installed}
        updates={v["available"] for v in self.client.updates(installed)}
        labels={"maya":"Maya","blender":"Blender","common":"Common","multi":"Multi-DCC"}
        for entry in entries:
            if self.studio.host_filter and entry.dcc not in (self.studio.host_filter,"common"):continue
            state="已安装" if entry.ref in refs else ("有更新" if entry.ref in updates else "可安装")
            item=w.QListWidgetItem("[%s] %s  %s · %s"%(labels[entry.dcc],entry.name,entry.ref.rsplit("@",1)[1],state))
            item.setData(c.Qt.UserRole,entry.ref);item.setToolTip(entry.description);self.list.addItem(item)
        self.info.setText("目录已检查。请选择固定版本。");self.buttons()
    def install_selected(self):
        ref=self.selected()
        if not ref:return
        from .storage import ModuleLibrary
        directory=self.studio.config
        self._start(lambda:self.client.install(ref,ModuleLibrary(directory)),lambda _:self._display(self.entries))
    def upgrade_selected(self):
        ref=self.selected();item=self.studio.flow.currentItem()
        if not ref or not item:return
        try:
            wf=upgrade_instance(self.studio.document(),item.data(c.Qt.UserRole),ref,self.studio.library.load())
            if w.QMessageBox.question(self,"升级模块","仅升级当前选中的步骤，其他版本保持不变。确认？",w.QMessageBox.Yes|w.QMessageBox.No,w.QMessageBox.No)!=w.QMessageBox.Yes:return
            self.upgraded=wf;self.accept()
        except Exception as exc:self.info.setText(str(exc))
    def reject(self):
        if self.worker is None:super().reject()
    def closeEvent(self,event):
        if self.worker is not None:event.ignore();return
        super().closeEvent(event)
