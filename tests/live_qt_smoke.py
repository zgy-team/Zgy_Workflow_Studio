"""Actual Qt canvas and quick-run mode switches; no DCC needed for CI."""
import os,sys,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c
from workflow_studio.editor import StudioWindow
from workflow_studio.templates import build
from workflow_studio.live import LiveBinding,compile_live
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
app=w.QApplication.instance() or w.QApplication([])
def click(b):QtTest.QTest.mouseClick(b,c.Qt.LeftButton);app.processEvents()
binding=LiveBinding("maya","untitled","Untitled Maya",True,("|Mesh",),12,("test",),(1,20))
def plan(g,h):return compile_live(g,h,binding=binding,validate_targets=False)
with tempfile.TemporaryDirectory() as td,patch("workflow_studio.live_ui.maya_available",return_value=True),patch("workflow_studio.live_ui.compile_live",side_effect=plan):
    root=Path(td).resolve()
    win=StudioWindow(root/"cfg",host_filter="maya");win.show();win.open_graph();app.processEvents()
    graph=win._graph_window;graph.load_value(build("maya-obj",dict(directory=str(root))))
    assert not graph.live_toggle.isChecked()
    click(graph.live_toggle);assert graph.live_toggle.isChecked() and graph.preview().outputs==(root/"untitled_obj.obj",)
    with patch("workflow_studio.live_ui.confirm_plan",return_value=False),patch("workflow_studio.live_ui.execute") as execute:
        click(graph.run_button);execute.assert_not_called()
    with patch("workflow_studio.live_ui.confirm_plan",return_value=True),patch("workflow_studio.live_ui.execute",return_value=(root/"untitled_obj.obj",)) as execute:
        click(graph.run_button);execute.assert_called_once();assert not graph.process.busy
    click(graph.live_toggle);assert not graph.live_toggle.isChecked()
    win.open_quick();app.processEvents();qc=win._quick_window
    qc.shelf.switch("builtin");qc.shelf.search.setText("maya-obj");app.processEvents()
    item=next(qc.shelf.builtin_list.item(i) for i in range(qc.shelf.builtin_list.count()) if not qc.shelf.builtin_list.item(i).isHidden())
    qc.shelf.builtin_list.setCurrentItem(item);app.processEvents()
    qc.params._basic[("output","directory")].setText(str(root))
    assert qc.batch_button.isEnabled()
    click(qc.live_toggle);assert not qc.batch_button.isEnabled()
    assert not qc.params._basic[("source","source")].isEnabled()
    assert qc.preview().outputs==(root/"untitled_obj.obj",)
    with patch("workflow_studio.live_ui.confirm_plan",return_value=True),patch("workflow_studio.live_ui.execute",return_value=(root/"untitled_obj.obj",)) as execute:
        click(qc.run_button);execute.assert_called_once();assert not qc.process.busy
    click(qc.live_toggle);assert qc.batch_button.isEnabled() and qc.params._basic[("source","source")].isEnabled()
    assert win.close()
print("Current scene Qt mode: preview, explicit confirmation, run, return to background PASS")
