# -*- coding: utf-8 -*-
"""只读采样角色的 Extra Attributes。由共享导出流程负责落盘事务。"""

import csv
import math
from . import progress

DEFAULT_NODE = "FRM_WMmultipliers"
_SCALAR_TYPES = {
    "bool", "byte", "char", "short", "long", "int", "int64", "enum",
    "float", "double", "doubleAngle", "doubleLinear", "floatAngle",
    "floatLinear", "string",
}


def resolve_node(cmds, requested):
    name = (requested or "").strip()
    if not name:
        raise ValueError("请填写 CSV 节点名或从场景拾取。")
    if any(ch in name for ch in "*?[]"):
        raise ValueError("CSV 节点名不支持通配符，请使用具体节点名。")
    candidates = [name]
    if "|" not in name and ":" not in name:
        # :: 可查任意深度的命名空间；不使用子串猜测目标。
        candidates.append("::" + name)
    hits = []
    for candidate in candidates:
        for node in cmds.ls(candidate, long=True) or []:
            if node in hits or cmds.nodeType(node) == "objectSet":
                continue
            # 即使用户输入通配符，也不允许它静默选中其它角色。
            if candidate.startswith("::") and node.rsplit("|", 1)[-1].rsplit(":", 1)[-1] != name:
                continue
            hits.append(node)
    if not hits:
        raise ValueError("找不到 CSV 节点：{}".format(name))
    if len(hits) != 1:
        raise ValueError("CSV 节点不唯一，请拾取实际角色的节点：{}".format(", ".join(hits[:8])))
    return hits[0]


def extra_columns(cmds, node):
    ordered = []
    seen = set()

    def query(attr, flag):
        return cmds.attributeQuery(attr, node=node, **{flag: True})

    def visit(attr):
        if attr in seen or not query(attr, "exists"):
            return
        seen.add(attr)
        # 多值属性（包括数组复合属性的子项）不进入固定宽表。
        parent = attr
        while parent:
            if query(parent, "multi"):
                return
            parents = query(parent, "listParent") or []
            parent = parents[0] if parents else None
        children = query(attr, "listChildren") or []
        if children:
            for child in children:
                visit(child)
        elif query(attr, "readable"):
            kind = query(attr, "attributeType")
            if kind == "typed":  # 动态 string 可能以通用 typed 类型被报告。
                kind = cmds.getAttr("{}.{}".format(node, attr), type=True)
            if kind in _SCALAR_TYPES:
                ordered.append(attr)

    for name in cmds.listAttr(node, userDefined=True) or []:
        visit(name)
    return ordered


def _cell(value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("发现非有限数值：{}".format(value))
        return round(value, 6)
    if isinstance(value, str):
        # 文本在 Excel 中也按数据处理，不把公式前缀交给电子表格执行。
        if value and (value[0] in "\t\r\n" or value.lstrip().startswith(("=", "+", "-", "@"))):
            return "'" + value
        return value
    raise ValueError("不是可导出的标量：{}".format(type(value).__name__))


class _NeedsTimeline(Exception):
    pass


def write_csv(cmds, path, node, start, end, step):
    """写入调用者提供的临时文件；不吞掉属性失败，也不留下半张成品。"""
    attrs = extra_columns(cmds, node)
    if not attrs:
        raise ValueError("节点 {} 没有可读取的标量 Extra Attributes。".format(node))
    frames = range(start, end + 1, step)
    if not frames:
        raise ValueError("CSV 帧范围为空。")
    plugs = ["{}.{}".format(node, attr) for attr in attrs]

    def write(use_context):
        detail = "读取属性" if use_context else "时间轴重采样"
        progress.report("CSV", 0, len(frames), detail)
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["frame"] + attrs)
            for index, frame in enumerate(frames, 1):
                if not use_context:
                    cmds.currentTime(frame, edit=True)
                row = [frame]
                for plug in plugs:
                    try:
                        value = cmds.getAttr(plug, time=frame) if use_context else cmds.getAttr(plug)
                    except (RuntimeError, ValueError) as exc:
                        if use_context:
                            raise _NeedsTimeline() from exc
                        raise RuntimeError("第 {} 帧读取 {} 失败：{}".format(frame, plug, exc)) from exc
                    try:
                        row.append(_cell(value))
                    except ValueError as exc:
                        raise ValueError("第 {} 帧 {}：{}".format(frame, plug, exc)) from exc
                writer.writerow(row)
                progress.report("CSV", index, len(frames), detail)

    try:
        write(True)
    except _NeedsTimeline:
        print("[CSV] 属性不支持按时间读取，改为从起始帧逐帧切换时间。")
        original_time = cmds.currentTime(query=True)
        try:
            write(False)
        finally:
            cmds.currentTime(original_time, edit=True)
    return len(attrs), len(frames)
