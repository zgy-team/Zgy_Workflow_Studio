"""Real StudioWindow→Qt BridgeMonitor→real local authenticated bridge worker.

The host is a synthetic query-only MayaReader (no Maya SDK/FBX exporter).
Blender comparison here is also synthetic; existing native Blender smoke
independently covers real Blender 4.x. Supports the project's Qt5/Qt6 lanes.
"""
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w, QtCore as c
from workflow_studio.editor import StudioWindow
from workflow_studio.templates import build
from workflow_studio.bridge_ui import BridgeMonitor
from workflow_studio.runtime.adapters.maya.bridge import MayaReader
from workflow_studio.runtime.bridge.service import BridgeServer
from workflow_studio.runtime.bridge.protocol import make_snapshot,new_id


class QueryOnlyMaya:
    """Inject existing MayaReader with an exact read-only SDK-shaped surface."""
    def __init__(self):
        self.owner=threading.get_ident()
        self.path=""
        self.dirty=True
        self.frame=-1.5
        self.playback=[-5,5]
        self.fps=24
        self.selection=["|Character|Body"]
        self.reads=0
        self.calls=[]
        host=self
        class MTime:
            kSeconds="seconds"
            def __init__(self,value,unit):
                assert value==1 and unit==self.kSeconds
                host.query("MTime")
            @staticmethod
            def uiUnit():return "ui-frame"
            def asUnits(self,unit):
                assert unit=="ui-frame"
                return host.fps
        class OM:pass
        OM.MTime=MTime
        self.reader=MayaReader(self,OM)

    def query(self,action):
        assert threading.get_ident()==self.owner,"SDK-shaped query off owning thread"
        self.calls.append(action)

    def file(self,**kw):
        assert kw in ({"q":True,"sceneName":True},{"q":True,"modified":True})
        self.query("file")
        return self.path if kw.get("sceneName") else self.dirty

    def currentTime(self,**kw):
        assert kw=={"q":True}
        self.query("currentTime")
        return self.frame

    def playbackOptions(self,**kw):
        assert kw in ({"q":True,"minTime":True},{"q":True,"maxTime":True})
        self.query("playbackOptions")
        return self.playback[0 if kw.get("minTime") else 1]

    def ls(self,**kw):
        assert kw=={"selection":True,"long":True}
        self.query("ls")
        return list(self.selection)

    def snapshot(self):
        self.reads+=1
        return self.reader.read()


