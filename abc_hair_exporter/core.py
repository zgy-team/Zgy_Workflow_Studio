# -*- coding: utf-8 -*-
"""
Maya 导出指定组 Alembic (.abc) 脚本 + Hair Ctrl 流程
V1.13.0 - 前后台共享核心（Maya 2024 / Python 3）
由 UI 或独立 worker 导入；不要单独执行本文件。
切线类型：自动 (auto)
CSV 先采样原动画；其余 ABC、Hair、TXT、ZIP 顺序不变。
"""

import os
import re
import json
import zipfile
import datetime
import time
import tempfile
import shutil
import subprocess
import sys
import traceback
import math
from contextlib import contextmanager

import maya.cmds as cmds
import maya.mel as mel

from .abc_config import ABC_JOB_FLAGS, ABC_VERBOSE
from . import extra_csv, preferences, progress, reference_swap, batch_queue, resume, disk_space, abc_selection


_EXPORT_RUNNING = False
_PIPELINE_RUNNING = False
_SELECTED_CONTROLLERS = []
_SOURCE_SCENE_NAME = None
_SOURCE_FPS = None
_BACKGROUND_FBX_SETTINGS = None
_BACKGROUND_REFERENCE_REPLACE = None
_QUEUE_NO_OVERWRITE = False
_RESUME_STATE = None
_BACKGROUND_JOB = globals().get("_BACKGROUND_JOB")
TEMP_LAYER_NAME = "_PreRoll_Temp"
_OWNER_PREFIX = "abcExporter.v1:"
_OWNER_KEY_PREFIX = "abcExpOwner_"


# ============================================================
# 设置持久化
# ============================================================
def _opt_save_many(values):
    return preferences.save(cmds, values)


def _opt_save(key, value):
    return _opt_save_many({key: value})


def _opt_load(key, default):
    return preferences.load(cmds, key, default)


# ============================================================
# 通用工具
# ============================================================
def _normalize_output_dir(value):
    """统一目录格式；不创建目录、不改变当前工作目录。"""
    value = (value or "").strip()
    if not value:
        return ""
    return os.path.normpath(os.path.expanduser(value))


def _output_dir_error(path):
    """在任何场景修改前检查目录；写入错误仍由导出阶段处理。"""
    if not path:
        return "请先设置导出目录。"
    if not os.path.isabs(path):
        return "请输入绝对路径：{}".format(path)
    if not os.path.isdir(path):
        return "输出目录不存在或不可访问：{}".format(path)
    return ""


def sanitize_filename(name):
    if not name:
        return ""
    for ch in '\\/:*?"<>|':
        name = name.replace(ch, "_")
    return name.strip().strip(".")


def _align_cn(label, width=18):
    w = sum(2 if ord(c) > 127 else 1 for c in label)
    return label + " " * max(1, width - w)


def get_scene_basename():
    scene_path = _SOURCE_SCENE_NAME if _SOURCE_SCENE_NAME is not None else cmds.file(query=True, sceneName=True)
    if not scene_path:
        return ""
    return os.path.splitext(os.path.basename(scene_path))[0]


def resolve_group_name(user_input):
    user_input = user_input.strip()
    if not user_input:
        return None, "输入为空"
    if user_input.startswith("|"):
        if cmds.objExists(user_input):
            return user_input, None
        return None, "找不到节点：{}".format(user_input)
    matches = cmds.ls(user_input, type="transform", long=True) or []
    if not matches:
        matches = cmds.ls("*{}*".format(user_input), type="transform", long=True) or []
    if not matches:
        return None, "场景中找不到名为 '{}' 的 transform 节点".format(user_input)
    if len(matches) > 1:
        msg = "找到 {} 个匹配，使用第一个：{}\n其他：{}".format(
            len(matches), matches[0], ", ".join(matches[1:])
        )
        return matches[0], msg
    return matches[0], None


def get_keyable_plugs(nodes):
    plugs = []
    invalid_types = (
        'double3', 'float3', 'long3', 'short3',
        'double2', 'float2', 'long2', 'short2',
        'compound', 'message', 'matrix', 'string', 'time'
    )
    seen = set()
    skipped = 0
    for node in dict.fromkeys(nodes):
        try:
            attrs = cmds.listAttr(node, keyable=True) or []
            for attr in attrs:
                if '[' in attr or ']' in attr:
                    continue
                plug = "{}.{}".format(node, attr)
                try:
                    if cmds.getAttr(plug, lock=True):
                        continue
                    at_type = cmds.attributeQuery(attr, node=node, attributeType=True)
                    if at_type in invalid_types:
                        continue
                    if plug not in seen:
                        seen.add(plug)
                        plugs.append(plug)
                except Exception:
                    skipped += 1
        except Exception:
            skipped += 1
    if skipped:
        cmds.warning("[PRE-ROLL] {} 次属性查询失败，已跳过。".format(skipped))
    return plugs



# ============================================================
# 生命周期、插件与文件工具
# ============================================================
def _ensure_plugin(name):
    if not cmds.pluginInfo(name, query=True, loaded=True):
        cmds.loadPlugin(name)


def _node_uuid(node):
    matches = cmds.ls(node, uuid=True) or []
    if len(matches) != 1:
        raise RuntimeError("节点不存在或名称不唯一: {}".format(node))
    return matches[0]


def _owner_key(uid):
    return _OWNER_KEY_PREFIX + uid.replace("-", "_")


def _owned(node, kind):
    try:
        uid = _node_uuid(node)
        marker = cmds.fileInfo(_owner_key(uid), query=True) or []
        return (not cmds.referenceQuery(node, isNodeReferenced=True)
                and marker == [_OWNER_PREFIX + kind])
    except Exception:
        return False


def _mark_owned(node, kind):
    # 标记保存在 Maya 场景 fileInfo，不给 Cube 增加导出的自定义属性。
    cmds.fileInfo(_owner_key(_node_uuid(node)), _OWNER_PREFIX + kind)


def _delete_registered(node, uid, kind=None):
    """仅删除 UUID 仍匹配的节点；不根据同名替换节点误删。"""
    try:
        matches = cmds.ls(uid, long=True) or []
        if not matches:
            return True  # 已不存在
        if len(matches) != 1:
            raise RuntimeError("UUID 对应节点不唯一")
        actual = matches[0]
        if _node_uuid(actual) != uid or (kind and not _owned(actual, kind)):
            raise RuntimeError("节点身份或所有权不匹配")
        if kind == "hair" and (cmds.listRelatives(actual, children=True, type="transform", fullPath=True) or []):
            raise RuntimeError("Cube 下存在子级，拒绝自动删除")
        cmds.delete(actual)
        if kind:
            try:
                cmds.fileInfo(remove=_owner_key(uid))
            except Exception as exc:
                cmds.warning("[CLEANUP] 删除所有权记录失败: {}".format(exc))
        return True
    except Exception as exc:
        cmds.warning("[CLEANUP] 清理 {} 失败: {}".format(node, exc))
        return False


def _delete_owned_previous_layer():
    # 仅处理本工具创建的固定名/数字后缀层，不影响用户同名层。
    if cmds.objExists(TEMP_LAYER_NAME) and not _owned(TEMP_LAYER_NAME, "preroll"):
        cmds.warning("[PRE-ROLL] 同名节点不属于本工具，将创建唯一名称的临时层。")
    for layer in cmds.ls(TEMP_LAYER_NAME + "*", type="animLayer") or []:
        suffix = layer[len(TEMP_LAYER_NAME):]
        if suffix and not suffix.isdigit():
            continue
        if not _owned(layer, "preroll"):
            continue
        if cmds.animLayer(layer, query=True, children=True):
            cmds.warning("[PRE-ROLL] 已有层包含子动画层，将保留: {}".format(layer))
            continue
        _delete_registered(layer, _node_uuid(layer), "preroll")


def _require_nonempty_file(path):
    if not os.path.isfile(path) or os.path.getsize(path) <= 0:
        raise IOError("文件未生成或为空: {}".format(path))


@contextmanager
def _staged_output(path):
    """同目录临时文件，成功后原子替换；避免把旧文件误判为本次结果。"""
    directory = os.path.dirname(os.path.abspath(path))
    _, ext = os.path.splitext(os.path.basename(path))
    # 保留扩展名，兼容 Maya 导出器自动补扩展名的行为。
    disk_space.check(directory, purpose="写文件前空间检查")
    fd, temporary = tempfile.mkstemp(prefix=".abcExp_", suffix=ext, dir=directory)
    os.close(fd)
    try:
        os.remove(temporary)
        yield temporary
        _require_nonempty_file(temporary)
        disk_space.check(directory, purpose="文件发布前空间检查")
        if _QUEUE_NO_OVERWRITE:
            if os.name == "nt":
                os.rename(temporary,path)  # Windows rename refuses existing destination.
            else:
                os.link(temporary,path)  # Atomic exclusive create; staged file cleanup below.
        else:
            os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            try:
                os.remove(temporary)
            except OSError as exc:
                cmds.warning("[IO] 清理临时文件失败: {}".format(exc))


class _StageTimer:
    def __init__(self):
        self.entries = []
        self.start = time.perf_counter()

    @contextmanager
    def stage(self, name):
        start = time.perf_counter()
        try:
            yield
        finally:
            self.entries.append((name, time.perf_counter() - start))

    def report(self):
        print("[PERF] " + " | ".join("{}: {:.3f}s".format(n, t) for n, t in self.entries))
        print("[PERF] 总耗时: {:.3f}s".format(time.perf_counter() - self.start))


# ============================================================
# Hair Ctrl 流程
# ============================================================
def key_all_curves_default_at_frame0():
    curve_shapes = cmds.ls(type=['nurbsCurve', 'bezierCurve'], long=True) or []
    if not curve_shapes:
        print("[HAIR] 场景中没有找到任何曲线，跳过归零")
        return
    curve_transforms = list(set(
        cmds.listRelatives(curve_shapes, parent=True, fullPath=True) or []
    ))
    if not curve_transforms:
        return

    transform_defaults = {
        'translateX': 0, 'translateY': 0, 'translateZ': 0,
        'rotateX': 0, 'rotateY': 0, 'rotateZ': 0,
        'scaleX': 1, 'scaleY': 1, 'scaleZ': 1,
        'visibility': 1,
    }
    shape_defaults = {
        'template': 0, 'castsShadows': 1, 'receiveShadows': 1,
        'motionBlur': 0, 'primaryVisibility': 1,
        'visibleInReflections': 1, 'visibleInRefractions': 1,
        'doubleSided': 1,
    }
    # 保持原来的 setAttr → setKeyframe 顺序与属性范围。
    def reset_attrs(node, defaults):
        success = skipped = 0
        for attr, val in defaults.items():
            plug = "{}.{}".format(node, attr)
            if not cmds.objExists(plug):
                continue
            try:
                cmds.setAttr(plug, val)
                cmds.setKeyframe(plug, time=0, value=val)
                success += 1
            except RuntimeError:
                skipped += 1
        return success, skipped

    success = skipped = 0
    for curve in curve_transforms:
        n, f = reset_attrs(curve, transform_defaults)
        success += n
        skipped += f
        for shape in cmds.listRelatives(curve, shapes=True, fullPath=True) or []:
            n, f = reset_attrs(shape, shape_defaults)
            success += n
            skipped += f
    cmds.currentTime(0)
    print("[HAIR] 第0帧归零: 成功 {}，跳过 {}".format(success, skipped))


