"""Vertical geometry stress: isolated virtual native/offscreen windows."""
import os,sys,tempfile,time,ctypes
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
native="--native" in sys.argv and os.name=="nt"
os.environ.setdefault("QT_QPA_PLATFORM","windows" if native else "offscreen")
from zgy_ui.qt import QtCore as c,QtWidgets as w
from workflow_studio.editor import StudioWindow
app=w.QApplication([])
def spin(ms=50):
    end=time.monotonic()+ms/1000
    while time.monotonic()<end:app.processEvents();time.sleep(.004)
def point_in_window(button,window):
    pos=button.mapTo(window,c.QPoint(0,button.height()))
    return 0<=pos.y()<=window.height()
if native:
    from ctypes import wintypes
    user32=ctypes.windll.user32
    class MINMAXINFO(ctypes.Structure):
        _fields_=[("reserved",wintypes.POINT),("maxsize",wintypes.POINT),("maxposition",wintypes.POINT),("mintrack",wintypes.POINT),("maxtrack",wintypes.POINT)]
    user32.SendMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
    user32.SetWindowPos.argtypes=[wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.UINT]
def move_stable(win):
    size=win.size()
    for screen in app.screens():
        origin=screen.geometry().topLeft()
        for i in range(12):
            pos=origin+c.QPoint(20+i*3,30+i*2)
            if native:
                hwnd=int(win.winId());assert not user32.IsWindowVisible(hwnd)
                dpr=screen.devicePixelRatio()
                assert user32.SetWindowPos(hwnd,None,int(pos.x()*dpr),int(pos.y()*dpr),0,0,0x0001|0x0004|0x0010)
            else:win.move(pos)
            spin(8)
            assert win.size()==size,(size,win.size())
with tempfile.TemporaryDirectory(prefix="zgy_vertical_geometry_") as td:
    parent=w.QMainWindow()
    if native:parent.setAttribute(c.Qt.WA_DontShowOnScreen,True)
    win=StudioWindow(td,parent,host_filter="maya")
    win.setWindowFlag(c.Qt.Window,True)
    if native:win.setAttribute(c.Qt.WA_DontShowOnScreen,True)
    win.open_graph();win.show();spin(200)
    graph=win._graph_window;graph.shelf.set_kind("atomic")
    graph.add_module("builtin.context.output@1.0.0",c.QPointF(50,50))
    graph.add_module("builtin.maya.context.selection@1.0.0",c.QPointF(250,100))
    win.resize(1095,1254);spin(200);move_stable(win)
    win.resize(1095,600);spin(200)
    # Host style can ask for content size; scroll boundary must not obey.
    graph.shelf.scroll.setSizeAdjustPolicy(w.QAbstractScrollArea.AdjustToContents)
    graph.form_scroll.setSizeAdjustPolicy(w.QAbstractScrollArea.AdjustToContents)
    graph.shelf._body.setMinimumHeight(2500);graph.form_body.setMinimumHeight(3000)
    graph.shelf._body.updateGeometry();graph.form_body.updateGeometry();spin(200)
    assert graph.shelf.scroll.sizeHint().height()<=260
    assert graph.form_scroll.sizeHint().height()<=220
    assert win.minimumSizeHint().height()<600,(win.minimumSizeHint(),win.minimumSize())
    move_stable(win)
    for height in (600,500,440):
        win.resize(1095,height);spin(120)
        assert win.height()==height,(height,win.height(),win.minimumSize())
        assert point_in_window(graph.run_button,win) and point_in_window(graph.parameter_status,win)
        for bar in (graph.shelf.scroll.verticalScrollBar(),graph.form_scroll.verticalScrollBar()):
            assert bar.maximum()>0
            # Native scrollbar geometry may settle again as the orthogonal
            # scrollbar appears. Follow the settled range, as a real wheel user can.
            for _ in range(3):
                bar.setValue(bar.maximum());spin(60)
                if bar.value()==bar.maximum():break
            assert bar.value()==bar.maximum(),(height,bar.value(),bar.maximum())
        move_stable(win)
        if native:
            info=MINMAXINFO();user32.SendMessageW(int(win.winId()),0x24,0,ctypes.addressof(info))
            assert info.mintrack.y<600*max(s.devicePixelRatio() for s in app.screens())+60,info.mintrack.y
    if not native:
        win.resize(1095,2200);spin(250)
        limits=win.geometry_guard._body_limits()
        assert limits is not None and win.height()<=max(win.minimumHeight(),limits[2]),(win.height(),limits)
        win.geometry_guard.restore();spin(200)
        assert win.height()<=760 and point_in_window(graph.run_button,win)
        assert win.geometry_guard.diagnostic()["minimum"][1]<=440
    win.close()
print("Vertical geometry / scroll reachability stable",w.__name__,"native hidden" if native else "offscreen",
      "scale",[s.devicePixelRatio() for s in app.screens()],flush=True)
