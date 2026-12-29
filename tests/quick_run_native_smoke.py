"""Actual quick-run UI -> child mayapy -> full FBX receipt (synthetic scene)."""
import os,sys,tempfile,time,hashlib,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c,QtWidgets as w,QtGui as g
from workflow_studio.editor import StudioWindow
from workflow_studio.templates import build
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
MAYA_FIXTURE=r"""
import maya.standalone,sys
maya.standalone.initialize(name="python")
from maya import cmds
cmds.file(new=True,force=True);cmds.currentUnit(time="ntsc")
cmds.polyCube(name="QuickAnimated");cmds.polySphere(name="QuickOther")
cmds.setKeyframe("QuickAnimated",attribute="translateX",time=1001,value=1)
cmds.setKeyframe("QuickAnimated",attribute="translateX",time=1003,value=5)
cmds.playbackOptions(minTime=1001,maxTime=1003,animationStartTime=1001,animationEndTime=1003)
cmds.file(rename=sys.argv[1]);cmds.file(save=True,type="mayaAscii")
maya.standalone.uninitialize()
"""
app=w.QApplication.instance() or w.QApplication([])
font=Path("C:/Windows/Fonts/msyh.ttc")
if font.is_file():
    i=g.QFontDatabase.addApplicationFont(str(font))
    if i>=0:app.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(i)[0],10))
def click(button):QtTest.QTest.mouseClick(button,c.Qt.LeftButton);app.processEvents()
def finish(qc):
    end=time.monotonic()+180
    while qc.process.busy and time.monotonic()<end:app.processEvents();time.sleep(.025)
    app.processEvents();assert not qc.process.busy and qc.process.state=="succeeded",(qc.status.text(),qc.log.toPlainText())
with tempfile.TemporaryDirectory(prefix="studio_quick_native_") as tmp:
    temp=Path(tmp);source=temp/"synthetic.ma";out=temp/"output";out.mkdir();maker=temp/"fixture.py";maker.write_text(MAYA_FIXTURE,encoding="utf-8")
    subprocess.run([sys.executable,str(maker),str(source)],cwd=str(temp),check=True,timeout=120)
    before=hashlib.sha256(source.read_bytes()).hexdigest()
    win=StudioWindow(temp/"cfg",host_filter="maya");win.resize(1200,720);win.show();win.open_quick();app.processEvents()
    qc=win._quick_window
    assert qc.builtin_id=="maya-fbx" and qc.run_button.isEnabled() and qc.list.count()==0
    assert qc.executables["maya"].text()
    click(qc.run_button);assert not qc.process.busy and "请选择有效" in qc.status.text()
    qc.params._basic[("source","source")].setText(str(source));qc.params._basic[("output","directory")].setText(str(out))
    click(qc.preview_button);assert "预检通过" in qc.status.text(),qc.status.text()
    click(qc.run_button);assert qc.process.busy;finish(qc)
    assert (out/"synthetic_fbx.fbx").is_file() and not qc.library.list()[0]
    assert hashlib.sha256(source.read_bytes()).hexdigest()==before
    # Saved snapshot can be reused with a per-run different output name.
    saved=qc.library.save(build("maya-fbx",dict(source=str(source),directory=str(out))))
    qc.refresh(saved.ident);app.processEvents();assert qc.selected_id==saved.ident
    original=qc.library.load(saved.ident).digest
    click(qc.run_button);assert not qc.process.busy and "输出已存在" in qc.status.text()
    qc.params._basic[("output","name")].setText("repeat")
    click(qc.run_button);finish(qc)
    assert (out/"repeat_fbx.fbx").is_file() and qc.library.load(saved.ident).digest==original
    assert hashlib.sha256(source.read_bytes()).hexdigest()==before
    snapshot=os.environ.get("STUDIO_QUICK_SNAPSHOT")
    if snapshot:
        qc.log_toggle.setChecked(False);app.processEvents();win.grab().save(str(Path(snapshot)/("quick-"+w.__name__.split(".")[0]+".png")))
    # Same workspace: run from the new canvas toolbar, and confirm visible
    # per-node completion states rather than relying on a console only.
    win.open_graph();app.processEvents();graph=win._graph_window
    raw=build("maya-fbx",dict(source=str(source),directory=str(out))).document()
    for node in raw["nodes"]:
        if node["id"]=="output":node["params"]["name"]="canvas"
    from workflow_studio.graph import GraphWorkflow
    graph.load_value(GraphWorkflow.parse(raw));graph.executables["maya"].setText(sys.executable)
    click(graph.run_button);assert graph.process.busy
    end=time.monotonic()+180
    while graph.process.busy and time.monotonic()<end:app.processEvents();time.sleep(.025)
    assert graph.process.state=="succeeded" and (out/"canvas_fbx.fbx").is_file()
    assert any(item.runtime_state=="succeeded" for item in graph.scene.items_by_id.values())
    assert hashlib.sha256(source.read_bytes()).hexdigest()==before
    assert win.close();app.processEvents()
print("QUICK RUN NATIVE: builtin, saved override and canvas executed via visible Run button, fail-closed missing input/collision, original preserved",w.__name__)