def _check_existing_cube(name):
    if not cmds.objExists(name):
        return None
    matches = cmds.ls(name, long=True) or []
    if len(matches) != 1:
        raise RuntimeError("Hair Cube 名称不唯一: {}".format(name))
    cube = matches[0]
    if cmds.nodeType(cube) != "transform" or not _owned(cube, "hair"):
        raise RuntimeError("同名节点不属于本工具，拒绝修改。请改名或使用新的 Cube 名: {}".format(name))
    if not (cmds.listRelatives(cube, shapes=True, type="mesh", fullPath=True) or []):
        raise RuntimeError("Hair Cube 没有 Mesh Shape: {}".format(cube))
    if cmds.listRelatives(cube, children=True, type="transform", fullPath=True):
        raise RuntimeError("Hair Cube 含有子级，拒绝复用: {}".format(cube))
    if cmds.listConnections(cube, source=True, destination=False, type="constraint"):
        raise RuntimeError("Hair Cube 已有输入约束，拒绝复用: {}".format(cube))
    return cube


def create_ctrl_cube(name='hair_contrl', scale=10):
    existing = _check_existing_cube(name)
    if existing:
        cmds.warning("[HAIR] 复用本工具保留的 Cube（原有冻结与烘焙逻辑不变）: {}".format(existing))
        return existing
    cube = cmds.polyCube(name=name)[0]
    uid = _node_uuid(cube)
    try:
        cmds.setAttr(cube + '.scale', scale, scale, scale)
        cmds.makeIdentity(cube, apply=True, t=True, r=True, s=True, n=False, pn=True)
        shapes = cmds.listRelatives(cube, shapes=True, fullPath=True) or []
        if not shapes:
            raise RuntimeError("未找到 {} 的 shape 节点".format(cube))
        render_attrs = {
            'template': 1, 'castsShadows': 0, 'receiveShadows': 0,
            'motionBlur': 0, 'primaryVisibility': 0, 'smoothShading': 0,
            'visibleInReflections': 0, 'visibleInRefractions': 0, 'doubleSided': 0,
        }
        for attr, val in render_attrs.items():
            plug = '{}.{}'.format(shapes[0], attr)
            if cmds.objExists(plug):
                cmds.setAttr(plug, val)
        _mark_owned(cube, "hair")
    except Exception:
        _delete_registered(cube, uid)
        raise
    print("[HAIR] 控制器创建成功: {}".format(cube))
    return cube


def _hair_pose_defaults(controllers):
    """只处理用户明确拾取的角色控制器，不猜测全场景控制器。"""
    if not controllers:
        raise RuntimeError("Hair 默认姿势需要完整角色控制器列表，请在共享列表中拾取。")
    nodes = []
    for node in controllers:
        matches = cmds.ls(node, long=True) or []
        if len(matches) != 1 or cmds.nodeType(matches[0]) not in ('transform', 'joint'):
            raise RuntimeError("角色控制器不存在、不唯一或类型无效: {}".format(node))
        nodes.append(matches[0])
    defaults = {}
    for plug in get_keyable_plugs(nodes):
        node, attr = plug.split('.', 1)
        values = cmds.attributeQuery(attr, node=node, listDefault=True)
        if not values or len(values) != 1 or not isinstance(values[0], (int, float, bool)):
            raise RuntimeError("无法取得标量属性默认值: {}".format(plug))
        defaults[plug] = values[0]
    if not defaults:
        raise RuntimeError("角色控制器没有可设置默认值的属性。")
    return defaults


def _pose_mismatches(expected):
    failed = []
    for plug, value in expected.items():
        actual = cmds.getAttr(plug)
        if not isinstance(actual, (int, float, bool)) or not math.isclose(
                float(actual), float(value), rel_tol=1e-7, abs_tol=1e-5):
            failed.append(plug)
    return failed


def _reevaluate_hair_pose(plugs, frame):
    # 定向刷新控制器的 DG 求值，不改变全局求值模式，也不依赖 VP2 视口。
    nodes = list(dict.fromkeys(plug.split('.', 1)[0] for plug in plugs))
    if nodes:
        cmds.dgdirty(*nodes)
    cmds.currentTime(frame, edit=True, update=True)


def _hair_restore_details(expected, mismatches, label):
    print("[HAIR] {}: {} 个属性不一致".format(label, len(mismatches)))
    for plug in mismatches[:30]:
        actual = cmds.getAttr(plug)
        print("[HAIR] {} | 原值={!r} | 实际={!r}".format(
            plug, expected[plug], actual))


def _verify_restored_hair_pose(expected, static_plugs, frame):
    # 删除层后，先重新求值；若 Maya 保留了无输入静态通道的临时值，
    # 只恢复已确认在操作前后均无驱动连接的通道，绝不覆盖动画曲线。
    _reevaluate_hair_pose(expected, frame)
    mismatches = _pose_mismatches(expected)
    restored = []
    if mismatches:
        _hair_restore_details(expected, mismatches, "删除层后首次校验")
        for plug in mismatches:
            if (plug in static_plugs
                    and not cmds.connectionInfo(plug, isDestination=True)
                    and cmds.getAttr(plug, settable=True)):
                cmds.setAttr(plug, expected[plug])
                restored.append(plug)
        if restored:
            print("[HAIR] 已恢复 {} 个原本无输入连接的静态属性".format(len(restored)))
        _reevaluate_hair_pose(expected, frame)
        mismatches = _pose_mismatches(expected)
    if mismatches:
        _hair_restore_details(expected, mismatches, "最终恢复校验失败")
        raise RuntimeError("角色原始值恢复校验失败: {} 个属性；{}".format(
            len(mismatches), ', '.join(mismatches[:12])))
    print("[HAIR] 角色原始值恢复校验通过: {} 个属性".format(len(expected)))


@contextmanager
def _hair_default_pose(defaults, frame):
    """仅在创建空间参考时应用临时层；恢复并验证原动画后才能烘焙。"""
    original_time = cmds.currentTime(query=True)
    original_layers = _snapshot_layers()
    layer = uid = None
    original_values = None
    static_plugs = set()
    try:
        _reevaluate_hair_pose(defaults, frame)
        original_values = {plug: cmds.getAttr(plug) for plug in defaults}
        static_plugs = {
            plug for plug in defaults
            if not cmds.connectionInfo(plug, isDestination=True)
            and cmds.getAttr(plug, settable=True)
        }
        name = "_HairPose_Temp"
        index = 1
        while cmds.objExists(name):
            name = "_HairPose_Temp{}".format(index)
            index += 1
        layer = cmds.animLayer(name, override=True, weight=1.0, passthrough=False)
        uid = _node_uuid(layer)
        progress.report("Hair 姿势", 0, len(defaults), "应用控制器默认值")
        for index, (plug, value) in enumerate(defaults.items(), 1):
            cmds.animLayer(layer, edit=True, attribute=plug)
            if not cmds.setKeyframe(plug, animLayer=layer, time=frame, value=value,
                                    noResolve=True):
                raise RuntimeError("默认姿势 K 帧失败: {}".format(plug))
            progress.report("Hair 姿势", index, len(defaults), "应用控制器默认值")
        progress.report("Hair 姿势", detail="验证默认姿势与创建约束")
        cmds.currentTime(frame, edit=True, update=True)
        mismatches = _pose_mismatches(defaults)
        if mismatches:
            raise RuntimeError("默认姿势求值不一致（检查 Solo、驱动连接、动画层）: {}".format(', '.join(mismatches[:12])))
        print("[HAIR] 第 {} 帧默认姿势已验证: {} 个属性".format(frame, len(defaults)))
        yield
    finally:
        progress.report("Hair 恢复", detail="删除临时姿势层并校验原动画")
        try:
            try:
                if layer and uid:
                    # 先让原始动画重新参与求值，再移除临时层。
                    # 即使静音或预检查失败，也必须尝试删除本次临时层。
                    try:
                        cmds.animLayer(layer, edit=True, mute=True)
                        _restore_layers(original_layers)
                        _reevaluate_hair_pose(defaults, frame)
                        if original_values is not None:
                            pending = _pose_mismatches(original_values)
                            if pending:
                                _hair_restore_details(original_values, pending, "静音临时层后预检查")
                    finally:
                        if not _delete_registered(layer, uid):
                            raise RuntimeError("无法删除 Hair 默认姿势临时层，停止导出: {}".format(layer))
            finally:
                _restore_layers(original_layers)
            if original_values is not None:
                _verify_restored_hair_pose(original_values, static_plugs, frame)
        finally:
            cmds.currentTime(original_time, edit=True)
    print("[HAIR] 默认姿势层已移除，恢复角色动画。")


@contextmanager
def _hair_without_preroll(pre_state):
    """只暂停本次 ABC 的预热层，Hair 烘焙使用原角色动画。"""
    layer = pre_state.get('temp_layer') if pre_state else None
    if not layer:
        yield
        return
    original = cmds.animLayer(layer, query=True, mute=True)
    try:
        cmds.animLayer(layer, edit=True, mute=True)
        yield
    finally:
        cmds.animLayer(layer, edit=True, mute=original)


def _align_hair_cube(target, contrl):
    """在角色默认姿势有效期间完成对齐、冻结及正式约束。"""
    c1 = cmds.parentConstraint(target, contrl, mo=False, weight=1)[0]
    if not _delete_registered(c1, _node_uuid(c1)):
        raise RuntimeError("无法删除对齐约束: {}".format(c1))
    cmds.makeIdentity(contrl, apply=True, t=True, r=True, s=True, n=False, pn=True)
    c2 = cmds.parentConstraint(target, contrl, mo=True, weight=1)[0]
    return c2, _node_uuid(c2)


