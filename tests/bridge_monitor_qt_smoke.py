
"""Independent Qt monitor uses the same pure read bridge as future Web UI."""
import os,sys,time,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c,QtWidgets as w,QtGui as g
from workflow_studio.runtime.bridge.protocol import make_snapshot,new_id
from workflow_studio.runtime.bridge.service import BridgeServer
from workflow_studio.runtime.bridge.connections import ConnectionHub
from workflow_studio.bridge_ui import BridgeMonitor
from workflow_studio.editor import StudioWindow
from workflow_studio.templates import build
app=w.QApplication.instance() or w.QApplication([])
snap=os.environ.get("STUDIO_BRIDGE_SNAPSHOT")
if snap:
    font=Path("C:/Windows/Fonts/msyh.ttc")
    if font.is_file():
        i=g.QFontDatabase.addApplicationFont(str(font))
        if i>=0:app.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(i)[0],10))
errors=[];old=sys.excepthook
def hook(t,v,tb):errors.append(str(v));old(t,v,tb)
sys.excepthook=hook
with tempfile.TemporaryDirectory() as td:
    maya_state={"scene":new_id()}
    a=BridgeServer("maya","2024",lambda:make_snapshot(maya_state["scene"],"Synthetic Maya","",True,"maya",1002,[1001,1005],30,["|Body"])).start()
    state={"scene":new_id(),"meshes":3,"calls":0}
    def snapshot_blender():
        return make_snapshot(state["scene"],"Synthetic Blender","",True,"OBJECT",102,[101,105],30,["Body"])
    def inspect_blender():
        state["calls"]+=1
        return dict(meshes=state["meshes"],cameras=0,armatures=1,libraries=0,fps=30.0,playback=[101.0,105.0])
    def target_blender(checks):
        return [dict(row,status="eligible" if row["name"]=="Body" else "missing") for row in checks]
    b=BridgeServer("blender","5.2",snapshot_blender,inspector=inspect_blender,target_checker=target_blender).start()
    win=StudioWindow(td);win.resize(1100,760);win.show();app.processEvents()
    graph=build("blender-fbx",{"frames":[103,104]})
    hub=ConnectionHub();dialog=BridgeMonitor(hub,win,graph_provider=lambda:graph);dialog.show();app.processEvents()
    def wait():
        until=time.monotonic()+10
        while dialog.worker is not None and time.monotonic()<until:
            a.pump();b.pump();app.processEvents();time.sleep(.01)
        assert dialog.worker is None,dialog.status.text()
    for host in (a,b):
        dialog.code.setText(host.pairing.code());dialog.attach_button.click();wait()
        assert host.host in {x["host"] for x in hub.list_connections()}
        assert dialog.code.text()=="" and "Body" in dialog.snapshot.toPlainText()
    assert dialog.hosts.count()==2 and "Blender" in dialog.snapshot.toPlainText()
    assert dialog.frame_preview_button.isEnabled()
    dialog.frame_preview_button.click();wait()
    assert "自定义：103 – 104（含首尾，共 2 帧）" in dialog.snapshot.toPlainText()
    assert dialog.target_preview_button.isEnabled()
    dialog.target_preview_button.click();wait()
    assert "当前选择 · 通过 1/1" in dialog.snapshot.toPlainText()
    assert "Body：通过" in dialog.snapshot.toPlainText()
    assert dialog.inspect_button.isEnabled() and state["calls"]==0
    dialog.inspect_button.click();wait()
    text=dialog.snapshot.toPlainText()
    assert "网格对象：3" in text and "相机：0" in text and "骨架：1" in text and state["calls"]==1,text
    # Switch host scene outside the monitor. Old identity must fail, clear the
    # previously displayed report and require a deliberate new snapshot.
    state["scene"]=new_id();state["meshes"]=7
    dialog.inspect_button.click();wait()
    assert state["calls"]==1 and dialog.snapshot.toPlainText()=="" and not dialog.inspect_button.isEnabled()
    assert "重新读取" in dialog.status.toolTip()
    dialog.refresh_button.click();wait();assert dialog.inspect_button.isEnabled()
    dialog.inspect_button.click();wait()
    text=dialog.snapshot.toPlainText()
    assert "网格对象：7" in text and state["calls"]==2,text
    dialog.hosts.setCurrentRow(0);app.processEvents();assert dialog.snapshot.toPlainText()=="" and not dialog.inspect_button.isEnabled()
    dialog.refresh_button.click();wait();assert "Maya" in dialog.snapshot.toPlainText() and "|Body" in dialog.snapshot.toPlainText() and not dialog.inspect_button.isEnabled()
    assert dialog.frame_preview_button.isEnabled() and not dialog.target_preview_button.isEnabled()
    dialog.frame_preview_button.click();wait();assert "宿主不一致" in dialog.status.toolTip()
    assert "自定义：" not in dialog.snapshot.toPlainText()
    graph=build("maya-fbx",{"frames":[-2,3]})
    dialog.frame_preview_button.click();wait()
    assert "自定义：-2 – 3（含首尾，共 6 帧）" in dialog.snapshot.toPlainText()
    assert not dialog.inspect_button.isEnabled() and not dialog.target_preview_button.isEnabled()
    maya_state["scene"]=new_id();dialog.frame_preview_button.click();wait()
    assert dialog.snapshot.toPlainText()=="" and not dialog.frame_preview_button.isEnabled()
    dialog.refresh_button.click();wait();dialog.frame_preview_button.click();wait()
    assert "自定义：-2 – 3（含首尾，共 6 帧）" in dialog.snapshot.toPlainText()
    if snap:dialog.grab().save(str(Path(snap)/("bridge-monitor-"+w.__name__.split(".")[0]+".png")))
    a.stop();dialog.refresh_button.click();wait();assert dialog.snapshot.toPlainText()=="" and "断开" in dialog.status.toolTip()
    dialog.disconnect_button.click();app.processEvents();assert dialog.hosts.count()==1
    assert b.running and len(hub.list_connections())==1
    dialog.close();hub.close();b.stop();win.close();app.processEvents()
    assert not errors,errors
print("BRIDGE Qt monitor: two local connections, exact snapshot and explicit scene report, no stale report or unadvertised inspection, password cleared, disconnect PASS",w.__name__,flush=True)
