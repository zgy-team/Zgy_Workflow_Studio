"""Real Qt modal lifecycle regression, including native QDialog.done(int)."""
import os,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c,QtWidgets as w
from workflow_studio.editor import StudioWindow
from workflow_studio.module_center import ModuleCenter
from workflow_studio.registry import CatalogClient
from workflow_studio.model import ValidationError
app=w.QApplication.instance() or w.QApplication([])
errors=[]
sys.excepthook=lambda t,v,tb:errors.append(repr(v))
def show_modal(window,dialog,how,offline=False,install=False):
    state={}
    start=time.monotonic()
    def begin():
        assert dialog.isVisible()
        dialog.check.click()
        c.QTimer.singleShot(10,ready)
    def ready():
        try:
            if time.monotonic()-start>10:raise AssertionError("worker did not finish")
            if dialog.worker is not None:
                c.QTimer.singleShot(10,ready);return
            assert "done" not in vars(dialog), "QDialog native method shadowed"
            assert dialog.close_btn.isEnabled()
            if offline:
                assert "fixture offline" in dialog.info.text()
                assert dialog.list.count()==0
            else:
                assert dialog.list.count()==3
                if install and not state.get("install_started"):
                    state["install_started"]=True
                    dialog.list.setCurrentRow(0)
                    dialog.install.click()
                    c.QTimer.singleShot(10,ready);return
                if install:assert len(window.library.load())==1
            state["count"]=dialog.list.count()
            if how=="button":dialog.close_btn.click()
            elif how=="x":assert dialog.close()
            elif how=="escape":
                if c.__name__.startswith("PySide2"):
                    from PySide2.QtTest import QTest
                else:
                    from PySide6.QtTest import QTest
                QTest.keyClick(dialog,c.Qt.Key_Escape)
            else:raise AssertionError(how)
            assert not dialog.isVisible(), "modal remains visible"
            assert dialog.list.count()==state["count"],"close unexpectedly refreshed list"
            state["ok"]=True
        except Exception as exc:
            errors.append(repr(exc))
            # Leave modal loop on failure without calling a possibly shadowed hook.
            if "done" in vars(dialog):del dialog.done
            w.QDialog.done(dialog,0)
    c.QTimer.singleShot(0,begin)
    (getattr(dialog,"exec",None) or dialog.exec_)()
    assert state.get("ok"),errors
    assert dialog.worker is None and not dialog.isVisible()
    assert not errors,errors
def local_fetch(path,limit):
    return (ROOT/"registry"/path).read_bytes()
def offline_fetch(path,limit):
    raise ValidationError("fixture offline")
with tempfile.TemporaryDirectory() as td:
    window=StudioWindow(td,host_filter="maya")
    for how in ("button","x","escape"):
        show_modal(window,ModuleCenter(window,CatalogClient(local_fetch)),how,install=how=="button")
        show_modal(window,ModuleCenter(window,CatalogClient(offline_fetch)),how,offline=True)
    window.close()
    app.processEvents()
print("QT MODULE CENTER 6 MODAL CLOSE PATHS / INSTALL / OFFLINE OK",flush=True)
