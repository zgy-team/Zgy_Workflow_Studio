"""Real in-place library, saved-workflow open/append and themed confirmation."""
import os,sys,tempfile,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from workflow_studio.editor import StudioWindow
from workflow_studio.dialogs import StudioDialog
from workflow_studio.version import __version__
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
app=w.QApplication.instance() or w.QApplication([])
for path in ("C:/Windows/Fonts/msyh.ttc","C:/Windows/Fonts/msyhbd.ttc"):
    if Path(path).is_file():g.QFontDatabase.addApplicationFont(path)
app.setFont(g.QFont("Microsoft YaHei UI",10))
errors=[];old=sys.excepthook;sys.excepthook=lambda typ,value,tb:errors.append(str(value))
snapshot=os.environ.get("STUDIO_TEMPLATE_SNAPSHOT")
def click(b):QtTest.QTest.mouseClick(b,c.Qt.LeftButton);app.processEvents()
def choose_dialog(yes):
    def respond():
        dialog=app.activeModalWidget()
        assert isinstance(dialog,StudioDialog),dialog
        assert dialog.confirm_button.text()=="确认" and dialog.cancel_button.text()=="取消"
        assert dialog.windowFlags()&c.Qt.FramelessWindowHint
        if snapshot:dialog.grab().save(str(Path(snapshot)/("dialog-"+w.__name__.split(".")[0]+".png")))
        click(dialog.confirm_button if yes else dialog.cancel_button)
    c.QTimer.singleShot(100,respond)

try:
    with tempfile.TemporaryDirectory(prefix="zgy_library_") as td:
        win=StudioWindow(td,host_filter="maya");win.resize(1210,750);win.show();win.open_graph();app.processEvents()
        graph=win._graph_window;sh=graph.workflow_shelf
        assert __version__ in win.windowTitle() and __version__ in win.version_label.text()
        assert isinstance(win.tools_button,w.QPushButton)
        click(graph.workflow_tab)
        assert sh.isVisible() and sh.builtin_list.isVisible() and sh.builtin_list.count()==8
        assert "FBX" in sh.builtin_list.item(0).text() and "拍屏" in sh.builtin_list.item(1).text()
        assert not hasattr(graph,"templates_button")
        click(graph.open_workflow_button)
        assert graph.name.text()=="场景导出 FBX" and len(graph.nodes)==4 and not graph.saved_workflows.list()[0]
        rect=graph.view.mapFromScene(graph.scene.itemsBoundingRect()).boundingRect()
        assert graph.view.viewport().rect().adjusted(-2,-2,2,2).contains(rect)
        # The initial fit follows a late layout-size change, then stops when
        # the user explicitly zooms. Keep the complete graph in the viewport.
        graph.request_fit();win.resize(910,670);app.processEvents()
        rect=graph.view.mapFromScene(graph.scene.itemsBoundingRect()).boundingRect()
        assert graph.view.viewport().rect().adjusted(-2,-2,2,2).contains(rect)
        graph.view.set_zoom(.72);zoom=graph.view.transform().m11()
        loop=c.QEventLoop();c.QTimer.singleShot(100,loop.quit);(getattr(loop,"exec",None) or loop.exec_)()
        assert not graph._fit_pending and abs(graph.view.transform().m11()-zoom)<.00001
        win.resize(1210,750);app.processEvents();graph.fit()
        graph.name.setText("已保存示例");entry=graph.save_to_library();app.processEvents()
        assert entry and sh.saved_list.count()==1 and sh.saved_list.isVisible()
        saved=copy.deepcopy(entry.graph.document())
        if snapshot:win.grab().save(str(Path(snapshot)/("saved-"+w.__name__.split(".")[0]+".png")))
        # Append via the actual left-pane action; no modal replacement,
        # current positions and old links stay in place.
        click(graph.append_workflow_button)
        assert len(graph.nodes)==8 and len(graph.edges)==10
        assert graph.saved_workflows.load(entry.ident).graph.document()==saved
        assert all(graph.nodes[n["id"]]==n for n in saved["nodes"])
        assert len(set(graph.nodes))==8
        old_graph=graph.document().document()
        # Native dialog has been replaced by themed Chinese confirmation.
        choose_dialog(False);click(graph.open_workflow_button)
        assert graph.document().document()==old_graph
        choose_dialog(True);click(graph.open_workflow_button)
        assert graph.document().document()==saved
        # Builtins are first-class cards: visible and loadable, read-only.
        click(sh.builtin_tab);sh.builtin_list.setCurrentRow(1);app.processEvents()
        if snapshot:win.grab().save(str(Path(snapshot)/("builtin-"+w.__name__.split(".")[0]+".png")))
        click(graph.open_workflow_button)
        assert "拍屏" in graph.name.text() and any("camera-preview" in v["ref"] for v in graph.nodes.values())
        win.open_quick();app.processEvents()
        qc=win._quick_window;assert qc.list.count()==1
        qc.shelf.switch("builtin");qc.shelf.builtin_list.setCurrentRow(0);app.processEvents()
        assert qc.builtin_id and qc.edit_button.isEnabled() and qc.run_button.isEnabled()
        click(qc.run_button);assert not qc.process.busy and "请选择有效" in qc.status.text()
        fake_source=Path(td)/"source.ma";fake_source.touch()
        qc.params._basic[("source","source")].setText(str(fake_source))
        qc.params._basic[("output","directory")].setText(td)
        old_program=qc.executables["maya"].text()
        qc.executables["maya"].setText(str(Path(td)/"not-mayapy.exe"))
        plan=qc.preview();assert plan is not None and "配置宿主" in qc.status.text()
        click(qc.run_button);assert not qc.process.busy and "宿主设置" in qc.status.text()
        qc.executables["maya"].setText(old_program)

        qc.shelf.switch("saved");app.processEvents()
        assert qc.selected_id==entry.ident and qc.run_button.isEnabled()
        choose_dialog(True);click(qc.edit_button)
        assert win.pages.currentWidget() is graph and graph.document().document()==saved
        app.sendPostedEvents(None,c.QEvent.DeferredDelete);app.processEvents()
        assert not win.findChildren(StudioDialog),"closed dialog objects still owned by Studio"
        assert win.close();app.processEvents();assert not errors,errors
finally:sys.excepthook=old
print("LIBRARY: builtin + saved / append distinct IDs / cancel and accept Chinese dialog / quick-run safety",w.__name__)
