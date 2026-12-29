# -*- coding: utf-8 -*-
"""Real Qt entry: single embedded editor, unified theme and retained drafts."""
import os,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from zgy_ui.theme import THEME_IDS,theme_for
from workflow_studio.qt_host import show_studio
from workflow_studio.storage import WorkspaceStore
app=w.QApplication.instance() or w.QApplication([])
font_path=Path("C:/Windows/Fonts/msyh.ttc")
if font_path.is_file():
    font_id=g.QFontDatabase.addApplicationFont(str(font_path))
    if font_id>=0:app.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(font_id)[0],10))
def events():
    app.processEvents();app.sendPostedEvents(None,c.QEvent.DeferredDelete);app.processEvents()
out=Path(os.environ["STUDIO_PREVIEW_DIR"]) if os.environ.get("STUDIO_PREVIEW_DIR") else None
if out:out.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    store=WorkspaceStore(root)
    old=store.defaults()
    old["theme"]="daiqing-light"
    assert store.validate(old)["theme"]=="daiqing-dark"
    host=w.QMainWindow();host.resize(1100,720);host.show()
    win=show_studio(host,root,host="maya")
    win.resize(960,680);events()
    win.name.setText("顺序草稿")
    win.add_module("builtin.maya.context.selection@1.0.0",0)
    win.open_graph();events()
    graph=win._graph_window
    assert graph is not None and graph.parentWidget() is win.pages and not graph.isWindow()
    assert win.pages.currentWidget() is graph and graph.isVisible() and not win.sequence_page.isVisible()
    graph.name.setText("节点草稿")
    ref="builtin.maya.context.selection@1.0.0"
    if not graph.nodes:graph.add_module(ref,c.QPointF(10,10))
    graph.fit();events()
    assert len(graph.nodes)==1
    assert win.theme_box.count()==3
    for ident in THEME_IDS:
        win.theme_box.setCurrentIndex(win.theme_box.findData(ident));events()
        assert theme_for(graph) is theme_for(win)
        assert graph.scene.backgroundBrush().color()==g.QColor(theme_for(win)["input"])
        assert not graph.log.isVisible() and not graph.props.isVisible()
        back=win._zgy_material_backdrop;back.ensure()
        im=back.background.toImage()
        assert len({im.pixelColor(x,y).name() for x in range(im.width()) for y in range(im.height())})==1
        assert graph.view.viewport().width()>280 and graph.view.viewport().height()>220
        if out:win.grab().save(str(out/(ident+"-graph.png")))
        win.open_sequence();events()
        assert win.pages.currentWidget() is win.sequence_page and win.name.text()=="顺序草稿"
        assert not graph.isVisible() and not win.log.isVisible()
        if out:win.grab().save(str(out/(ident+"-ordered.png")))
        win.open_graph();events();assert win._graph_window is graph and graph.name.text()=="节点草稿"
        assert len(graph.nodes)==1
    win.resize(800,580);events();assert win.pages.currentWidget() is graph and graph.view.viewport().width()>180
    graph.log_toggle.setChecked(True);events();assert graph.log.isVisible()
    graph.log_toggle.setChecked(False);events();assert not graph.log.isVisible()
    graph.inspect_toggle.setChecked(True);events();assert graph.right_card.isVisible()
    graph.advanced_toggle.setChecked(True);events();assert graph.props.isVisible()
    graph.advanced_toggle.setChecked(False);events();assert not graph.props.isVisible()
    visible=[x for x in app.topLevelWidgets() if x.isVisible() and x is not host]
    assert visible==[win],[(type(x).__name__,x.windowTitle()) for x in visible]
    assert win.close();events()
    reopened=show_studio(host,root,host="maya");reopened.open_graph();events()
    assert reopened.name.text()=="顺序草稿" and reopened._graph_window.name.text()=="节点草稿"
    assert len(reopened._graph_window.nodes)==1
    assert reopened.close();events()
    host.close();events()
print("UNIFIED WINDOW / 3 THEMES / SOLID CANVAS / COLLAPSED LOGS / DRAFT PERSISTENCE OK")
