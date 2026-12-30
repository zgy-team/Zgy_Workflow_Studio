"""Read-only, bounded projections from report outputs witnessed at native receipt time."""
import hashlib
import math
import os
import stat
from pathlib import Path

from .module_paths import decode_json, safe_path
from .runtime.model import ValidationError
from .runtime.task_profile import _bytes, _replace
from .web_run_history import _read, _run_id

LIMIT = 256 * 1024
MAX_REPORTS = 8
KINDS = {"builtin.%s.inspect.%s@%s" % (host, kind, version): (host, kind)
         for host in ("maya", "blender")
         for kind, version in (("scene", "1.1.0"), ("timing", "1.0.0"), ("transform", "1.0.0"))}
KINDS["builtin.blender.inspect.mesh-budget@1.0.0"] = ("blender", "mesh-budget")
KINDS["builtin.blender.inspect.mesh-topology@1.0.0"] = ("blender", "mesh-topology")
KINDS["builtin.blender.inspect.mesh-material@1.0.0"] = ("blender", "mesh-material")
KINDS["builtin.blender.inspect.skin-coverage@1.0.0"] = ("blender", "skin-coverage")
KINDS["builtin.blender.inspect.armature-action@1.0.0"] = ("blender", "armature-action")
MISSING = "此报告没有可核对的预览凭据（旧记录或未完成核对），不会重新执行"


def _require(ok, message="报告字段不完整或类型不符"):
    if not ok:
        raise ValidationError(message)


def _identity(s):
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def _read_report(path, root, expected=None):
    path = safe_path(path)
    _require(safe_path(root) in path.parents and path.suffix.lower() == ".json", "报告不在本次授权输出目录")
    initial = path.lstat()
    _require(stat.S_ISREG(initial.st_mode) and initial.st_nlink == 1, "报告不是独立普通文件")
    _require(0 < initial.st_size <= LIMIT, "报告为空或超过 256 KiB 预览上限")
    identity = _identity(initial)
    _require(expected is None or expected == identity, "报告已变化，未读取内容")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) |
                 getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as stream:
        _require(_identity(os.fstat(fd)) == identity, "报告已变化")
        raw = stream.read(LIMIT + 1)
        _require(len(raw) == initial.st_size and _identity(os.fstat(fd)) == identity
                 and _identity(safe_path(path).lstat()) == identity, "读取时报告已变化")
    return identity, raw


def capture(entries, index, node, root):
    """Called immediately after poll verifies this exact task. Never changes run status."""
    if node.ref not in KINDS or len(entries) >= MAX_REPORTS or index in entries:
        return
    try:
        _require(len(node.artifacts) == 1)
        path = node.artifacts[0].path
        ident, raw = _read_report(path, root)
        entries[index] = dict(path=str(path), ref=node.ref, identity=ident,
                              sha256=hashlib.sha256(raw).hexdigest())
    except (ValueError, OSError):
        entries[index] = {"error": "文件不可安全读取，或超过 256 KiB 预览上限"}


def _digest(value):
    return hashlib.sha256(_bytes(value)).hexdigest()


def seal(directory, run_id, entries, ledger, output_root):
    if not entries or ledger.get("state") != "succeeded":
        return
    folder = safe_path(directory / run_id)
    journal = _read(folder / "web.json")
    _require(journal.get("runId") == run_id and _read(folder / "ledger.json") == ledger, MISSING)
    target = safe_path(folder / "report-preview.json")
    _require(not os.path.lexists(target), MISSING)
    _replace(target, _bytes(dict(schema=1, runId=run_id, journal=_digest(journal),
                                 ledger=_digest(ledger), outputRoot=str(output_root), reports=entries)))


def _num(v):
    _require(type(v) in (int, float) and -1e15 <= v <= 1e15 and math.isfinite(v))
    return v


def _count(v):
    _require(type(v) is int and 0 <= v <= 2**53-1)
    return v


