"""Native current and saved scene transform report with parent offsets and time restore."""
import sys,tempfile,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.templates import build
from workflow_studio.live import run_live,current_binding
from workflow_studio.compiler import compile_workflow
from workflow_studio.runtime.model import Job
from workflow_studio.runtime.runner import run

def read(path):return json.loads(path.read_text(encoding="utf8"))
def check(report,host,values,world):
    assert report["first_frame"]==12 and report["last_frame"]==14
    for row,local,global_ in zip(report["samples"],values,world):
        assert len(row)==1
        assert abs(row[0]["channels"]["translate"][0]-local)<1e-4,row
        assert abs(row[0]["world_matrix"][12 if host=="maya" else 3]-global_)<1e-4,row

def test(host):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve()
        if host=="maya":
            import maya.cmds as cmds
            cmds.file(new=True,force=True)
            parent=cmds.group(empty=True,name="Parent");target=cmds.createNode("transform",name="Sample",parent=parent)
            target="|Parent|Sample";cmds.setAttr("|Parent.translateX",10)
            for frame,x in ((12,1),(13,2),(14,3)):cmds.setKeyframe(target,attribute="translateX",time=frame,value=x)
            path=root/"source.ma";cmds.file(rename=str(path));cmds.file(save=True,type="mayaAscii")
            cmds.setAttr("|Parent.translateX",20);cmds.currentTime(12);cmds.select(target)
        else:
            import bpy
            bpy.ops.wm.read_factory_settings(use_empty=True);scene=bpy.context.scene
            parent=bpy.data.objects.new("Parent",None);scene.collection.objects.link(parent)
            bpy.ops.mesh.primitive_cube_add();obj=bpy.context.object;obj.name="Sample";obj.parent=parent;target=obj.name;parent.location.x=10
            for frame,x in ((12,1),(13,2),(14,3)):obj.location.x=x;obj.keyframe_insert(data_path="location",frame=frame)
            path=root/"source.blend";bpy.ops.wm.save_as_mainfile(filepath=str(path))
            parent.location.x=20;scene.frame_set(12)
        sha=hashlib.sha256(path.read_bytes()).hexdigest();before=current_binding(host)
        current_dir=root/"live";current_dir.mkdir()
        graph=build(host+"-transforms",dict(directory=str(current_dir),frames=[12,14]))
        report=read(run_live(graph,host)[0]);check(report,host,[1,2,3],[21,22,23]);assert report["execution_mode"]=="current_scene"
        assert current_binding(host)==before and hashlib.sha256(path.read_bytes()).hexdigest()==sha
        graph=build(host+"-transforms",dict(source=str(path),directory=str(root),targets=[target],frames=[12,14]))
        task=compile_workflow(graph).tasks[0]
        run(Job.parse(task.draft))
        check(read(root/"source_transforms.json"),host,[1,2,3],[11,12,13])
        assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
        print("Native transform reports PASS",host,flush=True)

if __name__=="__main__":
    try:import bpy
    except ImportError:
        import maya.standalone
        maya.standalone.initialize(name="python")
        try:test("maya")
        finally:maya.standalone.uninitialize()
    else:test("blender")
