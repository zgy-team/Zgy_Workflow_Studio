"""Read evaluated Blender object transforms; rotation representation is explicit."""
from ...model import ValidationError
from ...transform_report import validate_request,finite

def resolve_targets(targets):
    import bpy
    objects=[]
    for name in targets:
        obj=bpy.context.view_layer.objects.get(name)
        if obj is None or obj.name!=name:raise ValidationError("Missing current view-layer object: "+name)
        objects.append(obj)
    return objects

def inspect_current(task):
    import bpy
    validate_request(task.targets,task.frames);objects=resolve_targets(task.targets)
    scene=bpy.context.scene;old=(scene.frame_current,scene.frame_subframe);rows=[]
    try:
        for frame in range(task.frames[0],task.frames[1]+1):
            scene.frame_set(frame)
            if scene.frame_current!=frame:raise ValidationError("Host rejected sample frame")
            deps=bpy.context.evaluated_depsgraph_get();values=[]
            for obj in objects:
                obj=obj.evaluated_get(deps);mode=obj.rotation_mode
                rotation=obj.rotation_quaternion if mode=="QUATERNION" else obj.rotation_axis_angle if mode=="AXIS_ANGLE" else obj.rotation_euler
                values.append(dict(channels=dict(translate=finite(obj.location),rotate=finite(rotation),rotation_mode=mode,scale=finite(obj.scale)),
                                   world_matrix=finite(x for row in obj.matrix_world for x in row)))
            rows.append(values)
    finally:
        if (scene.frame_current,scene.frame_subframe)!=old:scene.frame_set(old[0],subframe=old[1])
    return dict(targets=list(task.targets),first_frame=task.frames[0],last_frame=task.frames[1],
                samples=rows,matrix_layout="Blender row-major, translation elements 3,7,11",
                channel_units=dict(translation="Blender units",rotation="radians or quaternion WXYZ or axis-angle angle XYZ"))

def inspect(job):
    import bpy
    if not bpy.app.background:raise RuntimeError("Transform report requires isolated Blender")
    bpy.ops.wm.open_mainfile(filepath=str(job.source),load_ui=False,use_scripts=False)
    return inspect_current(job)
