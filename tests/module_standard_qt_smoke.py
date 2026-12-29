"""Real Qt graph compose/reopen and exact shared-module migration entrypoints."""
import json,os,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c,QtWidgets as w
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
from workflow_studio.graph_editor import GraphWindow
from workflow_studio.module_paths import manifest_path
from workflow_studio.registry import CatalogClient,relative_manifest,share_link,parse_index
from workflow_studio.storage import ModuleLibrary
from workflow_studio.model import ValidationError
app=w.QApplication.instance() or w.QApplication([])
PUBLIC=ROOT/"registry"
OLD="zgy.maya.abc-delivery@1.0.0"
NEW="zgy.maya.abc-delivery@1.1.0"
GRAPH="zgy.blender.dual-graph@1.0.0"
def read(p):return json.loads(p.read_bytes())
def doc(ref):return read(PUBLIC/relative_manifest(ref))
def events():
    for _ in range(5):app.processEvents();time.sleep(.01)
def wait_worker(win):
    end=time.monotonic()+15
    while win._catalog_worker is not None and time.monotonic()<end:events()
    assert win._catalog_worker is None,win.status.text()
    events()

with tempfile.TemporaryDirectory(prefix="zgy_module_qt_") as td:
    d=Path(td);old=[doc(NEW),doc(GRAPH)]
    library=ModuleLibrary(d)
    original=(json.dumps(dict(schema=1,modules=old),ensure_ascii=False,indent=2)+"\n").encode("utf8")
    library.legacy_path.write_bytes(original)
    win=GraphWindow(d);win.show();events()
    assert win.modules==old and not library.path.exists()
    assert library.legacy_path.read_bytes()==original
    calls=[]
    def fetch(rel,limit):
        calls.append(rel);return (PUBLIC/rel).read_bytes()
    entry=parse_index(read(PUBLIC/"index.json"))[OLD]
    link=share_link(entry)
    # Real GraphWindow shared-link UI and async worker; only the dialog choice
    # and official public network response are replaced with reviewed fixtures.
    with patch.object(w.QInputDialog,"getText",return_value=(link,True)),patch("workflow_studio.registry.CatalogClient",return_value=CatalogClient(fetch)):
        win.import_share_dialog();wait_worker(win)
    assert calls==["index.json",relative_manifest(OLD)],calls
    assert old+[doc(OLD)]==win.modules
    assert library.legacy_path.read_bytes()==original and library.path.is_file()
    backup=library._legacy_backup_path(read(library.path)["legacy_sha256"]);assert backup.read_bytes()==original
    assert read(manifest_path(library.root,"maya",OLD))==doc(OLD)
    assert read(manifest_path(library.root,"maya",NEW))==doc(NEW)
    assert read(manifest_path(library.root,"blender",GRAPH))==doc(GRAPH)
    win.reveal_module(GRAPH);events()
    card=win.shelf._cards[GRAPH]
    QtTest.QTest.mouseDClick(card,c.Qt.LeftButton,c.Qt.NoModifier,c.QPoint(30,25));events()
    assert len(win.nodes)==1 and next(iter(win.nodes.values()))["ref"]==GRAPH
    ident=next(iter(win.nodes));win.scene.items_by_id[ident].setSelected(True);events()
    composed=win.compose_selected("Synthetic nested graph");events()
    ref=composed["module_id"]+"@"+composed["version"]
    assert read(manifest_path(library.root,"blender",ref))==composed
    assert library.legacy_path.read_bytes()==original
    assert any(n["ref"]==ref for n in win.nodes.values())
    win.close();events()
    reopened=GraphWindow(d);reopened.show();events()
    assert reopened.restored and any(n["ref"]==ref for n in reopened.nodes.values())
    assert reopened.registry().get(ref).sha256==composed["sha256"]
    assert {m["sha256"] for m in reopened.modules}=={m["sha256"] for m in old+[doc(OLD),composed]}
    before=library.path.read_bytes()
    library.legacy_path.write_bytes(b'{"schema":1,"modules":[]}')
    reopened.refresh_library();events()
    assert "Legacy module backup changed" in reopened.status.text(),reopened.status.text()
    assert not reopened.library.loaded and library.path.read_bytes()==before and backup.read_bytes()==original
    try:ModuleLibrary(d).load()
    except ValidationError:pass
    else:raise AssertionError("legacy drift must fail closed")
    reopened.close();events()
print("Qt real shared-link migration, version retention, graph compose/reopen, old-writer fail-closed PASS",flush=True)
