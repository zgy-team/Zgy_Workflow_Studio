# -*- coding: utf-8 -*-
"""只允许在独立场景副本中通过 Maya 原生 loadReference 替换选定引用。"""
import os
from collections import Counter


def _same_path(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def describe(cmds, reference_node):
    if not reference_node or reference_node in ("sharedReferenceNode", "_UNKNOWN_REF_NODE_"):
        raise ValueError("请拾取有效的角色引用")
    matches = cmds.ls(reference_node, type="reference", long=True) or []
    if len(matches) != 1 or matches[0] != reference_node:
        raise ValueError("引用节点不存在或不唯一，请重新拾取：" + reference_node)
    if cmds.referenceQuery(reference_node, referenceNode=True, topReference=True) != reference_node:
        raise ValueError("只支持顶层角色引用，请重新拾取外层角色")
    if not cmds.referenceQuery(reference_node, isLoaded=True):
        raise ValueError("源引用未加载，请先加载角色并拾取")
    return dict(node=reference_node,
                source=cmds.referenceQuery(reference_node, filename=True, withoutCopyNumber=True),
                namespace=cmds.referenceQuery(reference_node, namespace=True))


def pick(cmds):
    nodes = cmds.ls(selection=True, long=True) or []
    refs = set()
    if not nodes:
        raise ValueError("先选择动画角色的一个引用节点或控制器")
    for node in nodes:
        if cmds.nodeType(node) == "reference":
            rn = cmds.referenceQuery(node, referenceNode=True, topReference=True)
        elif cmds.referenceQuery(node, isNodeReferenced=True):
            rn = cmds.referenceQuery(node, referenceNode=True, topReference=True)
        else:
            raise ValueError("选择中含非引用节点，请只选择同一个角色的引用对象")
        refs.add(rn)
    if len(refs) != 1:
        raise ValueError("选择跨多个引用，请只选择一个角色")
    return describe(cmds, refs.pop())


def validate_saved(request):
    """Validate a saved reference template even if the GUI has no open rig."""
    if not isinstance(request,dict):
        raise ValueError("引用替换参数无效")
    node,source,namespace = request.get("node"),request.get("source"),request.get("namespace")
    if not isinstance(node,str) or not node.strip() or not isinstance(source,str) or not source.strip() or not isinstance(namespace,str):
        raise ValueError("请先保存完整的源引用节点、文件和命名空间")
    path = os.path.normpath((request.get("path") or "").strip().strip('"'))
    if not os.path.isabs(path) or os.path.splitext(path)[1].lower() not in (".ma",".mb") or not os.path.isfile(path):
        raise ValueError("请选择可访问的 Maya 渲染绑定文件（.ma 或 .mb）")
    if _same_path(path,source):
        raise ValueError("替换文件与当前引用相同，请选择渲染版绑定")
    return dict(node=node,source=source,namespace=namespace,path=path)


def match(cmds,request):
    """Read-only identity match; never erase the saved template if the rig is absent."""
    actual = describe(cmds,request.get("node",""))
    source=request.get("source","")
    if not source or not _same_path(actual["source"],source) or actual["namespace"]!=request.get("namespace"):
        raise ValueError("源引用路径或命名空间已改变，请重新拾取引用")
    return actual


def prepare(cmds, request):
    """Strict read-only validation of the actually opened scene."""
    request=validate_saved(request)
    actual=match(cmds,request)
    path=request["path"]
    current=cmds.file(query=True,sceneName=True) or ""
    if current and _same_path(current,path):
        raise ValueError("不能引用当前场景自身")
    return dict(actual,path=path)


def _edits(cmds, rn, failed):
    return Counter(cmds.referenceQuery(rn, editStrings=True,
                       failedEdits=failed, successfulEdits=not failed) or [])


def apply(cmds, request, snapshot):
    # 绝不允许直接在主场景调用。调用方必须已打开自己的临时快照。
    opened = cmds.file(query=True, sceneName=True) or ""
    if not opened or not _same_path(opened, snapshot):
        raise RuntimeError("引用替换仅允许在本次后台场景副本中执行")
    request = prepare(cmds, request)
    rn, path = request["node"], request["path"]
    before = _edits(cmds, rn, True)
    successful_before = _edits(cmds, rn, False)
    print("[REF] 替换引用: {} | {}".format(rn, request["namespace"]), flush=True)
    print("[REF] 原文件: {}\n[REF] 渲染绑定: {}".format(request["source"], path), flush=True)
    # Maya 自己重新应用保存在父场景的引用编辑，保持原有 reference node/namespace。
    # 不删除引用、不 import、不 saveReference，也不向任何源文件写入。
    cmds.file(path.replace("\\", "/"), loadReference=rn,
              type="mayaAscii" if path.lower().endswith(".ma") else "mayaBinary",
              prompt=False,executeScriptNodes=False)
    after = describe(cmds, rn)
    if not _same_path(after["source"], path) or after["namespace"] != request["namespace"]:
        raise RuntimeError("引用替换后路径或命名空间验证失败，停止导出")
    newly_failed = _edits(cmds, rn, True) - before
    if newly_failed:
        for edit, count in list(newly_failed.items())[:12]:
            print("[REF] 新失败的引用编辑 x{}: {}".format(count, edit), flush=True)
        raise RuntimeError("渲染绑定不兼容：新增 {} 项失败的引用编辑，未开始导出".format(sum(newly_failed.values())))
    lost_success = successful_before - _edits(cmds, rn, False)
    if lost_success:
        for edit, count in list(lost_success.items())[:12]:
            print("[REF] 未保留的成功引用编辑 x{}: {}".format(count, edit), flush=True)
        raise RuntimeError("渲染绑定未保留 {} 项原成功引用编辑，未开始导出".format(sum(lost_success.values())))
    if before:
        print("[REF] 原场景已有 {} 项失败的引用编辑，请检查动画".format(sum(before.values())), flush=True)
    print("[REF] 引用替换路径、命名空间与新增失败编辑检查通过", flush=True)


def unique_node(cmds, value, label, node_type=None):
    value = (value or "").strip()
    if not value or any(c in value for c in "*?[]"):
        raise ValueError("{} 必须填写确切的节点名或完整路径".format(label))
    flags = {"long": True}
    if node_type:
        flags["type"] = node_type
    hits = cmds.ls(value, **flags) or []
    if len(hits) != 1:
        raise ValueError("替换后 {} 找不到或不唯一：{}，请核对渲染绑定的名称".format(label, value))
    return hits[0]
