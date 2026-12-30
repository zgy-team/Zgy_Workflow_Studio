"""Read base polygon slot indices and effective per-object material slots only."""
from array import array
from ...mesh_budget_report import bounded_name
from ...mesh_material_report import COUNTS, SCOPE, MAX_POLYGONS, MAX_SLOTS, validate_request
from ...model import ValidationError
from .mesh_budget_report import resolve_targets as resolve_base_meshes


def resolve_targets(task):
    validate_request(task.targets, task.frames)
    objects = resolve_base_meshes(task)
    # Shared meshes may resolve different materials via OBJECT overrides.
    # Bound the per-object total before any face array allocation or slot walk.
    if sum(len(obj.data.polygons) for obj in objects) > MAX_POLYGONS:
        raise ValidationError("Base material assignment exceeds 1000000 object polygons")
    if sum(len(obj.material_slots) for obj in objects) > MAX_SLOTS:
        raise ValidationError("Base material assignment exceeds 1024 object material slots")
    return objects


def _object_row(obj):
    slots = []
    for slot in obj.material_slots:
        material = slot.material.name if slot.material is not None else None
        if slot.link not in ("OBJECT", "DATA") or (material is not None and not bounded_name(material)):
            raise ValidationError("Unsupported material slot metadata")
        slots.append(dict(link=slot.link, material=material, faces=0))
    polygons = obj.data.polygons
    indices = array("i", [0])*len(polygons)
    if indices:
        polygons.foreach_get("material_index", indices)
    no_slot, out_of_range = 0, 0
    for index in indices:
        if 0 <= index < len(slots):
            slots[index]["faces"] += 1
        elif not slots and index == 0:
            # Blender's default material index is zero even for meshes
            # with no slots. That can be intentional, not an invalid index.
            no_slot += 1
        else:
            out_of_range += 1
    counts = dict(polygons=len(polygons),
                  assigned_faces=sum(s["faces"] for s in slots if s["material"] is not None),
                  empty_slot_faces=sum(s["faces"] for s in slots if s["material"] is None),
                  no_slot_faces=no_slot, out_of_range_faces=out_of_range,
                  slots=len(slots), empty_slots=sum(s["material"] is None for s in slots),
                  unused_slots=sum(s["faces"] == 0 for s in slots),
                  object_link_slots=sum(s["link"] == "OBJECT" for s in slots))
    return dict(object=obj.name, mesh=obj.data.name, slots=slots, counts=counts)


def inspect_current(task):
    objects = resolve_targets(task)
    rows = [_object_row(obj) for obj in objects]
    return dict(scope=SCOPE, advisory_only=True, objects=rows, mesh_object_count=len(rows),
                object_material_totals={key: sum(row["counts"][key] for row in rows) for key in COUNTS})


def inspect(job):
    import bpy
    if not bpy.app.background:
        raise RuntimeError("Base material assignment requires isolated background Blender")
    bpy.ops.wm.open_mainfile(filepath=str(job.source), load_ui=False, use_scripts=False)
    return inspect_current(job)