def process_hair_contrl(target='FKHead_M', contrl=None,
                        start_frame=0, end_frame=60, zero_preframe=False,
                        constraint=None):
    # 正常流程由 run_hair_ctrl_workflow 在默认姿势期间建立约束。
    # 不允许旧入口在未知姿势下重新计算空间偏移。
    if constraint is None:
        raise RuntimeError("请通过 run_hair_ctrl_workflow 在角色默认姿势下建立 Hair 约束。")
    c2, constraint_uid = constraint
    try:
        cmds.select(contrl, r=True)
        progress.report("Hair 烘焙", detail="Maya 内部烘焙 {}～{} 帧".format(start_frame, end_frame))
        cmds.bakeResults(
            contrl,
            simulation=True,
            time=(start_frame, end_frame),
            hierarchy='below',
            sampleBy=1,
            oversamplingRate=1,
            disableImplicitControl=True,
            preserveOutsideKeys=True,
            sparseAnimCurveBake=False,
            removeBakedAttributeFromLayer=False,
            removeBakedAnimFromLayer=False,
            bakeOnOverrideLayer=False,
            minimizeRotation=True,
            controlPoints=False,
            shape=True,
        )
    finally:
        if not _delete_registered(c2, constraint_uid):
            raise RuntimeError("无法删除烘焙约束: {}".format(c2))

    # ---- 在数据前一帧将属性归零并 K 帧（使用自动 auto 切线）----
    if zero_preframe:
        pre_frame = start_frame - 1
        attrs = cmds.listAttr(contrl, keyable=True) or []
        k_count = 0
        failed = 0
        for attr in attrs:
            if attr in ('translate', 'rotate', 'scale'):
                continue
            plug = f"{contrl}.{attr}"
            try:
                if cmds.getAttr(plug, lock=True):
                    continue
                at_type = cmds.attributeQuery(attr, node=contrl, attributeType=True)
                if at_type in ('double3', 'float3', 'long3', 'short3', 'compound', 'matrix'):
                    continue

                default_val = 1.0 if 'scale' in attr.lower() else 0.0
                cmds.setKeyframe(plug, time=pre_frame, value=default_val)
                # 修正：切线类型改为 auto
                cmds.keyTangent(plug, edit=True, time=(pre_frame, pre_frame),
                                inTangentType='auto', outTangentType='auto')
                k_count += 1
            except Exception:
                failed += 1
        if failed:
            cmds.warning("[HAIR] 前置归零有 {} 个属性处理失败。".format(failed))
        print("[HAIR] 已在第 {} 帧将 {} 个属性归零并 K 帧（自动切线）".format(pre_frame, k_count))

    print("[HAIR] 烘焙完成: {} → {}，帧范围 {} ~ {}".format(
        target, contrl, start_frame, end_frame))
    return True


def _export_fbx_staged(fbx_path):
    """FBX 使用普通 ASCII 文件名；失败时尝试系统临时目录。

    保留原有 FBX 导出选项。只有验证成功后才替换目标文件。
    """
    output_dir = os.path.dirname(os.path.abspath(fbx_path))
    failures = []
    for label, directory in (("目标目录", output_dir), ("系统临时目录", None)):
        exported = False
        try:
            with tempfile.TemporaryDirectory(prefix="abcExp_fbx_", dir=directory) as staging_dir:
                disk_space.check(staging_dir,purpose="FBX 临时目录空间检查")
                temporary = os.path.join(staging_dir, "hair_contrl.fbx")
                maya_path = temporary.replace("\\", "/")
                print("[HAIR] FBX 写入尝试（{}）: {}".format(label, maya_path))
                cmds.file(maya_path, force=True, options="v=0;", type="FBX export",
                          preserveReferences=True, exportSelected=True)
                _require_nonempty_file(temporary)
                exported = True
                disk_space.check(output_dir, os.path.getsize(temporary), "FBX 实际容量预检")
                # 此处的临时文件只由 Python 写入，不交给 FBX 插件。
                with _staged_output(fbx_path) as destination:
                    shutil.copyfile(temporary, destination)
                return
        except disk_space.SpaceError:
            raise
        except Exception as exc:
            if exported:
                # 写入 FBX 已经成功；目标复制/替换失败时不要重复烘焙或导出。
                raise IOError("FBX 已生成，但目标文件提交或临时目录清理失败: {}".format(exc)) from exc
            message = "{}: {}".format(label, exc)
            failures.append(message)
            cmds.warning("[HAIR] FBX 写入尝试失败: {}".format(message))
    raise IOError("FBX 两次写入均失败；请检查 FBX 插件日志。{}".format(" | ".join(failures)))


@contextmanager
def _temporary_fbx_range(frame_range):
    """仅在指定 FBX 写入范围时临时调整时间轴与插件范围。"""
    if frame_range is None:
        yield
        return

    start, end = map(int, frame_range)
    if end < start:
        raise ValueError("FBX 结束帧不能小于起始帧。")
    flags = ("minTime", "maxTime", "animationStartTime", "animationEndTime")
    original = {flag: cmds.playbackOptions(query=True, **{flag: True}) for flag in flags}
    commands = ("FBXExportBakeComplexStart", "FBXExportBakeComplexEnd")
    original_fbx = {name: int(mel.eval(name + " -q;")) for name in commands}
    try:
        cmds.playbackOptions(minTime=start, maxTime=end,
                             animationStartTime=start, animationEndTime=end)
        # 不改变 Bake Animation 开关、采样步长或其他插件设置。
        for name, value in zip(commands, (start, end)):
            mel.eval("{} -v {};".format(name, value))
        print("[HAIR] FBX 导出范围: {} ~ {}".format(start, end))
        yield
    finally:
        try:
            cmds.playbackOptions(**original)
        except Exception as exc:
            cmds.warning("[HAIR] 恢复原时间轴失败: {}".format(exc))
        for name, value in original_fbx.items():
            try:
                mel.eval("{} -v {};".format(name, value))
            except Exception as exc:
                cmds.warning("[HAIR] 恢复 FBX 范围设置失败: {}".format(exc))


def export_hair_contrl_fbx(contrl, output_dir, base_name=None, frame_range=None):
    if not cmds.objExists(contrl):
        cmds.warning("[HAIR] 场景中找不到节点: {}".format(contrl))
        return None
    try:
        _ensure_plugin('fbxmaya')
        if _BACKGROUND_FBX_SETTINGS is not None:
            _apply_fbx_settings(_BACKGROUND_FBX_SETTINGS)
        cmds.select(contrl, r=True)
        base_name = base_name or get_scene_basename() or "untitled"
        fbx_path = os.path.join(output_dir, "{}_hair_contrl.fbx".format(sanitize_filename(base_name)))
        if os.path.exists(fbx_path):
            if _QUEUE_NO_OVERWRITE:
                raise FileExistsError("队列不允许覆盖已有 FBX："+fbx_path)
            cmds.warning("[HAIR] 原命名规则不含时间戳，本次将覆盖: {}".format(fbx_path))
        # 保留原有 FBX 插件设置和导出选择参数。
        with _temporary_fbx_range(frame_range):
            _export_fbx_staged(fbx_path)
        print("[HAIR] FBX 导出成功: {}".format(fbx_path))
        return fbx_path
    except disk_space.SpaceError:
        raise
    except Exception as exc:
        cmds.warning("[HAIR] FBX 导出失败: {}".format(exc))
        return None


def run_hair_ctrl_workflow(target, ctrl_name, start_frame, end_frame,
                           output_dir, base_name=None,
                           reset_curves=False, cleanup=False, zero_preframe=False,
                           fbx_frame_range=None, controllers=None):
    progress.report("Hair 姿势", detail="创建参考姿势与约束")
    print("[HAIR] ========== 开始 Hair Ctrl 流程 ==========")
    cube = uid = None
    constraint = None
    backup = backup_uid = None
    created = False
    success = False
    baked = False
    try:
        targets = cmds.ls(target, long=True) or []
        if len(targets) != 1 or cmds.nodeType(targets[0]) not in ('transform', 'joint'):
            raise RuntimeError("Hair 目标不存在、类型不正确或名称不唯一: {}".format(target))
        target = targets[0]
        _ensure_plugin('fbxmaya')
        existing = _check_existing_cube(ctrl_name)
        if existing and _node_uuid(existing) == _node_uuid(target):
            raise RuntimeError("Hair 目标与 Cube 不能是同一个节点")
        defaults = _hair_pose_defaults(controllers)
        if existing and any(_node_uuid(plug.split('.', 1)[0]) == _node_uuid(existing) for plug in defaults):
            raise RuntimeError("角色控制器列表不能包含 Hair Cube。")
        # 原有破坏性选项仍为显式选择，默认关闭。
        if reset_curves:
            key_all_curves_default_at_frame0()
        with _hair_default_pose(defaults, start_frame - 1):
            # 已冻结过的 Cube 不能直接再次冻结：暂存旧 Cube，生成全新参考几何。
            if existing:
                backup_uid = _node_uuid(existing)
                backup = cmds.rename(existing, ctrl_name.split('|')[-1] + '_Previous#')
            cube = create_ctrl_cube(name=ctrl_name, scale=10)
            uid = _node_uuid(cube)
            created = True
            constraint = _align_hair_cube(target, cube)
        # 临时默认姿势已经删除；此处只烘焙原始角色动画。
        if not process_hair_contrl(target, cube, start_frame, end_frame,
                                   zero_preframe=zero_preframe, constraint=constraint):
            return None
        constraint = None
        baked = True
        progress.report("FBX", detail="写入 FBX")
        fbx_path = export_hair_contrl_fbx(cube, output_dir, base_name,
                                          frame_range=fbx_frame_range if fbx_frame_range is not None
                                          else (start_frame - 1, end_frame))
        success = bool(fbx_path)
        if not success:
            cmds.warning("[HAIR] FBX 未生成；已保留烘焙完成的 Cube: {}。可单独重试 FBX。".format(cube))
        return fbx_path
    except disk_space.SpaceError:
        raise
    except Exception as exc:
        cmds.warning("[HAIR] 流程失败: {}".format(exc))
        if reset_curves:
            cmds.warning("[HAIR] 第0帧归零可能已修改场景，不自动撤销。")
        if cube and not created:
            cmds.warning("[HAIR] 复用的 Cube 可能已被修改，请检查其动画。")
        return None
    finally:
        if constraint:
            _delete_registered(*constraint)
        if cube and uid and ((success and cleanup) or (not success and created and not baked)):
            if _delete_registered(cube, uid, "hair"):
                print("[HAIR] 已清理临时 Cube: {}".format(cube))
        if backup and backup_uid:
            if success:
                _delete_registered(backup, backup_uid, "hair")
            else:
                try:
                    # FBX 写入失败时保留新烘焙结果，并恢复旧 Cube 的原名称。
                    if cube and cmds.objExists(cube) and _node_uuid(cube) == uid:
                        retained = cmds.rename(cube, ctrl_name.split('|')[-1] + '_Retry#')
                        cmds.warning("[HAIR] 已保留新烘焙 Cube: {}".format(retained))
                    cmds.rename(backup, ctrl_name.split('|')[-1])
                except Exception as exc:
                    cmds.warning("[HAIR] 恢复旧 Cube 名称失败: {}".format(exc))
        print("[HAIR] ========== Hair Ctrl 流程结束 ==========")


# ============================================================
# 解算预热
# ============================================================
def _snapshot_layers():
    state = []
    for layer in cmds.ls(type="animLayer") or []:
        try:
            state.append((_node_uuid(layer),
                          cmds.animLayer(layer, query=True, selected=True),
                          cmds.animLayer(layer, query=True, preferred=True)))
        except Exception as exc:
            cmds.warning("[PRE-ROLL] 无法记录动画层状态 {}: {}".format(layer, exc))
    return state


def _restore_layers(state):
    # 先清除额外层的选择/优先状态，再恢复原层。不要修改 mute/solo/weight。
    desired = {uid: (selected, preferred) for uid, selected, preferred in state}
    for layer in cmds.ls(type="animLayer") or []:
        try:
            uid = _node_uuid(layer)
            selected, preferred = desired.get(uid, (False, False))
            if cmds.animLayer(layer, query=True, selected=True) != selected:
                cmds.animLayer(layer, edit=True, selected=selected)
            if cmds.animLayer(layer, query=True, preferred=True) != preferred:
                cmds.animLayer(layer, edit=True, preferred=preferred)
        except Exception as exc:
            cmds.warning("[PRE-ROLL] 恢复动画层状态失败 {}: {}".format(layer, exc))


