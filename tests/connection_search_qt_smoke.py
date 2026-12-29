
"""Native Qt drag-to-blank compatible node search, atomic creation and cancel."""
import os,sys,tempfile,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from workflow_studio.graph_editor import GraphWindow
from workflow_studio.connection_choices import compatible_connections
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
app=w.QApplication.instance() or w.QApplication([])
snapshot=os.environ.get("STUDIO_CONNECTION_SNAPSHOT")
if snapshot:
    font=Path("C:/Windows/Fonts/msyh.ttc")
    if font.is_file():
        i=g.QFontDatabase.addApplicationFont(str(font))
        if i>=0:app.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(i)[0],10))
errors=[];original_hook=sys.excepthook
def hook(t,v,tb):
    errors.append(str(v));original_hook(t,v,tb)
sys.excepthook=hook
def events():app.processEvents()
def wait(ms):
    loop=c.QEventLoop();c.QTimer.singleShot(ms,loop.quit);(getattr(loop,"exec",None) or loop.exec_)()
with tempfile.TemporaryDirectory(prefix="studio_link_search_") as td:
    win=GraphWindow(td);win.resize(1400,780);win.show();events()
    win.add_module("builtin.maya.scene.source@1.0.0",c.QPointF(0,0))
    source=next(iter(win.nodes));view=win.view;scene=win.scene;vp=view.viewport()
    events();win.fit();wait(80)
    def port(ident,name,output):return (scene.items_by_id[ident].outs if output else scene.items_by_id[ident].ins)[name]
    def drop_blank(anchor):
        win.fit();events()
        start=view.mapFromScene(anchor.scenePos());end=c.QPoint(vp.width()*3//4,35)
        if view.itemAt(end) is not None:end=c.QPoint(vp.width()-12,12)
        assert view.itemAt(end) is None,(end,vp.rect())
        QtTest.QTest.mousePress(vp,c.Qt.LeftButton,c.Qt.NoModifier,start)
        move=g.QMouseEvent(c.QEvent.MouseMove,c.QPointF(end),c.QPointF(vp.mapToGlobal(end)),c.Qt.NoButton,c.Qt.LeftButton,c.Qt.NoModifier)
        app.sendEvent(vp,move);events()
        QtTest.QTest.mouseRelease(vp,c.Qt.LeftButton,c.Qt.NoModifier,end);events()
        assert scene.pending is None and scene._preview_path is None
        assert win._connection_picker is not None
        return win._connection_picker
    def pick(picker,ref,port_name):
        matches=[i for i in range(picker.list.count()) if picker.list.item(i).data(c.Qt.UserRole)==ref and picker.list.item(i).data(c.Qt.UserRole+1)==port_name]
        assert len(matches)==1,(ref,port_name)
        picker.list.setCurrentRow(matches[0]);QtTest.QTest.keyClick(picker.search,c.Qt.Key_Return);events()
        assert win._connection_picker is None
    before=win.document().document();history=len(win._undo)
    picker=drop_blank(port(source,"scene",True))
    assert win.document().document()==before
    refs={picker.list.item(i).data(c.Qt.UserRole) for i in range(picker.list.count())}
    assert "builtin.context.output@1.0.0" in refs and not any(".blender." in ref for ref in refs)
    assert picker.list.count()==len(compatible_connections(win.registry(),win.nodes[source]["ref"],"scene",True))
    snap=os.environ.get("STUDIO_CONNECTION_SNAPSHOT")
    if snap:picker.grab().save(str(Path(snap)/("connection-picker-"+w.__name__.split(".")[0]+".png")))
    pick(picker,"builtin.context.output@1.0.0","scene")
    target=next(n for n in win.nodes if n!=source)
    assert len(win.nodes)==2 and win.edges==[dict(source=source,output="scene",target=target,input="scene")]
    after=win.document().document()
    assert len(win._undo)==history+1 and win.undo_edit() and win.document().document()==before
    assert win.redo_edit() and win.document().document()==after
    # Reverse from a connected input. Preserve original edge until user picks.
    picker=drop_blank(port(target,"scene",False));assert win.document().document()==after
    pick(picker,"builtin.maya.scene.source@1.0.0","scene")
    new_source=next(n for n in win.nodes if n not in {source,target})
    assert len(win.nodes)==3 and win.edges==[dict(source=new_source,output="scene",target=target,input="scene")]
    assert win.undo_edit() and win.document().document()==after
    # Escape dismisses the picker without changing the still-connected input.
    picker=drop_blank(port(target,"scene",False));QtTest.QTest.keyClick(picker.search,c.Qt.Key_Escape);events()
    assert win._connection_picker is None and win.document().document()==after
    # A stale origin rejects selection, even if programmatically changed.
    picker=drop_blank(port(source,"scene",True));win._select_nodes([source]);win.delete_selected()
    stale=win.document().document();pick(picker,"builtin.context.output@1.0.0","scene")
    assert win.document().document()==stale
    assert not errors,errors
    assert win.close();events()
sys.excepthook=original_hook
print("CONNECTION SEARCH: host-aware options, native accept/escape, reverse replacement, one-step undo, stale-origin rejection PASS",w.__name__,flush=True)
