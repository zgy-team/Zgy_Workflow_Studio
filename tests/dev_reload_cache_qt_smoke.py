
"""Regression: selected cache may differ from bundled Kit; don't reload Qt."""
import hashlib,io,json,os,shutil,subprocess,sys,tempfile,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from workflow_studio.kit_bootstrap import trusted_updater,BUNDLED
u=trusted_updater()

def staged(store,version):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED) as z:
        for file in sorted(BUNDLED.rglob("*")):
            name=file.relative_to(BUNDLED)
            if not file.is_file() or "__pycache__" in name.parts or file.suffix.lower() not in u.ALLOWED_EXTENSIONS:continue
            data=file.read_bytes()
            if name.as_posix()=="__init__.py":
                import re
                data=re.sub(rb'(__version__\s*=\s*")[^"]+(")',lambda m:m[1]+version.encode()+m[2],data,count=1)
            z.writestr("zgy_ui/"+name.as_posix(),data)
    raw=stream.getvalue()
    manifest=dict(schema=1,api=1,version=version,archive="zgy_ui-"+version+".zip",sha256=hashlib.sha256(raw).hexdigest(),
                  commit="a"*40,size=len(raw),qt=["PySide2","PySide6"],python_min="3.8")
    return store.stage(dict(tag="v"+version,manifest=manifest),getter=lambda *_:raw)

def child(config,active,other):
    # Fresh process so that the verified cache is the first Qt package imported.
    code=r'''
import sys,importlib,json
from pathlib import Path
root=Path(sys.argv[1]);config=Path(sys.argv[2]);sys.path.insert(0,str(root))
requested=json.loads(sys.argv[3]);other=json.loads(sys.argv[4])
from workflow_studio.kit_bootstrap import prepare_kit,trusted_updater
choice=prepare_kit(config)
import zgy_ui
from zgy_ui.qt import QtWidgets as w,QtCore as c
import workflow_studio.qt_host as host
import reload_workflow_studio as dev
assert choice["source"]=="cache" and zgy_ui.__version__==requested["version"]
assert dev._version(root/"zgy_ui")!=zgy_ui.__version__
kit=zgy_ui;package=Path(kit.__file__).parent
app=w.QApplication.instance() or w.QApplication([]);parent=w.QMainWindow()
window=host.show_studio(parent,config,host="maya");window.open_graph()
window._graph_window.name.setText("cache reload draft")
new=dev.reload_core(root,lambda:importlib.import_module("workflow_studio.qt_host").show_studio(parent,config,host="maya"),config)
assert sys.modules["zgy_ui"] is kit and type(new) is not type(window)
new.open_graph();assert new._graph_window.name.text()=="cache reload draft"
assert Path(zgy_ui.__file__).parent==package
host=importlib.import_module("workflow_studio.qt_host")
updater=trusted_updater();store=updater.Store(config/"ui_kit_cache",updater.detect_qt())
if other:
    # Switch next-process activation while old package remains resident.
    current=store.pointer()
    if tuple(map(int,other["version"].split(".")))>tuple(map(int,requested["version"].split("."))):
        store.activate(other)
    else:
        assert current["previous"]==other;store.rollback()
    try:dev.reload_core(root,lambda:None,config)
    except RuntimeError as exc:
        assert requested["version"] in str(exc) and other["version"] in str(exc),exc
    else:raise AssertionError("Reload permitted a changed activation")
    assert sys.modules["zgy_ui"] is kit and host._WINDOW is new
    store.rollback()
    assert store.pointer()["active"]==requested
# Mutate only the isolated cache, simulating tampered same-version files.
module=package/"theme.py";original=module.read_bytes()
module.write_bytes(original+b"\n# test-only cache tampering")
try:dev.reload_core(root,lambda:None,config)
except RuntimeError as exc:assert "UI Kit" in str(exc),exc
else:raise AssertionError("Reload permitted a corrupted cache")
finally:module.write_bytes(original)
assert sys.modules["zgy_ui"] is kit and host._WINDOW is new
assert new.close();c.QCoreApplication.sendPostedEvents(None,c.QEvent.DeferredDelete)
print("CACHE RELOAD PASS",kit.__version__,"bundled",dev._version(root/"zgy_ui"),"activation changes and tamper rejected",flush=True)
'''
    env=os.environ.copy();env.pop("PYTHONDONTWRITEBYTECODE",None)
    subprocess.run([sys.executable,"-c",code,str(ROOT),str(config),json.dumps(active),json.dumps(other)],
                   cwd=str(config),env=env,check=True,timeout=120)

with tempfile.TemporaryDirectory(prefix="studio_cache_reload_") as td:
    config=Path(td);store=u.Store(config/"ui_kit_cache",u.detect_qt())
    a=staged(store,"1.6.2");b=staged(store,"1.6.3");store.activate(a);child(config,a,b)
# Optional maintenance-only verification of a real already-present official
# cache; copy just verified releases into temporary storage, never mutate it.
real=os.environ.get("STUDIO_REAL_KIT_CACHE")
if real:
    source=Path(real);official=u.Store(source,u.detect_qt());pointer=official.pointer();active=pointer["active"];other=pointer["previous"]
    assert active;official.validate(active)
    if other:official.validate(other)
    with tempfile.TemporaryDirectory(prefix="studio_real_cache_reload_") as td:
        config=Path(td);cache=config/"ui_kit_cache";cache.mkdir()
        for identity in (active,other):
            if identity is None:continue
            name=identity["version"]+"-"+identity["sha256"]
            shutil.copytree(source/name,cache/name)
        (cache/"activation.json").write_text(json.dumps(pointer),encoding="utf8")
        child(config,active,other)