def prepare_simulation_pre_roll(start_frame, end_frame, pre_roll,
                                reset_to_default, controllers):
    if not controllers:
        cmds.warning("未拾取控制器，跳过预热。")
        return None
    valid = [c for c in controllers if cmds.objExists(c)]
    if not valid:
        cmds.warning("拾取的控制器都已不存在，跳过预热。")
        return None
    all_plugs = get_keyable_plugs(valid)
    if not all_plugs:
        cmds.warning("控制器没有可 K 帧的 keyable 属性。")
        return None

    state = {
        'original_current': cmds.currentTime(query=True),
        'original_min': cmds.playbackOptions(query=True, minTime=True),
        'original_max': cmds.playbackOptions(query=True, maxTime=True),
        'original_layers': _snapshot_layers(),
        'temp_layer': None, 'temp_uuid': None,
    }
    prepared = False
    try:
        _delete_owned_previous_layer()
        # Maya 返回实际名称；遇到用户同名层自动使用唯一名称。
        name = TEMP_LAYER_NAME
        suffix = 1
        while cmds.objExists(name):
            name = "{}{}".format(TEMP_LAYER_NAME, suffix)
            suffix += 1
        layer = cmds.animLayer(name)
        state['temp_layer'] = layer
        state['temp_uuid'] = _node_uuid(layer)
        _mark_owned(layer, "preroll")
        state['marked'] = True

        # 保留逐属性添加逻辑，不改变成员范围或动画层混合方式。
        added = []
        failed = []
        progress.report("预热", 0, len(all_plugs), "加入动画层属性")
        for index, plug in enumerate(all_plugs, 1):
            try:
                cmds.animLayer(layer, edit=True, attribute=plug)
                added.append(plug)
            except Exception:
                failed.append(plug)
            progress.report("预热", index, len(all_plugs), "加入动画层属性")
        if failed:
            cmds.warning("[PRE-ROLL] {} 个属性加入失败: {}".format(len(failed), ', '.join(failed[:8])))
        if not added:
            cmds.warning("没有属性成功加入动画层。")
            return None

        # 不使用不存在的 current/currentLayer 标志。每次明确指定目标层。
        cmds.currentTime(start_frame, edit=True)
        start_keyed = []
        progress.report("预热", 0, len(added), "写入起始关键帧")
        for index, plug in enumerate(added, 1):
            try:
                val = cmds.getAttr(plug)
                if cmds.setKeyframe(plug, animLayer=layer, time=start_frame, value=val):
                    start_keyed.append(plug)
            except Exception:
                pass
            progress.report("预热", index, len(added), "写入起始关键帧")
        if not start_keyed:
            cmds.warning("[PRE-ROLL] 起始帧没有成功写入关键帧，跳过预热。")
            return None

        pre_frame = start_frame - pre_roll
        cmds.currentTime(pre_frame, edit=True)
        default_count = 0
        progress.report("预热", 0, len(start_keyed), "写入预热关键帧")
        for index, plug in enumerate(start_keyed, 1):
            try:
                node, attr = plug.split('.', 1)
                target_val = None
                if reset_to_default:
                    defaults = cmds.attributeQuery(attr, node=node, listDefault=True)
                    if defaults:
                        target_val = defaults[0]
                if target_val is None:
                    target_val = cmds.getAttr(plug)
                if cmds.setKeyframe(plug, animLayer=layer, time=pre_frame, value=target_val,
                                    inTangentType='auto', outTangentType='auto'):
                    default_count += 1
            except Exception:
                pass
            progress.report("预热", index, len(start_keyed), "写入预热关键帧")
        if not default_count:
            cmds.warning("[PRE-ROLL] 没有成功写入预热关键帧，跳过预热。")
            return None
        if len(start_keyed) != len(added) or default_count != len(start_keyed):
            cmds.warning("[PRE-ROLL] 部分属性 K 帧失败: 加入 {}，起始 {}，预热 {}。".format(
                len(added), len(start_keyed), default_count))
        cmds.playbackOptions(minTime=pre_frame, maxTime=end_frame)
        state.update(new_start=pre_frame, new_end=end_frame,
                     anim_start=start_frame, anim_end=end_frame,
                     initial_pose=pre_frame, pre_roll=pre_roll,
                     k_count=len(start_keyed), default_count=default_count,
                     controller_count=len(valid), plug_count=len(added))
        print("[PRE-ROLL] 临时层 {}，属性 {}，K帧 {}，恢复默认 {}".format(
            layer, len(added), len(start_keyed), default_count))
        prepared = True
        return state
    finally:
        # state 在创建层后立即登记；即使准备阶段异常也可清理。
        if not prepared:
            cleanup_after_pre_roll(state, restore_timeline=True, keep_layer=False)


def cleanup_after_pre_roll(state, restore_timeline=False, keep_layer=False):
    if not state:
        return
    # 保留原版成功路径的时间恢复及清理顺序。
    try:
        cmds.currentTime(state['original_current'], edit=True)
    except Exception as exc:
        cmds.warning("[PRE-ROLL] 恢复当前帧失败: {}".format(exc))
    if restore_timeline:
        try:
            cmds.playbackOptions(minTime=state['original_min'], maxTime=state['original_max'])
        except Exception as exc:
            cmds.warning("[PRE-ROLL] 恢复时间轴失败: {}".format(exc))
    try:
        _restore_layers(state.get('original_layers', []))
    except Exception as exc:
        cmds.warning("[PRE-ROLL] 恢复动画层选择失败: {}".format(exc))
    if not keep_layer and state.get('temp_layer') and state.get('temp_uuid'):
        _delete_registered(state['temp_layer'], state['temp_uuid'],
                           "preroll" if state.get('marked') else None)


# ============================================================
# 核心导出
# ============================================================
def _export_names(custom_name, short_name, start_frame, end_frame, add_timestamp):
    scene_base = get_scene_basename()
    if custom_name and custom_name.strip():
        base = sanitize_filename(custom_name.strip())
    elif scene_base:
        base = sanitize_filename(scene_base)
    else:
        base = "{}_{}_{}".format(sanitize_filename(short_name), start_frame, end_frame)
    base = base or "Alembic_export"
    final_base = "{}_{}".format(base, datetime.datetime.now().strftime("%Y%m%d_%H%M%S")) if add_timestamp else base
    return _RESUME_STATE.names(base, final_base) if _RESUME_STATE is not None else (base, final_base)


def _export_alembic(group_name, start_frame, end_frame, abc_path, selection_plan=None):
    # 保持求值刷新；固定生产导出配置来自 abc_config.py。
    cmds.currentTime(start_frame, edit=True)
    try:
        cmds.refresh(force=True)
    except RuntimeError:
        if _SOURCE_SCENE_NAME is None or not cmds.about(batch=True):
            raise
        print("[BG] 独立进程不支持视口刷新；继续使用 currentTime 与 ABC 原生求值。")
    with _staged_output(abc_path) as temporary:
        roots = selection_plan["roots"] if selection_plan else [group_name]
        if '"' in temporary or any('"' in node for node in roots):
            raise ValueError("ABC 导出路径或节点包含不支持的双引号。")
        scope_args = " ".join('-root "{}"'.format(node) for node in roots)
        if selection_plan:
            scope_args = "-selection " + scope_args
        job_args = ('-frameRange {} {} {} -file "{}" {}').format(
            start_frame, end_frame, scope_args, temporary.replace("\\", "/"),
            " ".join(ABC_JOB_FLAGS))
        print("[ABC] 导出参数: {} | verbose={}".format(job_args, ABC_VERBOSE))
        progress.report("ABC", start=start_frame, end=end_frame, detail="Maya Alembic 导出")
        with progress.observe_abc(start_frame, end_frame):
            if selection_plan:
                # Verify the selected model set again after pre-roll / refresh.
                current = abc_selection.resolve(cmds, selection_plan["nodes"])
                if current != selection_plan:
                    raise RuntimeError("精确模型形状清单在导出前发生变化，请重新拾取。")
                with abc_selection.selected_shapes(cmds, selection_plan["shapes"]):
                    cmds.AbcExport(j=job_args, verbose=ABC_VERBOSE)
            else:
                cmds.AbcExport(j=job_args, verbose=ABC_VERBOSE)
        progress.report("ABC", end_frame - start_frame + 1, end_frame - start_frame + 1,
                        "帧导出完成", start_frame, end_frame)
    print("[ABC] 导出成功：{}".format(abc_path))


def _write_info(info_path, abc_path, fbx_path, group_name, fps_display,
                pre_state, start_frame, end_frame, original_anim_start,
                hair_target, hair_ctrl_name, hair_zero_preframe,
                fbx_frame_range=None, pre_roll_requested=False,
                csv_requested=False, csv_path=None, csv_node=None, csv_step=1):
    # ---- 信息文本 ----
    scene_name_full = (_SOURCE_SCENE_NAME if _SOURCE_SCENE_NAME is not None else cmds.file(query=True, sceneName=True)) or "未保存场景"
    scene_file_display = (
        os.path.basename(scene_name_full)
        if scene_name_full != "未保存场景" else scene_name_full
    )
    export_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if pre_state:
        initial_pose_frame = pre_state['initial_pose']
        anim_start_frame = pre_state['anim_start']
        anim_end_frame = pre_state['anim_end']
    else:
        initial_pose_frame = "未完成" if pre_roll_requested else "未开启"
        anim_start_frame = start_frame
        anim_end_frame = end_frame

    anim_frame_count = anim_end_frame - anim_start_frame + 1
    sep = "=" * 55

    info_lines = [
        sep, "Alembic 导出信息", sep,
        _align_cn("导出时间") + ": " + export_time,
        _align_cn("场景文件") + ": " + scene_file_display,
        _align_cn("导出对象") + ": " + group_name,
        sep, "动画数据", sep,
        _align_cn("初始姿势") + ": " + str(initial_pose_frame),
        _align_cn("动画起始帧") + ": " + str(anim_start_frame),
        _align_cn("动画结束帧") + ": " + str(anim_end_frame),
        _align_cn("总帧数") + ": " + str(anim_frame_count),
        _align_cn("帧率 (FPS)") + ": " + str(fps_display),
        _align_cn("ABC 文件") + ": " + (os.path.basename(abc_path) if abc_path else "未启用"),
    ]
    if _BACKGROUND_REFERENCE_REPLACE:
        ref = _BACKGROUND_REFERENCE_REPLACE
        info_lines.extend([
            sep, "渲染绑定引用替换（后台副本）", sep,
            _align_cn("引用节点") + ": " + ref["node"],
            _align_cn("命名空间") + ": " + ref["namespace"],
            _align_cn("原引用文件") + ": " + ref["source"],
            _align_cn("渲染绑定文件") + ": " + ref["path"],
        ])
    if fbx_path:
        info_lines.extend([
            sep, "Hair 控制器", sep,
            _align_cn("烘焙目标") + ": " + hair_target,
            _align_cn("控制器名") + ": " + hair_ctrl_name,
            _align_cn("Hair 参考姿势") + ": 角色属性默认值 (第 {} 帧)".format(original_anim_start - 1),
        ])
        if hair_zero_preframe:
            info_lines.append(_align_cn("前置归零") + f": 是 (第 {original_anim_start - 1} 帧)")
        else:
            info_lines.append(_align_cn("前置归零") + ": 否")
        if fbx_frame_range is not None:
            info_lines.append(_align_cn("FBX 导出范围") + ": {} ~ {}".format(*fbx_frame_range))
        info_lines.append(_align_cn("FBX 文件") + ": " + os.path.basename(fbx_path))

    if csv_requested:
        info_lines.extend([
            sep, "Extra Attributes CSV", sep,
            _align_cn("CSV 文件") + ": " + (os.path.basename(csv_path) if csv_path else "未生成"),
            _align_cn("CSV 节点") + ": " + (csv_node or "未找到"),
        ])
        if csv_path:
            info_lines.append(_align_cn("CSV 帧范围") + ": {} ~ {} / 步长 {}".format(
                original_anim_start, end_frame, csv_step))
    info_lines.append(sep)

    try:
        with _staged_output(info_path) as temporary:
            with open(temporary, "w", encoding="utf-8") as f:
                f.write("\n".join(info_lines))
        print("[TXT] 信息文本已生成：{}".format(info_path))
        return True
    except disk_space.SpaceError:
        raise
    except Exception as exc:
        cmds.warning("信息文本写入失败：{}".format(exc))
        return False


