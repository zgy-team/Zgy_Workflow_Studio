"""Run as isolated Blender --background --factory-startup --python this script."""
import bpy,tempfile,sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.runtime.runner import run
from workflow_studio.runtime.model import Job
with tempfile.TemporaryDirectory(prefix="zgy_blender_report_") as td:
    d=Path(td);bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_cube_add();bpy.context.object.name="ReportMesh"
    bpy.ops.object.camera_add();bpy.context.object.name="ReportCamera"
    bpy.context.scene.frame_start=101;bpy.context.scene.frame_end=104;bpy.context.scene.render.fps=30
    src=d/"scene.blend";bpy.ops.wm.save_as_mainfile(filepath=str(src))
    before=hashlib.sha256(src.read_bytes()).hexdigest()
    result=run(Job.parse(dict(schema=1,host="blender",source=str(src),output_dir=td,name="report",formats=["scene-report"],targets=[],frames=None,options={})))
    report=json.loads(result[0].read_text(encoding="utf8"))
    assert report["meshes"]["names"]==["ReportMesh"] and report["cameras"]["names"]==["ReportCamera"]
    assert report["timeline"]["saved"]=={"minTime":101,"maxTime":104} and report["fps"]==30
    assert hashlib.sha256(src.read_bytes()).hexdigest()==before
print("BLENDER REPORT: exact objects, camera, frames and source unchanged",bpy.app.version_string)
