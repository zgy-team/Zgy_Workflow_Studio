"""Read-only frame projection of a Blender FBX graph, never an execution plan."""
import math
from .graph import GraphWorkflow
from .graph_composite import flatten_graph
from .model import Composite, Registry

_FBX = "builtin.blender.export.fbx@1.0.0"
_SOURCE = "builtin.blender.scene.source@1.0.0"
_FRAMES = "builtin.blender.context.frames@1.0.0"


def frame_requests(graph):
    """Follow actual graph wires; never open source/destination or read the DCC."""
    graph = GraphWorkflow.parse(graph.document() if isinstance(graph, GraphWorkflow) else graph)
    registry = Registry(graph.composites)
    paths = {node.id: (node.id,) for node in graph.nodes}
    if any(isinstance(registry.get(n.instance.ref), Composite) for n in graph.nodes):
        graph, paths = flatten_graph(graph)
    nodes = {n.id: n.instance for n in graph.nodes}
    if any(isinstance(registry.get(n.ref), Composite) for n in nodes.values()):
        raise ValueError("顺序复合模块无法展开为帧连线，请在编排画布中使用图形节点。")
    fbxs = [n for n in nodes.values() if n.ref == _FBX]
    if not fbxs:
        raise ValueError("当前画布没有可预览的 Blender 动画 FBX 节点。")
    roots = [n for n in nodes.values() if registry.get(n.ref).executor == "context.scene"]
    if len(roots) != 1 or roots[0].ref != _SOURCE or roots[0].params["host"] != "blender":
        raise ValueError("当前场景预览需要唯一的 Blender 场景来源。")
    source = roots[0].id
    incoming = {(e.target, e.input): (e.source, e.output) for e in graph.edges}
    requests = []
    for node in fbxs:
        if incoming.get((node.id, "scene")) != (source, "scene"):
            raise ValueError("请将动画 FBX 节点连接到当前的 Blender 场景来源。")
        timeline = incoming.get((node.id, "timeline"))
        frames = None
        if timeline:
            step = nodes[timeline[0]]
            if (step.ref != _FRAMES or timeline[1] != "timeline" or
                    incoming.get((step.id, "scene")) != (source, "scene")):
                raise ValueError("FBX 时间范围必须来自同一 Blender 场景。")
            frames = step.params["frames"]
            if frames is not None:
                if frames[0] > frames[1]:
                    raise ValueError("自定义结束帧不能小于起始帧。")
                frames = tuple(frames)
        requests.append(("/".join(paths[node.id]), frames))
    return tuple(requests)


def preview_lines(requests, snapshot):
    """Display frame count / playback duration, not render time or readiness."""
    lines = ["画布 FBX 帧范围 · 只读预览", "仅核对时间，不检查输出目录或导出目标，也不执行工作流。"]
    for node_id, custom in requests:
        lo, hi = custom if custom is not None else snapshot.playback
        if any(not math.isfinite(v) or int(v) != v or abs(v) > 1000000 for v in (lo, hi)) or hi < lo:
            raise ValueError("FBX 帧范围需为有效整数；请修正时间节点，不会自动取整。")
        if lo < 0:
            # Studio's Blender FBX executor sets Scene.frame_start/end and requires
            # exact readback. The current supported floor is 0 (verified 4.3.2).
            raise ValueError("Blender FBX 场景导出范围不支持负起始帧；不会自动裁剪为 0。")
        count = int(hi) - int(lo) + 1
        origin = "自定义" if custom is not None else "宿主播放范围"
        lines.extend(["", "节点：" + node_id,
                      "%s：%d – %d（含首尾，共 %d 帧）" % (origin, lo, hi, count),
                      "按 %g FPS 播放约 %.3f 秒" % (snapshot.fps, count / snapshot.fps)])
        if lo < snapshot.playback[0] or hi > snapshot.playback[1]:
            lines.append("注意：自定义区间超出当前播放范围，不会自动裁剪。")
    return lines
