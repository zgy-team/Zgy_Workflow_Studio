"""Fixed data-only projection of Blender FBX / OBJ target nodes, not execution."""
from .bridge_preview_scope import semantic_basis
from .graph import GraphWorkflow
from .graph_composite import flatten_graph
from .model import Registry, Composite
from .runtime.bridge.protocol import BridgeError,parse_target_checks

_FORMATS={
    "builtin.blender.export.fbx@1.0.0":"fbx",
    "builtin.blender.export.obj-snapshot@1.0.0":"obj-snapshot",
}
_SOURCE="builtin.blender.scene.source@1.0.0"
_SELECTION="builtin.blender.context.selection@1.0.0"


def target_preview_plan(graph,snapshot):
    if snapshot.mode!="OBJECT":
        raise ValueError("请切换 Blender 到物体模式并重新读取场景。")
    graph=GraphWorkflow.parse(graph.document() if isinstance(graph,GraphWorkflow) else graph)
    basis=semantic_basis(graph)
    registry=Registry(graph.composites);paths={n.id:(n.id,) for n in graph.nodes}
    if any(isinstance(registry.get(n.instance.ref),Composite) for n in graph.nodes):
        graph,paths=flatten_graph(graph);registry=Registry(graph.composites)
    nodes={n.id:n.instance for n in graph.nodes}
    if any(isinstance(registry.get(n.ref),Composite) for n in nodes.values()):
        raise ValueError("顺序复合模块无法核对对象连线。请使用图形节点。")
    if any("blender" not in registry.get(n.ref).hosts for n in nodes.values()):
        raise ValueError("当前画布与已连接的 Blender 宿主不一致；不支持混合 DCC 对象核对。")
    exports=[n for n in nodes.values() if n.ref in _FORMATS]
    if not exports:raise ValueError("当前画布没有可检查的 Blender 动画 FBX 或指定帧 OBJ 节点。")
    roots=[n for n in nodes.values() if registry.get(n.ref).executor=="context.scene"]
    if len(roots)!=1 or roots[0].ref!=_SOURCE or roots[0].params["host"]!="blender":
        raise ValueError("对象核对需要唯一的 Blender 场景来源。")
    source=roots[0].id;incoming={(e.target,e.input):(e.source,e.output) for e in graph.edges}
    requests=[];checks={}
    for node in exports:
        if incoming.get((node.id,"scene"))!=(source,"scene"):
            raise ValueError("请将导出节点连接到当前 Blender 场景来源。")
        conn=incoming.get((node.id,"selection"))
        step=nodes[conn[0]] if conn else None
        if (step is None or step.ref!=_SELECTION or conn[1]!="selection" or
                incoming.get((step.id,"scene"))!=(source,"scene")):
            raise ValueError("请连接来自同一 Blender 场景的精确对象节点。")
        names=tuple(step.params["targets"]);explicit=bool(names)
        if not names:
            if snapshot.selection_truncated:
                raise ValueError("当前选择已截断；请缩小选择或填写精确对象名，不能以部分对象代替。")
            names=snapshot.selection
        if not names:raise ValueError("没有导出对象；请选择对象或填写精确对象名。")
        if len(set(names))!=len(names):raise ValueError("导出对象名称不能重复。")
        fmt=_FORMATS[node.ref];requests.append(("/".join(paths[node.id]),fmt,explicit,names))
        for name in names:checks[(fmt,name)]={"format":fmt,"name":name}
    try:checked=parse_target_checks(list(checks.values()))
    except BridgeError as exc:
        raise ValueError("对象核对仅支持最多 128 个不同格式/精确名称组合，总名称 32 KiB，名称不能包含控制字符。") from exc
    return tuple(requests),checked,basis


def target_requests(graph,snapshot):
    """Compatibility entry returning only ordered object requests and checks."""
    requests,checks,_=target_preview_plan(graph,snapshot)
    return requests,checks


def target_lines(requests,result):
    labels={"eligible":"通过","missing":"当前视图层不存在","hidden":"不可见","unselectable":"禁止选择","not_mesh":"OBJ 仅支持网格对象"}
    by={(row["format"],row["name"]):row["status"] for row in result["checks"]}
    lines=["画布 FBX / OBJ 对象资格 · 只读检查",
           "仅核对当时的当前视图层对象；未核对输出路径、时间、实际导出或完整工作流。"]
    for node,fmt,explicit,names in requests:
        good=sum(by[fmt,name]=="eligible" for name in names)
        lines.extend(["",node+" · "+("FBX" if fmt=="fbx" else "OBJ"),
                      "%s · 通过 %d/%d" % ("显式对象" if explicit else "当前选择",good,len(names))])
        lines.extend(name+"："+labels[by[fmt,name]] for name in names)
    return lines
