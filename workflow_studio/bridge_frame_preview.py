"""Read-only exact host FBX frame projection, never an execution plan."""
import json
import math
from .graph import GraphWorkflow
from .graph_composite import flatten_graph
from .model import Composite, Registry

# Only these exact implemented built-ins. Maya selection-FBX/Hair nodes are
# intentionally not eligible for this scene FBX preview.
_REFS = {
    "blender": ("Blender", "builtin.blender.export.fbx@1.0.0", "builtin.blender.scene.source@1.0.0",
                "builtin.blender.context.frames@1.0.0"),
    "maya": ("Maya", "builtin.maya.export.fbx@1.0.0", "builtin.maya.scene.source@1.0.0",
             "builtin.maya.context.frames@1.0.0"),
}


def _host_refs(host):
    if not isinstance(host, str) or host not in _REFS:
        raise ValueError("当前宿主不支持 FBX 帧范围预览。")
    return _REFS[host]


def _semantic_basis(graph):
    """Stable exact semantics for readback, ignoring canvas coordinates/name."""
    raw = graph.document()
    nodes = [{k: row[k] for k in ("id", "ref", "params")} for row in raw["nodes"]]
    edges = sorted(raw["edges"], key=lambda e: (e["source"], e["output"], e["target"], e["input"]))
    composites = sorted(raw["composites"], key=lambda c: (c["module_id"], c["version"]))
    return json.dumps(dict(nodes=sorted(nodes, key=lambda n: n["id"]), edges=edges, composites=composites),
                      ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def frame_preview_plan(graph, host="blender"):
    """Return wire-derived requests and their exact semantic graph checkpoint.

    Never open source/destination or read the DCC. `host` must come from the
    selected authenticated connection, not a node's text or user guess.
    """
    label, fbx_ref, source_ref, frames_ref = _host_refs(host)
    graph = GraphWorkflow.parse(graph.document() if isinstance(graph, GraphWorkflow) else graph)
    basis = _semantic_basis(graph)
    registry = Registry(graph.composites)
    paths = {node.id: (node.id,) for node in graph.nodes}
    if any(isinstance(registry.get(n.instance.ref), Composite) for n in graph.nodes):
        graph, paths = flatten_graph(graph)
    nodes = {n.id: n.instance for n in graph.nodes}
    if any(isinstance(registry.get(n.ref), Composite) for n in nodes.values()):
        raise ValueError("顺序复合模块无法展开为帧连线，请在编排画布中使用图形节点。")
    if any(host not in registry.get(n.ref).hosts for n in nodes.values()):
        raise ValueError("当前画布与已连接的 %s 宿主不一致；不支持混合 DCC 帧范围预览。" % label)
    fbxs = [n for n in nodes.values() if n.ref == fbx_ref]
    if not fbxs:
        raise ValueError("当前画布没有可预览的 %s %s FBX 节点。" % (label, "动画" if host == "blender" else "场景"))
    roots = [n for n in nodes.values() if registry.get(n.ref).executor == "context.scene"]
    if len(roots) != 1 or roots[0].ref != source_ref or roots[0].params["host"] != host:
        raise ValueError("当前场景预览需要唯一的 %s 场景来源。" % label)
    source = roots[0].id
    incoming = {(e.target, e.input): (e.source, e.output) for e in graph.edges}
    requests = []
    for node in fbxs:
        if incoming.get((node.id, "scene")) != (source, "scene"):
            raise ValueError("请将%s FBX 节点连接到当前的 %s 场景来源。" % ("动画" if host == "blender" else "场景", label))
        timeline = incoming.get((node.id, "timeline"))
        frames = None
        if timeline:
            step = nodes[timeline[0]]
            if (step.ref != frames_ref or timeline[1] != "timeline" or
                    incoming.get((step.id, "scene")) != (source, "scene")):
                raise ValueError("FBX 时间范围必须来自同一 %s 场景。" % label)
            frames = step.params["frames"]
            if frames is not None:
                if frames[0] > frames[1]:
                    raise ValueError("自定义结束帧不能小于起始帧。")
                frames = tuple(frames)
        requests.append(("/".join(paths[node.id]), frames))
    return tuple(requests), basis


def frame_requests(graph, host="blender"):
    """Compatibility entry: only the ordered frame requests."""
    return frame_preview_plan(graph, host)[0]


def preview_lines(requests, snapshot, host="blender"):
    """Display frame count / playback duration, not render time or readiness."""
    label = _host_refs(host)[0]
    # MayaReader reports the fixed native mode marker `maya`; Blender modes
    # are separate. Authority remains the caller's authenticated host record.
    if (snapshot.mode == "maya") != (host == "maya"):
        raise ValueError("当前快照与 %s 宿主不一致，请重新读取。" % label)
    if not math.isfinite(snapshot.fps) or not 0 < snapshot.fps <= 1000000:
        raise ValueError("当前宿主 FPS 无效，请重新读取。")
    lines = ["画布 FBX 帧范围 · 只读预览" if host == "blender" else "画布 Maya 场景 FBX 帧范围 · 只读预览",
             "仅核对时间，不检查输出目录或导出目标，也不执行工作流。"]
    if host == "maya":
        lines.append("场景 FBX 按现有执行器的整数闭区间静态规则预览；未检查 Maya FBX 插件实际导出。")
    for node_id, custom in requests:
        lo, hi = custom if custom is not None else snapshot.playback
        if any(not math.isfinite(v) or int(v) != v or abs(v) > 1000000 for v in (lo, hi)) or hi < lo:
            raise ValueError("FBX 帧范围需为有效整数；请修正时间节点，不会自动取整。")
        if host == "blender" and lo < 0:
            # Studio's Blender FBX executor sets Scene.frame_start/end and requires
            # exact readback. The current supported floor is 0 (verified 4.3.2).
            raise ValueError("Blender FBX 场景导出范围不支持负起始帧；不会自动裁剪为 0。")
        # Maya's pinned scene FBX executor receives signed integers directly;
        # no assertion about the installed SDK's actual export is made here.
        count = int(hi) - int(lo) + 1
        origin = "自定义" if custom is not None else "宿主播放范围"
        lines.extend(["", "节点：" + node_id,
                      "%s：%d – %d（含首尾，共 %d 帧）" % (origin, lo, hi, count),
                      "按 %g FPS 播放约 %.3f 秒" % (snapshot.fps, count / snapshot.fps)])
        if lo < snapshot.playback[0] or hi > snapshot.playback[1]:
            lines.append("注意：自定义区间超出当前播放范围，不会自动裁剪。")
    return lines
