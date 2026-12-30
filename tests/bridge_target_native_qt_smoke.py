"""Actual standalone Qt graph → native Blender paired object qualification."""
import os,sys,subprocess,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c
from workflow_studio.editor import StudioWindow
from workflow_studio.templates import build
from workflow_studio.bridge_ui import BridgeMonitor
from bridge_native_smoke import wait_for


def main():
    blender=os.environ.get("ZGY_TEST_BLENDER")
    if not blender:raise SystemExit("Set ZGY_TEST_BLENDER")
    app=w.QApplication.instance() or w.QApplication([])
    with tempfile.TemporaryDirectory(prefix="studio_target_check_") as td:
        root=Path(td);win=StudioWindow(str(root/"studio"));win.show();win.open_graph();graph=win._graph_window
        names=["BridgeBody","HiddenMesh","LockedMesh","Camera","OutsideLayer","bridgebody"]
        graph.load_value(build("blender-obj",{"targets":names}))
        before=graph.document().document()
        errors=[]
        def check(dialog,wait):
            dialog.code.setText((root/"ready").read_text(encoding="ascii"));(root/"ready").unlink()
            dialog.attach_button.click();wait()
            assert dialog.target_preview_button.isEnabled()
            dialog.target_preview_button.click();wait();text=dialog.snapshot.toPlainText()
            for expected in ["通过 1/6","BridgeBody：通过","HiddenMesh：不可见","LockedMesh：禁止选择",
                             "Camera：OBJ 仅支持网格对象","OutsideLayer：当前视图层不存在","bridgebody：当前视图层不存在"]:
                assert expected in text,(expected,text)
            # Visibility can change without snapshot summary changing. Ask again,
            # do not reuse previously returned status or treat it as a geometry revision.
            (root/"unhide").touch();wait_for(root/"unhidden",proc)
            old=dialog._snapshot_binding
            dialog.target_preview_button.click();wait()
            assert old==dialog._snapshot_binding and "HiddenMesh：通过" in dialog.snapshot.toPlainText()
            assert graph.document().document()==before
            graph.load_value(build("blender-fbx",{"targets":["Camera"]}))
            dialog.target_preview_button.click()
            graph.load_value(build("blender-fbx"))
            wait()
            assert "画布对象参数已变化" in dialog.status.toolTip() and "Camera：通过" not in dialog.snapshot.toPlainText()
            dialog.target_preview_button.click();wait()
            assert "当前选择 · 通过 1/1" in dialog.snapshot.toPlainText()
            assert "BridgeBody：通过" in dialog.snapshot.toPlainText()
            graph.load_value(build("blender-fbx",{"targets":["Camera"]}))
            dialog.target_preview_button.click();wait()
            assert "Camera：通过" in dialog.snapshot.toPlainText() # FBX not mesh-only
            (root/"change").touch();wait_for(root/"changed",proc)
            dialog.target_preview_button.click();wait()
            assert not dialog.snapshot.toPlainText() and not dialog.target_preview_button.isEnabled()
            dialog.refresh_button.click();wait()
            dialog.target_preview_button.click();wait()
            assert "BridgeNext" in dialog.snapshot.toPlainText() and "Camera：通过" in dialog.snapshot.toPlainText()
        def callback():
            dialog=app.activeModalWidget()
            try:
                assert isinstance(dialog,BridgeMonitor)
                def wait():
                    deadline=time.monotonic()+15
                    while dialog.worker is not None and time.monotonic()<deadline:
                        app.processEvents();time.sleep(.01)
                    assert dialog.worker is None
                check(dialog,wait)
            except BaseException as exc:errors.append(exc)
            finally:
                if dialog:dialog.close()
        with (root/"blender.log").open("wb") as log:
            proc=subprocess.Popen([blender,"-b","--factory-startup","--disable-autoexec","--python-exit-code","17",
                 "--python",str(ROOT/"tests/bridge_native_host_fixture.py"),"--","blender",td,"targets"],
                cwd=td,env=dict(os.environ,BLENDER_USER_CONFIG=str(root/"blender_config")),stdout=log,stderr=subprocess.STDOUT)
            try:
                wait_for(root/"ready",proc)
                c.QTimer.singleShot(50,callback);win.open_host_connections()
                if errors:raise errors[0]
                (root/"stop").touch();assert proc.wait(timeout=40)==0
            finally:
                win.close();app.processEvents();(root/"stop").touch()
                if proc.poll() is None:
                    try:proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
        assert "main-thread fixture unchanged: blender" in (root/"blender.log").read_text(errors="replace")
    print("Qt graph → actual Blender: hidden/unselectable/camera/missing/exact selection, eligibility refresh, graph/scene stale reject, untouched fixture PASS")

if __name__=="__main__":main()