def _write_zip(zip_path, abc_path, info_path, fbx_path, csv_path=None):
    try:
        paths = [p for p in (abc_path, info_path, fbx_path, csv_path) if p]
        for path in paths:
            _require_nonempty_file(path)
        disk_space.check(os.path.dirname(zip_path), disk_space.zip_budget(sum(os.path.getsize(p) for p in paths)), "ZIP 实际容量预检")
        with _staged_output(zip_path) as temporary:
            with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
                for path in paths:
                    info = zipfile.ZipInfo.from_file(path, arcname=os.path.basename(path))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    with open(path,"rb") as src, archive.open(info,"w",force_zip64=True) as dst:
                        last=0.0
                        for chunk in iter(lambda:src.read(4*1024*1024),b""):
                            now=time.monotonic()
                            if now-last>=0.25:
                                disk_space.check(os.path.dirname(zip_path),purpose="ZIP 写入空间检查")
                                last=now
                            dst.write(chunk)
        print("[ZIP] 已打包：{}".format(zip_path))
        return True
    except disk_space.SpaceError:
        raise
    except Exception as exc:
        cmds.warning("ZIP 打包失败：{}".format(exc))
        return False


def estimate_export_space(config, background=True, checkpoint=None):
    """Estimate without changing the scene, timeline, selection or output files."""
    config = dict(config)
    if config.get("use_auto_timeline", True):
        start = int(cmds.playbackOptions(query=True, minTime=True))
        end = int(cmds.playbackOptions(query=True, maxTime=True))
    else:
        start, end = int(config["manual_start"]), int(config["manual_end"])
    root = config.get("group_name") or ""
    exact_shapes = None
    if config.get("enable_abc"):
        if config.get("abc_exact"):
            exact_shapes = abc_selection.resolve(cmds, config.get("abc_models"))["shapes"]
        else:
            resolved, _ = resolve_group_name(root) if root else (None, None)
            root = resolved or root
    cols = None
    if config.get("enable_csv"):
        try:
            node = extra_csv.resolve_node(cmds, config.get("csv_node", extra_csv.DEFAULT_NODE))
            cols = len(extra_csv.extra_columns(cmds, node))
        except Exception:
            pass
    reused, published = {}, {}
    if checkpoint is not None:
        for kind,row in checkpoint.data.get("artifacts",{}).items():
            try:
                size = int(row["digest"][0])
                file = os.path.join(checkpoint.stage, row["name"])
                if os.path.isfile(file) and not os.path.islink(file) and os.path.getsize(file)==size:
                    reused[kind]=size
                    # Reuse is later validated by SHA-256. Published candidates
                    # only reduce this estimate; actual publish rechecks hashes.
                    fingerprint=checkpoint.data.get("published",{}).get(row["name"])
                    dst=os.path.join(checkpoint.output,row["name"])
                    if fingerprint == row["digest"] and os.path.isfile(dst) and not os.path.islink(dst) and os.path.getsize(dst)==size:
                        published[kind]=size
            except (OSError, ValueError, KeyError, TypeError):
                pass
    return disk_space.estimate(cmds, config, start, end, root, cols, background, reused, published, exact_shapes=exact_shapes)


def export_group_to_abc(
        group_name=None,
        use_auto_timeline=True,
        manual_start=None,
        manual_end=None,
        output_dir=None,
        custom_name=None,
        add_timestamp=True,
        enable_zip=True,
        enable_pre_roll=False,
        pre_roll_frames=20,
        reset_to_default=True,
        restore_timeline_after=False,
        keep_pre_roll_layer=False,
        controllers=None,
        enable_hair_ctrl=False,
        hair_target='FKHead_M',
        hair_ctrl_name='hair_contrl',
        hair_reset_curves=False,
        hair_cleanup=False,
        hair_zero_preframe=False,
        enable_abc=True,
        enable_csv=False,
        csv_node=extra_csv.DEFAULT_NODE,
        csv_step=1,
        space_allow_risk=False,
        abc_exact=False,
        abc_models=None,
):
    global _PIPELINE_RUNNING
    if _PIPELINE_RUNNING or _BACKGROUND_JOB is not None:
        cmds.warning("导出正在进行，请勿重复执行。")
        return None
    config = locals().copy()
    _PIPELINE_RUNNING = True
    try:
        return _export_pipeline(**config)
    finally:
        _PIPELINE_RUNNING = False