def main():
    app=w.QApplication.instance() or w.QApplication([])
    maya=QueryOnlyMaya()
    a=BridgeServer("maya","2024-query-only-fixture",maya.snapshot).start()
    blend={"id":new_id(),"reads":0}
    def blender_snapshot():
        blend["reads"]+=1
        return make_snapshot(blend["id"],"Synthetic Blender","",True,"OBJECT",102,[101,105],30,["Body"])
    b=BridgeServer("blender","5.2-fixture",blender_snapshot).start()
    errors=[]
    old_hook=sys.excepthook
    def hook(kind,value,tb):
        errors.append(str(value));old_hook(kind,value,tb)
    sys.excepthook=hook
    with tempfile.TemporaryDirectory(prefix="studio_maya_frame_projection_") as td:
        win=StudioWindow(td);win.show();win.open_graph()
        graph=win._graph_window
        def set_graph(template,frames=None,directory=None):
            params={"frames":frames}
            if directory is not None:params["directory"]=directory
            graph.load_value(build(template,params))
        def run_modal():
            failure=[]
            def run():
                dialog=app.activeModalWidget()
                try:
                    assert isinstance(dialog,BridgeMonitor)
                    hub=dialog.hub
                    def settle():
                        deadline=time.monotonic()+12
                        while dialog.worker is not None and time.monotonic()<deadline:
                            if a.running:a.pump()
                            if b.running:b.pump()
                            app.processEvents();time.sleep(.01)
                        assert dialog.worker is None,dialog.status.toolTip()
                    def pending(server):
                        deadline=time.monotonic()+3
                        while time.monotonic()<deadline:
                            with server._lock:
                                if server._pending is not None:return
                            time.sleep(.01)
                        raise AssertionError("Expected genuine authenticated pending snapshot")
                    def attach(server):
                        dialog.code.setText(server.pairing.code())
                        dialog.attach_button.click();settle()
                        assert dialog.code.text()==""
                    def selected(host):
                        rows={row["id"]:row for row in hub.list_connections()}
                        matches=[i for i in range(dialog.hosts.count())
                                 if rows.get(dialog.hosts.item(i).data(c.Qt.UserRole),{}).get("host")==host]
                        assert len(matches)==1
                        dialog.hosts.setCurrentRow(matches[0]);app.processEvents()
                    def text():return dialog.snapshot.toPlainText()
                    def check(preview,host="maya"):
                        before=graph.document().document()
                        reads=maya.reads if host=="maya" else blend["reads"]
                        assert dialog.frame_preview_button.isEnabled()
                        dialog.frame_preview_button.click();settle()
                        assert preview in text(),text()
                        assert graph.document().document()==before,"preview changed graph"
                        assert (maya.reads if host=="maya" else blend["reads"])==reads+1,"not one actual fresh snapshot"
                    def reject_graph():
                        before=graph.document().document();reads=maya.reads
                        assert dialog.frame_preview_button.isEnabled()
                        dialog.frame_preview_button.click();settle()
                        assert "FBX 帧范围 · 只读预览" not in text()
                        assert maya.reads==reads and graph.document().document()==before
                    attach(a)
                    assert "Untitled Maya scene" in text() and "|Character|Body" in text()
                    assert not dialog.inspect_button.isEnabled() and not dialog.target_preview_button.isEnabled()
                    check("宿主播放范围：-5 – 5（含首尾，共 11 帧）")
                    assert "0.458 秒" in text() and "不执行" in text()
                    set_graph("maya-fbx",[-8,-8]);check("自定义：-8 – -8（含首尾，共 1 帧）")
                    assert "超出" in text()
                    # Same-range graph changed while true bridge read in flight:
                    # do not publish old result even though effective time is identical.
                    dialog.frame_preview_button.click();pending(a)
                    set_graph("maya-fbx",[-8,-8],"Z:/changed-private-output")
                    settle()
                    assert "画布帧参数已变化" in dialog.status.toolTip()
                    assert "自定义：" not in text()
                    check("自定义：-8 – -8（含首尾，共 1 帧）")
                    # Wrong host/unsupported same DCC do not even query the host.
                    set_graph("blender-fbx",[1,3]);reject_graph()
                    set_graph("maya-selection-fbx",[1,3]);reject_graph()
                    set_graph("maya-fbx")
                    # Actual stale scene/selection and playback changes require explicit refresh.
                    maya.playback=[-2,3]
                    maya.selection=["|Different"]
                    dialog.frame_preview_button.click();settle()
                    assert text()=="" and not dialog.frame_preview_button.isEnabled()
                    assert "重新读取" in dialog.status.toolTip()
                    dialog.refresh_button.click();settle()
                    check("宿主播放范围：-2 – 3（含首尾，共 6 帧）")
                    # Fractional playback readback is displayed, but frame projection must not round.
                    maya.playback=[-2.5,3]
                    dialog.refresh_button.click();settle()
                    reject_graph()
                    assert "不" in dialog.status.toolTip() and "取整" in dialog.status.toolTip()
                    maya.playback=[-2,3]
                    dialog.refresh_button.click();settle()
                    # Independent Blender connection remains scoped and still works.
                    set_graph("blender-fbx",[103,104]);attach(b)
                    check("自定义：103 – 104（含首尾，共 2 帧）","blender")
                    set_graph("blender-fbx",[-1,1]);reads=blend["reads"]
                    dialog.frame_preview_button.click();settle()
                    assert blend["reads"]==reads and "负起始帧" in dialog.status.toolTip()
                    # Actual UI switching clears old projection/binding until deliberate refresh.
                    selected("maya");assert text()=="" and not dialog.frame_preview_button.isEnabled()
                    set_graph("maya-fbx");dialog.refresh_button.click();settle()
                    # True snapshot pending; UI selection changes programmatically as
                    # a concurrent identity transition, no fake host responses.
                    dialog.frame_preview_button.click();pending(a);selected("blender")
                    newer=dialog._current()
                    settle()
                    assert dialog._current()==newer,"late read reset the newer host selection"
                    assert "FBX 帧范围 · 只读预览" not in text(),"old host projection leaked"
                    # Re-select and bind Maya. Complete worker without processing
                    # the queued GUI result, then re-pair exact endpoint for a new ID.
                    selected("maya");dialog.refresh_button.click();settle()
                    old=dialog._current()
                    dialog.frame_preview_button.click();pending(a)
                    deadline=time.monotonic()+6
                    while not dialog.worker.isFinished() and time.monotonic()<deadline:
                        a.pump();time.sleep(.01)
                    assert dialog.worker.isFinished(),"fresh real snapshot did not finish"
                    fresh=hub.attach(a.pairing.code())
                    assert fresh!=old and old not in {r["id"] for r in hub.list_connections()}
                    settle()
                    assert "FBX 帧范围 · 只读预览" not in text(),"retired endpoint receipt rendered"
                    assert not dialog.frame_preview_button.isEnabled()
                    selected("maya");dialog.refresh_button.click();settle()
                    check("宿主播放范围：-2 – 3（含首尾，共 6 帧）")
                    a.stop();dialog.frame_preview_button.click();settle()
                    assert text()=="" and not dialog.frame_preview_button.isEnabled()
                    assert "断开" in dialog.status.toolTip()
                    assert b.running
                    assert not errors,errors
                except BaseException as exc:
                    failure.append(exc)
                finally:
                    if dialog and dialog.worker is not None:
                        # Never leave an actual pending read to hold the modal
                        # window on a failed fixture assertion.
                        deadline=time.monotonic()+12
                        while dialog.worker is not None and time.monotonic()<deadline:
                            if a.running:a.pump()
                            if b.running:b.pump()
                            app.processEvents();time.sleep(.01)
                    if dialog:dialog.close()
            c.QTimer.singleShot(50,run)
            win.open_host_connections()
            if failure:raise failure[0]
        try:
            set_graph("maya-fbx")
            run_modal()
            assert set(maya.calls)=={"file","MTime","currentTime","playbackOptions","ls"}
        finally:
            win.close()
            if a.running:a.stop()
            if b.running:b.stop()
            app.processEvents();sys.excepthook=old_hook
    print("MayaReader query-only synthetic loopback + real Qt frame widget; Blender synthetic regression; no actual Maya/FBX export",w.__name__,flush=True)


if __name__=="__main__":main()
