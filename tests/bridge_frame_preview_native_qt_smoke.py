"""Real independent Qt graph menu → paired synthetic Blender background session."""
import os
import sys
import subprocess
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w, QtCore as c
from workflow_studio.editor import StudioWindow
from workflow_studio.templates import build
from workflow_studio.bridge_ui import BridgeMonitor
from bridge_native_smoke import wait_for


def main():
    blender=os.environ.get("ZGY_TEST_BLENDER")
    if not blender:raise SystemExit("Set ZGY_TEST_BLENDER to Blender")
    app=w.QApplication.instance() or w.QApplication([])
    with tempfile.TemporaryDirectory(prefix="studio_frame_preview_") as td:
        root=Path(td);win=StudioWindow(str(root/"studio"));win.show();win.open_graph()
        graph=win._graph_window
        def use_monitor(check):
            errors=[]
            def run():
                dialog=app.activeModalWidget()
                try:
                    assert isinstance(dialog,BridgeMonitor)
                    def wait():
                        deadline=time.monotonic()+15
                        while dialog.worker is not None and time.monotonic()<deadline:
                            app.processEvents();time.sleep(.01)
                        assert dialog.worker is None
                    check(dialog,wait)
                except BaseException as exc:
                    errors.append(exc)
                finally:
                    if dialog:dialog.close()
            c.QTimer.singleShot(50,run)
            win.open_host_connections()
            if errors:raise errors[0]
        graph.load_value(build("blender-fbx"))
        before=graph.document().document()
        with (root/"blender.log").open("wb") as log:
            proc=subprocess.Popen([blender,"-b","--factory-startup","--disable-autoexec","--python-exit-code","17",
                "--python",str(ROOT/"tests/bridge_native_host_fixture.py"),"--","blender",td],
                cwd=td,env=dict(os.environ,BLENDER_USER_CONFIG=str(root/"blender_config")),stdout=log,stderr=subprocess.STDOUT)
            try:
                wait_for(root/"ready",proc)
                def first(dialog,wait):
                    dialog.code.setText((root/"ready").read_text(encoding="ascii"));(root/"ready").unlink()
                    dialog.attach_button.click();wait()
                    assert dialog.frame_preview_button.isVisible() and dialog.frame_preview_button.isEnabled()
                    dialog.frame_preview_button.click();wait()
                    assert "宿主播放范围：101 – 105（含首尾，共 5 帧）" in dialog.snapshot.toPlainText()
                use_monitor(first)
                assert graph.document().document()==before
                graph.load_value(build("blender-fbx",{"frames":[100,102]}))
                before=graph.document().document()
                def custom(dialog,wait):
                    dialog.refresh_button.click();wait()
                    dialog.frame_preview_button.click();wait()
                    text=dialog.snapshot.toPlainText()
                    assert "自定义：100 – 102（含首尾，共 3 帧）" in text and "超出" in text
                    (root/"change").touch();wait_for(root/"changed",proc)
                    dialog.frame_preview_button.click();wait()
                    assert dialog.snapshot.toPlainText()=="" and not dialog.frame_preview_button.isEnabled()
                    assert "重新读取" in dialog.status.toolTip()
                    dialog.refresh_button.click();wait()
                    dialog.frame_preview_button.click();wait()
                    assert "BridgeNext" in dialog.snapshot.toPlainText() and "自定义：100 – 102" in dialog.snapshot.toPlainText()
                use_monitor(custom)
                assert graph.document().document()==before
                def changed_graph(dialog,wait):
                    dialog.refresh_button.click();wait()
                    dialog.frame_preview_button.click()
                    # Simulate a UI-side graph replacement while the read is in flight.
                    graph.load_value(build("blender-fbx",{"frames":[112,113]}))
                    wait()
                    assert "画布帧参数已变化" in dialog.status.toolTip()
                    assert "自定义：" not in dialog.snapshot.toPlainText()
                    dialog.frame_preview_button.click();wait()
                    assert "自定义：112 – 113" in dialog.snapshot.toPlainText()
                use_monitor(changed_graph)
                (root/"stop").touch();assert proc.wait(timeout=40)==0
            finally:
                win.close();app.processEvents()
                (root/"stop").touch()
                if proc.poll() is None:
                    try:proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
        assert "main-thread fixture unchanged: blender" in (root/"blender.log").read_text(errors="replace")
    print("Qt graph + real Blender: wired scene/custom FBX frames, stale reject/refresh; graph and scene unchanged PASS")


if __name__=="__main__":main()