def _interval(v):
    if v is None:
        return "未确定"
    _require(isinstance(v, list) and len(v) == 2)
    lo, hi = map(_num, v)
    _require(lo <= hi)
    return "%s 至 %s" % (lo, hi)


def _names(group):
    count = _count(group["count"])
    names = group["names"]
    _require(isinstance(names, list) and len(names) == min(count, 1024)
             and all(isinstance(n, str) and n for n in names)
             and len(set(names)) == len(names) and group["truncated"] is (count > 1024))
    return count


def _vector(value, length):
    _require(isinstance(value, list) and len(value) == length)
    for component in value:
        _num(component)


def _transform_rows(doc, host):
    targets, samples = doc["targets"], doc["samples"]
    first, last = doc["first_frame"], doc["last_frame"]
    _require(doc.get("execution_mode") == "background" and type(first) is int and type(last) is int
             and -1000000 <= first <= last <= 1000000 and isinstance(targets, list) and targets
             and all(isinstance(t, str) and t.strip() and (host != "maya" or t.startswith("|")) for t in targets)
             and len(set(targets)) == len(targets) and isinstance(samples, list)
             and len(samples) == last-first+1 and len(samples)*len(targets) <= 20000)
    modes = {"XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX", "QUATERNION", "AXIS_ANGLE"}
    for frame in samples:
        _require(isinstance(frame, list) and len(frame) == len(targets))
        for obj in frame:
            _require(isinstance(obj, dict) and isinstance(obj.get("channels"), dict))
            _vector(obj["world_matrix"], 16)
            channels = obj["channels"]
            _vector(channels["translate"], 3)
            _vector(channels["scale"], 3)
            if host == "maya":
                order = channels["rotate_order"]
                _require(type(order) is int and 0 <= order <= 5)
                _vector(channels["rotate"], 3)
            else:
                mode = channels["rotation_mode"]
                _require(isinstance(mode, str) and mode in modes)
                _vector(channels["rotate"], 4 if mode in {"QUATERNION", "AXIS_ANGLE"} else 3)
    return [("采样范围", _interval([first,last])), ("对象数", len(targets)),
            ("对象帧样本", len(targets)*len(samples))]


def _timing_rows(doc, host):
    _require(doc.get("advisory_only") is True)
    playback, requested = doc["playback_range"], doc["requested_range"]
    extent, count = doc["animation_extent"], _count(doc["animation_sources"])
    status = doc["playback_status"]
    _require((status == "verified" and playback is not None) or (status == "ambiguous" and playback is None))
    _interval(requested)
    playback_text, extent_text = _interval(playback), _interval(extent)
    comparison = requested if requested is not None else playback
    _require(_interval(doc["comparison_range"]) == _interval(comparison)
             and (extent is None) == (count == 0))
    def outside(a,b):
        return None if a is None or b is None else (a[0] < b[0] or a[1] > b[1])
    scope = ("all_nonempty_action_data_blocks_action_local_not_nla_scene_time" if host == "blender"
             else "all_time_input_anim_curves_including_references_not_evaluated_motion")
    _require(doc["extent_scope"] == scope and doc["requested_outside_playback"] is outside(requested, playback)
             and doc["extent_outside_comparison"] is (None if host == "blender" else outside(extent, comparison)))
    sample = doc["sample"]
    _require(isinstance(sample,list) and len(sample) == min(1024,count) and doc["truncated"] is (count > 1024))
    for row in sample:
        _require(isinstance(row,dict) and isinstance(row.get("name"), str) and row["name"]
                 and extent[0] <= _num(row["first"]) <= _num(row["last"]) <= extent[1])
    return [("播放范围", playback_text),
            ("Action 局部范围（非 NLA 场景时间）" if host == "blender" else "动画曲线范围", extent_text),
            ("动画源数量", count)]


