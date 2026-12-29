# -*- coding: utf-8 -*-
"""Exact Alembic geometry selection; no scene edits or fuzzy DAG lookup.

A selected model transform means its own non-intermediate geometry shapes,
not child transforms. An explicitly selected shape means only that shape.
The exporter uses shape-only active selection plus explicit assembly roots
so Alembic keeps required ancestor transforms without traversing siblings.
"""
from contextlib import contextmanager

MODEL_TYPES = frozenset(("mesh", "nurbsCurve", "nurbsSurface"))


def normalized_paths(nodes):
    """Validate the saved selection contract even without an open scene."""
    if not isinstance(nodes, (list, tuple)) or not nodes:
        raise ValueError("精确模型导出：请先拾取至少一个模型节点。")
    result = []
    for node in nodes:
        if (not isinstance(node, str) or not node.startswith("|")
                or node == "|" or node.endswith("|") or "||" in node
                or any(c in node for c in ('"', "'", "\\", "*", "?", "[", "]", "."))
                or any(ord(c) < 32 for c in node)):
            raise ValueError("精确模型需要完整 DAG 节点路径（不能是组件、通配符或短名称）：{}".format(node))
        if node not in result:
            result.append(node)
    return result


def _existing(cmds, path):
    matches = list(dict.fromkeys(cmds.ls(path, long=True) or []))
    if matches != [path]:
        raise ValueError("模型节点不存在、路径已变化或不唯一：{}".format(path))
    return path


def _shape(cmds, path):
    _existing(cmds, path)
    if cmds.nodeType(path) not in MODEL_TYPES:
        raise ValueError("不是支持的模型形状：{}".format(path))
    if cmds.getAttr(path + ".intermediateObject"):
        raise ValueError("不能导出中间形状：{}".format(path))
    return path


def resolve(cmds, nodes):
    """Return the exact geometry set and minimum assembly roots. Fail as a unit."""
    paths = normalized_paths(nodes)
    shapes = []
    for node in paths:
        _existing(cmds, node)
        kind = cmds.nodeType(node)
        if kind in MODEL_TYPES:
            shapes.append(_shape(cmds, node))
        elif kind == "transform":
            direct = cmds.listRelatives(node, shapes=True, noIntermediate=True, fullPath=True) or []
            own = [_shape(cmds, p) for p in direct
                   if p.rsplit("|", 1)[0] == node and cmds.nodeType(p) in MODEL_TYPES]
            if not own:
                raise ValueError("该节点没有直接模型形状，请展开层级后拾取模型本身（不会递归导出组）：{}".format(node))
            shapes.extend(own)
        else:
            raise ValueError("仅支持多选网格/NURBS 模型 Transform 或 Shape：{}".format(node))
    shapes = list(dict.fromkeys(shapes))
    # Maya's Alembic writer has a special riCurves group flattening path that
    # may aggregate descendant curves regardless of normal selection pruning.
    # Refuse it rather than silently including unselected curves.
    ancestors = set()
    for shape in shapes:
        parent = shape.rsplit("|", 1)[0]
        while parent:
            ancestors.add(parent)
            parent = parent.rsplit("|", 1)[0]
    for node in sorted(ancestors):
        if cmds.attributeQuery("riCurves", node=node, exists=True) and cmds.getAttr(node + ".riCurves"):
            raise ValueError("精确模式不支持启用 riCurves 合并的层级：{}。请使用原根节点模式或调整选择。".format(node))
    roots = list(dict.fromkeys("|" + p.split("|")[1] for p in shapes))
    return {"nodes": paths, "shapes": shapes, "roots": roots}


@contextmanager
def selected_shapes(cmds, shapes):
    """Guard Maya's global selection at command time, restoring it on failure."""
    original = cmds.ls(selection=True, long=True) or []
    try:
        cmds.select(shapes, replace=True, noExpand=True)
        actual = cmds.ls(selection=True, long=True) or []
        if len(actual) != len(shapes) or set(actual) != set(shapes):
            raise RuntimeError("Maya 当前选择与精确模型清单不一致，已停止 ABC 导出。")
        yield
    finally:
        if original:
            cmds.select(original, replace=True, noExpand=True)
        else:
            cmds.select(clear=True)
