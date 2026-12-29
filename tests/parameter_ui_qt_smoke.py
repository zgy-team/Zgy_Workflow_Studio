"""Actual node inspector and quick-run fields, typed frame and option semantics."""
import os,sys,tempfile,json,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from workflow_studio.graph_editor import GraphWindow
from workflow_studio.quick_parameters import QuickParameters
from workflow_studio.parameter_ui import FrameRangeEditor,HostOptionsEditor
from workflow_studio.templates import build
from workflow_studio.compiler import compile_workflow
from workflow_studio.live import compile_live,LiveBinding
from workflow_studio.catalog import builtins
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
app=w.QApplication.instance() or w.QApplication([])
def wait_ms(ms):
    loop=c.QEventLoop();c.QTimer.singleShot(ms,loop.quit);(getattr(loop,'exec',None) or loop.exec_)()
font=Path("C:/Windows/Fonts/msyh.ttc")
if font.is_file():
    i=g.QFontDatabase.addApplicationFont(str(font))
    if i>=0:app.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(i)[0],10))
def mode(field,name):
    field.mode.setCurrentIndex(field.mode.findData(name));app.processEvents()
with tempfile.TemporaryDirectory() as td:
    root=Path(td).resolve()
    for host in ("maya","blender"):
        source=root/("fixture.ma" if host=="maya" else "fixture.blend");source.touch()
        original=build(host+"-fbx",dict(source=str(source),directory=str(root),targets=["Body"] if host=="blender" else []))
        win=GraphWindow(root/host,host_filter=host);win.resize(1240,760);win.show()
        win.load_value(original);win._select_nodes(["frames"]);win.show_inspector();app.processEvents()
        field=win._frame_editor;assert isinstance(field,FrameRangeEditor)
        assert field.mode.currentData()=="scene" and field.value() is None and not field.start.isEnabled()
        assert "播放范围" in field.hint.text() and "源场景" in field.hint.text()
        assert win.scene.items_by_id["frames"].param_summary.text()=="场景时间"
        assert compile_workflow(win.document()).tasks[0].draft["frames"] is None
        field.set_custom(-10,20);wait_ms(330);assert not win.pending and "31" in field.hint.text()
        assert field is win._frame_editor and win.nodes["frames"]["params"]["frames"]==[-10,20]
        assert json.loads(win.props.toPlainText())["frames"]==[-10,20]
        field.end.setValue(-11);wait_ms(330);assert win.pending and "结束帧" in win.status.text()
        assert win.nodes["frames"]["params"]["frames"]==[-10,20] and win.discard_button.isVisible()
        field.end.setValue(20);wait_ms(330);assert not win.pending and not win.discard_button.isVisible()
        assert win.document().document()["nodes"]!=original.document()["nodes"]
        assert compile_workflow(win.document()).tasks[0].draft["frames"]==[-10,20]
        assert "20" in win.scene.items_by_id["frames"].param_summary.text()
        assert win.undo_edit();assert win.scene.items_by_id["frames"].param_summary.text()=="场景时间"
        assert win.redo_edit();assert "20" in win.scene.items_by_id["frames"].param_summary.text()
        win._select_nodes(["frames"]);field=win._frame_editor;app.processEvents()
        assert field.isVisible() and field.mode.isVisible()
        snap=os.environ.get("STUDIO_PARAMETER_SNAPSHOT")
        if snap:win.grab().save(str(Path(snap)/(host+"-custom-"+w.__name__.split(".")[0]+".png")))
        mode(field,"scene");assert field.value() is None
        mode(field,"custom");assert field.value()==[-10,20]
        mode(field,"scene");assert compile_workflow(win.document()).tasks[0].draft["frames"] is None
        binding=LiveBinding(host,"untitled","Untitled",True,("|Body" if host=="maya" else "Body",),15.,("test",),(101,150))
        assert compile_live(win.document(),host,binding=binding,validate_targets=False).tasks[0].frames==(101,150)
        win._select_nodes(["frames"]);win._frame_editor.set_custom(110,119)
        assert compile_live(win.document(),host,binding=binding,validate_targets=False).tasks[0].frames==(110,119)
        assert win.save_workspace();win.close();app.processEvents()
        reopened=GraphWindow(root/host,host_filter=host);assert reopened.nodes["frames"]["params"]["frames"]==[110,119]
        # A named saved workflow is a separate immutable run snapshot; draft
        # auto-save must not overwrite it. Close immediately before the timer.
        stored=reopened.saved_workflows.save(original)
        reopened._select_nodes(["frames"]);reopened._frame_editor.set_custom(120,124)
        assert reopened.close();app.processEvents()
        again=GraphWindow(root/host,host_filter=host)
        assert not again.pending and again.nodes["frames"]["params"]["frames"]==[120,124]
        assert again.saved_workflows.load(stored.ident).digest==stored.digest
        # Non-object JSON is invalid, but its last valid graph remains intact.
        again._select_nodes(["frames"]);again.props.setPlainText("[]")
        assert not again.finish_parameter_edit() and again.pending
        assert again.nodes["frames"]["params"]["frames"]==[120,124]
        again.discard_pending();assert again.close()
        quick=QuickParameters(host,lambda msg:None);quick.set_graph(original);base=copy.deepcopy(original.document())
        frame=quick._basic[("frames","frames")];frame.set_custom(8,8)
        assert compile_workflow(quick.graph()).tasks[0].draft["frames"]==[8,8]
        mode(frame,"scene");assert compile_workflow(quick.graph()).tasks[0].draft["frames"] is None
        quick.set_live_mode(True);assert "当前场景" in frame.hint.text()
        assert original.document()==base
        quick.close()
    specs=builtins()
    maya=HostOptionsEditor(specs["builtin.maya.export.abc@1.0.0"],{})
    assert maya.value()=={} and "enable_pre_roll" in maya.fields and "space_allow_risk" not in maya.fields
    override,field,_,_=maya.fields["enable_pre_roll"];assert not field.isEnabled()
    override.setChecked(True);field.setChecked(True);assert maya.value()=={"enable_pre_roll":True}
    override.setChecked(False);assert maya.value()=={}
    maya.set_live_mode(True);assert not maya.body.isEnabled() and maya.value()=={}
    maya.set_live_mode(False);assert maya.body.isEnabled()
    preserved={"global_scale":0.123456789,"unknown":True}
    blender=HostOptionsEditor(specs["builtin.blender.export.abc@1.0.0"],preserved)
    assert blender.value()==preserved
    override,field,_,_=blender.fields["export_hair"];override.setChecked(True);field.setChecked(True)
    assert blender.value()==dict(preserved,export_hair=True)
    hair=HostOptionsEditor(specs["builtin.maya.export.hair-fbx@1.0.0"],{})
    assert hair.required and hair.value()=={}
    hair.fields["hair_target"][1].setText("|Rig|Hair")
    hair.fields["controllers"][1].setPlainText("|Rig|Ctrl1\n|Rig|Ctrl2")
    assert hair.value()=={"hair_target":"|Rig|Hair","controllers":["|Rig|Ctrl1","|Rig|Ctrl2"]}
    from workflow_studio.graph import GraphWorkflow
    from workflow_studio.model import Registry
    instance=Registry().instance("builtin.maya.export.hair-fbx@1.0.0")
    quick=QuickParameters("maya",lambda msg:None)
    quick.set_graph(GraphWorkflow.parse(dict(schema=2,name="Hair",nodes=[dict(instance.document(),x=0,y=0)],edges=[],composites=[])))
    quick.show();app.processEvents()
    assert quick.fields[(instance.id,"options")][1].isVisible()
    assert quick.fields[(instance.id,"options")][1].required
    quick.close()
    # Inspector options edit only one key, preserving untouched advanced JSON.
    win=GraphWindow(root/"options",host_filter="maya");win.load_value(build("maya-abc"))
    win._select_nodes(["result"]);field=win._host_option_editors[0]
    raw=json.loads(win.props.toPlainText());raw["options"]["pre_roll_frames"]=12
    win.props.setPlainText(json.dumps(raw))
    override,check,_,_=field.fields["enable_pre_roll"];override.setChecked(True);check.setChecked(True)
    assert json.loads(win.props.toPlainText())["options"]=={"pre_roll_frames":12,"enable_pre_roll":True}
    win.apply();assert not win.pending and win.nodes["result"]["params"]["options"]["pre_roll_frames"]==12
    win.close()
print("Frame modes, invalid bounds, saved reopen, live/worker plan, Chinese options and exact override preservation PASS",w.__name__)