def _mesh_budget_rows(doc, host):
    from .runtime.mesh_budget_report import COUNTS, SCOPE, MAX_OBJECTS, bounded_name
    _require(set(doc) == {"schema", "host", "source_name", "execution_mode", "scope", "objects",
                          "mesh_object_count", "unique_mesh_count", "object_geometry_totals", "unique_geometry_totals"}
             and host == "blender" and doc.get("scope") == SCOPE and doc.get("execution_mode") == "background"
             and isinstance(doc["source_name"], str) and bool(doc["source_name"]))
    objects = doc["objects"]
    _require(isinstance(objects, list) and 1 <= len(objects) <= MAX_OBJECTS)
    _require(_count(doc["mesh_object_count"]) == len(objects))
    unique, names = {}, set()
    def counts(value):
        _require(isinstance(value, dict) and set(value) == set(COUNTS))
        return {k: _count(value[k]) for k in COUNTS}
    def totals(records):
        return {k: sum(row[k] for row in records) for k in COUNTS}
    object_counts = []
    for row in objects:
        _require(isinstance(row, dict) and set(row) == {"object", "mesh", "mesh_index", "counts", "material_slots", "modifiers"})
        _require(bounded_name(row["object"]) and bounded_name(row["mesh"]) and row["object"] not in names)
        names.add(row["object"])
        index = _count(row["mesh_index"])
        record = (row["mesh"], counts(row["counts"]))
        if index in unique:
            _require(unique[index] == record)
        else:
            _require(index == len(unique))
            unique[index] = record
        _count(row["material_slots"]); _count(row["modifiers"])
        object_counts.append(record[1])
    _require(_count(doc["unique_mesh_count"]) == len(unique))
    all_counts = counts(doc["object_geometry_totals"]); unique_counts = counts(doc["unique_geometry_totals"])
    _require(all_counts == totals(object_counts) and unique_counts == totals([row[1] for row in unique.values()]))
    return [("统计范围", "基础网格（非求值或实际导出）"), ("网格对象数", len(objects)),
            ("独立网格数据数", len(unique)), ("对象顶点总数", all_counts["vertices"]),
            ("共享数据去重后顶点数", unique_counts["vertices"]), ("对象多边形总数", all_counts["polygons"]),
            ("共享数据去重后多边形数", unique_counts["polygons"])]


def _mesh_topology_rows(doc, host):
    from .runtime.mesh_budget_report import MAX_OBJECTS, bounded_name
    from .runtime.mesh_topology_report import COUNTS, SCOPE, MAX_ELEMENTS
    _require(set(doc) == {"schema", "host", "source_name", "execution_mode", "scope", "advisory_only", "objects",
                          "mesh_object_count", "unique_mesh_count", "unique_topology_totals"}
             and host == "blender" and doc["scope"] == SCOPE and doc["advisory_only"] is True
             and doc["execution_mode"] == "background" and isinstance(doc["source_name"], str) and bool(doc["source_name"]))
    objects = doc["objects"]
    _require(isinstance(objects, list) and 1 <= len(objects) <= MAX_OBJECTS)
    _require(_count(doc["mesh_object_count"]) == len(objects))

    def counts(value):
        _require(isinstance(value, dict) and set(value) == set(COUNTS))
        c = {k: _count(value[k]) for k in COUNTS}
        _require(c["isolated_vertices"] <= c["vertices"]
                 and c["unused_edges"] + c["one_corner_edges"] + c["two_corner_edges"] + c["excess_corner_edges"] == c["edges"])
        minimum = c["one_corner_edges"] + 2*c["two_corner_edges"] + 3*c["excess_corner_edges"]
        _require(c["face_corners"] >= minimum and (c["excess_corner_edges"] > 0 or c["face_corners"] == minimum))
        _require(c["vertices"] + 2*c["edges"] + c["face_corners"] <= MAX_ELEMENTS)
        return c

    names, unique = set(), {}
    for row in objects:
        _require(isinstance(row, dict) and set(row) == {"object", "mesh", "mesh_index", "counts"}
                 and bounded_name(row["object"]) and bounded_name(row["mesh"]) and row["object"] not in names)
        names.add(row["object"])
        index = _count(row["mesh_index"])
        record = (row["mesh"], counts(row["counts"]))
        if index in unique:
            _require(unique[index] == record)
        else:
            _require(index == len(unique))
            unique[index] = record
    _require(_count(doc["unique_mesh_count"]) == len(unique))
    totals = counts(doc["unique_topology_totals"])
    _require(totals == {k: sum(row[1][k] for row in unique.values()) for k in COUNTS})
    return [("统计范围", "基础网格，仅连接参考（非完整流形）"),
            ("网格对象数", len(objects)), ("独立网格数据数", len(unique)),
            ("孤立顶点数", totals["isolated_vertices"]), ("未被面角引用的边", totals["unused_edges"]),
            ("单面角引用的边（边界）", totals["one_corner_edges"]),
            ("双面角引用的边", totals["two_corner_edges"]),
            ("三次及以上面角引用的边（待检查）", totals["excess_corner_edges"])]


