"""Real Qt entry points plus same-process synthetic Maya scene.

Availability is patched only because mayapy itself reports batch mode; the
actual native APIs and the UI run path are not mocked.
"""
import os,sys,tempfile,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c
app=w.QApplication.instance() or w.QApplication([])
print("QApp ready",flush=True)
import maya.standalone
maya.standalone.initialize(name="python")
print("Maya ready",flush=True)
try:
    import maya.cmds as cmds
    from workflow_studio.editor import StudioWindow
    from workflow_studio.templates import build
    if w.__name__.startswith("PySide6"):from PySide6 import QtTest
    else:from PySide2 import QtTest
    print("UI imports ready",flush=True)
    def click(b):QtTest.QTest.mouseClick(b,c.Qt.LeftButton);app.processEvents()
    cmds.file(new=True,force=True);cmds.polyCube(name="CurrentMesh");cmds.select("CurrentMesh");cmds.currentTime(11)
    with tempfile.TemporaryDirectory() as td,patch("workflow_studio.live_ui.maya_available",return_value=True),patch("workflow_studio.live_ui.confirm_plan",return_value=True):
        root=Path(td).resolve();win=StudioWindow(root/"cfg",host_filter="maya");win.show();win.open_graph();app.processEvents()
        graph=win._graph_window;graph.load_value(build("maya-report",dict(directory=str(root))))
        click(graph.live_toggle);assert graph.preview() is not None;click(graph.run_button)
        report=json.loads((root/"untitled_scene_report.json").read_text(encoding="utf8"))
        assert "|CurrentMesh" in report["meshes"]["names"] and report["execution_mode"]=="current_scene"
        graph.load_value(build("maya-abc",dict(directory=str(root),frames=[10,12])))
        assert graph.live_toggle.isChecked()
        assert graph.preview().tasks[0].targets==("|CurrentMesh",)
        assert "ABC" in graph.log.toPlainText() and "10" in graph.log.toPlainText()
        click(graph.run_button)
        assert (root/"untitled_abc.abc").is_file()
        win.open_quick();app.processEvents();qc=win._quick_window
        qc.shelf.switch("builtin");qc.shelf.search.setText("maya-obj");app.processEvents()
        item=next(qc.shelf.builtin_list.item(i) for i in range(qc.shelf.builtin_list.count()) if not qc.shelf.builtin_list.item(i).isHidden())
        qc.shelf.builtin_list.setCurrentItem(item);app.processEvents()
        qc.params._basic[("output","directory")].setText(str(root));click(qc.live_toggle)
        assert qc.preview() is not None;click(qc.run_button)
        assert (root/"untitled_obj.obj").is_file()
        qc.shelf.search.setText("maya-transforms");app.processEvents()
        item=next(qc.shelf.builtin_list.item(i) for i in range(qc.shelf.builtin_list.count()) if not qc.shelf.builtin_list.item(i).isHidden())
        qc.shelf.builtin_list.setCurrentItem(item);app.processEvents()
        qc.params._basic[("output","directory")].setText(str(root))
        assert qc.live_toggle.isChecked() and qc.preview().tasks[0].frames==(11,11)
        click(qc.run_button)
        transform=json.loads((root/"untitled_transforms.json").read_text(encoding="utf8"))
        assert transform["targets"]==["|CurrentMesh"] and transform["first_frame"]==11
        assert cmds.currentTime(q=True)==11 and cmds.ls(selection=True,long=True)==["|CurrentMesh"] and not cmds.file(q=True,sceneName=True)
        assert win.close();app.processEvents()
    print("REAL Qt current-scene graph and quick-run entry points PASS",w.__name__)
finally:maya.standalone.uninitialize()
