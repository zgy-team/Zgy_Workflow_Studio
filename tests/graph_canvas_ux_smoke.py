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
            press(pos(a));move(pos(b));assert b.state==(valid if isinstance(valid,str) else "valid" if valid else "invalid"),(b.state,a.node.ident,b.node.ident,pos(a),pos(b),vp.rect(),scene.pending,scene._target_state(b))
            release(pos(b));assert scene.pending is None and scene._preview_path is None
        # Connect in either direction, hover/snap, refuse wrong type and duplicate.
        drag(dest.ins["scene"],sp,True)
        drag(sp,sel.ins["scene"],True)
        drag(sel.outs["selection"],abc.ins["scene"],False)
        drag(sp,dest.ins["scene"],False)
        drag(sp,abc.ins["scene"],True)
        drag(dest.outs["destination"],abc.ins["destination"],True)
        drag(sel.outs["selection"],abc.ins["selection"],True)
        assert len(win.edges)==5
        assert sp.connected and abc.ins["selection"].connected
        assert "5" in win.canvas_info.text()
        # Occupied input: new source is preview only until release. Both
        # directions support replacement, with exactly one graph undo entry.
        win.add_module("builtin.maya.scene.source@1.0.0",c.QPointF(-315,90));alt_id=next(reversed(win.nodes))
        alt=scene.items_by_id[alt_id].outs["scene"];win.fit();events()
        old_edges=copy.deepcopy(win.edges);old_wires=list(scene.wires)
        original=next(e for e in old_edges if e["target"]==dest.ident)
        history=len(win._undo)
        press(pos(alt));move(pos(dest.ins["scene"]))
        assert dest.ins["scene"].state=="replace" and "替换" in win.canvas_info.text()
        assert win.edges==old_edges and len(scene.wires)==5
        snapshot=os.environ.get("STUDIO_CANVAS_SNAPSHOT")
        if snapshot:assert win.grab().save(str(Path(snapshot)/("wire-replace-"+w.__name__.split(".")[0]+".png")))
        release(pos(dest.ins["scene"]))
        changed=copy.deepcopy(win.edges)
        assert len(changed)==5 and any(e["source"]==alt_id and e["target"]==dest.ident for e in changed)
        assert len(win._undo)==min(40,history+1) and all(a is b for a,b in zip(old_wires[1:],scene.wires[1:]))
        assert win.undo_edit() and win.edges==old_edges
        assert win.redo_edit() and win.edges==changed
        # Reverse rewire back to the original endpoint; blank/cancel do not unplug.
        press(pos(dest.ins["scene"]));move(pos(sp))
        assert sp.state=="replace" and win.edges==changed
        move(c.QPoint(3,3));release(c.QPoint(3,3));win.cancel_connection_picker();events();assert win.edges==changed
        drag(dest.ins["scene"],sp,"replace");assert win.edges==old_edges
        assert win.undo_edit() and win.edges==changed
        assert win.redo_edit() and win.edges==old_edges
        drag(dest.ins["scene"],sel.outs["selection"],False);assert win.edges==old_edges
        drag(dest.ins["scene"],sp,False);assert win.edges==old_edges
        # Direct stale replacement cannot disconnect the present source.
        assert not win.connect_edge(dict(original,source=alt_id),replace_edge=dict(original,source=alt_id))
        assert win.edges==old_edges
        win._select_nodes([alt_id]);win.delete_selected();win.fit();events()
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
            press(pos(sp));move(c.QPoint(3,3));release(c.QPoint(3,3));win.cancel_connection_picker();events()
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
    with tempfile.TemporaryDirectory(prefix="studio_canvas_cycle_") as temp:
        win=GraphWindow(temp,host_filter="maya");win.resize(1300,720);win.show();events()
        for x in (0,330,660):win.add_module("builtin.maya.scene.reference-swap@1.1.0",c.QPointF(x,80))
        view=win.view;scene=win.scene;vp=view.viewport();events();win.fit();events();win.fit();events()
        a,b,d=list(scene.items_by_id.values())
        drag(a.outs["scene"],b.ins["scene"],True);drag(b.outs["scene"],d.ins["scene"],True)
        old=copy.deepcopy(win.edges);history=len(win._undo)
        # A->B->D: D->A and D->B would form cycles, even if B's old input
        # is replaced. Reverse input-origin gesture must reject these too.
        for start,end in ((d.outs["scene"],a.ins["scene"]),(d.outs["scene"],b.ins["scene"]),
                          (a.ins["scene"],d.outs["scene"]),(b.ins["scene"],d.outs["scene"])):
            drag(start,end,False);assert win.edges==old and len(win._undo)==history
        assert not errors,errors
        assert win.close();events()
finally:sys.excepthook=old_hook
print("CANVAS UX: 20 middle pans / 100 cancel and popup gestures / bidirectional rewire / safe replacement & zoom pivot / 3 themes; no Qt callback exception",w.__name__,flush=True)