def _mesh_material_rows(doc, host):
    from .runtime.mesh_budget_report import MAX_OBJECTS, bounded_name
    from .runtime.mesh_material_report import COUNTS, SCOPE, MAX_POLYGONS, MAX_SLOTS
    _require(set(doc) == {"schema", "host", "source_name", "execution_mode", "scope", "advisory_only",
                          "objects", "mesh_object_count", "object_material_totals"}
             and host == "blender" and doc["scope"] == SCOPE and doc["advisory_only"] is True
             and doc["execution_mode"] == "background" and isinstance(doc["source_name"], str) and bool(doc["source_name"]))
    objects = doc["objects"]
    _require(isinstance(objects, list) and 1 <= len(objects) <= MAX_OBJECTS
             and _count(doc["mesh_object_count"]) == len(objects))

    def counts(value):
        _require(isinstance(value, dict) and set(value) == set(COUNTS))
        return {key: _count(value[key]) for key in COUNTS}

    names, totals = set(), {key: 0 for key in COUNTS}
    for row in objects:
        _require(isinstance(row, dict) and set(row) == {"object", "mesh", "slots", "counts"}
                 and bounded_name(row["object"]) and bounded_name(row["mesh"]) and row["object"] not in names)
        names.add(row["object"])
        c = counts(row["counts"])
        slots = row["slots"]
        _require(isinstance(slots, list) and len(slots) == c["slots"] <= MAX_SLOTS)
        assigned, empty_faces, empty, unused, object_links = 0, 0, 0, 0, 0
        for slot in slots:
            _require(isinstance(slot, dict) and set(slot) == {"link", "material", "faces"}
                     and slot["link"] in ("DATA", "OBJECT")
                     and (slot["material"] is None or bounded_name(slot["material"])))
            faces = _count(slot["faces"])
            if slot["material"] is None:
                empty += 1
                empty_faces += faces
            else:
                assigned += faces
            unused += faces == 0
            object_links += slot["link"] == "OBJECT"
        _require(c["assigned_faces"] == assigned and c["empty_slot_faces"] == empty_faces
                 and c["empty_slots"] == empty and c["unused_slots"] == unused
                 and c["object_link_slots"] == object_links and (not slots or c["no_slot_faces"] == 0)
                 and c["polygons"] == assigned + empty_faces + c["no_slot_faces"] + c["out_of_range_faces"])
        for key in COUNTS:
            totals[key] += c[key]
        _require(totals["polygons"] <= MAX_POLYGONS and totals["slots"] <= MAX_SLOTS)
    _require(counts(doc["object_material_totals"]) == totals)
    return [("统计范围", "基础面、按对象有效材质槽（非求值）"),
            ("网格对象数", len(objects)), ("对象多边形总数", totals["polygons"]),
            ("有效非空材质面数", totals["assigned_faces"]), ("指向空槽的面数", totals["empty_slot_faces"]),
            ("无槽默认索引的面数（可合法）", totals["no_slot_faces"]),
            ("越界索引面数（待检查）", totals["out_of_range_faces"]),
            ("空材质槽数", totals["empty_slots"]), ("未使用槽数", totals["unused_slots"]),
            ("对象级材质槽数", totals["object_link_slots"])]