def _export_pipeline(
        group_name=None,
        use_auto_timeline=True,
        manual_start=None,
        manual_end=None,
        output_dir=None,
        custom_name=None,
        add_timestamp=True,
        enable_zip=True,
        enable_pre_roll=False,
        pre_roll_frames=20,
        reset_to_default=True,
        restore_timeline_after=False,
        keep_pre_roll_layer=False,
        controllers=None,
        enable_hair_ctrl=False,
        hair_target='FKHead_M',
        hair_ctrl_name='hair_contrl',
        hair_reset_curves=False,
        hair_cleanup=False,
        hair_zero_preframe=False,
        enable_abc=True,
        enable_csv=False,
        csv_node=extra_csv.DEFAULT_NODE,
        csv_step=1,
        space_allow_risk=False,
        abc_exact=False,
        abc_models=None,
):
    progress.report("检查", detail="检查导出参数与场景")
    # 未显式传入目录时使用持久化配置；任何导出入口均不弹出目录选择框。
    if output_dir is None:
        output_dir = _opt_load("outputDir", "")
    output_dir = _normalize_output_dir(output_dir)
    error = _output_dir_error(output_dir)
    if error:
        cmds.warning(error)
        return None

    if not (enable_abc or enable_hair_ctrl or enable_csv):
        cmds.warning("请至少启用 ABC、Hair FBX 或 CSV 中的一项。")
        return None

    # 预热属于 ABC 解算流程；仅导出 FBX 时不修改预热层或要求拾取控制器。
    enable_pre_roll = bool(enable_abc and enable_pre_roll)
    selection_plan = None
    if enable_abc and abc_exact:
        try:
            selection_plan = abc_selection.resolve(cmds, abc_models)
        except (ValueError, RuntimeError) as exc:
            cmds.warning("[ABC] " + str(exc))
            return None
        group_name = "精确模型（{} 形状）：\n{}".format(
            len(selection_plan["shapes"]), "\n".join(selection_plan["shapes"]))
        short_name = selection_plan["nodes"][0].split("|")[-1] if len(selection_plan["nodes"]) == 1 else "SelectedModels"
    elif enable_abc:
        if not group_name:
            sel = cmds.ls(selection=True, long=True)
            if not sel:
                cmds.warning("请填写导出物体名，或先选中一个物体。")
                return None
            group_name = sel[0]
        else:
            resolved, warn_msg = resolve_group_name(group_name)
            if warn_msg:
                cmds.warning(warn_msg)
            if not resolved:
                return None
            group_name = resolved
        short_name = group_name.split("|")[-1] or "ExportedObject"
    else:
        # FBX 单独导出不依赖 ABC 根节点；无场景名时使用 Hair 目标命名。
        group_name = "未启用"
        source_name = (hair_target or "Hair") if enable_hair_ctrl else (csv_node or extra_csv.DEFAULT_NODE)
        short_name = source_name.split("|")[-1] or "ExportedObject"

    if use_auto_timeline:
        start_frame = int(cmds.playbackOptions(query=True, minTime=True))
        end_frame = int(cmds.playbackOptions(query=True, maxTime=True))
    else:
        if manual_start is None or manual_end is None:
            cmds.warning("手动模式下必须提供 manual_start 和 manual_end。")
            return None
        start_frame = int(manual_start)
        end_frame = int(manual_end)

    if end_frame < start_frame:
        cmds.warning("结束帧不能小于起始帧。")
        return None

    original_anim_start = start_frame
    original_anim_end = end_frame

    if enable_pre_roll and pre_roll_frames < 0:
        cmds.warning("预热帧数不能为负数。")
        return None
    if enable_pre_roll and not controllers:
        cmds.warning("已启用预热，但没有拾取控制器。")
        return None
    if enable_hair_ctrl:
        try:
            _hair_pose_defaults(controllers)
        except Exception as exc:
            cmds.warning("[HAIR] 导出前检查失败: {}".format(exc))
            return None
    # The actual scene (including render reference replacement) is available
    # here. Estimate before changing frames, layers, or starting any output.
    space_config = dict(enable_abc=enable_abc, enable_hair_ctrl=enable_hair_ctrl,
                        enable_csv=enable_csv, enable_zip=enable_zip,
                        enable_pre_roll=enable_pre_roll, pre_roll_frames=pre_roll_frames,
                        group_name=group_name, abc_exact=abc_exact, abc_models=abc_models, use_auto_timeline=False,
                        manual_start=start_frame, manual_end=end_frame,
                        csv_node=csv_node, csv_step=csv_step)
    try:
        plan = estimate_export_space(space_config, _RESUME_STATE is not None, _RESUME_STATE)
        summary = disk_space.describe(plan, output_dir)
        print("[SPACE] " + summary.replace("\n", " | "))
        progress.report("空间预检", detail=summary.replace("\n", " | "))
        relaxed=disk_space.preflight(output_dir,plan,bool(space_allow_risk and _RESUME_STATE is not None))
        if relaxed:
            print("[SPACE] 用户允许按较小估算尝试，实际容量保护仍启用")
            progress.report("空间预检",detail="按较小估算尝试；运行中磁盘保护仍启用")
    except disk_space.SpaceError as exc:
        cmds.warning("[SPACE] " + str(exc))
        if _RESUME_STATE is not None:
            raise
        return None
    pre_state = None
    completed = False
    timer = _StageTimer()
    csv_path = csv_resolved = abc_path = fbx_path = None
    info_path = None
    info_ok = False
    names = None
    try:
        if enable_csv:
            # 提前统一命名，然后在任何预热、烘焙或全局归零之前取原始动画值。
            names = _export_names(custom_name, short_name, original_anim_start, original_anim_end, add_timestamp)
            wanted = os.path.join(output_dir, names[1] + ".csv")
            try:
                with timer.stage("CSV"):
                    progress.report('CSV', detail='准备属性采样')
                    if isinstance(csv_step, bool) or not isinstance(csv_step, int) or csv_step < 1:
                        raise ValueError("CSV 采样步长必须为正整数。")
                    csv_resolved = extra_csv.resolve_node(cmds, csv_node)
                    if _RESUME_STATE is not None and _RESUME_STATE.reuse("CSV", wanted):
                        progress.report("续传", detail="CSV 已完成，跳过重复采样")
                    else:
                        with _staged_output(wanted) as temporary:
                            columns, count = extra_csv.write_csv(cmds, temporary, csv_resolved,
                                                                original_anim_start, original_anim_end, csv_step)
                        if _RESUME_STATE is not None:
                            _RESUME_STATE.record("CSV", wanted)
                        print("[CSV] 导出成功：{}（{} 帧，{} 个属性）".format(wanted, count, columns))
                    csv_path = wanted
            except Exception as exc:
                if isinstance(exc,(resume.CheckpointError,disk_space.SpaceError)):
                    raise
                cmds.warning("[CSV] 导出失败：{}".format(exc))
                if not (enable_abc or enable_hair_ctrl):
                    return None
        if enable_abc:
            with timer.stage("ABC 插件检查"):
                progress.report('ABC 准备', detail='检查插件')
                _ensure_plugin("AbcExport")
        if enable_pre_roll:
            with timer.stage("预热"):
                progress.report('预热', detail='准备动画预热层')
                pre_state = prepare_simulation_pre_roll(
                    start_frame, end_frame, pre_roll=pre_roll_frames,
                    reset_to_default=reset_to_default, controllers=controllers)
            if pre_state:
                start_frame, end_frame = pre_state['new_start'], pre_state['new_end']
            else:
                cmds.warning("[PRE-ROLL] 未完成预热，沿用原动画范围导出。")

        fps = float(_SOURCE_FPS if _SOURCE_FPS is not None else mel.eval("currentTimeUnitToFPS"))
        fps_display = int(fps) if fps == int(fps) else fps
        base, final_base = names or _export_names(custom_name, short_name, start_frame, end_frame, add_timestamp)
        wanted_abc = os.path.join(output_dir, final_base + ".abc") if enable_abc else None
        info_path = os.path.join(output_dir, final_base + "_info.txt")
        zip_path = os.path.join(output_dir, final_base + ".zip")

        if enable_abc:
            with timer.stage("ABC"):
                if _RESUME_STATE is not None and _RESUME_STATE.reuse("ABC", wanted_abc):
                    progress.report("续传", detail="ABC 已完成，跳过重复解算")
                else:
                    if selection_plan:
                        _export_alembic(group_name, start_frame, end_frame, wanted_abc, selection_plan)
                    else:
                        _export_alembic(group_name, start_frame, end_frame, wanted_abc)
                    if _RESUME_STATE is not None:
                        _RESUME_STATE.record("ABC", wanted_abc)
                abc_path = wanted_abc
        else:
            print("[ABC] 已跳过（未启用 ABC 导出）")
        fbx_path = None
        fbx_frame_range = (min(start_frame, original_anim_start - 1), original_anim_end)
        if enable_hair_ctrl:
            with timer.stage("Hair + FBX"):
                wanted_fbx = os.path.join(output_dir, "{}_hair_contrl.fbx".format(sanitize_filename(base)))
                if _RESUME_STATE is not None and _RESUME_STATE.reuse("FBX", wanted_fbx):
                    fbx_path = wanted_fbx
                    progress.report("续传", detail="Hair FBX 已完成，跳过重复烘焙")
                elif not cmds.objExists(hair_target):
                    cmds.warning("[HAIR] 目标不存在：{}，跳过".format(hair_target))
                else:
                    with _hair_without_preroll(pre_state):
                        fbx_path = run_hair_ctrl_workflow(
                            target=hair_target, ctrl_name=hair_ctrl_name,
                            start_frame=original_anim_start, end_frame=original_anim_end,
                            output_dir=output_dir, base_name=base,
                            reset_curves=hair_reset_curves, cleanup=hair_cleanup,
                            zero_preframe=hair_zero_preframe,
                            fbx_frame_range=fbx_frame_range, controllers=controllers)
                    if fbx_path and _RESUME_STATE is not None:
                        _RESUME_STATE.record("FBX", fbx_path)
        if not (abc_path or fbx_path or csv_path):
            cmds.warning("[EXPORT] 未生成任何数据文件，不生成 TXT 或 ZIP。")
            return None
        with timer.stage("TXT"):
            progress.report('TXT', detail='写入信息文件')
            info_ok = _write_info(info_path, abc_path, fbx_path, group_name, fps_display,
                                  pre_state, start_frame, end_frame, original_anim_start,
                                  hair_target, hair_ctrl_name, hair_zero_preframe,
                                  fbx_frame_range=fbx_frame_range,
                                  pre_roll_requested=enable_pre_roll, csv_requested=enable_csv,
                                  csv_path=csv_path, csv_node=csv_resolved, csv_step=csv_step)
        zip_ok = False
        if enable_zip:
            with timer.stage("ZIP"):
                progress.report('ZIP', detail='压缩文件')
                zip_ok = _write_zip(zip_path, abc_path, info_path if info_ok else None, fbx_path, csv_path)
        else:
            print("[ZIP] 已跳过打包（未启用 ZIP 开关）")
        completed = True
        if (enable_hair_ctrl and not fbx_path) or (enable_csv and not csv_path) or not info_ok or (enable_zip and not zip_ok):
            cmds.warning("[EXPORT] 部分完成：请检查各阶段日志；已成功生成的文件保留。")
        result = (zip_path if zip_ok else None, abc_path, info_path if info_ok else None, fbx_path)
        return result + (csv_path,) if enable_csv else result
    except Exception as exc:
        cmds.warning("[EXPORT] 导出失败: {}".format(exc))
        if _RESUME_STATE is not None:
            raise
        # CSV 若已独立写成，回报已完成项，不把可用文件藏在失败结果之后。
        if isinstance(exc,disk_space.SpaceError) and (abc_path or fbx_path or csv_path):
            partial=(None,abc_path,info_path if info_ok else None,fbx_path)
            return partial+(csv_path,) if enable_csv else partial
        if csv_path:
            return (None, abc_path, None, fbx_path, csv_path)
        return None
    finally:
        with timer.stage("清理"):
            progress.report('清理', detail='恢复场景与清理临时对象')
            if pre_state:
                cleanup_after_pre_roll(pre_state,
                                       restore_timeline=restore_timeline_after or not completed,
                                       keep_layer=keep_pre_roll_layer and completed)
        timer.report()


# ============================================================
# 后台导出：独立 Maya 进程，主进程只负责快照和监控
# ============================================================
_FBX_TRANSFER_FLAGS = (
    "FBXExportAnimationOnly", "FBXExportBakeComplexAnimation",
    "FBXExportBakeComplexStart", "FBXExportBakeComplexEnd",
    "FBXExportBakeComplexStep", "FBXExportApplyConstantKeyReducer",
    "FBXExportConstraints", "FBXExportShapes", "FBXExportSkins",
    "FBXExportCameras", "FBXExportLights", "FBXExportEmbeddedTextures",
    "FBXExportInputConnections", "FBXExportInAscii",
    "FBXExportSmoothingGroups", "FBXExportSmoothMesh", "FBXExportTangents",
    "FBXExportTriangulate", "FBXExportScaleFactor",
)


def _write_job_json(path, data):
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
    os.replace(temporary, path)


