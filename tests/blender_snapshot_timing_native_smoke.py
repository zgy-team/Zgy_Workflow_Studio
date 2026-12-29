"""Real isolated Blender: typed workflow -> OBJ at chosen frame + timing report."""
import bpy,tempfile,sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.templates import build
from workflow_studio.compiler import compile_workflow
from workflow_studio.runtime.runner import run
from workflow_studio.runtime.model import Job
with tempfile.TemporaryDirectory(prefix="studio_obj_blender_") as td:
    d=Path(td).resolve();out=d/"output";out.mkdir()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_cube_add();mesh=bpy.context.object;mesh.name="SelectedMesh"
    for frame,x in ((101,1),(103,9),(105,15)):
        mesh.location.x=x;mesh.keyframe_insert(data_path="location",frame=frame)
    bpy.ops.mesh.primitive_uv_sphere_add();bpy.context.object.name="ExcludedMesh"
    bpy.ops.mesh.primitive_cube_add();bpy.context.object.name="ExcludedChild";bpy.context.object.parent=mesh
    bpy.ops.mesh.primitive_cube_add();bpy.context.object.name="HiddenMesh";bpy.context.object.hide_viewport=True
    bpy.ops.object.empty_add();bpy.context.object.name="Empty"
    scene=bpy.context.scene;scene.frame_start=101;scene.frame_end=103;scene.render.fps=30
    source=d/"fixture.blend";bpy.ops.wm.save_as_mainfile(filepath=str(source))
    before=hashlib.sha256(source.read_bytes()).hexdigest()
    def invoke(template,**ctx):
        plan=compile_workflow(build(template,dict(source=str(source),directory=str(out),**ctx)))
        return run(Job.parse(plan.tasks[0].draft))[0]
    obj=invoke("blender-obj",targets=["SelectedMesh"],frames=[103,103])
    points=[tuple(map(float,line.split()[1:4])) for line in obj.read_text().splitlines() if line.startswith("v ")]
    assert len(points)==8 and min(v[0] for v in points)==8 and max(v[0] for v in points)==10,points
    assert not list(out.glob("*.mtl"))
    report=json.loads(invoke("blender-timing",frames=[101,103]).read_text(encoding="utf8"))
    assert report["playback_range"]==[101,103] and report["fps"]==30,report
    assert report["animation_extent"]==[101,105] and report["extent_outside_comparison"] is None,report
    draft=compile_workflow(build("blender-obj",dict(source=str(source),directory=str(out),targets=["SelectedMesh"],frames=[103,103]))).tasks[0].draft
    for target in ("Missing","HiddenMesh","Empty"):
        try:run(Job.parse(dict(draft,name="invalid",targets=[target])))
        except ValueError:pass
        else:raise AssertionError("Invalid target accepted: "+target)
        assert not (out/"invalid.obj").exists()
    try:run(Job.parse(draft))
    except FileExistsError:pass
    else:raise AssertionError("Existing output overwritten")
    assert hashlib.sha256(source.read_bytes()).hexdigest()==before
print("BLENDER OBJ + TIMING exact selected geometry, chosen frame, action range and source unchanged",bpy.app.version_string)