def _skin_coverage_rows(doc, host):
    from .runtime.mesh_budget_report import MAX_OBJECTS, bounded_name
    from .runtime.skin_coverage_report import (COUNTS, SCOPE, REASONS, MAX_VERTICES, MAX_MODIFIERS,
                                               MAX_GROUPS, MAX_BONES, MAX_WEIGHTS, SUM_TOLERANCE,
                                               INFLUENCE_ADVISORY)
    _require(set(doc) == {"schema", "host", "source_name", "execution_mode", "scope", "advisory_only",
                          "sum_tolerance", "influence_advisory", "objects", "mesh_object_count",
                          "applicable_objects", "status_counts", "applicable_totals"}
             and host == "blender" and doc["scope"] == SCOPE and doc["advisory_only"] is True
             and type(doc["sum_tolerance"]) is float and doc["sum_tolerance"] == SUM_TOLERANCE
             and _count(doc["influence_advisory"]) == INFLUENCE_ADVISORY
             and doc["execution_mode"] == "background" and isinstance(doc["source_name"], str) and bool(doc["source_name"]))
    objects = doc["objects"]
    _require(isinstance(objects, list) and 1 <= len(objects) <= MAX_OBJECTS
             and _count(doc["mesh_object_count"]) == len(objects))

    def counts(value, keys):
        _require(isinstance(value, dict) and set(value) == set(keys))
        return {key: _count(value[key]) for key in keys}

    names, totals, status = set(), {key: 0 for key in COUNTS}, {key: 0 for key in REASONS}
    vertices, modifiers, groups, bones = 0, 0, 0, 0
    for row in objects:
        _require(isinstance(row, dict) and set(row) == {"object", "mesh", "vertices", "modifiers",
                 "vertex_groups", "status", "armature", "counts", "armature_bones"}
                 and bounded_name(row["object"]) and bounded_name(row["mesh"]) and row["object"] not in names
                 and row["status"] in REASONS)
        names.add(row["object"])
        reason = row["status"]
        status[reason] += 1
        v, m, g, b = (_count(row[key]) for key in ("vertices", "modifiers", "vertex_groups", "armature_bones"))
        vertices += v
        modifiers += m
        groups += g
        bones += b
        _require(vertices <= MAX_VERTICES and modifiers <= MAX_MODIFIERS and groups <= MAX_GROUPS and bones <= MAX_BONES)
        if reason != "no_armature_modifier":
            _require(m >= (2 if reason == "multiple_armature_modifiers" else 1))
        if reason != "applicable":
            _require(row["armature"] is None and row["counts"] is None and (reason == "no_deform_bones" or b == 0))
            continue
        _require(bounded_name(row["armature"]))
        c = counts(row["counts"], COUNTS)
        matched = c["matched_deform_groups"]
        weighted = v - c["zero_positive_vertices"]
        positive = c["positive_deform_entries"]
        multiple = c["over_four_vertices"]
        _require(c["vertices"] == v and c["vertex_groups"] == g and c["armature_bones"] == b
                 and 1 <= c["deform_bones"] <= b and matched <= min(g,c["deform_bones"])
                 and 0 <= weighted <= v and c["sum_outside_tolerance_vertices"] <= weighted
                 and multiple <= weighted and (matched > INFLUENCE_ADVISORY or multiple == 0)
                 and weighted + INFLUENCE_ADVISORY*multiple <= positive
                 <= (weighted-multiple)*min(matched,INFLUENCE_ADVISORY)+multiple*matched
                 and positive <= c["weight_entries"] <= v*g)
        for key in COUNTS:
            totals[key] += c[key]
        _require(totals["weight_entries"] <= MAX_WEIGHTS)
    _require(counts(doc["status_counts"], REASONS) == status
             and _count(doc["applicable_objects"]) == status["applicable"]
             and counts(doc["applicable_totals"], COUNTS) == totals)
    return [("统计范围", "基础顶点变形骨骼正权重（非求值）"),
            ("网格对象数", len(objects)), ("适用对象数", status["applicable"]),
            ("不适用对象数", len(objects)-status["applicable"]),
            ("适用对象顶点数", totals["vertices"]),
            ("零正权重覆盖顶点数", totals["zero_positive_vertices"]),
            ("权重和偏离 1 的已覆盖顶点数（待检查）", totals["sum_outside_tolerance_vertices"]),
            ("超过 4 个正权重影响的顶点数（参考）", totals["over_four_vertices"]),
            ("无骨架修改器对象数", status["no_armature_modifier"]),
            ("多骨架修改器对象数", status["multiple_armature_modifiers"]),
            ("骨架修改器未同时启用对象数", status["disabled_armature_modifier"]),
            ("缺失骨架目标对象数", status["missing_armature_target"]),
            ("其他绑定模式对象数", status["unsupported_binding_mode"]),
            ("无变形骨骼对象数", status["no_deform_bones"])]


