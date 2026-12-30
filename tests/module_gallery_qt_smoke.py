"""Actual Qt cards, responsive layout, category chips, drag MIME and online catalog fixture."""
import os,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from unittest.mock import patch
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from zgy_ui.theme import apply_theme
from zgy_ui.motion import active_motion_count,set_motion_scale
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
from workflow_studio.graph_editor import GraphWindow
from workflow_studio.module_gallery import ModuleGallery,item_for,ModuleCard,MIME
from workflow_studio.model import Registry
from workflow_studio.graph_catalog import GraphCatalog
from workflow_studio.registry import CatalogClient
from workflow_studio.storage import ModuleLibrary
app=w.QApplication.instance() or w.QApplication([])
def events():
    for _ in range(5):app.processEvents();time.sleep(.01)
with tempfile.TemporaryDirectory() as td:
    d=Path(td);gallery=ModuleGallery();gallery.resize(330,560);gallery.show()
    reg=Registry()
    for ref in reg.entries:
        if reg.visible(ref):gallery.addItem(item_for(reg,ref))
    events();assert gallery._columns>=2 and len(gallery._groups)>=4
    QtTest.QTest.mouseClick(gallery._chips["导出"],c.Qt.LeftButton);events()
    assert set(gallery._cards)=={
        "builtin.maya.export.abc@1.0.0","builtin.blender.export.abc@1.0.0",
        "builtin.blender.export.fbx@1.0.0","builtin.maya.export.hair-fbx@1.0.0",
        "builtin.maya.export.csv@1.0.0","builtin.maya.export.fbx@1.0.0",
        "builtin.maya.export.selection-fbx@1.0.0","builtin.maya.export.obj-snapshot@1.0.0",
        "builtin.blender.export.obj-snapshot@1.0.0",
    }
    assert all(card.isEnabled() for card in gallery._cards.values())
    # Gallery cards use the shared scope motion policy; zero motion settles immediately.
    for tile in gallery._cards.values():tile._animate(1.)
    assert active_motion_count(gallery)<=6
    set_motion_scale(gallery,0)
    assert active_motion_count(gallery)==0
    for tile in gallery._cards.values():tile._animate(0.)
    assert active_motion_count(gallery)==0
    set_motion_scale(gallery,1)
    ref="builtin.blender.export.fbx@1.0.0";card=gallery._cards[ref]
    assert card.isEnabled() and card.meta["dcc"]=="Blender"
    captured=[]
    class FakeDrag:
        def __init__(self,parent):self.source=parent
        def setMimeData(self,mime):captured.append(bytes(mime.data(MIME)).decode())
        def setPixmap(self,pixmap):assert not pixmap.isNull()
        def exec(self,action):return c.Qt.CopyAction
    with patch("workflow_studio.module_gallery.g.QDrag",FakeDrag):
        QtTest.QTest.mousePress(card,c.Qt.LeftButton,c.Qt.NoModifier,c.QPoint(30,30))
        pos=c.QPoint(70,30);event=g.QMouseEvent(c.QEvent.MouseMove,c.QPointF(pos),c.QPointF(card.mapToGlobal(pos)),c.Qt.NoButton,c.Qt.LeftButton,c.Qt.NoModifier);app.sendEvent(card,event)
        QtTest.QTest.mouseRelease(card,c.Qt.LeftButton,c.Qt.NoModifier,pos)
    assert captured==[ref]
    gallery.resize(175,560);events();assert gallery._columns==1 and gallery._chip_columns==3
    gallery.resize(420,560);events();assert gallery._columns>=2
    for theme in ("liquid-dark","heritage","daiqing-dark"):
        apply_theme(gallery,theme);events();assert not gallery.grab().isNull()
    gallery.set_category("制作");events()
    assert {key for key,card in gallery._cards.items() if card.isEnabled()}=={
        "builtin.maya.capture.camera-preview@1.0.0","builtin.blender.capture.camera-preview@1.0.0",
        "builtin.maya.scene.reference-swap@1.1.0","builtin.maya.inspect.scene@1.1.0",
        "builtin.blender.inspect.scene@1.1.0","builtin.maya.inspect.timing@1.0.0",
        "builtin.blender.inspect.timing@1.0.0","builtin.maya.inspect.transform@1.0.0",
        "builtin.blender.inspect.transform@1.0.0","builtin.blender.inspect.mesh-budget@1.0.0",
        "builtin.blender.inspect.mesh-topology@1.0.0","builtin.blender.inspect.mesh-material@1.0.0","builtin.blender.inspect.skin-coverage@1.0.0","builtin.blender.inspect.armature-action@1.0.0",
    }
    assert {key for key,card in gallery._cards.items() if not card.isEnabled()}=={
        "builtin.maya.scene.bake@1.0.0","builtin.blender.scene.bake@1.0.0",
        "builtin.maya.capture.playblast@1.0.0","builtin.blender.capture.playblast@1.0.0",
    }
    budget=gallery._cards["builtin.blender.inspect.mesh-budget@1.0.0"]
    assert budget.meta["dcc"]=="Blender" and budget.meta["title"]=="基础网格规模检查"
    topo=gallery._cards["builtin.blender.inspect.mesh-topology@1.0.0"]
    assert topo.meta["dcc"]=="Blender" and topo.meta["title"]=="基础网格拓扑检查"
    material=gallery._cards["builtin.blender.inspect.mesh-material@1.0.0"]
    assert material.meta["dcc"]=="Blender" and material.meta["title"]=="基础网格材质分配检查"
    skin=gallery._cards["builtin.blender.inspect.skin-coverage@1.0.0"]
    assert skin.meta["dcc"]=="Blender" and skin.meta["title"]=="基础蒙皮权重覆盖检查"
    action=gallery._cards["builtin.blender.inspect.armature-action@1.0.0"]
    assert action.meta["dcc"]=="Blender" and action.meta["title"]=="骨骼 Action 关键帧覆盖检查"
    assert all(card.isEnabled() for card in list(gallery._cards.values())[:2])
    gallery.close()
    win=GraphWindow(d);win.show();events();win.shelf.set_category("导出");events()
    card=win.shelf._cards[ref];QtTest.QTest.mouseDClick(card,c.Qt.LeftButton,c.Qt.NoModifier,c.QPoint(30,40));events()
    assert len(win.nodes)==1 and next(iter(win.nodes.values()))["ref"]==ref
    # Exercise the real scoped shelf, not only the all-host Registry cards.
    # The Blender-only report must never appear in the Maya filtered shelf.
    budget_ref="builtin.blender.inspect.mesh-budget@1.0.0"
    topology_ref="builtin.blender.inspect.mesh-topology@1.0.0"
    material_ref="builtin.blender.inspect.mesh-material@1.0.0"
    skin_ref="builtin.blender.inspect.skin-coverage@1.0.0"
    action_ref="builtin.blender.inspect.armature-action@1.0.0"
    win.scope.setCurrentIndex(win.scope.findData("maya"));win.shelf.set_category("制作");events()
    assert budget_ref not in win.shelf._cards and topology_ref not in win.shelf._cards and material_ref not in win.shelf._cards and skin_ref not in win.shelf._cards and action_ref not in win.shelf._cards
    assert win.shelf._cards["builtin.maya.inspect.transform@1.0.0"].isEnabled()
    win.scope.setCurrentIndex(win.scope.findData("blender"));events()
    assert win.shelf._cards["builtin.blender.inspect.transform@1.0.0"].isEnabled()
    card=win.shelf._cards[budget_ref];assert card.isEnabled() and card.meta["dcc"]=="Blender"
    QtTest.QTest.mouseDClick(card,c.Qt.LeftButton,c.Qt.NoModifier,c.QPoint(30,40));events()
    topo=win.shelf._cards[topology_ref];assert topo.isEnabled() and topo.meta["dcc"]=="Blender"
    QtTest.QTest.mouseDClick(topo,c.Qt.LeftButton,c.Qt.NoModifier,c.QPoint(30,40));events()
    material=win.shelf._cards[material_ref];assert material.isEnabled() and material.meta["dcc"]=="Blender"
    QtTest.QTest.mouseDClick(material,c.Qt.LeftButton,c.Qt.NoModifier,c.QPoint(30,40));events()
    skin=win.shelf._cards[skin_ref];assert skin.isEnabled() and skin.meta["dcc"]=="Blender"
    QtTest.QTest.mouseDClick(skin,c.Qt.LeftButton,c.Qt.NoModifier,c.QPoint(30,40));events()
    action=win.shelf._cards[action_ref];assert action.isEnabled() and action.meta["dcc"]=="Blender"
    QtTest.QTest.mouseDClick(action,c.Qt.LeftButton,c.Qt.NoModifier,c.QPoint(30,40));events()
    assert {node["ref"] for node in win.nodes.values()}=={ref,budget_ref,topology_ref,material_ref,skin_ref,action_ref}
    calls=[]
    def fetch(path,limit):calls.append(path);return (ROOT/"registry"/path).read_bytes()
    dialog=GraphCatalog(d/"catalog","blender",CatalogClient(fetch));dialog.show();events();assert not calls
    def wait():
        due=time.monotonic()+10
        while dialog.worker is not None and time.monotonic()<due:events()
        assert dialog.worker is None
    dialog.refresh();wait();events();assert len(dialog.entries)==3
    target="zgy.blender.dual-graph@1.0.0";assert target in dialog.gallery._cards
    card=dialog.gallery._cards[target];QtTest.QTest.mouseClick(card,c.Qt.LeftButton);events();assert dialog.selected()==target
    dialog.install_selected();wait();assert dialog.last_installed==target
    assert len(ModuleLibrary(d/"catalog").load())==1
    dialog.close();win.close();events()
print("Card grouping, search/category, 1/2+ columns, real Qt mouse, exact drag MIME, three themes, reviewed catalog async install OK",flush=True)
