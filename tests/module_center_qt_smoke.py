"""Isolated real Qt module center; local fixture stands in for HTTP."""
import tempfile,time,sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c
from workflow_studio.editor import StudioWindow
from workflow_studio.module_center import ModuleCenter
from workflow_studio.registry import CatalogClient
app=w.QApplication.instance() or w.QApplication([])
def wait(dialog):
    until=time.monotonic()+10
    while dialog.worker is not None and time.monotonic()<until:
        app.processEvents();time.sleep(.01)
    assert dialog.worker is None
with tempfile.TemporaryDirectory() as td:
    win=StudioWindow(td,host_filter="maya");calls=[]
    def fetch(path,limit):calls.append(path);return (ROOT/"registry"/path).read_bytes()
    dialog=ModuleCenter(win,CatalogClient(fetch))
    assert not calls and dialog.list.count()==0
    dialog.show();dialog.refresh();wait(dialog)
    assert dialog.list.count()==2
    assert all(dialog.list.item(i).data(c.Qt.UserRole).startswith("zgy.maya.") for i in range(2))
    dialog.list.setCurrentRow(1);dialog.install_selected();wait(dialog)
    installed=win.library.load()
    assert len(installed)==1 and installed[0]["module_id"].startswith("zgy.maya.")
    win.modules=installed;win.refresh_shelf()
    assert all("blender" not in win.registry().dcc_tags(win.shelf.item(i).data(c.Qt.UserRole)) for i in range(win.shelf.count()))
    dialog.close();win.close();app.processEvents()
print("QT MODULE CENTER ASYNC / DCC FILTER / PINNED INSTALL OK",flush=True)