def _read_job_json(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


# FBX 开关、整数范围和浮点比例分别转换，避免 bool("false") 等错误。
_FBX_INT_FLAGS = frozenset(("FBXExportBakeComplexStart", "FBXExportBakeComplexEnd",
                            "FBXExportBakeComplexStep"))
_FBX_FLOAT_FLAGS = frozenset(("FBXExportScaleFactor",))
_FBX_PROPERTY_PATHS = {
    "FBXExportBakeComplexAnimation": "Export|IncludeGrp|Animation|BakeComplexAnimation",
}


def _normalize_fbx_value(flag, value):
    """只接受可无歧义转换的值；不从空值或多元素数组猜测设置。"""
    if flag not in _FBX_TRANSFER_FLAGS:
        raise ValueError("未知 FBX 设置: {}".format(flag))
    while isinstance(value, (list, tuple)):
        if len(value) != 1:
            raise ValueError("非单元素返回: {!r}".format(value))
        value = value[0]
    if isinstance(value, str):
        value = value.strip().lower()
        if flag not in _FBX_INT_FLAGS and flag not in _FBX_FLOAT_FLAGS:
            if value in ("true", "on", "1"):
                return True
            if value in ("false", "off", "0"):
                return False
        try:
            value = float(value)
        except (ValueError, OverflowError):
            raise ValueError("无法解析返回值: {!r}".format(value))
    if not isinstance(value, (bool, int, float)) or not math.isfinite(value):
        raise ValueError("无有效标量: {!r}".format(value))
    if flag in _FBX_INT_FLAGS:
        if isinstance(value, bool) or int(value) != value:
            raise ValueError("不是整数帧参数: {!r}".format(value))
        return int(value)
    if flag in _FBX_FLOAT_FLAGS:
        if isinstance(value, bool):
            raise ValueError("不是数值比例: {!r}".format(value))
        return float(value)
    if value not in (0, 1):
        raise ValueError("不是有效开关值: {!r}".format(value))
    return bool(value)


def _fbx_setting_commands(flag):
    if flag not in _FBX_TRANSFER_FLAGS:
        raise ValueError("未知 FBX 设置: {}".format(flag))
    commands = [flag]
    path = _FBX_PROPERTY_PATHS.get(flag)
    if path:
        commands.append('FBXProperty "{}"'.format(path))
    return commands


def _query_fbx_setting(flag):
    errors = []
    for command in _fbx_setting_commands(flag):
        try:
            value = _normalize_fbx_value(flag, mel.eval(command + " -q;"))
            return value, command
        except Exception as exc:
            errors.append("{}: {}".format(command, exc))
    raise ValueError(" | ".join(errors))


def _capture_fbx_settings():
    _ensure_plugin("fbxmaya")
    values = {}
    for flag in _FBX_TRANSFER_FLAGS:
        try:
            value, command = _query_fbx_setting(flag)
            values[flag] = value
            if command != flag:
                print("[BG] FBX 备用查询成功 {}: {}".format(flag, value))
        except Exception as exc:
            cmds.warning("[BG] FBX 设置无法同步 {}: {}；保留后台插件现有值，不猜测设置。".format(flag, exc))
    return values


def _apply_fbx_settings(values):
    _ensure_plugin("fbxmaya")
    # 先校验全部参数，再修改独立进程的 FBX 设置。
    normalized = {flag: _normalize_fbx_value(flag, value) for flag, value in values.items()}
    for flag, value in normalized.items():
        errors = []
        for command in _fbx_setting_commands(flag):
            try:
                if isinstance(value, bool):
                    literal = str(int(value)) if command.startswith("FBXProperty ") else str(value).lower()
                else:
                    literal = str(value)
                # ScaleFactor 是位置参数命令，不接受 -v；其他现有设置使用 -v。
                # Autodesk Maya 2024 FBX Export MEL commands:
                # FBXExportScaleFactor [float]; / FBXExportScaleFactor -q;
                if command == "FBXExportScaleFactor":
                    setter = "{} {};".format(command, literal)
                else:
                    setter = "{} -v {};".format(command, literal)
                mel.eval(setter)
                actual, _ = _query_fbx_setting(flag)
                equal = (math.isclose(actual, value, rel_tol=1e-7, abs_tol=1e-9)
                         if flag in _FBX_FLOAT_FLAGS else actual == value)
                if not equal:
                    raise RuntimeError("回读不一致：期望 {!r}，实际 {!r}".format(value, actual))
                if flag == "FBXExportBakeComplexAnimation":
                    print("[BG] FBX Bake Animation 已同步并验证: {}".format(value))
                elif flag == "FBXExportScaleFactor":
                    print("[BG] FBX Scale Factor 已同步并验证: {}".format(actual))
                break
            except Exception as exc:
                errors.append("{}: {}".format(command, exc))
        else:
            raise RuntimeError("FBX 设置应用失败 {}: {}".format(flag, " | ".join(errors)))
    print("[BG] FBX 已同步并回读验证 {} 项设置。".format(len(normalized)))


def _scene_fingerprint(path):
    st = os.stat(path)
    return [st.st_size, st.st_mtime_ns]


def _file_project(path, fallback):
    directory = os.path.dirname(path)
    while directory:
        if os.path.isfile(os.path.join(directory, "workspace.mel")):
            return directory
        parent = os.path.dirname(directory)
        if parent == directory:
            break
        directory = parent
    return fallback


def _prepare_file_job(config, source, directory):
    """Queue a saved Maya file without opening it in the user's GUI session."""
    source = os.path.realpath(os.path.abspath(source))
    if os.path.splitext(source)[1].lower() not in (".ma", ".mb") or not os.path.isfile(source):
        raise ValueError("场景文件不存在或不是 .ma/.mb：" + source)
    config = dict(config)
    if config.get("enable_abc") and config.get("abc_exact"):
        config["abc_models"] = abc_selection.normalized_paths(config.get("abc_models"))
    replacement = config.pop("reference_replace", None)
    workspace = cmds.workspace(query=True, rootDirectory=True)
    fbx = {}
    if config["enable_hair_ctrl"]:
        try:
            fbx = _capture_fbx_settings()
        except Exception as exc:
            cmds.warning("[BG] FBX 设置读取失败，将在后台检查: {}".format(exc))
    return {"config": config, "source_scene": source, "source_file": source,
            "source_fingerprint": _scene_fingerprint(source),
            "snapshot": os.path.join(directory,"scene.mb"),
            "workspace": _file_project(source,workspace),
            "reference_replace": replacement, "fbx_settings": fbx}


def _open_queued_file(job):
    source = job["source_file"]
    if _scene_fingerprint(source) != job["source_fingerprint"]:
        raise RuntimeError("入队后场景文件发生变化，请删除该项并重新添加：" + source)
    cmds.file(source.replace("\\","/"), open=True, force=True, prompt=False)
    if _scene_fingerprint(source) != job["source_fingerprint"]:
        raise RuntimeError("读取过程中源场景发生变化，停止导出")
    flags = ("minTime","maxTime","animationStartTime","animationEndTime")
    job["timeline"] = {f:cmds.playbackOptions(query=True,**{f:True}) for f in flags}
    job["current_time"] = cmds.currentTime(query=True)
    job["fps"] = float(mel.eval("currentTimeUnitToFPS"))
    modes = cmds.evaluationManager(query=True, mode=True) or []
    job["evaluation_mode"] = modes[0] if modes else None
    config = job["config"]
    if config["use_auto_timeline"]:
        config.update(use_auto_timeline=False,manual_start=int(job["timeline"]["minTime"]),
                      manual_end=int(job["timeline"]["maxTime"]))
    if config["manual_start"] is None or config["manual_end"] is None or config["manual_end"] < config["manual_start"]:
        raise ValueError("批量任务帧范围无效")
    # Staging uses Maya exportAll, not a filesystem copy; references keep their scene context.
    disk_space.check(os.path.dirname(job["snapshot"]), os.path.getsize(source), "队列场景副本预检")
    cmds.file(job["snapshot"].replace("\\","/"), force=True, type="mayaBinary",
              exportAll=True, preserveReferences=True, exportUnloadedReferences=True, options="v=0;")
    _require_nonempty_file(job["snapshot"])


def _queue_check_outputs(config):
    # Check stable names before exporting anything; atomic exclusive commit also
    # protects timestamped outputs and races after this check.
    base = sanitize_filename(config.get("custom_name") or get_scene_basename()) or "Alembic_export"
    names = []
    if config.get("enable_hair_ctrl"):
        names.append(base+"_hair_contrl.fbx")
    if not config.get("add_timestamp"):
        if config.get("enable_abc"): names.append(base+".abc")
        if config.get("enable_csv"): names.append(base+".csv")
        names.append(base+"_info.txt")
        if config.get("enable_zip"): names.append(base+".zip")
    existing = [name for name in names if os.path.lexists(os.path.join(config["output_dir"],name))]
    if existing:
        raise RuntimeError("队列输出已存在（默认不覆盖）：{}。请更换名称或明确允许覆盖。".format(", ".join(existing)))


def _background_worker(job_path):
    global _SOURCE_SCENE_NAME, _SOURCE_FPS, _BACKGROUND_FBX_SETTINGS, _BACKGROUND_REFERENCE_REPLACE, _QUEUE_NO_OVERWRITE, _RESUME_STATE
    _RESUME_STATE = None
    _BACKGROUND_REFERENCE_REPLACE = None
    _QUEUE_NO_OVERWRITE = False
    job = _read_job_json(job_path)
    result_path = os.path.join(os.path.dirname(job_path), "result.json")
    worker_lock = None
    resume_lock = None
    try:
        if job.get("resume_version") == resume.SCHEMA:
            try:
                resume_lock = batch_queue.acquire_file_lock(os.path.join(os.path.dirname(job_path), "resume.lock"))
            except OSError:
                # 未持有此任务锁不能覆盖另一工作进程的结果文件。
                print("[BG] 原任务仍在运行，拒绝并行续传。", flush=True)
                return 1
        if job.get("queue_worker_lock"):
            try:
                worker_lock = batch_queue.acquire_file_lock(job["queue_worker_lock"])
            except OSError as exc:
                raise RuntimeError("另一个后台队列仍在运行，未开始导出") from exc
        with progress.listen(progress.log_event):
            progress.report("加载场景", detail="打开后台场景副本")
        disk_space.check(os.path.dirname(job_path), purpose="后台任务磁盘预检")
        disk_space.check(job["config"]["output_dir"], purpose="输出磁盘预检")
        cmds.workspace(job["workspace"], openWorkspace=True)
        if job.get("source_file"):
            if job.get("resume_version") == resume.SCHEMA and job.get("snapshot_ready"):
                if _scene_fingerprint(job["source_file"]) != job["source_fingerprint"]:
                    raise RuntimeError("源场景已变化，不能续传；请重新入队")
                _require_nonempty_file(job["snapshot"])
            else:
                with progress.listen(progress.log_event):
                    progress.report("队列场景", detail="打开磁盘场景并创建独立副本")
                _open_queued_file(job)
                if job.get("resume_version") == resume.SCHEMA:
                    job["snapshot_ready"] = True
                    _write_job_json(job_path, job)
        cmds.file(job["snapshot"].replace("\\", "/"), open=True, force=True,
                  prompt=False)
        if job.get("reference_replace"):
            with progress.listen(progress.log_event):
                progress.report("引用替换", detail="加载渲染版绑定并校验引用编辑")
            reference_swap.apply(cmds, job["reference_replace"], job["snapshot"])
            # Do not start any output if a selected export target is missing or ambiguous.
            _validate_replacement_targets(job["config"])
            _BACKGROUND_REFERENCE_REPLACE = job["reference_replace"]
        elif job.get("source_file") or job.get("queued"):
            _validate_replacement_targets(job["config"])
        _SOURCE_SCENE_NAME = job["source_scene"]
        _SOURCE_FPS = job["fps"]
        _QUEUE_NO_OVERWRITE = bool(job.get("queued") and not job.get("queue_allow_overwrite"))
        if _QUEUE_NO_OVERWRITE and not os.path.isfile(os.path.join(os.path.dirname(job_path), "checkpoint.json")):
            _queue_check_outputs(job["config"])
        cmds.playbackOptions(**job["timeline"])
        # 独立进程重新求值；保持原进程的求值模式和起始时刻。
        if job.get("evaluation_mode"):
            cmds.evaluationManager(mode=job["evaluation_mode"])
        cmds.currentTime(job["current_time"], edit=True)
        if job["config"]["enable_hair_ctrl"]:
            _BACKGROUND_FBX_SETTINGS = job["fbx_settings"]
        print("[BG] 开始执行原有导出工作流", flush=True)
        config = dict(job["config"])
        no_overwrite = _QUEUE_NO_OVERWRITE or bool(job.get("resume_attempt"))
        if job.get("resume_version") == resume.SCHEMA:
            refs = cmds.file(query=True, reference=True) or []
            if isinstance(refs, str):
                refs = [refs]
            dependencies = [re.sub(r"\{\d+\}$", "", str(p)) for p in refs]
            if job.get("reference_replace"):
                dependencies.append(job["reference_replace"]["path"])
            if config.get("enable_abc") and config.get("abc_exact"):
                job["abc_shape_paths"] = abc_selection.resolve(cmds, config.get("abc_models"))["shapes"]
            with progress.listen(progress.log_event):
                _RESUME_STATE = resume.Checkpoint(os.path.dirname(job_path), job, dependencies, progress.report)
            config["output_dir"] = _RESUME_STATE.stage
            _QUEUE_NO_OVERWRITE = False  # 私有暂存目录，未完成阶段可覆盖
        with progress.listen(progress.log_event):
            result = export_group_to_abc(**config)
            if result and _RESUME_STATE is not None:
                result = _RESUME_STATE.publish(result, no_overwrite, progress.report)
            progress.report("收尾", detail="写入任务结果，等待 Maya 退出")
        required = [config.get("enable_zip"), config.get("enable_abc"), True, config.get("enable_hair_ctrl")]
        if config.get("enable_csv"):
            required.append(True)
        complete = bool(result and len(result)==len(required) and all(not required[i] or result[i] for i in range(len(required))))
        _write_job_json(result_path, {"result": result, "error": "" if result else "导出失败，请查看日志。", "complete": complete})
        return 0 if result else 1
    except Exception:
        error = traceback.format_exc()
        if "No space left on device" in error or "There is not enough space on the disk" in error or "WinError 112" in error or "Errno 28" in error:
            error = "空间不足：后台写入时磁盘已不足，停止并保留已完成断点。\n" + error
        print(error, flush=True)
        _write_job_json(result_path, {"result": None, "error": error})
        return 1
    finally:
        _BACKGROUND_REFERENCE_REPLACE = None
        _QUEUE_NO_OVERWRITE = False
        _RESUME_STATE = None
        if worker_lock is not None:
            worker_lock.close()
        if resume_lock is not None:
            resume_lock.close()

def _find_mayapy():
    executable = "mayapy.exe" if os.name == "nt" else "mayapy"
    candidates = [os.path.join(os.path.dirname(sys.executable), executable)]
    location = os.environ.get("MAYA_LOCATION")
    if location:
        candidates.append(os.path.join(location, "bin", executable))
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    raise RuntimeError("未找到当前 Maya 安装目录下的 mayapy。")


def _validate_replacement_targets(config):
    if config["enable_abc"]:
        if config.get("abc_exact"):
            config["abc_models"] = abc_selection.resolve(cmds, config.get("abc_models"))["nodes"]
        else:
            config["group_name"] = reference_swap.unique_node(cmds, config["group_name"], "ABC 根节点", "transform")
    if config["enable_hair_ctrl"]:
        config["hair_target"] = reference_swap.unique_node(cmds, config["hair_target"], "Hair 目标")
        _hair_pose_defaults(config.get("controllers"))
    if config["enable_abc"] and config["enable_pre_roll"]:
        if not config.get("controllers"):
            raise ValueError("预热需要拾取控制器")
        for node in config["controllers"]:
            reference_swap.unique_node(cmds, node, "预热控制器")
    if config.get("enable_csv"):
        config["csv_node"] = extra_csv.resolve_node(cmds, config["csv_node"])


def _prepare_background_job(config, directory):
    config = dict(config)
    request = config.pop("reference_replace", None)
    replacement = reference_swap.prepare(cmds, request) if request is not None else None
    flags = ("minTime", "maxTime", "animationStartTime", "animationEndTime")
    timeline = {flag: cmds.playbackOptions(query=True, **{flag: True}) for flag in flags}
    if config["use_auto_timeline"]:
        config.update(use_auto_timeline=False, manual_start=int(timeline["minTime"]),
                      manual_end=int(timeline["maxTime"]))
    if config["manual_end"] < config["manual_start"]:
        raise ValueError("结束帧不能小于起始帧。")
    if config["enable_abc"] and config.get("abc_exact"):
        config["abc_models"] = (abc_selection.normalized_paths(config.get("abc_models")) if replacement
                                else abc_selection.resolve(cmds, config.get("abc_models"))["nodes"])
    elif not replacement and config["enable_abc"]:
        resolved, warning = resolve_group_name(config["group_name"])
        if warning:
            cmds.warning(warning)
        if not resolved:
            raise ValueError("找不到 ABC 根节点。")
        config["group_name"] = resolved
    if not replacement and config["enable_hair_ctrl"]:
        _hair_pose_defaults(config.get("controllers"))
        matches = cmds.ls(config["hair_target"], long=True) or []
        if len(matches) != 1:
            raise ValueError("Hair 目标不存在或不唯一，请重新拾取。")
        config["hair_target"] = matches[0]
    if not replacement and config["enable_abc"] and config["enable_pre_roll"] and not any(cmds.objExists(n) for n in config["controllers"]):
        raise ValueError("预热已启用，请拾取有效控制器。")
    source_scene = cmds.file(query=True, sceneName=True) or ""
    workspace = cmds.workspace(query=True, rootDirectory=True)
    modes = cmds.evaluationManager(query=True, mode=True) or []
    current_time = cmds.currentTime(query=True)
    fps = float(mel.eval("currentTimeUnitToFPS"))
    fbx_settings = {}
    if config["enable_hair_ctrl"]:
        try:
            fbx_settings = _capture_fbx_settings()
        except Exception as exc:
            cmds.warning("[BG] 无法同步 FBX 插件设置，将由独立进程检查插件: {}".format(exc))
    snapshot = os.path.join(directory, "scene.mb")
    snapshot_size = os.path.getsize(source_scene) if source_scene and os.path.isfile(source_scene) else 0
    disk_space.check(directory, snapshot_size, "场景副本空间预检")
    disk_space.check(config["output_dir"], purpose="输出磁盘预检")
    # 不保存/重命名当前工作文件；导出整个场景并保留引用。
    cmds.file(snapshot.replace("\\", "/"), force=True, type="mayaBinary",
              exportAll=True, preserveReferences=True, exportUnloadedReferences=True,
              options="v=0;")
    _require_nonempty_file(snapshot)
    return {"config": config, "snapshot": snapshot, "source_scene": source_scene,
            "workspace": workspace, "timeline": timeline, "current_time": current_time,
            "reference_replace": replacement,
            "evaluation_mode": modes[0] if modes else None, "fbx_settings": fbx_settings, "fps": fps}


class _BackgroundJob:
    def __init__(self, config, on_done):
        self.on_done = on_done
        self.directory = None
        self.process = None
        self.timer = None
        self.log_path = None
        self.started = time.monotonic()
        self.config = config
        self.on_progress = None
        self.progress_reader = progress.LogProgress()
        self.prepared_job = None
        self.cancel_requested = False
        self.cancel_started = None
        self.finished = False
        self.resumable = False
        self.resuming = False
        self.space_watchdog = None
        self.space_reason = ""
        self.space_update_at = 0.0
        self.space_display = ""

    def cancel(self):
        if self.finished or self.cancel_requested or self.process is None or self.process.poll() is not None:
            return False
        self.cancel_requested = True
        self.cancel_started = time.monotonic()
        try:
            self.process.terminate()
        except OSError:
            pass
        return True

    def start(self):
        try:
            from PySide2 import QtCore
        except ImportError:
            from PySide6 import QtCore
        executable = _find_mayapy()
        if self.prepared_job is None:
            self.directory = resume.new_directory(preferences._project_root())
        elif not self.directory or not os.path.isdir(self.directory):
            raise RuntimeError("队列临时目录已失效，请重新添加任务")
        self.log_path = os.path.join(self.directory, "export.log")
        try:
            job_path = os.path.join(self.directory, "job.json")
            if self.resuming:
                probe = batch_queue.acquire_file_lock(os.path.join(self.directory, "resume.lock"))
                probe.close()
                job = _read_job_json(job_path)
                job["resume_attempt"] = True
            else:
                job = self.prepared_job if self.prepared_job is not None else _prepare_background_job(self.config, self.directory)
                resume.assign(job)
            self.resumable = True
            self.prepared_job = job
            for filename in ("result.json",):
                path = os.path.join(self.directory, filename)
                if os.path.isfile(path):
                    os.replace(path, path + ".previous")
            if os.path.isfile(self.log_path):
                os.replace(self.log_path, self.log_path + ".previous")
            # 使用安装目录中的明文 worker，前后台导入同一个 core.py。
            worker_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "worker.py")
            if not os.path.isfile(worker_path):
                raise RuntimeError("后台 worker.py 不存在，请完整解压工具包。")
            _write_job_json(job_path, job)
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            self.timer = QtCore.QTimer()
            self.timer.setInterval(200)
            self.timer.timeout.connect(self.poll)
            with open(self.log_path, "wb") as log:
                self.process = subprocess.Popen(
                    [executable, "-u", worker_path, job_path],
                    cwd=job["workspace"], env=env, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            output=job["config"]["output_dir"]
            stage=os.path.join(output,".abcExp_resume",job["resume_id"])
            self.space_watchdog = disk_space.Watchdog(self.process,(output,self.directory),stage=stage)
            self.space_watchdog.start()
            self.timer.start()
        except Exception:
            if self.timer:
                self.timer.stop()
            if self.process is None and self.prepared_job is None:
                shutil.rmtree(self.directory, ignore_errors=True)
            raise

    def poll(self):
        if self.process is None or self.finished:
            return
        if self.cancel_requested and self.process.poll() is None and time.monotonic()-self.cancel_started>3:
            try:
                self.process.kill()
            except OSError:
                pass
        watchdog = self.space_watchdog
        if watchdog and watchdog.reason:
            self.space_reason = watchdog.reason
        if self.on_progress:
            event = self.progress_reader.read(self.log_path)
            now = time.monotonic()
            if now-self.space_update_at >= 1:
                self.space_update_at = now
                # Disk / network-share probes run only on the watchdog thread.
                # Avoid blocking the Maya UI on disk_usage/scandir.
                if watchdog and watchdog.status:
                    free,staged=watchdog.status
                    self.space_display="磁盘可用 "+disk_space.human(free)
                    if staged is not None:
                        self.space_display+=" · 暂存 "+disk_space.human(staged)
                elif watchdog and watchdog.reason:
                    self.space_display="磁盘状态不可用"
            try:
                display = {"stage":"空间保护","detail":self.space_reason} if self.space_reason else ({"stage":"正在取消","detail":"等待后台进程退出；保留已完成断点"} if self.cancel_requested else (event or {"stage": "启动 Maya", "detail": "等待后台场景加载"}))
                self.on_progress(dict(display, space=self.space_display))
            except Exception:
                pass
        if self.process.poll() is None:
            return
        self.timer.stop()
        if watchdog:
            watchdog.stop()
            self.space_reason = watchdog.reason or self.space_reason
        self.finished = True
        result = None
        error = ""
        complete = False
        try:
            data = _read_job_json(os.path.join(self.directory, "result.json"))
            result = data.get("result")
            error = data.get("error", "")
            complete = bool(data.get("complete", result))
            if self.process.returncode != 0:
                complete = False
                result = None
                error = error or "后台进程退出码 {}".format(self.process.returncode)
            if result:
                if not isinstance(result, (list, tuple)) or len(result) not in (4, 5):
                    raise ValueError("后台返回数据格式错误")
                for path in result:
                    if path:
                        _require_nonempty_file(path)
        except Exception as exc:
            complete = False
            result = None
            error = "后台结果读取失败: {} (退出码 {})".format(exc, self.process.returncode)
        if self.space_reason and not complete:
            result = None
            error = self.space_reason + " 已停止后台导出，保留已完成断点。"
            try:
                # Another Maya instance might have resumed immediately after
                # this worker exited. Acquire the original job lock first.
                cleanup_lock=batch_queue.acquire_file_lock(os.path.join(self.directory,"resume.lock"))
                try:
                    resume.cleanup_incomplete(self.prepared_job)
                finally:
                    cleanup_lock.close()
            except (OSError, ValueError, KeyError, TypeError):
                pass
        elif self.cancel_requested and not complete:
            error = "已取消；保留场景与已完成断点，可继续导出。"
        # 只有全部成功后清理快照和任务私有暂存；失败/取消保留恢复所需材料。
        if complete or not self.resumable:
            if complete and self.resumable:
                try:
                    job = _read_job_json(os.path.join(self.directory,"job.json"))
                    resume.cleanup_stage(job)
                except (OSError, ValueError, KeyError):
                    pass
            for filename in ("scene.mb", "job.json"):
                try:
                    os.remove(os.path.join(self.directory, filename))
                except OSError:
                    pass
        self.on_done(result, error, self.log_path)
