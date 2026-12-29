"""Qt5/6 wire preview lifecycle: actual events, late releases, rebuilds."""
import os,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c
from workflow_studio.graph_editor import GraphWindow
if w.__name__.startswith("PySide6"):
    from PySide6 import QtTest
    from shiboken6 import isValid
else:
    from PySide2 import QtTest
    from shiboken2 import isValid
app=w.QApplication.instance() or w.QApplication([])
errors=[];old_hook=sys.excepthook
sys.excepthook=lambda typ,value,tb:errors.append(str(value))
def events():app.processEvents()
try:
    with tempfile.TemporaryDirectory(prefix="zgy_wires_") as d:
        win=GraphWindow(d,host_filter="maya");win.resize(1000,680);win.show();events()
        for ref,pos in (("builtin.maya.scene.source@1.0.0",(0,0)),
                        ("builtin.context.output@1.0.0",(290,0)),
                        ("builtin.maya.context.selection@1.0.0",(290,180))):
            win.add_module(ref,c.QPointF(*pos))
        win.scene.clearSelection();win.fit();events()
        ids={row["ref"]:ident for ident,row in win.nodes.items()}
        scene=win.scene
        def source():return next(iter(scene.items_by_id[ids["builtin.maya.scene.source@1.0.0"]].outs.values()))
        def target(ref):return next(iter(scene.items_by_id[ids[ref]].ins.values()))
        viewport=win.view.viewport()
        def point(port):return win.view.mapFromScene(port.scenePos())
        # Preview is value data, not a scene-owned QGraphicsPathItem. Hundreds of
        # moves and native hit tests must not grow the scene or invalidate it.
        start=source();count=len(scene.items())
        scene.begin_wire(start,start.scenePos())
        for i in range(120):
            pos=c.QPointF(80+i,50+i%17)
            scene.move_wire(pos);scene.items(pos);events()
        assert len(scene.items())==count and scene._preview_path is not None
        scene.cancel_wire();scene.cancel_wire();assert scene.pending is None and scene._preview_path is None
        # A click, an empty release and a wrong type do not leave a dangling wire.
        QtTest.QTest.mouseClick(viewport,c.Qt.LeftButton,c.Qt.NoModifier,point(source()));events()
        assert scene.pending is None and not win.edges
        QtTest.QTest.mousePress(viewport,c.Qt.LeftButton,c.Qt.NoModifier,point(source()))
        QtTest.QTest.mouseMove(viewport,c.QPoint(3,3));QtTest.QTest.mouseRelease(viewport,c.Qt.LeftButton,c.Qt.NoModifier,c.QPoint(3,3));events();win.cancel_connection_picker();events()
        assert scene.pending is None and not win.edges
        for ref in ("builtin.context.output@1.0.0","builtin.maya.context.selection@1.0.0"):
            QtTest.QTest.mousePress(viewport,c.Qt.LeftButton,c.Qt.NoModifier,point(source()));events()
            end=point(target(ref))
            QtTest.QTest.mouseMove(viewport,end);QtTest.QTest.mouseRelease(viewport,c.Qt.LeftButton,c.Qt.NoModifier,end);events()
        assert len(win.edges)==2 and scene.pending is None
        # A stale item wrapper from the original gesture can survive as Python
        # data but the late release must never touch deleted C++ graphics.
        for i in range(30):
            stale=source() if i%2==0 else target("builtin.context.output@1.0.0");scene.begin_wire(stale,stale.scenePos());scene.move_wire(c.QPointF(40,80))
            scene.rebuild();events()
            assert not isValid(stale)
            scene.release_wire(stale,c.QPointF(400,100))
            scene.move_wire(c.QPointF(400,100));scene.cancel_wire()
            assert scene.pending is None and scene._preview_path is None
            assert len(win.edges)==2 and len(scene.wires)==2
        # Escape, blank click and mode hiding all cancel the temporary gesture.
        scene.begin_wire(source(),source().scenePos())
        QtTest.QTest.keyClick(win.view,c.Qt.Key_Escape);events();assert scene.pending is None
        scene.begin_wire(source(),source().scenePos());win.view.hide();events()
        assert scene.pending is None;win.view.show();events()
        scene.begin_wire(source(),source().scenePos());scene.clear();events()
        scene.move_wire(c.QPointF(20,20));scene.cancel_wire()
        assert scene.pending is None and not scene.items_by_id and not scene.wires
        scene.rebuild();events();assert len(scene.wires)==2
        assert not errors,errors
        assert win.close();events()
finally:sys.excepthook=old_hook
print("WIRE LIFE: 120 moves / native drag / blank cancellation / 30 stale releases (both port directions) / cancel and clear; no Qt exceptions",w.__name__)
