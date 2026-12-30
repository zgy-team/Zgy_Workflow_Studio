"""Read stored legacy active Action curve counts, never evaluate pose or change time."""
from ...mesh_budget_report import bounded_name
from ...armature_action_report import (CHANNELS, CHANNEL_COUNTS, COUNTS, REASONS, SCOPE,
                                       MAX_BONES, MAX_CONSTRAINTS, MAX_NLA_TRACKS, MAX_DRIVERS,
                                       MAX_CURVES, MAX_POINTS, validate_request)
from ...model import ValidationError


def resolve_targets(task):
    import bpy
    validate_request(task.targets, task.frames)
    if bpy.context.mode != "OBJECT":
        raise ValidationError("Armature Action coverage requires Object Mode")
    objects = []
    bones = 0
    for name in task.targets:
        obj = bpy.context.view_layer.objects.get(name)
        if obj is None or obj.name != name or obj.type != "ARMATURE" or obj.pose is None:
            raise ValidationError("Missing or non-armature view-layer object: "+name)
        if not bounded_name(obj.data.name):
            raise ValidationError("Armature data name exceeds report limit")
        bones += len(obj.pose.bones)
        if bones > MAX_BONES:
            raise ValidationError("Armature Action coverage exceeds 8192 object pose bones")
        objects.append(obj)
    return objects


def action_model(action, version):
    # 4.3 is verified. Newer hosts may expose legacy compatibility properties
    # that return only one layered/slot channel bag. Never guess which bag
    # belongs to the selected armature or read that compatibility projection.
    if (tuple(version)[:2] != (4, 3) or hasattr(action, "slots") or hasattr(action,"layers")
            or hasattr(action,"is_action_layered") or hasattr(action,"is_action_legacy")
            or not hasattr(action,"fcurves")):
        return "unsupported_action_model"
    return "applicable"


def _row(obj, version):
    data = obj.animation_data
    action = data.action if data is not None else None
    status = ("no_animation_data" if data is None else "no_active_action" if action is None
              else action_model(action,version))
    if action is not None and not bounded_name(action.name):
        raise ValidationError("Action name exceeds report limit")
    return dict(object=obj.name, armature=obj.data.name, status=status, action=action.name if action else None,
                bones=len(obj.pose.bones), deform_bones=sum(b.bone.use_deform for b in obj.pose.bones),
                nla_tracks=len(data.nla_tracks) if data is not None else 0,
                drivers=len(data.drivers) if data is not None else 0,
                object_constraints=len(obj.constraints),
                pose_constraints=sum(len(b.constraints) for b in obj.pose.bones),
                counts=None, channels=None), action


def _inspect_action(obj, action, point_budget):
    paths = {}
    for bone in obj.pose.bones:
        for channel in CHANNELS:
            # Blender's own RNA path quoting, not a fragile regex.
            path = bone.path_from_id(channel)
            if path in paths:
                raise ValidationError("Ambiguous pose-bone transform path")
            paths[path] = (bone.name,channel,bone.bone.use_deform)
    channels = {name:{key:0 for key in CHANNEL_COUNTS} for name in CHANNELS}
    keyed = {name:set() for name in CHANNELS}
    deform = {name:set() for name in CHANNELS}
    other, invalid, points, seen = 0, 0, 0, set()
    for curve in action.fcurves:
        keys, samples = len(curve.keyframe_points), len(curve.sampled_points)
        points += keys + samples
        point_budget += keys + samples
        if point_budget > MAX_POINTS:
            raise ValidationError("Armature Action coverage exceeds 2000000 stored curve points")
        target = paths.get(curve.data_path)
        if target is None:
            other += 1
            continue
        name, channel, is_deform = target
        index = curve.array_index
        if not 0 <= index < CHANNELS[channel]:
            invalid += 1
            continue
        identity = (name,channel,index)
        if identity in seen:
            raise ValidationError("Duplicate pose transform curve")
        seen.add(identity)
        c = channels[channel]
        c["curves"] += 1
        c["muted_curves"] += bool(curve.mute)
        if keys and samples:
            raise ValidationError("Ambiguous mixed keyframe/sample pose curve")
        if keys:
            c["keyed_curves"] += 1
            c["keyframes"] += keys
            keyed[channel].add(name)
            if is_deform:
                deform[channel].add(name)
        elif samples:
            c["sampled_curves"] += 1
            c["samples"] += samples
        else:
            c["empty_curves"] += 1
    for ch,c in channels.items():
        c["keyed_bones"] = len(keyed[ch])
        c["keyed_deform_bones"] = len(deform[ch])
    counts = dict(action_curves=len(action.fcurves),action_points=points,other_curves=other,invalid_index_curves=invalid,
                  keyed_bones=len(set().union(*keyed.values())),
                  keyed_deform_bones=len(set().union(*deform.values())),
                  transform_keyframes=sum(c["keyframes"] for c in channels.values()),
                  transform_samples=sum(c["samples"] for c in channels.values()))
    return counts, channels, point_budget


def inspect_current(task):
    import bpy
    objects = resolve_targets(task)
    rows = []
    constraints = tracks = drivers = curves = point_budget = 0
    for obj in objects:
        row, action = _row(obj,bpy.app.version)
        constraints += row["object_constraints"]+row["pose_constraints"]
        tracks += row["nla_tracks"]
        drivers += row["drivers"]
        if constraints > MAX_CONSTRAINTS or tracks > MAX_NLA_TRACKS or drivers > MAX_DRIVERS:
            raise ValidationError("Armature Action coverage exceeds constraint/NLA/driver count limits")
        if row["status"] == "applicable":
            curves += len(action.fcurves)
            if curves > MAX_CURVES:
                raise ValidationError("Armature Action coverage exceeds 16384 object Action curves")
            row["counts"],row["channels"],point_budget=_inspect_action(obj,action,point_budget)
        rows.append(row)
    totals = {key:sum(row["counts"][key] for row in rows if row["counts"] is not None) for key in COUNTS}
    channel_totals = {ch:{key:sum(row["channels"][ch][key] for row in rows if row["channels"] is not None)
                          for key in CHANNEL_COUNTS} for ch in CHANNELS}
    statuses = {reason:sum(row["status"]==reason for row in rows) for reason in REASONS}
    return dict(scope=SCOPE,advisory_only=True,objects=rows,armature_object_count=len(rows),
                applicable_objects=statuses["applicable"],status_counts=statuses,
                applicable_totals=totals,channel_totals=channel_totals,
                stored_points_counted=point_budget)


def inspect(job):
    import bpy
    if not bpy.app.background:
        raise RuntimeError("Armature Action coverage requires isolated background Blender")
    bpy.ops.wm.open_mainfile(filepath=str(job.source),load_ui=False,use_scripts=False)
    return inspect_current(job)
