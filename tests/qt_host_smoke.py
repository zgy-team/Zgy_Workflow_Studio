"""Verify Qt host ownership without opening production Maya."""
import os,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c, QtWidgets as w
from workflow_studio.qt_host import show_studio
app=w.QApplication.instance() or w.QApplication([])
with tempfile.TemporaryDirectory() as td:
    parent=w.QMainWindow()
    first=show_studio(parent,td)
    assert first.parentWidget() is parent and first.isWindow()
    assert show_studio(parent,td) is first
    assert w.QApplication.instance() is app
    first.close();app.sendPostedEvents(None,c.QEvent.DeferredDelete);app.processEvents()
    second=show_studio(parent,td)
    assert second is not first and second.parentWidget() is parent
    second.close();app.sendPostedEvents(None,c.QEvent.DeferredDelete)
    assert w.QApplication.instance() is app
    maya=show_studio(parent,td,host="maya")
    maya.add_module("builtin.scene.source@1.0.0",0)
    ident=maya.flow.item(0).data(c.Qt.UserRole)
    maya.change(ident,"host","blender")
    try:maya.document()
    except ValueError as exc:assert "only executes maya" in str(exc)
    else:raise AssertionError("Maya embedded accepted Blender source")
    maya.close();app.sendPostedEvents(None,c.QEvent.DeferredDelete)
print("QT EXISTING APP / MODELLESS PARENT / SINGLETON / REOPEN OK",flush=True)
