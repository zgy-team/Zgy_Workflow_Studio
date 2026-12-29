# -*- coding: utf-8 -*-
"""Real Qt widgets + deterministic HTTP fixture, no actual user project/config."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import shutil,subprocess,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
from test_kit_update import fixture,release_fixture
from abc_hair_exporter import kit_update as update, ui_kit_boundary as boundary
from abc_hair_exporter.kit_update_panel import KitUpdatePanel
from abc_hair_exporter._zgy_ui.qt import QtWidgets as w
import json

app=w.QApplication.instance() or w.QApplication([])
raw,m=fixture()
release,meta,prefix=release_fixture(raw,m)
calls=[]
use_fallback=bool(os.environ.get("ABC_TEST_FALLBACK"))
def get(url,limit):
    import threading
    assert threading.current_thread() is not threading.main_thread(), "network on UI thread"
    calls.append(url)
    if use_fallback and url==update.API:raise update.ReleaseUnavailable("mock API rate limit")
    return {update.API:json.dumps(release).encode(),prefix+"zgy-ui-manifest.json":meta,prefix+m["archive"]:raw}[url]


def latest():
    import threading
    assert threading.current_thread() is not threading.main_thread()
    calls.append(update.LATEST_MANIFEST)
    return meta,"v"+m["version"]


def wait(panel,operation):
    import threading
    started=time.monotonic()
    until=started+20
    pumps=0
    longest=0.0
    while panel.busy and time.monotonic()<until:
        tick=time.monotonic()
        app.processEvents();panel.poll()
        longest=max(longest,time.monotonic()-tick)
        pumps+=1
        time.sleep(.005)
    elapsed=time.monotonic()-started
    print("%s: %.3fs, %d UI event pumps, longest %.3fs" % (operation,elapsed,pumps,longest))
    assert not panel.busy,(operation,panel.status.text(),elapsed,
        [(t.name,t.is_alive()) for t in threading.enumerate()])


def child(project,expect):
    # Startup cannot contact network; run the actual boundary in an independent
    # interpreter, and check that a corrupt cache falls back.
    code="""import urllib.request
def forbidden(*a,**k):raise AssertionError('startup network forbidden')
urllib.request.build_opener=forbidden
from abc_hair_exporter import ui_kit_boundary as boundary
print(boundary.kit.__version__)
assert boundary.kit.__version__==%r
""" % expect
    env=os.environ.copy();env["PYTHONPATH"]=str(project)+os.pathsep+env.get("PYTHONPATH","")
    result=subprocess.run([sys.executable,"-c",code],cwd=str(project),env=env,capture_output=True,text=True,timeout=30)
    assert result.returncode==0,(result.stdout,result.stderr)


with tempfile.TemporaryDirectory(prefix="abcKitSmoke_") as temp:
    project=Path(temp)
    source=Path(__file__).resolve().parents[1]
    shutil.copytree(source/"abc_hair_exporter",project/"abc_hair_exporter",ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(source/"zgy_ui",project/"zgy_ui",ignore=shutil.ignore_patterns("__pycache__"))
    config=project/"config";config.mkdir();(config/"abc.json").write_text('{"sentinel":true}',encoding="utf-8")
    # Bind before patching, to avoid recursion.
    original_check=update.check_release;original_stage=update.Store.stage
    with patch.object(boundary,"PROJECT",project),patch.object(update,"check_release",lambda qt:original_check(qt,get,latest)),patch.object(update.Store,"stage",lambda store,candidate:original_stage(store,candidate,get)):
        panel=KitUpdatePanel(w.QWidget());busy=[False];panel.task_busy=lambda:busy[0]
        panel.show();app.processEvents()
        assert not calls and not panel.store.root.exists()
        panel.check_button.click();wait(panel,"check")
        assert panel.download_button.isEnabled() and "1.6.0" in panel.info.text()
        assert ("备用" in panel.info.text())==use_fallback
        panel.download_button.click();wait(panel,"download")
        assert panel.activate_button.isEnabled() and panel.store.selected() is None
        busy[0]=True;panel.activate();assert panel.store.selected() is None
        busy[0]=False;panel.activate_button.click()
        assert panel.store.selected() and boundary.kit.__version__=="1.5.4"
        child(project,"1.6.0")
        path=panel.store.selected()
        (path/"theme.py").write_bytes(b"corrupt")
        child(project,"1.5.4")
        panel.builtin_button.click();assert panel.store.selected() is None
        child(project,"1.5.4")
        assert (config/"abc.json").read_text(encoding="utf-8")=='{"sentinel":true}'
        assert calls==[update.API,update.LATEST_MANIFEST if use_fallback else prefix+"zgy-ui-manifest.json",prefix+m["archive"]]
        panel.close()
print("UI check/download/verify/activation guard, process restart, corruption fallback, builtin rollback, config intact PASS")
