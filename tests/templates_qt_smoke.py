"""Real Studio template picker, menu triggers and version visibility."""
import os,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from workflow_studio.editor import StudioWindow
from workflow_studio.template_picker import TemplatePicker
from workflow_studio.version import __version__
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
app=w.QApplication.instance() or w.QApplication([])
for path in ("C:/Windows/Fonts/msyh.ttc","C:/Windows/Fonts/msyhbd.ttc"):
    if Path(path).is_file():g.QFontDatabase.addApplicationFont(path)
app.setFont(g.QFont("Microsoft YaHei UI",10))
errors=[];sys.excepthook=lambda typ,value,tb:errors.append(str(value))
with tempfile.TemporaryDirectory(prefix="zgy_examples_") as td:
    win=StudioWindow(td,host_filter="maya");win.resize(1210,750);win.show();win.open_graph();app.processEvents()
    graph=win._graph_window
    assert __version__ in win.windowTitle() and __version__ in win.version_label.text()
    assert isinstance(win.tools_button,w.QPushButton) and win.tools_button.text().strip()=="工具"
    assert not win.findChildren(w.QToolButton),win.findChildren(w.QToolButton)
    QtTest.QTest.mouseClick(win.tools_button,c.Qt.LeftButton);app.processEvents()
    assert win.tools_button.popup_menu.isVisible()
    assert win.tools_button.popup_menu.actions()[0].text()=="恢复窗口大小"
    win.tools_button.popup_menu.hide();app.processEvents()
    picker=TemplatePicker("maya",graph);picker.show();app.processEvents()
    assert picker.items.count()==3 and "FBX" in picker.items.item(0).text()
    assert "拍屏" in picker.items.item(1).text()
    snapshot=os.environ.get("STUDIO_TEMPLATE_SNAPSHOT")
    if snapshot:picker.grab().save(str(Path(snapshot)/("examples-"+w.__name__.split(".")[0]+".png")))
    picker.reject();app.processEvents()
    assert graph.load_template("maya-fbx");app.processEvents()
    assert len(graph.nodes)==4 and graph.name.text()=="场景导出 FBX"
    rect=graph.view.mapFromScene(graph.scene.itemsBoundingRect()).boundingRect()
    assert graph.view.viewport().rect().adjusted(-2,-2,2,2).contains(rect),(rect,graph.view.viewport().rect())
    assert graph.preview() is None # incomplete source/destination is fail-closed
    assert not graph.load_template("blender-fbx")
    assert len(graph.nodes)==4 and not graph.saved_workflows.list()[0]
    if snapshot:win.grab().save(str(Path(snapshot)/("studio-"+w.__name__.split(".")[0]+".png")))
    graph.last_document=graph.document().document() # stand in for confirmed replacement
    assert graph.load_template("maya-camera")
    assert len(graph.nodes)==4 and any("camera-preview" in row["ref"] for row in graph.nodes.values())
    assert graph.preview() is None
    win.open_quick();app.processEvents()
    assert win._quick_window.list.count()==0
    assert any(b.text()=="示例工作流" for b in win._quick_window.findChildren(w.QPushButton))
    assert win.close();app.processEvents()
    assert not errors,errors
print("TEMPLATES: version / paint-aligned menu / DCC-filtered examples / no auto-save / preflight gates",w.__name__)
