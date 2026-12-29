"""Blender native selected-mesh OBJ export at an explicit frame."""
from ...model import ValidationError

def export(job,path):
    import bpy
    if not bpy.app.background:raise RuntimeError("OBJ snapshot requires background Blender")
    bpy.ops.wm.open_mainfile(filepath=str(job.source),load_ui=False,use_scripts=False)
    export_current(job,path)

def resolve_targets(job):
    import bpy
    layer=bpy.context.view_layer
    objects=[]
    for name in job.targets:
        obj=layer.objects.get(name)
        if obj is None or obj.name!=name or obj.type!="MESH" or not obj.visible_get(view_layer=layer) or obj.hide_select:
            raise ValidationError("Mesh is missing, hidden or not selectable in the active view layer: "+name)
        objects.append(obj)
    return objects

def export_current(job,path):
    import bpy
    scene=bpy.context.scene;layer=bpy.context.view_layer
    objects=resolve_targets(job)
    scene.frame_set(job.frames[0])
    if scene.frame_current!=job.frames[0]:raise ValidationError("Blender could not evaluate requested frame")
    for obj in layer.objects:obj.select_set(False,view_layer=layer)
    for obj in objects:obj.select_set(True,view_layer=layer)
    if {obj.name for obj in bpy.context.selected_objects}!=set(job.targets):
        raise ValidationError("Blender selection differs from requested meshes")
    result=bpy.ops.wm.obj_export(filepath=str(path),export_animation=False,export_selected_objects=True,
        export_materials=False,apply_modifiers=True,export_uv=True,export_normals=True)
    if "FINISHED" not in result:raise RuntimeError("Blender OBJ export did not finish")
