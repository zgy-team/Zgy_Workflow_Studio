
"""Actual graph-module reuse, nested drill-down, immutable edit version path."""
import os,sys,tempfile,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from workflow_studio.editor import StudioWindow
from workflow_studio.graph_editor import MIME
from workflow_studio.templates import build
from workflow_studio.compiler import compile_workflow
from workflow_studio.model import Composite
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
app=w.QApplication.instance() or w.QApplication([])
snap=os.environ.get("STUDIO_COMPOSITE_SNAPSHOT")
if snap:
    font=Path("C:/Windows/Fonts/msyh.ttc")
    if font.is_file():
        index=g.QFontDatabase.addApplicationFont(str(font))
        if index>=0:app.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(index)[0],10))
errors=[];old_hook=sys.excepthook
def hook(t,v,tb):
    errors.append(str(v));old_hook(t,v,tb)
sys.excepthook=hook
def events():app.processEvents()
def wait(ms):
    loop=c.QEventLoop();c.QTimer.singleShot(ms,loop.quit);(getattr(loop,"exec",None) or loop.exec_)()
def double(view,item):
    point=view.mapFromScene(item.scenePos()+c.QPointF(110,15))
    assert view.viewport().rect().contains(point),point
    QtTest.QTest.mouseDClick(view.viewport(),c.Qt.LeftButton,c.Qt.NoModifier,point);events()
