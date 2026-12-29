"""Real Qt event path for graph editing history and incremental scene updates."""
import os,sys,tempfile,time,statistics
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtGui as g,QtCore as c
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
from workflow_studio.graph_editor import GraphWindow
from workflow_studio.templates import build
from workflow_studio.graph import GraphWorkflow
app=w.QApplication.instance() or w.QApplication([])
def wait_ms(ms):
    loop=c.QEventLoop();c.QTimer.singleShot(ms,loop.quit);(getattr(loop,'exec',None) or loop.exec_)()
with tempfile.TemporaryDirectory() as td:
    win=GraphWindow(td,host_filter="maya");win.resize(1300,760);win.show()
    win.load_value(build("maya-transforms"));app.processEvents()
    initial=win.document().document()
    saved_items=dict(win.scene.items_by_id);saved_wires=list(win.scene.wires)
    win.add_module("builtin.maya.inspect.timing@1.0.0",c.QPointF(900,300));app.processEvents()
    ident=next(reversed(win.nodes))
    assert all(win.scene.items_by_id[k] is item for k,item in saved_items.items())
    assert all(a is b for a,b in zip(saved_wires,win.scene.wires))
    assert win.undo_button.isEnabled() and not win.redo_button.isEnabled()
    assert win.undo_edit() and win.document().document()==initial
    assert win.redo_edit() and ident in win.nodes
    win._select_nodes([ident]);win.delete_selected()
    assert win.document().document()==initial
    assert win.undo_edit() and ident in win.nodes
    assert win.redo_edit() and ident not in win.nodes
    win.view.setFocus();QtTest.QTest.keyClick(win.view,c.Qt.Key_A,c.Qt.ControlModifier);app.processEvents()
    assert len([i for i in win.scene.selectedItems() if hasattr(i,"ident")])==len(win.nodes)
    QtTest.QTest.keyClick(win.view,c.Qt.Key_F);app.processEvents()
    QtTest.QTest.keyClick(win.view,c.Qt.Key_D,c.Qt.ControlModifier);app.processEvents()
    assert len(win.nodes)==2*len(initial["nodes"]) and len(win.edges)==2*len(initial["edges"])
    duplicated={i.ident for i in win.scene.selectedItems() if hasattr(i,"ident")}
    assert len(duplicated)==len(initial["nodes"])
    assert all((e["source"] in duplicated)==(e["target"] in duplicated) for e in win.edges)
    QtTest.QTest.keyClick(win.view,c.Qt.Key_Z,c.Qt.ControlModifier);app.processEvents()
    assert win.document().document()==initial
    assert win.redo_edit();assert win.undo_edit()
    win.add_module("builtin.maya.inspect.timing@1.0.0",c.QPointF(1000,300));assert not win.redo_edit()
    # A drag is one undo step, independent of intermediate mouse positions.
    ident=next(reversed(win.nodes));win.fit();app.processEvents()
    node=win.scene.items_by_id[ident];before=win.document().document()
    vp=win.view.viewport();start=win.view.mapFromScene(node.scenePos()+c.QPointF(100,15))
    QtTest.QTest.mousePress(vp,c.Qt.LeftButton,c.Qt.NoModifier,start)
    for delta in (12,24,36,48):
        end=start+c.QPoint(delta,delta//2)
        move=g.QMouseEvent(c.QEvent.MouseMove,c.QPointF(end),c.QPointF(vp.mapToGlobal(end)),c.Qt.NoButton,c.Qt.LeftButton,c.Qt.NoModifier)
        app.sendEvent(vp,move)
    QtTest.QTest.mouseRelease(vp,c.Qt.LeftButton,c.Qt.NoModifier,end);app.processEvents()
    after=win.document().document();assert before!=after
    assert win.undo_edit() and win.document().document()==before
    assert win.redo_edit() and win.document().document()==after
    # One typing burst commits once with focus/caret/field identity intact.
    import json
    source=initial["nodes"][0]["id"]
    win._select_nodes([source]);win.show_inspector();app.processEvents()
    before=win.document().document();history=len(win._undo)
    field=next(f for f in win.form_body.findChildren(w.QLineEdit) if f.text()==win.nodes[source]["params"]["source"])
    field.setFocus();field.selectAll();QtTest.QTest.keyClicks(field,"another-scene.ma")
    wait_ms(340)
    assert not win.pending and win.nodes[source]["params"]["source"]=="another-scene.ma"
    assert field.hasFocus() and field.cursorPosition()==len("another-scene.ma")
    assert len(win._undo)==min(40,history+1) and field in win.form_body.findChildren(w.QLineEdit)
    assert win.undo_edit() and win.document().document()==before
    # Switch immediately, without waiting for the debounce. The old node
    # retains its own parameter and a graph action cannot consume stale data.
    win._select_nodes([source]);params=json.loads(win.props.toPlainText());params["source"]="switch.ma"
    win.props.setPlainText(json.dumps(params));win._select_nodes([ident])
    assert not win.pending and win.current==ident and win.nodes[source]["params"]["source"]=="switch.ma"
    assert win.undo_edit() and win.document().document()==before
    win._select_nodes([source]);params["source"]="duplicate.ma"
    win.props.setPlainText(json.dumps(params));assert win.duplicate_selected()
    dup=next(i.ident for i in win.scene.selectedItems() if hasattr(i,"ident"))
    assert win.nodes[dup]["params"]["source"]==win.nodes[source]["params"]["source"]=="duplicate.ma"
    assert win.undo_edit() and dup not in win.nodes
    assert win.undo_edit() and win.document().document()==before
    # Direct JSON editing flushes immediately before undo or run/preflight.
    win._select_nodes([source]);params["source"]="flush.ma";win.props.setPlainText(json.dumps(params))
    assert win.undo_edit() and win.document().document()==before
    win.scene.clearSelection();wire=win.scene.wires[-1];wire.setSelected(True);win.delete_selected()
    assert len(win.edges)==len(before["edges"])-1
    assert win.undo_edit() and win.document().document()==before
    assert win.redo_edit() and len(win.edges)==len(before["edges"])-1
    assert win.undo_edit()
    # Pending parameter edits remain bound to their actual visible node.
    source=initial["nodes"][0]["id"];win._select_nodes([source]);win.props.setPlainText("{")
    win.scene.items_by_id[ident].setSelected(True);app.processEvents()
    assert win.pending and win.current==source and win.props.toPlainText()=="{"
    assert win.discard_button.isVisible() and not win.finish_parameter_edit()
    assert {i.ident for i in win.scene.selectedItems() if hasattr(i,"ident")}=={source}
    assert not win.undo_edit() and not win.duplicate_selected() and not win.undo_button.isEnabled()
    win.discard_pending()
    # Replacing a document establishes a new history boundary.
    win.load_value(build("maya-fbx"));assert not win.undo_edit() and not win.redo_edit()
    template=build("maya-transforms").document()
    nodes=[];edges=[]
    for i in range(10):
        mapping={n["id"]:"g_%d_%s"%(i,n["id"]) for n in template["nodes"]}
        nodes.extend(dict(n,id=mapping[n["id"]],y=n["y"]+i*250) for n in template["nodes"])
        edges.extend(dict(e,source=mapping[e["source"]],target=mapping[e["target"]]) for e in template["edges"])
    win.load_value(GraphWorkflow.parse(dict(schema=2,name="Stress",nodes=nodes,edges=edges,composites=[])))
    app.processEvents()
    # Compare equivalent scene painting work, not a claimed end-to-end FPS.
    incremental=[];rebuild=[]
    for _ in range(7):
        reg=win.registry();new=reg.instance("builtin.maya.inspect.timing@1.0.0")
        win.nodes[new.id]=dict(new.document(),x=1000,y=1000)
        started=time.perf_counter();win.scene.sync_nodes(reg);app.processEvents()
        incremental.append(1000*(time.perf_counter()-started))
        win.nodes.pop(new.id);win.scene.sync_nodes(reg);app.processEvents()
        win.nodes[new.id]=dict(new.document(),x=1000,y=1000)
        started=time.perf_counter();win.scene.rebuild();app.processEvents()
        rebuild.append(1000*(time.perf_counter()-started))
        win.nodes.pop(new.id);win.scene.sync_nodes(reg);app.processEvents()
    print("Scene edit %d nodes/%d wires; incremental median %.2fms vs rebuild %.2fms"%(len(nodes),len(edges),statistics.median(incremental),statistics.median(rebuild)),flush=True)
    assert win.close();app.processEvents()
print("Graph edit history / native shortcuts / item retention PASS",w.__name__,flush=True)
