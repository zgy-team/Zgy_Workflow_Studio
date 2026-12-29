"""Explicit window recovery and an oversize-only height guard."""
import json
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w


class WindowGeometryGuard(c.QObject):
    """Normal moves do not resize. Only an actual oversized normal resize/show
    is clamped to the current screen work area after the host layout settles.
    The explicit restore action is available even if the native window is stuck.
    """
    def __init__(self,window):
        super().__init__(window)
        self.window=window
        self.timer=c.QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(120)
        self.timer.timeout.connect(self._clamp_oversize);window.installEventFilter(self)
    def _screen(self):
        win=self.window
        screen=win.windowHandle().screen() if win.windowHandle() is not None else None
        if screen is None and hasattr(g.QGuiApplication,"screenAt"):screen=g.QGuiApplication.screenAt(win.frameGeometry().center())
        return screen or g.QGuiApplication.primaryScreen()
    def _normal(self):
        win=self.window
        return win.isVisible() and not (win.isMaximized() or win.isFullScreen() or win.isMinimized())
    def _frame_delta(self):
        win=self.window
        return (max(0,win.frameGeometry().width()-win.width()),max(0,win.frameGeometry().height()-win.height()))
    def _body_limits(self):
        screen=self._screen()
        if screen is None:return None
        work=screen.availableGeometry();dx,dy=self._frame_delta()
        return work,max(1,work.width()-dx-12),max(1,work.height()-dy-12)
    def eventFilter(self,watched,event):
        if watched is self.window:
            if event.type() in (c.QEvent.Resize,c.QEvent.Show,c.QEvent.WindowStateChange):
                limits=self._body_limits()
                if self._normal() and limits is not None and self.window.height()>limits[2]:self.timer.start()
            elif event.type()==c.QEvent.Hide:self.timer.stop()
        return False
    def _clamp_oversize(self):
        limits=self._body_limits();win=self.window
        if not self._normal() or limits is None:return
        target=max(win.minimumHeight(),limits[2])
        if win.height()>target:
            win.resize(win.width(),target)
    def restore(self):
        # A user-requested restore exits native vertical maximize/snap state.
        self.window.showNormal()
        c.QTimer.singleShot(0,self._restore_now)
    def _restore_now(self):
        win=self.window;limits=self._body_limits()
        if limits is None:return
        work,max_width,max_height=limits
        self.timer.stop()
        win.setMinimumSize(700,440)
        win.resize(max(win.minimumWidth(),min(1180,max_width)),max(win.minimumHeight(),min(760,max_height)))
        frame=win.frameGeometry()
        top_left=c.QPoint(max(work.left(),work.center().x()-frame.width()//2),
                          max(work.top(),work.center().y()-frame.height()//2))
        win.move(top_left)
    def diagnostic(self):
        win=self.window;screen=self._screen();page=win.pages.currentWidget()
        def size(value):return [value.width(),value.height()]
        def rect(value):return [value.x(),value.y(),value.width(),value.height()]
        from .version import __version__
        return {"version":__version__,"window":rect(win.geometry()),"frame":rect(win.frameGeometry()),
                "minimum":size(win.minimumSize()),"minimumHint":size(win.minimumSizeHint()),
                "sizeHint":size(win.sizeHint()),"view":type(page).__name__ if page else None,
                "viewMinimumHint":size(page.minimumSizeHint()) if page else None,
                "screenWorkArea":rect(screen.availableGeometry()) if screen else None,
                "devicePixelRatio":screen.devicePixelRatio() if screen else None,
                "maximized":win.isMaximized(),"fullScreen":win.isFullScreen()}
    def copy_diagnostics(self):
        w.QApplication.clipboard().setText(json.dumps(self.diagnostic(),ensure_ascii=False,indent=2))
