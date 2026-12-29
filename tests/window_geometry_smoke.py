"""Isolated geometry regression. --native uses invisible Windows HWNDs only."""
import os,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
native="--native" in sys.argv and os.name=="nt"
os.environ.setdefault("QT_QPA_PLATFORM","windows" if native else "offscreen")
from zgy_ui.qt import QtCore as c,QtWidgets as w
from workflow_studio.editor import StudioWindow
from workflow_studio.batch.qt_window import BatchQueueWindow
app=w.QApplication([])

def spin(ms=50):
    until=time.monotonic()+ms/1000
    while time.monotonic()<until:app.processEvents();time.sleep(.004)

class ResizeWatch(c.QObject):
    def __init__(self):super().__init__();self.events=[]
    def eventFilter(self,watched,event):
        if event.type()==c.QEvent.Resize:self.events.append((event.oldSize(),event.size()))
        return False

def assert_move_stable(win,watch):
    expected=win.size();watch.events.clear()
    for screen in app.screens():
        origin=screen.geometry().topLeft()
        for i in range(12):
            # Both native QWidget overloads must remain callable.
            if i%2:win.move(origin+c.QPoint(20+i*5,30+i*3))
            else:win.move(origin.x()+20+i*5,origin.y()+30+i*3)
            spin(8)
            assert win.size()==expected,(win.size(),expected)
    assert not watch.events,watch.events
    if native:
        import ctypes
        from ctypes import wintypes
        user32=ctypes.windll.user32
        user32.SetWindowPos.argtypes=[wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.UINT]
        hwnd=int(win.winId())
        assert not user32.IsWindowVisible(hwnd),"Unsafe test: native window visible"
        for screen in app.screens():
            origin=screen.geometry().topLeft();scale=screen.devicePixelRatio()
            for i in range(12):
                x=int((origin.x()+30+i*4)*scale);y=int((origin.y()+40+i*3)*scale)
                assert user32.SetWindowPos(hwnd,None,x,y,0,0,0x0001|0x0004|0x0010)
                spin(8);assert win.size()==expected,(win.size(),expected)
        assert not watch.events,watch.events

with tempfile.TemporaryDirectory(prefix="zgy_window_geometry_") as td:
    # Test app-host parenting; no Maya interactive main window or user scene.
    parent=w.QMainWindow()
    if native:parent.setAttribute(c.Qt.WA_DontShowOnScreen,True)
    win=StudioWindow(td,parent,host_filter="maya")
    win.setWindowFlag(c.Qt.Window,True)
    if native:win.setAttribute(c.Qt.WA_DontShowOnScreen,True)
    watcher=ResizeWatch();win.installEventFilter(watcher);win.open_graph();win.show();spin(250)
    graph=win._graph_window;assert graph is not None
    assert_move_stable(win,watcher)
    baseline=win.minimumSizeHint()
    long="ERROR: "+("C:/animation_assets/"+("x"*100)+"/")*8
    for status in (graph.status,win.status):
        status.setText(long);spin(100)
        assert status.text()==long and status.toolTip()==long
        assert win.minimumSizeHint().width()<=baseline.width()+2,(win.minimumSizeHint(),baseline)
        assert_move_stable(win,watcher)
    win.resize(900,620);spin(100);assert_move_stable(win,watcher)
    win.open_sequence();spin(100);assert_move_stable(win,watcher)
    before=win.minimumSizeHint();old=graph.minimumWidth()
    graph.setMinimumWidth(2500);spin(100)
    assert not graph.isVisible()
    assert win.minimumSizeHint().width()==before.width(),(before,win.minimumSizeHint())
    assert_move_stable(win,watcher)
    graph.setMinimumWidth(old);spin(100)
    win.open_graph();spin(100);assert_move_stable(win,watcher)
    win.open_module();spin(120);module=win._module_window
    assert module is not None and module.isVisible();module.status.setText(long);spin(80);assert_move_stable(win,watcher)
    win.open_quick();spin(120);quick=win._quick_window
    assert quick is not None and quick.isVisible();quick.status.setText(long);spin(80);assert_move_stable(win,watcher)
    before=win.minimumSizeHint();old=module.minimumWidth()
    module.setMinimumWidth(2500);spin(80)
    assert win.minimumSizeHint().width()==before.width()
    assert_move_stable(win,watcher)
    module.setMinimumWidth(old);spin(80)
    win.open_graph();spin(80);assert_move_stable(win,watcher)
    queue=BatchQueueWindow(win)
    if native:queue.setAttribute(c.Qt.WA_DontShowOnScreen,True)
    qw=ResizeWatch();queue.installEventFilter(qw);queue.show();spin(100)
    assert_move_stable(queue,qw);queue.close();win.close()
print("Geometry stable",w.__name__,"mode",("native hidden" if native else "offscreen"),
      "scales",[(s.devicePixelRatio(),s.logicalDotsPerInch()) for s in app.screens()],flush=True)
