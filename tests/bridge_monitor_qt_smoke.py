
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
    a=BridgeServer("maya","2024",lambda:make_snapshot(new_id(),"Synthetic Maya","",True,"maya",1002,[1001,1005],30,["|Body"])).start()
    b=BridgeServer("blender","5.2",lambda:make_snapshot(new_id(),"Synthetic Blender","",True,"OBJECT",102,[101,105],30,["Body"])).start()
    win=StudioWindow(td);win.resize(1100,760);win.show();app.processEvents()
    hub=ConnectionHub();dialog=BridgeMonitor(hub,win);dialog.show();app.processEvents()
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
    dialog.hosts.setCurrentRow(0);app.processEvents();assert dialog.snapshot.toPlainText()==""
    dialog.refresh_button.click();wait();assert "Maya" in dialog.snapshot.toPlainText() and "|Body" in dialog.snapshot.toPlainText()
    if snap:dialog.grab().save(str(Path(snap)/("bridge-monitor-"+w.__name__.split(".")[0]+".png")))
    a.stop();dialog.refresh_button.click();wait();assert dialog.snapshot.toPlainText()=="" and "断开" in dialog.status.toolTip()
    dialog.disconnect_button.click();app.processEvents();assert dialog.hosts.count()==1
    assert b.running and len(hub.list_connections())==1
    dialog.close();hub.close();b.stop();win.close();app.processEvents()
    assert not errors,errors
print("BRIDGE Qt monitor: two local connections, exact snapshot, password cleared, stale state cleared, disconnect PASS",w.__name__,flush=True)