def _armature_action_rows(doc, host):
    from .runtime.mesh_budget_report import MAX_OBJECTS, bounded_name
    from .runtime.armature_action_report import (CHANNELS, CHANNEL_COUNTS, COUNTS, REASONS, SCOPE,
        MAX_BONES, MAX_CONSTRAINTS, MAX_NLA_TRACKS, MAX_DRIVERS, MAX_CURVES, MAX_POINTS)
    _require(set(doc) == {"schema", "host", "source_name", "execution_mode", "scope", "advisory_only",
                          "objects", "armature_object_count", "applicable_objects", "status_counts",
                          "applicable_totals", "channel_totals", "stored_points_counted"}
             and host == "blender" and doc["scope"] == SCOPE and doc["advisory_only"] is True
             and doc["execution_mode"] == "background" and isinstance(doc["source_name"], str) and bool(doc["source_name"]))
    objects = doc["objects"]
    _require(isinstance(objects, list) and 1 <= len(objects) <= MAX_OBJECTS
             and _count(doc["armature_object_count"]) == len(objects))
    def counts(value, keys):
        _require(isinstance(value, dict) and set(value) == set(keys))
        return {key: _count(value[key]) for key in keys}
    names, status = set(), {key:0 for key in REASONS}
    totals={key:0 for key in COUNTS}
    channel_totals={ch:{key:0 for key in CHANNEL_COUNTS} for ch in CHANNELS}
    bones=constraints=tracks=drivers=0
    for row in objects:
        _require(isinstance(row,dict) and set(row)=={"object","armature","status","action","bones","deform_bones",
                 "nla_tracks","drivers","object_constraints","pose_constraints","counts","channels"}
                 and bounded_name(row["object"]) and bounded_name(row["armature"]) and row["object"] not in names
                 and row["status"] in REASONS)
        names.add(row["object"])
        reason=row["status"];status[reason]+=1
        b,d,nla,dr,oc,pc=(_count(row[key]) for key in ("bones","deform_bones","nla_tracks","drivers","object_constraints","pose_constraints"))
        bones+=b;constraints+=oc+pc;tracks+=nla;drivers+=dr
        _require(d<=b and bones<=MAX_BONES and constraints<=MAX_CONSTRAINTS and tracks<=MAX_NLA_TRACKS and drivers<=MAX_DRIVERS)
        if reason in ("no_animation_data","no_active_action"):
            _require(row["action"] is None and (reason!="no_animation_data" or (nla==0 and dr==0)))
        else:
            _require(bounded_name(row["action"]))
        if reason!="applicable":
            _require(row["counts"] is None and row["channels"] is None)
            continue
        summary=counts(row["counts"],COUNTS)
        _require(isinstance(row["channels"],dict) and set(row["channels"])==set(CHANNELS))
        group={}
        for ch,dim in CHANNELS.items():
            c=counts(row["channels"][ch],CHANNEL_COUNTS)
            _require(c["curves"]==c["keyed_curves"]+c["sampled_curves"]+c["empty_curves"]
                     and c["curves"]<=b*dim and c["muted_curves"]<=c["curves"]
                     and c["keyed_bones"]<=min(b,c["keyed_curves"])
                     and c["keyed_curves"]<=c["keyed_bones"]*dim
                     and c["keyed_deform_bones"]<=min(d,c["keyed_bones"])
                     and c["keyed_bones"]-c["keyed_deform_bones"]<=b-d
                     and c["keyframes"]>=c["keyed_curves"] and (c["keyed_curves"]>0 or c["keyframes"]==0)
                     and c["samples"]>=c["sampled_curves"] and (c["sampled_curves"]>0 or c["samples"]==0))
            group[ch]=c
            for key in CHANNEL_COUNTS:channel_totals[ch][key]+=c[key]
        values=list(group.values())
        keyed=summary["keyed_bones"];deform=summary["keyed_deform_bones"]
        other=summary["other_curves"]+summary["invalid_index_curves"]
        _require(max(c["keyed_bones"] for c in values)<=keyed<=min(b,sum(c["keyed_bones"] for c in values))
                 and max(c["keyed_deform_bones"] for c in values)<=deform<=min(d,keyed,sum(c["keyed_deform_bones"] for c in values))
                 and max(c["keyed_bones"]-c["keyed_deform_bones"] for c in values)<=keyed-deform
                 <=min(b-d,sum(c["keyed_bones"]-c["keyed_deform_bones"] for c in values))
                 and summary["action_curves"]==other+sum(c["curves"] for c in values)
                 and summary["transform_keyframes"]==sum(c["keyframes"] for c in values)
                 and summary["transform_samples"]==sum(c["samples"] for c in values)
                 and summary["action_points"]>=summary["transform_keyframes"]+summary["transform_samples"]
                 and (other>0 or summary["action_points"]==summary["transform_keyframes"]+summary["transform_samples"]))
        for key in COUNTS:totals[key]+=summary[key]
        _require(totals["action_curves"]<=MAX_CURVES and totals["action_points"]<=MAX_POINTS)
    _require(counts(doc["status_counts"],REASONS)==status
             and _count(doc["applicable_objects"])==status["applicable"]
             and counts(doc["applicable_totals"],COUNTS)==totals
             and _count(doc["stored_points_counted"])==totals["action_points"]
             and isinstance(doc["channel_totals"],dict) and set(doc["channel_totals"])==set(CHANNELS))
    for ch in CHANNELS:_require(counts(doc["channel_totals"][ch],CHANNEL_COUNTS)==channel_totals[ch])
    labels={"location":"位置","rotation_euler":"欧拉旋转","rotation_quaternion":"四元数旋转",
            "rotation_axis_angle":"轴角旋转","scale":"缩放"}
    rows=[("统计范围","Blender 4.3 活动 Action 已存骨骼变换键（非求值）"),
          ("骨架对象数",len(objects)),("适用对象数",status["applicable"]),
          ("无动画数据对象数",status["no_animation_data"]),("无活动 Action 对象数",status["no_active_action"]),
          ("不支持的 Action 模式对象数",status["unsupported_action_model"]),
          ("有变换键骨骼数（按对象）",totals["keyed_bones"]),
          ("有变换键变形骨骼数（按对象）",totals["keyed_deform_bones"]),
          ("变换关键帧点数",totals["transform_keyframes"]),
          ("变换采样点数（非关键帧）",totals["transform_samples"]),
          ("其他路径曲线数",totals["other_curves"]),("无效分量索引曲线数",totals["invalid_index_curves"]),
          ("NLA 轨道数（不求值）",tracks),("驱动数（不求值）",drivers),("约束数（不求值）",constraints)]
    for ch in CHANNELS:rows.append((labels[ch]+"有键骨骼数",channel_totals[ch]["keyed_bones"]))
    return rows


