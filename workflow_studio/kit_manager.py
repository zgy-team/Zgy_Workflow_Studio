"""Studio's explicit generic UI Kit update dialog; independent of module library."""
from zgy_ui.qt import QtCore as c, QtWidgets as w
from zgy_ui.theme import apply_theme
from workflow_studio.presentation import inherited_theme
from zgy_ui import __version__ as current_version
from .kit_bootstrap import cache_directory,trusted_updater,BUNDLED
from .module_center import CatalogWorker

class KitManager(w.QDialog):
    def __init__(self,config=None,parent=None,updater=None):
        super().__init__(parent);self.updater=updater or trusted_updater()
        self.cache=cache_directory(config)
        self.qt=self.updater.detect_qt();self.store=self.updater.Store(self.cache,self.qt,current_version=current_version)
        self.candidate=None;self.staged=None;self.worker=None;self._callback=None
        self.setWindowTitle("UI Kit 更新管理");self.resize(520,300)
        layout=w.QVBoxLayout(self)
        layout.addWidget(w.QLabel("运行版本："+current_version))
        self.pointer=w.QLabel();self.pointer.setWordWrap(True);layout.addWidget(self.pointer)
        self.info=w.QLabel("手动检查官方稳定版。离线不会影响已安装组件。");self.info.setWordWrap(True);layout.addWidget(self.info,1)
        row=w.QHBoxLayout();layout.addLayout(row)
        self.check=w.QPushButton("检查更新");self.download=w.QPushButton("下载验证");self.activate=w.QPushButton("下次启动启用")
        for b in (self.check,self.download,self.activate):row.addWidget(b)
        row2=w.QHBoxLayout();layout.addLayout(row2)
        self.previous=w.QPushButton("回滚上一版");self.builtin=w.QPushButton("恢复内置");self.close_button=w.QPushButton("关闭")
        for b in (self.previous,self.builtin,self.close_button):row2.addWidget(b)
        self.check.clicked.connect(self.check_release);self.download.clicked.connect(self.stage_release);self.activate.clicked.connect(self.activate_release)
        self.previous.clicked.connect(lambda:self.rollback(False));self.builtin.clicked.connect(lambda:self.rollback(True));self.close_button.clicked.connect(self.accept)
        apply_theme(self, inherited_theme(self.parentWidget()));self.refresh_pointer();self.buttons()
    def refresh_pointer(self):
        try:
            state=self.store.pointer();active=state["active"]
            self.pointer.setText("下次启动："+(active["version"] if active else "内置版本"))
        except (OSError,ValueError,RuntimeError) as exc:self.pointer.setText("选择记录异常；可恢复内置。"+str(exc))
    def buttons(self):
        busy=self.worker is not None
        for b in (self.check,self.previous,self.builtin,self.close_button):b.setEnabled(not busy)
        self.download.setEnabled(not busy and self.candidate is not None)
        self.activate.setEnabled(not busy and self.staged is not None)
    def _start(self,fn,done):
        if self.worker is not None:return
        self._callback=done;self.worker=CatalogWorker(fn,self)
        self.worker.result.connect(self._result,c.Qt.QueuedConnection);self.worker.finished.connect(self._finished)
        self.info.setText("正在验证官方资源…");self.buttons();self.worker.start()
    @c.Slot(object,str)
    def _result(self,value,error):
        if error:self.info.setText(error)
        else:
            try:self._callback(value)
            except (OSError,ValueError,RuntimeError) as exc:self.info.setText(str(exc))
    @c.Slot()
    def _finished(self):
        worker=self.worker;self.worker=None;worker.deleteLater();self.buttons()
    def check_release(self):
        self.candidate=None;self.staged=None
        self._start(lambda:self.updater.check_release(self.qt),self._checked)
    def _checked(self,candidate):
        self.candidate=candidate;version=candidate["manifest"]["version"]
        self.info.setText("官方稳定版："+version+"。下载校验后可显式启用。")
    def stage_release(self):
        if self.candidate:self._start(lambda:self.store.stage(self.candidate),self._staged)
    def _staged(self,identity):
        self.staged=identity;self.info.setText("下载并验证完成："+identity["version"]+"。未影响运行中的界面。")
    def activate_release(self):
        if self.staged is None:return
        try:self.store.activate(self.staged);self.refresh_pointer();self.info.setText("已选择。重启 Studio 或 Maya 后生效。")
        except (ValueError,OSError,RuntimeError) as exc:self.info.setText(str(exc))
    def rollback(self,builtin):
        try:self.store.rollback(builtin=builtin);self.refresh_pointer();self.info.setText("回滚已安排，下次启动生效。")
        except (ValueError,OSError,RuntimeError) as exc:self.info.setText(str(exc))
    def reject(self):
        if self.worker is None:super().reject()
    def closeEvent(self,event):
        if self.worker is not None:event.ignore();return
        super().closeEvent(event)
