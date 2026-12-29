"""Generic UI Kit activation is offline-safe, process-bound and independent of module data."""
import os,sys,tempfile,json,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from workflow_studio.kit_bootstrap import trusted_updater,cache_directory,BUNDLED
u=trusted_updater()
from zgy_ui.qt import QtWidgets as w
from workflow_studio.kit_manager import KitManager
app=w.QApplication.instance() or w.QApplication([])
with tempfile.TemporaryDirectory() as td:
    config=Path(td);sentinel=config/"modules.json";sentinel.write_bytes(b"unchanged")
    dialog=KitManager(config);dialog.show();app.processEvents()
    assert not cache_directory(config).exists()
    def wait():
        until=time.monotonic()+70
        while dialog.worker is not None and time.monotonic()<until:app.processEvents();time.sleep(.02)
        assert dialog.worker is None,dialog.info.text()
    dialog.check_release();wait();assert dialog.candidate,dialog.info.text()
    dialog.stage_release();wait();assert dialog.staged,dialog.info.text()
    dialog.activate_release();assert dialog.store.pointer()["active"]==dialog.staged
    selected=Path(dialog.store.selected()).resolve()
    code="import sys,json;sys.path.insert(0,sys.argv[1]);from workflow_studio.kit_bootstrap import prepare_kit;choice=prepare_kit(sys.argv[2]);import zgy_ui,zgy_ui.widgets;print(json.dumps({'source':choice['source'],'file':zgy_ui.__file__,'version':zgy_ui.__version__,'bytecode':sys.dont_write_bytecode}))"
    env=os.environ.copy();env.pop("PYTHONDONTWRITEBYTECODE",None)
    def probe():
        result=subprocess.check_output([sys.executable,"-c",code,str(ROOT),str(config)],env=env,cwd=str(config))
        return json.loads(result.decode().splitlines()[-1])
    result=probe();assert result["source"]=="cache" and Path(result["file"]).resolve().parent==selected
    assert result["bytecode"] is False and not list(selected.rglob("__pycache__"))
    assert sentinel.read_bytes()==b"unchanged"
    dialog.rollback(True);assert dialog.store.pointer()["active"] is None
    result=probe();assert result["source"]=="bundled" and Path(result["file"]).resolve().parent==BUNDLED
    dialog.close()
print("Generic Studio Kit: anonymous check, download, verify, restart selection without bytecode, rollback and module config preservation OK",flush=True)