def _rows(doc, host, kind):
    _require(isinstance(doc, dict) and type(doc.get("schema")) is int and doc["schema"] == 1
             and doc.get("host") == host)
    if kind == "transform":
        rows = _transform_rows(doc, host)
    elif kind == "mesh-budget":
        rows = _mesh_budget_rows(doc, host)
    elif kind == "mesh-topology":
        rows = _mesh_topology_rows(doc, host)
    elif kind == "mesh-material":
        rows = _mesh_material_rows(doc, host)
    elif kind == "skin-coverage":
        rows = _skin_coverage_rows(doc, host)
    elif kind == "armature-action":
        rows = _armature_action_rows(doc, host)
    else:
        fps = _num(doc["fps"])
        _require(fps > 0)
        rows = [("帧率（FPS）", format(fps, ".8g"))]
        if kind == "scene":
            timeline = doc["timeline"]
            status, bounds = timeline["status"], timeline["saved"]
            _require((status == "ambiguous" and bounds is None) or (status == "verified" and isinstance(bounds,dict)))
            rows += [("已保存播放范围", _interval([bounds["minTime"], bounds["maxTime"]]) if bounds is not None else "未确定"),
                     ("网格数量", _names(doc["meshes"])), ("相机数量", _names(doc["cameras"]))]
        else:
            rows += _timing_rows(doc, host)
    return [dict(label=k,value=str(v)) for k,v in rows]


