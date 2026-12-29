# -*- coding: utf-8 -*-
"""Real graph/module/run UX; --actual uses a fresh synthetic Maya scene and children."""
from host_fixtures import *
from workflow_studio.editor import StudioWindow
from workflow_studio.model import Registry,ModuleInstance,Workflow
from workflow_studio.graph import GraphWorkflow,migrate_workflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.workflow_library import WorkflowLibrary
from workflow_studio.storage import ModuleLibrary
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from zgy_ui.theme import theme_for
from pathlib import Path
import time,hashlib
actual="--actual" in sys.argv
font=Path("C:/Windows/Fonts/msyh.ttc")
if font.is_file():
    font_id=g.QFontDatabase.addApplicationFont(str(font))
    if font_id>=0:APP.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(font_id)[0],10))
out=Path(os.environ["STUDIO_LAYERS_PREVIEW"]) if os.environ.get("STUDIO_LAYERS_PREVIEW") else None
if out:out.mkdir(parents=True,exist_ok=True)
def pump(until,seconds=15):
    deadline=time.monotonic()+seconds
    while not until() and time.monotonic()<deadline:APP.processEvents();time.sleep(.025)
    assert until(),"timeout"
def events():
    APP.processEvents();APP.sendPostedEvents(None,c.QEvent.DeferredDelete);APP.processEvents()
with tempfile.TemporaryDirectory(prefix="zgy_workflow_layers_") as td:
    d=Path(td);cfg=d/"cfg";source=d/"shot.ma"
    if actual:
        maker=d/"make.py";maker.write_text(MAYA_FIXTURE,encoding="utf8")
        env=dict(os.environ,MAYA_APP_DIR=str(d/"maya_app"))
        subprocess.run([sys.executable,str(maker),str(source)],cwd=str(d),env=env,timeout=120,check=True)
    else:source.write_text("// synthetic scene for preflight only")
    source_sha=hashlib.sha256(source.read_bytes()).hexdigest()
    one=d/"abc";two=d/"csv";one.mkdir();two.mkdir()
    reg=Registry()
    def graph(formats,folder):
        if isinstance(formats,str):formats=[formats]
        def node(i,kind,**kw):return reg.normalize(ModuleInstance(i,"builtin."+kind+"@1.0.0",kw)).document()
        steps=[node("source","maya.scene.source",source=str(source)),
               node("out","context.output",directory=str(folder),name="deliver"),
               node("sel","maya.context.selection",targets=["|RequiredBody"]),
               node("frames","maya.context.frames",frames=[1001,1003])]
        for fmt in formats:
            opts={"csv_node":"AttributeFixture","csv_step":1} if fmt=="csv" else {}
            steps.append(node(fmt,"maya.export."+fmt,options=opts))
        wf=Workflow.parse(dict(schema=1,name="角色资产输出",steps=steps,composites=[]))
        return migrate_workflow(wf)
    win=StudioWindow(cfg,host_filter="maya");win.resize(1140,700);win.show();win.executables["maya"].setText(sys.executable)
    win.open_graph();events();editor=win._graph_window
    win.open_module();events();lab=win._module_window
    assert lab is not editor and lab.isVisible() and not lab.isWindow()
    manifests=[];instances=[]
    for fmt,folder in (("abc",one),("csv",two)):
        gdoc=graph(fmt,folder);lab.load_value(gdoc);lab.scene.clearSelection();lab.auto_layout();events()
        label={"abc":"几何缓存模块","csv":"通道数据模块"}[fmt]
        if out:lab.name.setText(label);win.grab().save(str(out/("module-"+fmt+".png")))
        m=lab.compose_selected(label);manifests.append(m)
        assert len(lab.nodes)==5,"workshop must retain internal commands"
        m2,collapsed=compose_graph(gdoc,{n.id for n in gdoc.nodes},label,m["module_id"],m["version"])
        assert m2["sha256"]==m["sha256"]
        instances.append(collapsed.nodes[0].instance)
    assert len(ModuleLibrary(cfg).load())==2
    # Opening an existing composite restores internal commands rather than
    # placing an opaque instance into the module workbench.
    lab.last_document=lab.document().document()
    lab.reveal_module(manifests[0]["module_id"]+"@"+manifests[0]["version"])
    lab.edit_installed_module();events()
    assert len(lab.nodes)==5 and lab._editing_module_id==manifests[0]["module_id"]
    win.open_graph();events()
    assert editor.shelf._grouping=="kind" and "module" in editor.shelf._groups
    # Compose a real linked pipeline: context module -> export module.
    # Crossing graph edges become typed module inputs and outputs.
    combined=d/"combined";combined.mkdir()
    editor.load_value(graph(["abc","csv"],combined))
    for ident,raw in editor.nodes.items():
        if ".export." not in raw["ref"]:editor.scene.items_by_id[ident].setSelected(True)
    context=editor.compose_selected("场景预处理")
    editor.scene.clearSelection()
    for ident,raw in editor.nodes.items():
        if ".export." in raw["ref"]:editor.scene.items_by_id[ident].setSelected(True)
    exports=editor.compose_selected("资产导出")
    editor.name.setText("角色资产输出");editor.auto_layout();events()
    assert len(editor.nodes)==2 and len(editor.edges)>=4
    assert {n["ref"] for n in editor.nodes.values()}=={context["module_id"]+"@"+context["version"],exports["module_id"]+"@"+exports["version"]}
    if out:win.grab().save(str(out/"workflow.png"))
    saved=editor.save_to_library();assert saved and len(saved.graph.nodes)==2
    editor.name.setText("尚未保存的草稿")
    win.open_quick();events();qc=win._quick_window
    assert qc.list.count()==1 and qc.document().name=="角色资产输出"
    assert not qc.isWindow() and qc.isVisible() and theme_for(qc) is theme_for(win)
    plan=qc.preview();assert plan is not None and len(plan.tasks)==2 and not plan.conflicts
    if out:win.grab().save(str(out/"quick.png"))
    if actual:
        qc.run();pump(lambda:not qc.process.busy,240)
        assert qc.process.state=="succeeded",qc.status.text()
        assert list(combined.glob("*.abc")) and list(combined.glob("*.csv"))
        assert hashlib.sha256(source.read_bytes()).hexdigest()==source_sha
        assert qc.preview().conflicts
    assert win.close();events()
    restored=StudioWindow(cfg,host_filter="maya");restored.show();restored.open_quick();events()
    assert restored._quick_window.document().name=="角色资产输出"
    restored.open_module();events();assert len(restored._module_window.nodes)==5
    assert restored.close();events()
print("LAYERED WORKFLOW: atomic commands -> linked reusable modules -> saved quick run; independent drafts", "REAL MAYA EXPORT PASS" if actual else "QT/PREFLIGHT PASS")
