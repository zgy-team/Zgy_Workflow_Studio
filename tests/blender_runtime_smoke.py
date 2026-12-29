"""Run in Blender --background --factory-startup --disable-autoexec only."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import bpy
from workflow_studio.runtime import Job, run


def locations():
    obj=next(o for o in bpy.context.scene.objects if o.type=="MESH")
    values=[]
    for frame in (101,103):
        bpy.context.scene.frame_set(frame)
        values.append(float(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.x))
    return values


def main():
    assert bpy.app.background
    with tempfile.TemporaryDirectory(prefix="zgy_blender_smoke_") as td:
        root=Path(td)
        source=root/"synthetic.blend"
        out=root/"out";out.mkdir()
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.object.empty_add();parent=bpy.context.object;parent.name="HierarchyParent";parent.location.x=10.0
        bpy.ops.mesh.primitive_cube_add()
        body=bpy.context.object;body.name="RequiredBody";body.parent=parent
        body.location.x=1.0;body.keyframe_insert(data_path="location",frame=101)
        body.location.x=4.0;body.keyframe_insert(data_path="location",frame=103)
        bpy.ops.mesh.primitive_cube_add();sibling=bpy.context.object;sibling.name="ExcludedMesh";sibling.parent=parent
        bpy.context.scene.frame_start=1;bpy.context.scene.frame_end=250
        bpy.ops.wm.save_as_mainfile(filepath=str(source))
        original=hashlib.sha256(source.read_bytes()).hexdigest()
        raw=dict(schema=1,host="blender",source=str(source),output_dir=str(out),name="shot",
                 formats=["abc","fbx","zip"],targets=["RequiredBody"],frames=[101,103],options={})
        profile=root/"job.json";profile.write_text(json.dumps(raw),encoding="utf8")
        # Real script entry point with explicit background process flags.
        result=subprocess.run([bpy.app.binary_path,"--background","--factory-startup","--disable-autoexec",
                               "--python-exit-code","17","--python",str(ROOT/"run_workflow_task.py"),"--","run",str(profile)],
                              cwd=str(root),timeout=180)
        assert result.returncode==0,result.returncode
        assert hashlib.sha256(source.read_bytes()).hexdigest()==original
        assert {p.name for p in out.iterdir()}=={"shot.abc","shot.fbx","shot.zip"}
        with zipfile.ZipFile(out/"shot.zip") as z:
            assert set(z.namelist())=={"shot.abc","shot.fbx"} and z.testzip() is None
        before={p.name:hashlib.sha256(p.read_bytes()).digest() for p in out.iterdir()}
        try:
            run(Job.parse(raw))
            raise AssertionError("must reject overwrite")
        except FileExistsError:
            pass
        assert before=={p.name:hashlib.sha256(p.read_bytes()).digest() for p in out.iterdir()}
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.wm.alembic_import(filepath=str(out/"shot.abc"),as_background_job=False)
        assert {x.name for x in bpy.context.scene.objects if x.type=="MESH"}=={"RequiredBody"}
        abc=locations();assert abs(abc[0]-11)<.1 and abs(abc[1]-14)<.1,abc
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=str(out/"shot.fbx"),anim_offset=0.0)
        assert {x.name for x in bpy.context.scene.objects if x.type=="MESH"}=={"RequiredBody"}
        fbx=locations();assert abs(fbx[0]-11)<.1 and abs(fbx[1]-14)<.1,fbx
        try:
            run(Job.parse(dict(raw,name="bad",targets=["Missing"])))
            raise AssertionError("missing exact target must fail")
        except ValueError:
            pass
        assert not any(p.name.startswith("bad") for p in out.iterdir())
        print("[OK] Blender",bpy.app.version_string,"ABC/FBX readback exact selection frames 101-103",abc,fbx,"source unchanged, ZIP, overwrite and missing selection")


if __name__=="__main__":
    main()
