"""Read only base datablocks; never evaluate, triangulate or change selection."""
from ...mesh_budget_report import COUNTS, SCOPE, bounded_name, validate_request
from ...model import ValidationError


def resolve_targets(task):
    import bpy
    validate_request(task.targets, task.frames)
    if bpy.context.mode != "OBJECT":
        raise ValidationError("Mesh budget requires Object Mode; edit-mode base counts may be stale")
    objects = []
    for name in task.targets:
        obj = bpy.context.view_layer.objects.get(name)
        if obj is None or obj.name != name or obj.type != "MESH" or obj.data is None:
            raise ValidationError("Missing or non-mesh view-layer object: " + name)
        if not bounded_name(obj.data.name):
            raise ValidationError("Mesh datablock name exceeds the report limit or is invalid")
        objects.append(obj)
    return objects


def inspect_current(task):
    # A local integer id represents sharing strictly by actual datablock
    # identity, not its name. No process pointer is emitted to the report.
    objects = resolve_targets(task)
    unique = {}
    rows = []
    for obj in objects:
        mesh = obj.data
        key = mesh.as_pointer()
        if key not in unique:
            counts = dict(zip(COUNTS, map(len, (mesh.vertices, mesh.edges, mesh.polygons, mesh.loops))))
            unique[key] = (len(unique), counts)
        mesh_index, counts = unique[key]
        rows.append(dict(object=obj.name, mesh=mesh.name, mesh_index=mesh_index,
                         counts=counts.copy(), material_slots=len(obj.material_slots),
                         modifiers=len(obj.modifiers)))
    def totals(records):
        return {field: sum(row[field] for row in records) for field in COUNTS}
    return dict(scope=SCOPE, objects=rows, mesh_object_count=len(rows),
                unique_mesh_count=len(unique),
                object_geometry_totals=totals([row["counts"] for row in rows]),
                unique_geometry_totals=totals([counts for _, counts in unique.values()]))


def inspect(job):
    import bpy
    if not bpy.app.background:
        raise RuntimeError("Mesh budget requires isolated background Blender")
    bpy.ops.wm.open_mainfile(filepath=str(job.source), load_ui=False, use_scripts=False)
    return inspect_current(job)
