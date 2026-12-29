"""Qt QProcess controller; one reusable child, explicit RunRequest only."""
import codecs
import os
from zgy_ui.qt import QtCore as c
from .runtime.receipt import verified


class TaskProcess(c.QObject):
    statusChanged = c.Signal(str, str)
    logReceived = c.Signal(str)
    busyChanged = c.Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        # One QProcess per controller. Reuse after NotRunning instead of
        # deleting a sender inside its own slot (unsafe on some Qt5 wrappers).
        self.process = c.QProcess(self)
        self.process.setProcessChannelMode(c.QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read)
        self.process.started.connect(self._started)
        self.process.errorOccurred.connect(self._error_event)
        self.process.finished.connect(self._finished)
        self._cancel_timer=c.QTimer(self)
        self._cancel_timer.setSingleShot(True)
        self._cancel_timer.setInterval(2500)
        self._cancel_timer.timeout.connect(self._kill_if_current)
        self.request = None
        self.cancel_requested = False
        self.state = "idle"
        self._decoder = None
        self._error = ""

    @property
    def busy(self):
        return self.request is not None

    def _status(self, state, message):
        self.state = state
        self.statusChanged.emit(state, message)

    def start(self, request):
        p=self.process
        if self.busy or p.state()!=c.QProcess.NotRunning:
            request.close()
            raise RuntimeError("已有后台任务运行")
        self.request=request
        self.cancel_requested=False
        self._error=""
        self._decoder=codecs.getincrementaldecoder("utf-8")(errors="replace")
        p.setProgram(request.program)
        p.setArguments(request.args)
        p.setWorkingDirectory(str(request.directory))
        env=c.QProcessEnvironment.systemEnvironment()
        for key,value in request.env.items():
            env.insert(key,value)
        p.setProcessEnvironment(env)
        self.busyChanged.emit(True)
        self._status("starting","正在启动隔离后台宿主")
        try:
            p.start()
        except BaseException:
            self._complete("failed","启动失败，未发出有效任务")
            raise

    def _started(self):
        if self.busy:
            self._status("cancelling" if self.cancel_requested else "running",
                         "正在取消" if self.cancel_requested else "后台宿主运行中")

    def _read(self):
        raw=bytes(self.process.readAllStandardOutput())
        if self.busy and raw:
            text=self._decoder.decode(raw)
            if text:self.logReceived.emit(text)

    def _error_event(self,error):
        if not self.busy:return
        self._error=self.process.errorString()
        if error==c.QProcess.FailedToStart:
            self._complete("failed","宿主启动失败: "+self._error)

    def _finished(self,code,status):
        if not self.busy:return
        self._read()
        tail=self._decoder.decode(b"",final=True)
        if tail:self.logReceived.emit(tail)
        req=self.request
        present=[p for p in req.outputs if os.path.lexists(p)]
        proof=verified(req.token,req.receipt,req.outputs)
        if code==0 and status==c.QProcess.NormalExit and proof:
            message="所有计划文件及完成回执均已验证"
            if self.cancel_requested:message+="（取消请求到达前任务已完成）"
            self._complete("succeeded",message)
        elif self.cancel_requested and not present:
            self._complete("cancelled","已取消；未发现计划输出。若宿主被强制终止，输出目录可能留有暂存文件。")
        elif present or (code==0 and status==c.QProcess.NormalExit):
            self._complete("unknown","结果无法确认；发现输出或缺少可信回执，请先检查文件，不要盲目重发。")
        else:
            self._complete("failed","后台退出，未发现已发布输出；请查看日志。退出码: "+str(code))

    def cancel(self):
        if not self.busy or self.cancel_requested:return
        self.cancel_requested=True
        self._status("cancelling","正在请求取消；仅终止当前后台宿主")
        self._cancel_timer.start()
        self.process.terminate()

    def _kill_if_current(self):
        if self.busy and self.cancel_requested and self.process.state()!=c.QProcess.NotRunning:
            self.process.kill()

    def _complete(self,state,message):
        self._cancel_timer.stop()
        req=self.request
        self.request=None
        if req is not None:
            try:req.close()
            except OSError as exc:self.logReceived.emit("\n临时目录清理失败: "+str(exc))
        self._status(state,message)
        self.busyChanged.emit(False)
