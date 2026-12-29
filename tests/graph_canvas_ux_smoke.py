"""Qt5/6 pointer navigation, typed drag feedback, popup crossover and snapshots."""
import os,sys,tempfile,copy,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from zgy_ui.theme import apply_theme
from workflow_studio.graph_editor import GraphWindow
from zgy_ui.liquid import LiquidComboBox
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
app=w.QApplication.instance() or w.QApplication([])
# Offscreen Windows Qt does not discover system fonts automatically. For
# visual captures, load the installed test font without changing host fonts.
if os.environ.get("STUDIO_CANVAS_SNAPSHOT"):
    for path in ("C:/Windows/Fonts/msyh.ttc","C:/Windows/Fonts/msyhbd.ttc"):
        if Path(path).is_file():g.QFontDatabase.addApplicationFont(path)
    app.setFont(g.QFont("Microsoft YaHei UI",10))
errors=[];old_hook=sys.excepthook
sys.excepthook=lambda typ,value,tb:errors.append(str(value))
def events():app.processEvents()
try:
    with tempfile.TemporaryDirectory(prefix="studio_canvas_ux_") as temp:
        win=GraphWindow(temp);win.resize(1400,760);win.show();events()
        for ref,pos in (("builtin.maya.scene.source@1.0.0",(0,0)),
                        ("builtin.context.output@1.0.0",(315,0)),
                        ("builtin.maya.context.selection@1.0.0",(315,170)),
                        ("builtin.maya.export.abc@1.0.0",(630,70))):
            win.add_module(ref,c.QPointF(*pos))
        view=win.view;scene=win.scene;vp=view.viewport()
        win.fit();events()
        ids={v["ref"]:k for k,v in win.nodes.items()}
        src=scene.items_by_id[ids["builtin.maya.scene.source@1.0.0"]]
        dest=scene.items_by_id[ids["builtin.context.output@1.0.0"]]
        sel=scene.items_by_id[ids["builtin.maya.context.selection@1.0.0"]]
        abc=scene.items_by_id[ids["builtin.maya.export.abc@1.0.0"]]
        sp=src.outs["scene"]
        def pos(p):return view.mapFromScene(p.scenePos())
        def press(p,button=c.Qt.LeftButton):QtTest.QTest.mousePress(vp,button,c.Qt.NoModifier,p);events()
        def move(p,button=c.Qt.LeftButton):
            e=g.QMouseEvent(c.QEvent.MouseMove,c.QPointF(p),c.QPointF(vp.mapToGlobal(p)),c.Qt.NoButton,button,c.Qt.NoModifier)
            app.sendEvent(vp,e);events()
        def release(p,button=c.Qt.LeftButton):QtTest.QTest.mouseRelease(vp,button,c.Qt.NoModifier,p);events()
        def drag(a,b,valid):
            press(pos(a));move(pos(b));assert b.state==("valid" if valid else "invalid"),b.state
            release(pos(b));assert scene.pending is None and scene._preview_path is None
        # Connect valid nodes, hover/snap, refuse wrong type and occupied input.
        drag(sp,dest.ins["scene"],True)
        drag(sp,sel.ins["scene"],True)
        drag(sel.outs["selection"],abc.ins["scene"],False)
        drag(sp,dest.ins["scene"],False)
        drag(sp,abc.ins["scene"],True)
        drag(dest.outs["destination"],abc.ins["destination"],True)
        drag(sel.outs["selection"],abc.ins["selection"],True)
        assert len(win.edges)==5
        assert sp.connected and abc.ins["selection"].connected
        assert "5" in win.canvas_info.text()
        # Native mouse pan changes viewport only, no node or edge mutations.
        baseline=copy.deepcopy(win.nodes);edges=copy.deepcopy(win.edges)
        scene.clearSelection();src.setSelected(True)
        start=vp.rect().center();end=start+c.QPoint(65,41)
        for i in range(20):
            before=view.mapToScene(start);press(start,c.Qt.MiddleButton);move(end,c.Qt.MiddleButton);release(end,c.Qt.MiddleButton)
            after=view.mapToScene(start)
            assert before.x()-after.x()>20 and before.y()-after.y()>15
            assert view._pan is None and win.nodes==baseline and win.edges==edges and src.isSelected()
            win.fit();events()
        # Node dragging pauses persistence, then writes only once after release.
        node=scene.items_by_id[ids["builtin.maya.scene.source@1.0.0"]]
        point=view.mapFromScene(node.scenePos()+c.QPointF(95,15))
        before_position=copy.deepcopy(win.nodes[node.ident])
        win.save_workspace();press(point);move(point+c.QPoint(20,10))
        assert win._canvas_drag and not win.save_timer.isActive()
        until=time.monotonic()+.65
        while time.monotonic()<until:events();time.sleep(.01)
        assert not win.save_timer.isActive()
        release(point+c.QPoint(20,10));assert not win._canvas_drag and win.save_timer.isActive()
        node.setPos(before_position["x"],before_position["y"]);win.fit();events()
        # Zoom pivot remains at the cursor; zooming doesn't write model.
        anchor=c.QPoint(vp.width()//3,vp.height()//3)
        before=view.mapToScene(anchor);old_zoom=view.transform().m11()
        wheel=g.QWheelEvent(c.QPointF(anchor),c.QPointF(vp.mapToGlobal(anchor)),c.QPoint(),c.QPoint(0,120),c.Qt.NoButton,c.Qt.NoModifier,c.Qt.ScrollUpdate,False)
        app.sendEvent(vp,wheel);events();assert view.transform().m11()>old_zoom
        assert (view.mapToScene(anchor)-before).manhattanLength()<5,(before,view.mapToScene(anchor))
        win.fit();events()
        # Repeated empty / off-viewport release, cancel with Esc and middle
        # mouse, then popup show/hide plus scene mouse events.
        for i in range(20):
            press(pos(sp));move(c.QPoint(3,3));release(c.QPoint(3,3))
            assert scene.pending is None and len(win.edges)==5
            press(pos(sp));move(c.QPoint(-5,-5));release(c.QPoint(-5,-5))
            assert scene.pending is None and len(win.edges)==5
            press(pos(sp));QtTest.QTest.keyClick(view,c.Qt.Key_Escape);events();release(pos(sp))
            assert scene.pending is None
            press(pos(sp));middle=vp.rect().center();press(middle,c.Qt.MiddleButton);move(middle+c.QPoint(10,10),c.Qt.MiddleButton);release(middle+c.QPoint(10,10),c.Qt.MiddleButton)
            release(pos(sp));assert scene.pending is None;win.fit();events()
            win.scope.showPopup();events();win.scope.hidePopup();events()
            press(pos(sp));move(pos(dest.ins["scene"]));release(pos(dest.ins["scene"]))
            assert scene.pending is None and len(win.edges)==5
        # Render each curated theme, inspect visual output from real widgets.
        scene.clearSelection();abc.setSelected(True)
        for theme in ("daiqing-dark","heritage","liquid-dark"):
            apply_theme(win,theme);win.refresh_theme();win.fit();events()
            assert win.view.viewport().width()>250
            snapshot=os.environ.get("STUDIO_CANVAS_SNAPSHOT")
            if snapshot:
                destfile=Path(snapshot)/("canvas-"+theme+"-"+w.__name__.split(".")[0]+".png")
                assert win.grab().save(str(destfile))
        assert win.nodes==baseline and win.edges==edges
        assert not errors,errors
        assert win.close();events()
finally:sys.excepthook=old_hook
print("CANVAS UX: 20 middle pans / 100 cancel and popup gestures / typed drag & zoom pivot / 3 themes; no Qt callback exception",w.__name__,flush=True)
