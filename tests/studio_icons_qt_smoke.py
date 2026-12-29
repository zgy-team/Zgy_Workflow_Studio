"""Actual workbench icons, theme contrast, node geometry and search consistency."""
import os,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtGui as g,QtCore as c
from zgy_ui.theme import apply_theme
from workflow_studio.graph_editor import GraphWindow
from workflow_studio.templates import build
from workflow_studio.node_search import NodeSearch
from workflow_studio.studio_icons import glyph,icon
app=w.QApplication.instance() or w.QApplication([])
font=Path("C:/Windows/Fonts/msyh.ttc")
if font.exists():
    i=g.QFontDatabase.addApplicationFont(str(font))
    if i>=0:app.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(i)[0],10))
with tempfile.TemporaryDirectory() as td:
    win=GraphWindow(td,host_filter="maya");win.resize(1340,760);win.show();app.processEvents()
    win.load_value(build("maya-transforms"));win.fit();app.processEvents()
    canvas=win.scene.items_by_id
    assert canvas["result"].glyph=="transform"
    edges=win.document().document()["edges"]
    assert len({glyph("builtin.maya."+x+"@1.0.0") for x in ("inspect.transform","inspect.timing","export.obj-snapshot","export.abc","export.fbx")})==5
    for theme in ("liquid-dark","daiqing-dark","heritage"):
        apply_theme(win,theme);win.refresh_theme();app.processEvents()
        for b in (win.preview_button,win.run_button,win.cancel_button,win.add_node_button,win.inspect_toggle):
            assert not b.icon().isNull()
            image=b.icon().pixmap(16,16).toImage()
            assert sum(image.pixelColor(x,y).alpha()>0 for x in range(image.width()) for y in range(image.height()))>15
        for row in range(win.workflow_shelf.builtin_list.count()):
            assert not win.workflow_shelf.builtin_list.item(row).icon().isNull()
        search=NodeSearch(win.registry(),"maya",win);search.search.setText("inspect.transform")
        assert search.list.count()==1 and not search.list.item(0).icon().isNull()
        search.close()
        assert win.document().document()["edges"]==edges
        snap=os.environ.get("STUDIO_ICON_SNAPSHOT")
        if snap:win.grab().save(str(Path(snap)/(theme+"-"+w.__name__.split(".")[0]+".png")))
    win.close()
print("Semantic icons, Qt themes and search PASS",w.__name__)