def preview(history, run_id, node_index, output_root):
    _require(_run_id(run_id) and type(node_index) is int and 0 <= node_index < 65536, "无效的报告节点编号")
    try:
        _, _, _, state, _, nodes = history.read(run_id)
        _require(state == "succeeded" and node_index < len(nodes), MISSING)
        node = nodes[node_index]
        _require(node["ref"] in KINDS and node["state"] == "succeeded" and len(node["outputs"]) == 1,
                 "该节点不是已核对的检查报告")
        folder = safe_path(history.directory / run_id)
        target = safe_path(folder / "report-preview.json")
        _require(target.is_file(), MISSING)
        proof = _read(target)
        _require(proof.get("schema") == 1 and proof.get("runId") == run_id
                 and proof.get("outputRoot") == str(output_root)
                 and proof.get("ledger") == _digest(_read(folder / "ledger.json"))
                 and proof.get("journal") == _digest(_read(folder / "web.json")), "报告运行凭据或授权目录已变化")
        entry = proof["reports"].get(str(node_index))
        _require(isinstance(entry,dict), MISSING)
        _require("error" not in entry, "报告不可安全读取，或超过 256 KiB 预览上限")
        _require(entry["ref"] == node["ref"] and entry["path"] == node["outputs"][0], MISSING)
        identity, raw = _read_report(Path(entry["path"]), output_root, entry["identity"])
        _require(identity == entry["identity"] and hashlib.sha256(raw).hexdigest() == entry["sha256"], "报告内容已变化")
        host, kind = KINDS[node["ref"]]
        return dict(api=1,ok=True,runId=run_id,nodeIndex=node_index,host=host,kind=kind,
                    rows=_rows(decode_json(raw), host, kind))
    except (KeyError, TypeError, AttributeError, IndexError, OSError) as exc:
        raise ValidationError("报告文件或字段不可核对，预览不可用") from exc
