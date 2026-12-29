"""Current Blender scene via native sidebar operators, not background file reload."""
import bpy,tempfile,sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.templates import build
from workflow_studio.live import current_binding
import workflow_studio_blender as addon
with tempfile.TemporaryDirectory(prefix="studio_live_blender_") as td:
    root=Path(td).resolve()
    bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.mesh.primitive_uv_sphere_add()
    path=root/"saved.blend";bpy.ops.wm.save_as_mainfile(filepath=str(path))
    original=hashlib.sha256(path.read_bytes()).hexdigest()
    bpy.ops.mesh.primitive_cube_add();mesh=bpy.context.object;mesh.name="UnsavedMesh"
    for frame,x in ((12,10),(15,20)):
        mesh.location.x=x;mesh.keyframe_insert(data_path="location",frame=frame)
    scene=bpy.context.scene;scene.frame_start=10;scene.frame_end=30;scene.frame_set(12)
    binding=current_binding("blender")
    assert binding.selection==("UnsavedMesh",) and binding.dirty in (True,None),binding
    addon.register()
    try:
        wm=bpy.context.window_manager;wm.zgws_root=str(ROOT)
        opts=dict(source=str(root/"nonexistent.blend"),directory=str(root))
        def invoke(template,**kw):
            graph=build(template,dict(opts,**kw))
            file=root/"workflow.json";file.write_text(json.dumps(graph.document()),encoding="utf8")
            wm.zgws_workflow=str(file)
            assert bpy.ops.zgws.live_preflight()=={"FINISHED"}
            assert bpy.ops.zgws.live_run()=={"FINISHED"}
        invoke("blender-obj",frames=[15,15])
        out=root/"saved_obj.obj"
        points=[tuple(map(float,l.split()[1:4])) for l in out.read_text().splitlines() if l.startswith("v ")]
        assert len(points)==8 and min(v[0] for v in points)==19 and max(v[0] for v in points)==21,points
        after=current_binding("blender")
        assert after.selection==binding.selection and after.frame==12 and bpy.context.view_layer.objects.active.name=="UnsavedMesh"
        invoke("blender-report")
        report=json.loads((root/"saved_scene_report.json").read_text(encoding="utf8"))
        assert report["execution_mode"]=="current_scene" and report["unsaved_changes"] in (True,None)
        assert "UnsavedMesh" in report["meshes"]["names"] and report["timeline"]["current"]["minTime"]==10
        invoke("blender-timing")
        timing=json.loads((root/"saved_timing.json").read_text(encoding="utf8"))
        assert timing["playback_status"]=="live" and timing["playback_range"]==[10,30]
        assert timing["animation_extent"]==[12,15]
        invoke("blender-fbx",frames=[12,15])
        assert (root/"saved_fbx.fbx").stat().st_size>0
        assert current_binding("blender").selection==binding.selection and current_binding("blender").frame==12
        assert current_binding("blender").playback==(10,30)
        bpy.ops.mesh.primitive_uv_sphere_add();child=bpy.context.object
        child.name="NotSelectedChild";child.parent=mesh
        child.select_set(False);mesh.select_set(True);bpy.context.view_layer.objects.active=mesh
        invoke("blender-transforms",frames=[12,15])
        transforms=json.loads((root/"saved_transforms.json").read_text(encoding="utf8"))
        assert transforms["targets"]==["UnsavedMesh"] and transforms["samples"][0][0]["channels"]["translate"][0]==10
        assert transforms["samples"][-1][0]["channels"]["translate"][0]==20
        invoke("blender-abc",frames=[12,15])
        assert (root/"saved_abc.abc").stat().st_size>0
        assert current_binding("blender").selection==binding.selection and current_binding("blender").frame==12
        assert current_binding("blender").playback==(10,30) and bpy.context.view_layer.objects.active.name=="UnsavedMesh"
        assert hashlib.sha256(path.read_bytes()).hexdigest()==original
        assert bpy.data.filepath==str(path) and bpy.data.objects.get("UnsavedMesh")
    finally:addon.unregister()
    bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.fbx(filepath=str(root/"saved_fbx.fbx"))
    assert bpy.data.objects.get("UnsavedMesh") and not bpy.data.objects.get("Sphere")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.wm.alembic_import(filepath=str(root/"saved_abc.abc"),as_background_job=False)=={"FINISHED"}
    assert bpy.data.objects.get("UnsavedMesh") and not bpy.data.objects.get("Sphere")
    assert not bpy.data.objects.get("NotSelectedChild")
    for frame,x in ((12,10),(15,20)):
        bpy.context.scene.frame_set(frame)
        evaluated=bpy.data.objects["UnsavedMesh"].evaluated_get(bpy.context.evaluated_depsgraph_get())
        assert abs(evaluated.matrix_world.translation.x-x)<1e-4,evaluated.matrix_world.translation.x
    bpy.ops.wm.read_factory_settings(use_empty=True)  # release the cache file before cleanup
print("LIVE BLENDER native sidebar current scene preflight + run, no file reload PASS",bpy.app.version_string)
