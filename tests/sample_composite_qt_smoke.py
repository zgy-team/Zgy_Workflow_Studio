
"""Bundled sample library, actual drag use, typed Hair/CSV controls and Quick."""
import os,sys,tempfile,copy,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from workflow_studio.graph_editor import GraphWindow,MIME
from workflow_studio.quick_parameters import QuickParameters
from workflow_studio.compiler import compile_workflow
from workflow_studio.sample_composites import sample_manifests
from workflow_studio.storage import ModuleLibrary
app=w.QApplication.instance() or w.QApplication([])
snap=os.environ.get("STUDIO_SAMPLE_SNAPSHOT")
if snap:
    font=Path("C:/Windows/Fonts/msyh.ttc")
    if font.is_file():
        i=g.QFontDatabase.addApplicationFont(str(font))
        if i>=0:app.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(i)[0],10))
def wait(ms):
    loop=c.QEventLoop();c.QTimer.singleShot(ms,loop.quit);(getattr(loop,"exec",None) or loop.exec_)()
with tempfile.TemporaryDirectory(prefix="studio_sample_ui_") as td:
    d=Path(td);source=d/"shot.ma";source.touch()
    win=GraphWindow(d/"config",host_filter="maya");win.resize(1420,800);win.show();app.processEvents()
    refs={win.shelf.item(i).data(c.Qt.UserRole) for i in range(win.shelf.count())}
    maya={m["module_id"]+"@"+m["version"] for m in sample_manifests() if ".maya." in m["module_id"]}
    assert maya<=refs and not any(".blender." in ref for ref in refs)
    assert not ModuleLibrary(d/"config").load()
    win.add_module("builtin.maya.scene.source@1.0.0",c.QPointF(0,0))
    src=next(iter(win.nodes));win.edit_field("source",str(source))
    ref="zgy.sample.maya.hair-data@1.0.0"
    mime=c.QMimeData();mime.setData(MIME,ref.encode())
    event=g.QDropEvent(c.QPointF(330,300),c.Qt.CopyAction,mime,c.Qt.LeftButton,c.Qt.NoModifier)
    win.view.dropEvent(event);app.processEvents();assert event.isAccepted()
    ident=next(n for n in win.nodes if n!=src);assert win.nodes[ident]["ref"]==ref
    win.connect_edge(dict(source=src,output="scene",target=ident,input="scene"))
    win._select_nodes([ident]);win.edit_field("directory",str(d));win.edit_field("basename","hair")
    field=win._frame_editor;field.set_custom(1001,1003)
    # Both option editors expose the exact declared primitive fields.
    options=win._host_option_editors;hair=next(o for o in options if "hair_target" in o.fields);csv=next(o for o in options if "csv_node" in o.fields)
    app.processEvents();assert hair.required and csv.required and hair.body.isVisible() and csv.body.isVisible(),(hair.required,csv.required,hair.body.isVisible(),csv.body.isVisible(),win.right_card.isVisible(),hair.toggle.isChecked(),csv.toggle.isChecked())
    hair.fields["hair_target"][1].setText("Head");hair.fields["controllers"][1].setPlainText("Ctrl1\nCtrl2")
    csv.fields["csv_node"][1].setText("Attributes")
    wait(340);assert not win.pending
    graph=win.document();plan=compile_workflow(graph)
    assert len(plan.tasks)==2 and {t.draft["formats"][0] for t in plan.tasks}=={"hair-fbx","csv"}
    assert win.nodes[ident]["params"]["hair_options"]=={"hair_target":"Head","controllers":["Ctrl1","Ctrl2"]}
    assert win.nodes[ident]["params"]["csv_options"]=={"csv_node":"Attributes"}
    if snap:
        win.reveal_module(ref);win.split.setSizes([260,710,450]);app.processEvents();win.fit()
        win.form_scroll.ensureWidgetVisible(hair);app.processEvents()
        win.grab().save(str(Path(snap)/("sample-hair-"+w.__name__.split(".")[0]+".png")))
    quick=QuickParameters("maya",lambda msg:None);quick.set_graph(graph);quick.show();app.processEvents()
    assert quick.fields[(ident,"hair_options")][1].required and quick.fields[(ident,"csv_options")][1].required
    assert quick.fields[(ident,"hair_options")][1].isVisible()
    quick.fields[(ident,"hair_options")][1].fields["hair_target"][1].setText("OtherHead")
    quick.check_required(quick.graph())
    assert next(t.draft["options"]["hair_target"] for t in compile_workflow(quick.graph()).tasks if "hair-fbx" in t.draft["formats"])=="OtherHead"
    assert win.nodes[ident]["params"]["hair_options"]["hair_target"]=="Head"
    quick.close()
    assert not ModuleLibrary(d/"config").load()
    # Saving a normal draft embeds the sample without silently installing it.
    baseline=copy.deepcopy(graph.document());assert win.close()
    reopened=GraphWindow(d/"config",host_filter="maya")
    assert reopened.document().document()==baseline and not ModuleLibrary(d/"config").load()
    reopened.close()
print("SAMPLE UI: bundled cards, native drag, bound Hair/CSV controls, Quick override, portable workspace and no implicit install PASS",w.__name__,flush=True)