with tempfile.TemporaryDirectory(prefix="studio_nested_") as temp:
    d=Path(temp);source=d/"shot.ma";source.touch()
    base=build("maya-fbx",dict(source=str(source),directory=str(d),frames=[1001,1120]))
    win=StudioWindow(d/"config",host_filter="maya");win.resize(1400,800);win.show();win.open_graph();events()
    editor=win._graph_window;editor.load_value(base);events();editor.fit()
    original=editor.document().document()
    plan=compile_workflow(editor.document());old_source=editor.scene.items_by_id["source"]
    editor._select_nodes(["frames","result"]);inner=editor.compose_selected("动画导出模块")
    inner_ref=inner["module_id"]+"@1.0.0";inner_id=next(n for n,v in editor.nodes.items() if v["ref"]==inner_ref)
    assert len(editor.nodes)==3 and editor.scene.items_by_id["source"] is old_source
    collapsed=editor.document().document()
    assert editor.undo_edit() and editor.document().document()==original
    assert editor.redo_edit() and editor.document().document()==collapsed
    assert editor.library.load()
    editor._select_nodes([inner_id,"output"]);outer=editor.compose_selected("动画交付模块")
    outer_ref=outer["module_id"]+"@1.0.0";outer_id=next(n for n,v in editor.nodes.items() if v["ref"]==outer_ref)
    assert len(editor.nodes)==2 and compile_workflow(editor.document()).tasks[0].draft==plan.tasks[0].draft
    parent=copy.deepcopy(editor.document().document());history=copy.deepcopy(editor._undo);lib=copy.deepcopy(editor.library.load())
    editor.fit();events();editor.fit();wait(80)
    zoom=editor.view.transform().m11()
    double(editor.view,editor.scene.items_by_id[outer_id])
    browser=editor.composite_browser
    wait(90);assert editor.editor_stack.currentWidget() is browser and len(browser.frames)==1
    assert len(browser.nodes)==2 and len(browser._boundaries)==2
    assert not any(i.flags()&w.QGraphicsItem.ItemIsMovable for i in browser.scene.items_by_id.values())
    assert editor.document().document()==parent
    inner_child=next(n for n,v in browser.nodes.items() if v["ref"]==inner_ref)
    browser.fit();wait(80)
    view_before=browser.view.transform().m11()
    double(browser.view,browser.scene.items_by_id[inner_child]);wait(90)
    assert len(browser.frames)==2 and len(browser.nodes)==2 and len(browser._boundaries)==2
    frame_id=next(n for n,v in browser.nodes.items() if v["ref"]=="builtin.maya.context.frames@1.0.0")
    assert browser.nodes[frame_id]["params"]["frames"]==[1001,1120]
    frame=browser.scene.items_by_id[frame_id];frame.setSelected(True);events()
    assert any("1001" in label.text() and "1120" in label.text() for label in browser.body.findChildren(w.QLabel))
    assert editor.document().document()==parent
    if snap:win.grab().save(str(Path(snap)/("nested-module-"+w.__name__.split(".")[0]+".png")))
    # Pointer motion and destructive shortcuts in the inspector are read only.
    p=browser.view.mapFromScene(frame.scenePos()+c.QPointF(90,15));before=frame.pos()
    QtTest.QTest.mousePress(browser.view.viewport(),c.Qt.LeftButton,c.Qt.NoModifier,p)
    e=g.QMouseEvent(c.QEvent.MouseMove,c.QPointF(p+c.QPoint(22,12)),c.QPointF(browser.view.viewport().mapToGlobal(p+c.QPoint(22,12))),c.Qt.NoButton,c.Qt.LeftButton,c.Qt.NoModifier)
    app.sendEvent(browser.view.viewport(),e)
    QtTest.QTest.mouseRelease(browser.view.viewport(),c.Qt.LeftButton,c.Qt.NoModifier,p+c.QPoint(22,12))
    QtTest.QTest.keyClick(browser.view,c.Qt.Key_Delete);events()
    assert frame.pos()==before and len(browser.nodes)==2 and editor.document().document()==parent
    QtTest.QTest.keyClick(browser.view,c.Qt.Key_Escape);events()
    assert len(browser.frames)==1 and browser.view.transform().m11()==view_before
    QtTest.QTest.keyClick(browser.view,c.Qt.Key_Escape);events()
    assert editor.editor_stack.currentWidget() is editor.editor_page and editor.document().document()==parent
    assert editor._undo==history and editor.view.transform().m11()==zoom and editor.library.load()==lib
    # Browse again, edit the immutable definition in the module workshop.
    assert editor.open_node(outer_id);wait(80)
    browser.edit_version();events()
    workshop=win._module_window
    assert win.pages.currentWidget() is workshop and len(workshop.nodes)==2
    assert workshop._editing_module_id==outer["module_id"] and editor.document().document()==parent
    changed=workshop.compose_selected("动画交付模块",outer["module_id"],"1.1.0")
    assert changed["version"]=="1.1.0" and editor.document().document()==parent
    win.open_graph();events();assert win.pages.currentWidget() is editor and editor.editor_stack.currentWidget() is editor.editor_page
    # Drag an independent instance of the reusable outer module into the same canvas.
    mime=c.QMimeData();mime.setData(MIME,outer_ref.encode())
    event=g.QDropEvent(c.QPointF(250,240),c.Qt.CopyAction,mime,c.Qt.LeftButton,c.Qt.NoModifier)
    editor.view.dropEvent(event);events();assert event.isAccepted()
    extra=next(n for n in editor.nodes if n not in {outer_id,"source"})
    assert editor.nodes[extra]["ref"]==outer_ref and editor.nodes[extra]["params"]!=editor.nodes[outer_id]["params"]
    # Nest existing module instances again, pin their independent versions.
    editor._select_nodes([outer_id,extra]);multi=editor.compose_selected("再次组合")
    assert len(editor.nodes)==2 and len(multi["steps"])==2
    assert all(s["ref"]==outer_ref for s in multi["steps"])
    assert editor.undo_edit() and extra in editor.nodes
    assert not errors,errors
    # Closing while browsing must persist the workflow draft, never the child.
    editor._select_nodes([outer_id]);assert editor.open_node(outer_id)
    saved=editor.document().document();assert win.close();events()
    from workflow_studio.graph_editor import GraphWindow
    reopened=GraphWindow(d/"config",host_filter="maya")
    assert reopened.document().document()==saved and reopened.composite_browser is None
    reopened.close()
print("NESTED: encapsulate/undo, reuse, effective child values, boundary preview, nested back, private version editing, persisted parent PASS",w.__name__,flush=True)
