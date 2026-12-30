"""Only native base-mesh arrays; never edit, evaluate or invoke Mesh.validate."""
from array import array
from ...mesh_topology_report import COUNTS, SCOPE, MAX_ELEMENTS, validate_request
from ...model import ValidationError
from .mesh_budget_report import resolve_targets as resolve_base_meshes


def resolve_targets(task):
    validate_request(task.targets, task.frames)
    objects = resolve_base_meshes(task)  # exact view layer, object mode, bounded names
    unique = set()
    # Bounding raw read iterations + work arrays across all unique datablocks
    # before allocating or walking any actual geometry.
    elements = 0
    for obj in objects:
        mesh = obj.data
        pointer = mesh.as_pointer()
        if pointer in unique:
            continue
        unique.add(pointer)
        elements += len(mesh.vertices) + 2*len(mesh.edges) + len(mesh.loops)
        if elements > MAX_ELEMENTS:
            raise ValidationError("Base topology exceeds the 1000000 vertex + edge-endpoint + face-corner limit")
    return objects


def _counts(mesh):
    vertices, edges, corners = len(mesh.vertices), len(mesh.edges), len(mesh.loops)
    # foreach_get only accesses the existing base data; no modifier/depsgraph
    # evaluation or triangulation. Saturate use counts at 3 to cap memory.
    endpoints = array("i", [0])*(2*edges)
    loop_edges = array("i", [0])*corners
    if endpoints:
        mesh.edges.foreach_get("vertices", endpoints)
    if loop_edges:
        mesh.loops.foreach_get("edge_index", loop_edges)
    used_vertex = bytearray(vertices)
    uses = bytearray(edges)
    for index in endpoints:
        if not 0 <= index < vertices:
            raise ValidationError("Invalid base edge endpoint index")
        used_vertex[index] = 1
    for index in loop_edges:
        if not 0 <= index < edges:
            raise ValidationError("Invalid base face-corner edge index")
        if uses[index] < 3:
            uses[index] += 1
    return dict(vertices=vertices, edges=edges, face_corners=corners,
                isolated_vertices=used_vertex.count(0),
                unused_edges=uses.count(0), one_corner_edges=uses.count(1),
                two_corner_edges=uses.count(2), excess_corner_edges=uses.count(3))


def inspect_current(task):
    objects = resolve_targets(task)
    unique, rows = {}, []
    for obj in objects:
        mesh = obj.data
        key = mesh.as_pointer()
        if key not in unique:
            unique[key] = (len(unique), _counts(mesh))
        mesh_index, counts = unique[key]
        rows.append(dict(object=obj.name, mesh=mesh.name, mesh_index=mesh_index, counts=counts.copy()))
    # Shared datablocks counted once, so two instances do not imply duplicate anomalies.
    counts = [row[1] for row in unique.values()]
    return dict(scope=SCOPE, advisory_only=True, objects=rows, mesh_object_count=len(rows),
                unique_mesh_count=len(unique),
                unique_topology_totals={key: sum(c[key] for c in counts) for key in COUNTS})


def inspect(job):
    import bpy
    if not bpy.app.background:
        raise RuntimeError("Base topology requires isolated background Blender")
    bpy.ops.wm.open_mainfile(filepath=str(job.source), load_ui=False, use_scripts=False)
    return inspect_current(job)
