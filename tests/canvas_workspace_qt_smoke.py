"""Canvas-first layout: actual double-click search and panel collapse."""
import os,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from workflow_studio.editor import StudioWindow
from workflow_studio.node_search import NodeSearch
from workflow_studio.templates import build
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
app=w.QApplication.instance() or w.QApplication([])
font=Path("C:/Windows/Fonts/msyh.ttc")
if font.is_file():
    i=g.QFontDatabase.addApplicationFont(str(font))
    if i>=0:app.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(i)[0],10))
def click(b):QtTest.QTest.mouseClick(b,c.Qt.LeftButton);app.processEvents()
with tempfile.TemporaryDirectory(prefix="studio_workspace_") as td:
    win=StudioWindow(td,host_filter="maya");win.resize(1200,730);win.show();win.open_graph();app.processEvents()
    graph=win._graph_window
    assert not graph.right_card.isVisible() and not graph.settings.isVisible() and not graph.log.isVisible()
    vp=graph.view.viewport();old_width=vp.width()
    click(graph.resource_toggle);assert not graph.left_card.isVisible() and vp.width()>old_width
    click(graph.resource_toggle)
    def choose():
        dialog=app.activeModalWidget();assert isinstance(dialog,NodeSearch)
        dialog.search.setText("builtin.maya.export.fbx@1.0.0");app.processEvents()
        assert dialog.list.count()==1
        QtTest.QTest.keyClick(dialog.search,c.Qt.Key_Return)
    c.QTimer.singleShot(100,choose)
    QtTest.QTest.mouseDClick(vp,c.Qt.LeftButton,c.Qt.NoModifier,vp.rect().center());app.processEvents()
    assert len(graph.nodes)==1 and next(iter(graph.nodes.values()))["ref"]=="builtin.maya.export.fbx@1.0.0"
    assert graph.right_card.isVisible()
    click(graph.inspect_toggle);assert not graph.right_card.isVisible()
    item=next(iter(graph.scene.items_by_id.values()));point=graph.view.mapFromScene(item.scenePos()+c.QPointF(120,20))
    QtTest.QTest.mouseDClick(vp,c.Qt.LeftButton,c.Qt.NoModifier,point);app.processEvents()
    assert graph.right_card.isVisible()
    click(graph.inspect_toggle)
    graph.load_value(build("maya-fbx"));graph.fit_timer.start(0);app.processEvents()
    assert graph.run_button.isVisible() and graph.run_button.text()=="运行"
    # Opening and closing panels never mutates workflow contents.
    original=graph.document().document();click(graph.settings_toggle);assert graph.settings.isVisible();click(graph.settings_toggle)
    click(graph.resource_toggle);click(graph.resource_toggle);assert graph.document().document()==original
    snapshot=os.environ.get("STUDIO_QUICK_SNAPSHOT")
    if snapshot:win.grab().save(str(Path(snapshot)/("canvas-"+w.__name__.split(".")[0]+".png")))
    assert win.close();app.processEvents()
print("CANVAS WORKSPACE: double-click node search, inspector on demand, top Run, collapsible panels",w.__name__)
