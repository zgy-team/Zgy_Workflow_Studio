"""Inspect base mesh vertex weights; no bind, pose evaluation or scene changes."""
import math
from ...mesh_budget_report import bounded_name
from ...skin_coverage_report import (COUNTS, SCOPE, REASONS, MAX_VERTICES, MAX_MODIFIERS,
                                      MAX_GROUPS, MAX_BONES, MAX_WEIGHTS, SUM_TOLERANCE,
                                      INFLUENCE_ADVISORY, validate_request)
from ...model import ValidationError
from .mesh_budget_report import resolve_targets as resolve_base_meshes


def resolve_targets(task):
    validate_request(task.targets, task.frames)
    objects = resolve_base_meshes(task)
    # Shared Mesh weights must resolve against each object's own armature and
    # vertex-group mapping. Bound all object work, not only unique datablocks.
    if sum(len(obj.data.vertices) for obj in objects) > MAX_VERTICES:
        raise ValidationError("Base skin coverage exceeds 1000000 object vertices")
    if sum(len(obj.modifiers) for obj in objects) > MAX_MODIFIERS:
        raise ValidationError("Base skin coverage exceeds 4096 object modifiers")
    if sum(len(obj.vertex_groups) for obj in objects) > MAX_GROUPS:
        raise ValidationError("Base skin coverage exceeds 4096 object vertex groups")
    return objects


def _binding(obj):
    modifiers = [mod for mod in obj.modifiers if mod.type == "ARMATURE"]
    if not modifiers:
        return REASONS[1], None
    if len(modifiers) != 1:
        return REASONS[2], None
    mod = modifiers[0]
    if not mod.show_viewport or not mod.show_render:
        return REASONS[3], None
    target = mod.object
    if target is None or target.type != "ARMATURE" or target.data is None:
        return REASONS[4], None
    if (not mod.use_vertex_groups or mod.use_bone_envelopes or mod.vertex_group
            or mod.use_multi_modifier):
        return REASONS[5], None
    return REASONS[0], target


def _object_row(obj, reason, target, total_weights):
    row = dict(object=obj.name, mesh=obj.data.name, vertices=len(obj.data.vertices),
               modifiers=len(obj.modifiers), vertex_groups=len(obj.vertex_groups),
               status=reason, armature=None, counts=None, armature_bones=0)
    if target is None:
        return row, total_weights
    row["armature_bones"] = len(target.data.bones)
    bones = {bone.name for bone in target.data.bones if bone.use_deform}
    if not bones:
        row["status"] = "no_deform_bones"
        return row, total_weights
    if not bounded_name(target.name):
        raise ValidationError("Armature object name exceeds report limit")
    row["armature"] = target.name
    group_ids = {group.index for group in obj.vertex_groups}
    deform_ids = {group.index for group in obj.vertex_groups if group.name in bones}
    counts = dict(vertices=row["vertices"], armature_bones=row["armature_bones"],
                  deform_bones=len(bones),vertex_groups=row["vertex_groups"],
                  matched_deform_groups=len(deform_ids),weight_entries=0,positive_deform_entries=0,
                  zero_positive_vertices=0,sum_outside_tolerance_vertices=0,over_four_vertices=0)
    for vertex in obj.data.vertices:
        # RNA length is cheap; reject before entering the collection if this
        # vertex would exceed the aggregate read budget.
        entries = len(vertex.groups)
        total_weights += entries
        if total_weights > MAX_WEIGHTS:
            raise ValidationError("Base skin coverage exceeds 4000000 object weight entries")
        counts["weight_entries"] += entries
        positive = []
        seen = set()
        for group in vertex.groups:
            idx, weight = group.group, group.weight
            if idx not in group_ids or idx in seen or not math.isfinite(weight) or not 0 <= weight <= 1:
                raise ValidationError("Invalid base vertex-group weight record")
            seen.add(idx)
            if idx in deform_ids and weight > 0:
                positive.append(weight)
        counts["positive_deform_entries"] += len(positive)
        if not positive:
            counts["zero_positive_vertices"] += 1
        else:
            if abs(math.fsum(positive)-1) > SUM_TOLERANCE:
                counts["sum_outside_tolerance_vertices"] += 1
            if len(positive) > INFLUENCE_ADVISORY:
                counts["over_four_vertices"] += 1
    row["counts"] = counts
    return row, total_weights


def inspect_current(task):
    objects = resolve_targets(task)
    bindings = [_binding(obj) for obj in objects]
    if sum(len(target.data.bones) for _, target in bindings if target is not None) > MAX_BONES:
        raise ValidationError("Base skin coverage exceeds 32768 object armature bones")
    rows, total_weights = [], 0
    for obj, (reason, target) in zip(objects, bindings):
        row, total_weights = _object_row(obj, reason, target, total_weights)
        rows.append(row)
    totals = {key: sum(row["counts"][key] for row in rows if row["counts"] is not None) for key in COUNTS}
    applicable = sum(row["status"] == "applicable" for row in rows)
    reason_counts = {reason: sum(row["status"] == reason for row in rows) for reason in REASONS}
    return dict(scope=SCOPE, advisory_only=True, sum_tolerance=SUM_TOLERANCE,
                influence_advisory=INFLUENCE_ADVISORY, objects=rows, mesh_object_count=len(rows),
                applicable_objects=applicable, status_counts=reason_counts,
                applicable_totals=totals)


def inspect(job):
    import bpy
    if not bpy.app.background:
        raise RuntimeError("Base skin coverage requires isolated background Blender")
    bpy.ops.wm.open_mainfile(filepath=str(job.source), load_ui=False, use_scripts=False)
    return inspect_current(job)
