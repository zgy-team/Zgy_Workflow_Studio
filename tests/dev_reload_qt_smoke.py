"""Verify targeted teardown/reload, unchanged Kit and refusal while busy."""
import importlib,sys,tempfile,os
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
import zgy_ui
import reload_workflow_studio as dev
import workflow_studio.qt_host as host
from workflow_studio.version import __version__
app=w.QApplication.instance() or w.QApplication([])
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
errors=[];sys.excepthook=lambda typ,value,tb:errors.append(str(value))
def popup_canvas(window):
    window.open_graph();graph=window._graph_window
    graph.view.viewport().setMouseTracking(True)
    if not graph.nodes:
        graph.add_module("builtin.maya.scene.source@1.0.0",c.QPointF(0,0))
        graph.add_module("builtin.context.output@1.0.0",c.QPointF(310,0))
    graph.fit();app.processEvents()
    vp=graph.view.viewport();ids={v["ref"]:k for k,v in graph.nodes.items()}
    a=graph.scene.items_by_id[ids["builtin.maya.scene.source@1.0.0"]].outs["scene"]
    b=graph.scene.items_by_id[ids["builtin.context.output@1.0.0"]].ins["scene"]
    for _ in range(8):
        window.theme_box.showPopup();app.processEvents()
        QtTest.QTest.mouseClick(vp,c.Qt.LeftButton,c.Qt.NoModifier,c.QPoint(4,4))
        window.theme_box.hidePopup();app.processEvents()
        x=graph.view.mapFromScene(a.scenePos());y=graph.view.mapFromScene(b.scenePos())
        QtTest.QTest.mousePress(vp,c.Qt.LeftButton,c.Qt.NoModifier,x)
        QtTest.QTest.mouseMove(vp,y);QtTest.QTest.mouseRelease(vp,c.Qt.LeftButton,c.Qt.NoModifier,y);app.processEvents()
        assert graph.scene.pending is None and len(graph.edges)==1
        window.theme_box.showPopup();app.processEvents();window.theme_box.hidePopup();app.processEvents()
    assert not errors,errors
with tempfile.TemporaryDirectory(prefix="zgy_dev_reload_") as td:
    parent=w.QMainWindow()
    first=host.show_studio(parent,td,host="maya")
    first.open_graph();first.open_module();first.open_quick()
    first.open_graph();first._graph_window.name.setText("重载前草稿")
    popup_canvas(first)
    first.process.plan=object()
    try:dev.reload_core(ROOT,lambda:None,td)
    except RuntimeError as exc:assert "关闭" in str(exc)
    else:raise AssertionError("Reload allowed while workflow running")
    assert sys.modules["workflow_studio.qt_host"] is host and host._WINDOW is first
    first.process.plan=None
    with patch.object(dev,"_version",return_value="different-kit"):
        try:dev.reload_core(ROOT,lambda:None,td)
        except RuntimeError as exc:assert "UI Kit" in str(exc)
        else:raise AssertionError("Reload allowed changed Kit")
    assert sys.modules["workflow_studio.qt_host"] is host and host._WINDOW is first
    kit=zgy_ui
    second=dev.reload_core(ROOT,lambda:importlib.import_module("workflow_studio.qt_host").show_studio(parent,td,host="maya"),td)
    assert sys.modules["zgy_ui"] is kit
    assert sys.modules["workflow_studio.qt_host"] is not host
    assert type(second) is not type(first)
    second.open_graph();assert second._graph_window.name.text()=="重载前草稿"
    popup_canvas(second)
    assert second.close();c.QCoreApplication.sendPostedEvents(None,c.QEvent.DeferredDelete);app.processEvents()
    # Another install path is rejected without changing any loaded modules.
    loaded=sys.modules["workflow_studio"]
    try:dev.reload_core(Path(td)/"elsewhere",lambda:None,td)
    except RuntimeError as exc:assert "不同目录" in str(exc)
    else:raise AssertionError("Reload allowed a different folder")
    assert sys.modules["workflow_studio"] is loaded
print("DEV RELOAD: running task refused, window destroyed, fresh core classes, Kit retained, draft restored, 16 popup/drag/reopen cycles",__version__)


# A second isolated installation simulates a git pull in one live interpreter.
# Preserve source timestamp and byte length to exercise stale-pyc prevention.
import shutil,subprocess
with tempfile.TemporaryDirectory(prefix="zgy_dev_revision_") as temp:
    target=Path(temp)/"install";target.mkdir()
    for package in ("workflow_studio","zgy_ui"):
        shutil.copytree(ROOT/package,target/package,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    for f in ("reload_workflow_studio.py","maya_workflow_studio.py"):
        shutil.copy2(ROOT/f,target/f)
    code=r"""
import os,re,sys,importlib
from pathlib import Path
root=Path(sys.argv[1]);sys.path.insert(0,str(root))
from zgy_ui.qt import QtCore as c,QtWidgets as w
import zgy_ui,workflow_studio.version as version,reload_workflow_studio as dev
import workflow_studio.qt_host as host
app=w.QApplication([]);parent=w.QMainWindow();config=root/"temporary_config"
window=host.show_studio(parent,config,host="maya")
old=version.__version__
new=re.sub(r"\d(?=-dev$)",lambda x:"1" if x.group()=="0" else "0",old)
assert old!=new and len(new)==len(old)
file=root/"workflow_studio"/"version.py";st=file.stat();source=file.read_bytes()
file.write_bytes(source.replace(old.encode(),new.encode()));os.utime(file,ns=(st.st_atime_ns,st.st_mtime_ns))
kit=zgy_ui
reopened=dev.reload_core(root,lambda:importlib.import_module("workflow_studio.qt_host").show_studio(parent,config,host="maya"),config)
assert importlib.import_module("workflow_studio.version").__version__==new
assert sys.modules["zgy_ui"] is kit and type(reopened) is not type(window)
assert reopened.close()
print("LIVE SOURCE REVISION",old,"->",new,"same process / same Kit")
"""
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="0")
    subprocess.run([sys.executable,"-c",code,str(target)],cwd=target,env=env,check=True,timeout=60)
