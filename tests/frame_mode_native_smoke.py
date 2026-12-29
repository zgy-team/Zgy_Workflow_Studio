"""Native Alembic readback validates scene-follow vs custom in both modes."""
import tempfile,sys,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.templates import build
from workflow_studio.live import run_live,compile_live,current_binding
from workflow_studio.compiler import compile_workflow
from workflow_studio.runtime.model import Job
from workflow_studio.runtime.runner import run

def test(host):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve()
        if host=="maya":
            import maya.cmds as cmds
            cmds.file(new=True,force=True);cmds.polyCube(name="Body");target="|Body"
            for frame,x in ((101,1),(106,6),(201,10),(204,14)):cmds.setKeyframe(target,attribute="translateX",time=frame,value=x)
            cmds.playbackOptions(minTime=101,maxTime=106,animationStartTime=101,animationEndTime=106)
            cmds.currentTime(101);path=root/"source.ma";cmds.file(rename=str(path));cmds.file(save=True,type="mayaAscii")
            cmds.playbackOptions(minTime=201,maxTime=204);cmds.select(target);cmds.currentTime(201)
        else:
            import bpy
            bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.mesh.primitive_cube_add();obj=bpy.context.object;obj.name="Body";target=obj.name
            for frame,x in ((101,1),(106,6),(201,10),(204,14)):obj.location.x=x;obj.keyframe_insert(data_path="location",frame=frame)
            scene=bpy.context.scene;scene.frame_start=101;scene.frame_end=106;scene.frame_set(101)
            path=root/"source.blend";bpy.ops.wm.save_as_mainfile(filepath=str(path))
            scene.frame_start=201;scene.frame_end=204;scene.frame_set(201)
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        expected_outputs=[]
        before=current_binding(host)
        for label,frames,expected in (("live_scene",None,(201,204)),("live_custom",[202,203],(202,203))):
            out=root/label;out.mkdir()
            graph=build(host+"-abc",dict(directory=str(out),frames=frames))
            plan=compile_live(graph,host);assert plan.tasks[0].frames==expected
            output=run_live(graph,host,expected=plan)[0]
            assert current_binding(host)==before and hashlib.sha256(path.read_bytes()).hexdigest()==sha
            expected_outputs.append((output,expected))
        for label,frames,expected in (("saved_scene",None,(101,106)),("saved_custom",[102,104],(102,104))):
            out=root/label;out.mkdir()
            graph=build(host+"-abc",dict(source=str(path),directory=str(out),targets=[target],frames=frames))
            task=compile_workflow(graph).tasks[0];assert task.draft["frames"]==frames
            run(Job.parse(task.draft))
            expected_outputs.append((out/"source_abc.abc",expected))
            assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
        for output,expected in expected_outputs:
            assert output.is_file()
            if host=="maya":
                cmds.file(new=True,force=True);cmds.loadPlugin("AbcImport",quiet=True)
                cmds.AbcImport(str(output),mode="import",fitTimeRange=True)
                actual=(cmds.playbackOptions(q=True,minTime=True),cmds.playbackOptions(q=True,maxTime=True))
            else:
                bpy.ops.wm.read_factory_settings(use_empty=True)
                assert bpy.ops.wm.alembic_import(filepath=str(output),as_background_job=False,set_frame_range=True)=={"FINISHED"}
                scene=bpy.context.scene;actual=(scene.frame_start,scene.frame_end)
            assert actual==expected,(host,output,actual,expected)
            print(host,output.parent.name,actual,"PASS",flush=True)
        if host=="blender":bpy.ops.wm.read_factory_settings(use_empty=True)
        else:cmds.file(new=True,force=True)
if __name__=="__main__":
    try:import bpy
    except ImportError:
        import maya.standalone
        maya.standalone.initialize(name="python")
        try:test("maya")
        finally:maya.standalone.uninitialize()
    else:test("blender")
