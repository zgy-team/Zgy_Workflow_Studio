"""Qt5/Qt6 graph canvas interaction, actual drag/drop and port clicks."""
import os,sys,tempfile,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
from workflow_studio.graph_editor import GraphWindow,MIME
from workflow_studio.graph import save_graph,load_graph
from workflow_studio.editor import StudioWindow
app=w.QApplication.instance() or w.QApplication([])
with tempfile.TemporaryDirectory(prefix="zgy_graph_qt_") as td:
    d=Path(td);source=d/"sample.blend";source.write_bytes(b"synthetic")
    win=GraphWindow(d);win.show();app.processEvents()
    # Scope/search filters retain exact DCC identities and disabled planned items.
    win.scope.setCurrentIndex(win.scope.findData("maya"));app.processEvents()
    assert win.shelf.count()>0 and all(win.registry().dcc_tags(win.shelf.item(i).data(c.Qt.UserRole))=={"maya"} for i in range(win.shelf.count()))
    win.scope.setCurrentIndex(win.scope.findData("blender"));win.search.setText("FBX");app.processEvents()
    assert {"builtin.blender.export.fbx@1.0.0","zgy.sample.blender.geometry-delivery@1.0.0"}<={win.shelf.item(i).data(c.Qt.UserRole) for i in range(win.shelf.count())}
    win.search.clear();win.scope.setCurrentIndex(win.scope.findData("all"));app.processEvents()
    ref="builtin.blender.scene.source@1.0.0"
    mime=c.QMimeData();mime.setData(MIME,ref.encode())
    event=g.QDropEvent(c.QPointF(100,90),c.Qt.CopyAction,mime,c.Qt.LeftButton,c.Qt.NoModifier)
    win.view.dropEvent(event);app.processEvents()
    assert event.isAccepted() and len(win.nodes)==1
    src=next(iter(win.nodes));win.scene.items_by_id[src].setPos(50,50)
    win.props.setPlainText(json.dumps({"host":"blender","source":str(source)}));win.apply()
    def add(kind,x,y,params):
        win.add_module("builtin."+kind+"@1.0.0",c.QPointF(x,y))
        ident=next(reversed(win.nodes));win.props.setPlainText(json.dumps(params));win.apply();return ident
    loc=add("context.output",350,60,{"directory":str(d),"name":"sample"})
    sel=add("blender.context.selection",350,260,{"targets":["Body"]})
    abc=add("blender.export.abc",670,180,{})
    win.fit();app.processEvents()
    def port_point(ident,name,output):
        item=win.scene.items_by_id[ident];port=(item.outs if output else item.ins)[name]
        return win.view.mapFromScene(port.scenePos())
    def drag_link(a,out,b,ins):
        viewport=win.view.viewport();start=port_point(a,out,True);end=port_point(b,ins,False)
        QtTest.QTest.mousePress(viewport,c.Qt.LeftButton,c.Qt.NoModifier,start)
        QtTest.QTest.mouseMove(viewport,end)
        QtTest.QTest.mouseRelease(viewport,c.Qt.LeftButton,c.Qt.NoModifier,end);app.processEvents()
    def link(a,out,b,ins):
        before=len(win.edges);drag_link(a,out,b,ins)
        assert len(win.edges)==before+1,(a,b,win.status.text(),win.scene.pending)
    link(src,"scene",loc,"scene");link(src,"scene",sel,"scene")
    link(src,"scene",abc,"scene");link(loc,"destination",abc,"destination");link(sel,"selection",abc,"selection")
    assert win.preview() and len(win.preview().outputs)==1
    # Incompatible port does not mutate graph.
    before=len(win.edges);drag_link(sel,"selection",loc,"scene");assert len(win.edges)==before
    # Drag node via actual viewport events; graph tracks coordinates.
    node=win.scene.items_by_id[abc];start=win.view.mapFromScene(node.scenePos()+c.QPointF(200,15));end=start+c.QPoint(35,20)
    QtTest.QTest.mousePress(win.view.viewport(),c.Qt.LeftButton,c.Qt.NoModifier,start)
    move=g.QMouseEvent(c.QEvent.MouseMove,c.QPointF(end),c.QPointF(win.view.viewport().mapToGlobal(end)),c.Qt.NoButton,c.Qt.LeftButton,c.Qt.NoModifier);app.sendEvent(win.view.viewport(),move)
    QtTest.QTest.mouseRelease(win.view.viewport(),c.Qt.LeftButton,c.Qt.NoModifier,end);app.processEvents()
    assert abs(win.nodes[abc]["x"]-670)>1,win.nodes[abc]
    # Explicitly select edge and delete; required input becomes invalid.
    win.scene.clearSelection();wire=win.scene.wires[-1];wire.setSelected(True);win.delete_selected()
    assert len(win.edges)==before-1 and win.preview() is None
    link(sel,"selection",abc,"selection")
    path=d/"graph.json";save_graph(path,win.document());doc=load_graph(path)
    assert len(doc.edges)==5
    win.load(path);assert len(win.nodes)==4 and win.preview()
    win.scene.items_by_id[src].setSelected(True);app.processEvents()
    fields=win.form_body.findChildren(w.QLineEdit)
    assert fields
    fields[0].setText(str(source)+".tmp");assert win.pending;fields[0].setText(str(source))
    win.apply();assert not win.pending
    win.props.setPlainText("{");assert win.pending
    win.scene.items_by_id[abc].setSelected(True);app.processEvents()
    assert win.pending and win.current==src and win.props.toPlainText()=="{"
    win.close();app.processEvents()
    restored=GraphWindow(d)
    assert restored.restored and restored.pending and restored.current==src and restored.props.toPlainText()=="{"
    restored.discard_pending();assert not restored.pending and restored.preview()
    restored.executables["maya"].setText("graph-specific-mayapy.exe");restored.scene.clearSelection()
    restored.scene.items_by_id[sel].setSelected(True);restored.scene.items_by_id[abc].setSelected(True);app.processEvents()
    manifest=restored.compose_selected("Synthetic template")
    assert restored.preview() and len(restored.nodes)==3
    assert str(d) not in str(manifest) and "Body" not in str(manifest)
    restored.close();app.processEvents()
    final=GraphWindow(d);assert final.restored and final.preview() and len(final.nodes)==3
    seen=[]
    final._catalog_action(lambda:"fixture",lambda value:seen.append((value,c.QThread.currentThread() is app.thread())))
    import time
    end=time.monotonic()+5
    while final._catalog_worker is not None and time.monotonic()<end:app.processEvents();time.sleep(.01)
    assert seen==[("fixture",True)]
    final.close()
    legacy=StudioWindow(d);legacy.show();app.processEvents();legacy.open_graph()
    assert legacy._graph_window is not None
    assert legacy._graph_window.executables["maya"].text()=="graph-specific-mayapy.exe"
    legacy._graph_window.close();app.sendPostedEvents(None,c.QEvent.DeferredDelete)
    legacy.close()
print("Graph Qt real drop / port connection / node move / delete / save/load / legacy entry OK",flush=True)
