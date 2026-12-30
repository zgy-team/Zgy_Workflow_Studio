"""Actual Qt client to standalone synthetic Blender host. No production scenes.

Run with ZGY_TEST_BLENDER pointing to Blender and a supported PySide binding.
The host uses background native bpy and explicit main-thread pump; this does
not claim the interactive Blender GUI or native Tauri client is tested.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w
from workflow_studio.bridge_ui import BridgeMonitor
from workflow_studio.runtime.bridge.connections import ConnectionHub
from bridge_native_smoke import wait_for

def main():
    blender=os.environ.get("ZGY_TEST_BLENDER")
    if not blender:raise SystemExit("Set ZGY_TEST_BLENDER to the Blender executable")
    app=w.QApplication.instance() or w.QApplication([])
    errors=[];old_hook=sys.excepthook
    def hook(t,v,tb):
        errors.append(str(v));old_hook(t,v,tb)
    sys.excepthook=hook
    try:
        with tempfile.TemporaryDirectory(prefix="studio_live_report_qt_") as folder:
            root=Path(folder);hub=ConnectionHub();dialog=BridgeMonitor(hub)
            log=root/"native.log";env=dict(os.environ,BLENDER_USER_CONFIG=str(root/"blender_config"),PYTHONIOENCODING="utf8")
            dialog.show();app.processEvents()
            with log.open("wb") as output:
                proc=subprocess.Popen([blender,"-b","--factory-startup","--disable-autoexec","--python-exit-code","17",
                    "--python",str(ROOT/"tests/bridge_native_host_fixture.py"),"--","blender",str(root)],
                    cwd=str(root),env=env,stdout=output,stderr=subprocess.STDOUT)
                def wait_worker():
                    deadline=time.monotonic()+15
                    while dialog.worker is not None and time.monotonic()<deadline:
                        app.processEvents();time.sleep(.01)
                    assert dialog.worker is None,dialog.status.toolTip()
                    app.processEvents()
                try:
                    wait_for(root/"ready",proc)
                    dialog.code.setText((root/"ready").read_text(encoding="ascii"));(root/"ready").unlink()
                    dialog.attach_button.click();wait_worker()
                    assert dialog.code.text()=="" and dialog.inspect_button.isEnabled()
                    assert "BridgeBody" in dialog.snapshot.toPlainText()
                    dialog.inspect_button.click();wait_worker()
                    assert "网格对象：2" in dialog.snapshot.toPlainText() and "相机：0" in dialog.snapshot.toPlainText()
                    (root/"change").touch();wait_for(root/"changed",proc)
                    dialog.inspect_button.click();wait_worker()
                    assert dialog.snapshot.toPlainText()=="" and not dialog.inspect_button.isEnabled()
                    assert "重新读取" in dialog.status.toolTip()
                    dialog.refresh_button.click();wait_worker();assert "BridgeNext" in dialog.snapshot.toPlainText()
                    dialog.inspect_button.click();wait_worker()
                    text=dialog.snapshot.toPlainText()
                    assert "网格对象：2" in text and "111" in text and "115" in text,text
                    (root/"stop").touch();assert proc.wait(timeout=40)==0
                    dialog.refresh_button.click();wait_worker()
                    assert not dialog.inspect_button.isEnabled() and not dialog.snapshot.toPlainText()
                finally:
                    if dialog.worker is not None:wait_worker()
                    dialog.close();hub.close();(root/"stop").touch()
                    if proc.poll() is None:
                        try:proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
                    app.processEvents()
            assert "main-thread fixture unchanged: blender" in log.read_text(encoding="utf8",errors="replace")
            assert not errors,errors
            print("Actual Qt → paired Blender scene inspection, stale scene rejection, refresh, disconnect and untouched fixture PASS")
    finally:
        sys.excepthook=old_hook

if __name__=="__main__":main()
