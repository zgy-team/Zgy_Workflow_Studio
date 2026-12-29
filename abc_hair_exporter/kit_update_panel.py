# -*- coding: utf-8 -*-
"""Qt update management. Workers never touch Maya, widgets or activation."""
import queue
import threading
from . import kit_update as update
from . import ui_kit_boundary as boundary
from ._zgy_ui.qt import QtCore as c, QtWidgets as w
from ._zgy_ui.widgets import role, label, button


class KitUpdatePanel(w.QWidget):
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
        self.store=update.Store(boundary.PROJECT,boundary.binding())
        self.result=queue.Queue()
        self.busy=False
        self.candidate=None
        self.staged=None
        outer=w.QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(6)
        self.current=label("","preview");outer.addWidget(self.current)
        self.status=label("仅手动检查；启动时不会访问网络。","muted");outer.addWidget(self.status)
        self.info=label("未检查发布。","muted");outer.addWidget(self.info)
        self.log=w.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMinimumHeight(100)
        self.log.setPlaceholderText("发布说明（纯文本）");outer.addWidget(self.log)
        self.check_button=button("检查更新",self.check,"primary");outer.addWidget(self.check_button)
        self.download_button=button("下载并验证",self.download);outer.addWidget(self.download_button)
        self.activate_button=button("重启后启用",self.activate);outer.addWidget(self.activate_button)
        self.previous_button=button("回退上一版本",lambda:self.rollback(False));outer.addWidget(self.previous_button)
        self.builtin_button=button("恢复内置 " + update.BUILTIN,lambda:self.rollback(True));outer.addWidget(self.builtin_button)
        outer.addWidget(label("切换只修改独立 UI Kit 激活记录。请退出并重启 Maya；仅关闭插件窗口不会切换。不会更改导出配置或任务。","muted"))
        self.timer=c.QTimer(self);self.timer.setInterval(250);self.timer.timeout.connect(self.poll)
        self.refresh()

    def task_busy(self):
        from . import core
        return bool(core._EXPORT_RUNNING or core._PIPELINE_RUNNING or core._BACKGROUND_JOB is not None
                    or getattr(self.owner,"running",False)
                    or getattr(getattr(self.owner,"batch",None),"running",False))

    def refresh(self):
        try:
            state=self.store.pointer()
            active=state["active"]
            desired=active["version"] if active else update.BUILTIN
            pending=(active!=boundary._PINS.get(boundary._PIN_KEY,{}).get("identity"))
            self.current.setText("运行中："+boundary.kit.__version__+" · 下次启动："+desired+("（需重启 Maya）" if pending else ""))
            previous=state["previous"] is not None or state["active"] is not None
        except Exception as exc:
            self.current.setText("运行中："+boundary.kit.__version__+" · 激活记录不可读")
            self.status.setText(str(exc));previous=False;active=None
        if boundary.LOAD_WARNING:self.current.setText(self.current.text()+"\n"+boundary.LOAD_WARNING)
        try:task_busy=self.task_busy()
        except Exception:task_busy=False
        self.check_button.setEnabled(not self.busy)
        self.download_button.setEnabled(not self.busy and self.candidate is not None and self.staged is None)
        self.activate_button.setEnabled(not self.busy and self.staged is not None and not task_busy)
        self.previous_button.setEnabled(not self.busy and previous and not task_busy)
        self.builtin_button.setEnabled(not self.busy and not task_busy)

    def work(self,kind,call):
        if self.busy:return
        self.busy=True
        self.status.setText("正在检查…" if kind=="check" else "正在下载、SHA256 校验与静态接口检查…")
        self.refresh()
        out=self.result
        def worker():
            try:out.put((kind,True,call()))
            except Exception as exc:out.put((kind,False,str(exc)))
        threading.Thread(target=worker,name="ABC-UIKit-"+kind,daemon=True).start()
        self.timer.start()

    def check(self):
        self.candidate=None;self.staged=None;self.log.clear();self.info.setText("正在检查发布…")
        qt=self.store.qt
        self.work("check",lambda:update.check_release(qt))

    def download(self):
        if self.candidate is None:return
        candidate=self.candidate;store=self.store
        self.work("download",lambda:store.stage(candidate))

    def poll(self):
        try:kind,ok,value=self.result.get_nowait()
        except queue.Empty:return
        self.timer.stop();self.busy=False
        if not ok:
            self.status.setText("未完成："+value)
            if kind=="check":self.info.setText("本次检查未获得可用发布清单。")
            self.refresh();return
        if kind=="check":
            m=value["manifest"]
            self.info.setText("候选 "+m["version"]+" · "+str(m["size"])+" 字节\nPython ≥ "+m["python_min"]+" · "+"/".join(m["qt"])+" · API "+str(m["api"])+"\nSHA256:\n"+"\n".join(m["sha256"][i:i+24] for i in range(0,64,24))+"\nCommit:\n"+"\n".join(m["commit"][i:i+20] for i in range(0,40,20)))
            fallback=value.get("source")=="manifest"
            if fallback:
                self.info.setText(self.info.text()+"\n检查来源：公开发布清单（备用）\nREST 资产摘要/说明暂不可用")
            else:
                self.info.setText(self.info.text()+"\n检查来源：GitHub Release API")
            self.log.setPlainText((value.get("primary_error","")+"\n\n" if fallback else "")+value["notes"])
            try:active=self.store.pointer()["active"]
            except Exception:active=None
            current=active["version"] if active else boundary.kit.__version__
            if update.ver(m["version"])>update.ver(current):
                self.candidate=value
                self.status.setText(("备用检查成功。发现兼容更新；" if fallback else "发现兼容更新。")+"请选择下载并验证。")
            else:self.status.setText(("备用检查成功；" if fallback else "")+"已是当前或更高版本；不会覆盖或自动降级。")
        else:
            self.staged=value
            self.status.setText("下载及 SHA256/静态接口校验完成，尚未激活。")
        self.refresh()

    def activate(self):
        if self.busy or self.staged is None or self.task_busy():
            self.status.setText("导出任务执行中，请等待结束。");return
        try:
            self.store.activate(self.staged)
            self.status.setText("已安排切换。请重启 Maya。")
        except Exception as exc:self.status.setText("未切换："+str(exc))
        self.refresh()

    def rollback(self,builtin):
        if self.busy or self.task_busy():
            self.status.setText("导出任务执行中，请等待结束。");return
        try:
            self.store.rollback(builtin)
            self.status.setText("已安排回退。请重启 Maya。")
        except Exception as exc:self.status.setText("未回退："+str(exc))
        self.refresh()
