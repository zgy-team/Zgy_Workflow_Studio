"""Replace exactly the captured root instance with a verified private copy.

No library or work-draft writes, no generic upgrade. The candidate embeds
the exact verified target closure and retains every original manifest in
its original order. The caller performs one ordinary graph CAS separately;
the independent read-only library proof is not a cross-store transaction.
"""
import copy
from dataclasses import dataclass
from contextlib import contextmanager

from workflow_studio.catalog import canonical, digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import project_composite
from workflow_studio.host_context import require_host
from workflow_studio.model import Registry, ValidationError, INSTANCE_ID
from workflow_studio.module_paths import SHA256, ref_parts
from workflow_studio.storage import _safe_path

from .layout import empty_layout
from .store import HISTORY_LIMIT
from .template_draft_module import TemplateDraftModuleLibrary, derive_local_module
from .template_draft_store import TemplateDraftConflict, _check_lock, _index_revision, _revision
from .template_draft_work import _value_ok
from .template_draft_work_store import TemplateDraftWorkStore


def _ref(raw):
    return raw["module_id"] + "@" + raw["version"]


def _same(a, b):
    # JSON canonical equality distinguishes booleans/integers and numeric
    # types rather than Python's conflation of True with 1.
    return canonical(a) == canonical(b)


def _match_reference(actual, expected):
    if actual is None or not _same(actual, expected):
        raise ValidationError("原模块或依赖清单的固定内容已变化。")


def _verify_derived_contract(model, derived, overrides):
    old = model.definition
    target = next((raw for raw in derived.manifests if _ref(raw) == derived.ref), None)
    if target is None or target["sha256"] != derived.sha256:
        raise ValidationError("模块副本身份无法核对。")
    expected = copy.deepcopy(old)
    steps = {step["id"]:step for step in expected["steps"]}
    for op in overrides:
        steps[op["stepId"]]["params"][op["field"]] = op["value"]
    # Only the already-admitted direct defaults, generated root identity,
    # display name and digest may differ. Interfaces, bindings, edge map,
    # metadata, capabilities, license and dependency pins stay exact.
    for key in ("module_id", "version", "name", "sha256"):
        expected[key] = target[key]
    if not _same(expected, target):
        raise ValidationError("模块副本的接口、连接、绑定或权限已变化。")
    if not _same([raw for raw in derived.manifests if _ref(raw) != derived.ref],
                 model.dependencies):
        raise ValidationError("模块副本的依赖闭包已变化。")
    return target


def _check_instance_projection(old_graph, updated, node_id, overrides, model):
    old_node = next(n for n in old_graph.nodes if n.id == node_id)
    new_node = next(n for n in updated.nodes if n.id == node_id)
    old_registry, new_registry = Registry(old_graph.composites), Registry(updated.composites)
    _, old_children = project_composite(old_registry, old_node.instance)
    _, new_children = project_composite(new_registry, new_node.instance)
    expected = [child.document() for child in old_children]
    by_id = {row["id"]:row for row in expected}
    for op in overrides:
        by_id[op["stepId"]]["params"][op["field"]] = op["value"]
    if not _same([child.document() for child in new_children], expected):
        raise ValidationError("替换会改变当前实例未修改的内部参数或节点。")
    # Frozen definition-default eligibility is not the same as actual public
    # instance values. A bound MP4 formal may be true for this instance even
    # though the frozen definition default was false. Never silently adjust
    # user values, or accept newly invalid effective camera dimensions.
    actual = {child.id:child for child in new_children}
    for ident, (ref, fields, default_mp4) in model.primitives.items():
        child = actual.get(ident)
        if child is None or child.ref != ref:
            raise ValidationError("替换后当前实例的固定内部节点已变化。")
        mp4 = child.params.get("mp4") if default_mp4 is not None else None
        if default_mp4 is not None and type(mp4) is not bool:
            raise ValidationError("替换后当前实例的 MP4 参数无效。")
        for field, (kind, minimum, maximum, _) in fields.items():
            even = mp4 is True and field in ("width", "height")
            if not _value_ok(dict(kind=kind,min=minimum,max=maximum,even=even), child.params.get(field)):
                raise ValidationError("替换后当前实例的内部参数无效（MP4 尺寸须为偶数）。")


def _build_candidate(doc, graph, host, node_id, model, derived, overrides):
    target = _verify_derived_contract(model, derived, overrides)
    raw = copy.deepcopy(doc["graph"])
    old = {_ref(manifest):manifest for manifest in raw["composites"]}
    for manifest in [model.definition] + model.dependencies:
        _match_reference(old.get(_ref(manifest)), manifest)
    matches = [row for row in raw["nodes"] if row["id"] == node_id]
    if len(matches) != 1 or matches[0]["ref"] != model.ref:
        raise ValidationError("仅可替换原捕获的顶层复合实例。")
    matches[0]["ref"] = derived.ref
    for manifest in derived.manifests:
        ref = _ref(manifest)
        if ref in old:
            _match_reference(old[ref], manifest)
        else:
            raw["composites"].append(copy.deepcopy(manifest))
            old[ref] = manifest
    # The old root manifest and unrelated/unused closure must stay pinned.
    # The current actual public instance parameters are not reset to defaults.
    updated = require_host(GraphWorkflow.parse(raw), host)
    expected = graph.document()
    next(row for row in expected["nodes"] if row["id"] == node_id)["ref"] = derived.ref
    expected["composites"] = copy.deepcopy(raw["composites"])
    if not _same(updated.document(), expected):
        raise ValidationError("替换会改变当前工作流中未选中的内容。")
    if not _same(Registry(updated.composites).get(derived.ref).raw, target):
        raise ValidationError("替换后模块副本的固定清单无法核对。")
    _check_instance_projection(graph, updated, node_id, overrides, model)
    return raw, updated


def _history_candidate(store, doc, graph, host, raw):
    # Schema 1/2 undo normalizes the restored graph. A nonnormalized legacy
    # input cannot promise exact raw restoration, so refuse rather than
    # changing its semantics or silently migrating its history.
    if doc["schema"] < 3 and not _same(doc["graph"], graph.document()):
        raise ValidationError("旧草稿参数尚未规范化，无法保证精确撤销替换。")
    candidate = store.transition(doc, host, edited=raw)
    current_layout = doc.get("layout", empty_layout())
    before = (dict(graph=doc["graph"],layout=current_layout)
              if doc["schema"] >= 3 else doc["graph"])
    expected_undo = (list(doc.get("undo", [])) + [before])[-HISTORY_LIMIT:]
    if (candidate is doc or not _same(candidate["graph"],raw)
            or not _same(candidate.get("layout",empty_layout()),current_layout)
            or not _same(candidate["undo"],expected_undo) or candidate["redo"]
            or not _same(candidate.get("receipts",[]),doc.get("receipts",[]))
            or candidate["pending"] is not None
            or not _same(candidate["executables"],doc["executables"])):
        raise ValidationError("草稿空间不足，不能保留本次撤销及旧历史/回执。")
    # Ensure both subsequent explicit undo and redo remain representable
    # with the exact source and derivative and original receipt evidence.
    undone = store.transition(candidate, host, action="undo")
    redone = store.transition(undone, host, action="redo")
    if (not _same(undone["graph"],doc["graph"])
            or not _same(undone.get("layout",empty_layout()),current_layout)
            or not _same(undone["undo"],candidate["undo"][:-1])
            or not _same(redone["graph"],raw)
            or not _same(redone.get("layout",empty_layout()),current_layout)
            or not _same(redone["undo"],candidate["undo"]) or redone["redo"]
            or any(not _same(value.get("receipts",[]),doc.get("receipts",[]))
                   for value in (undone,redone))):
        raise ValidationError("草稿空间不足，无法保证精确撤销及重做。")
    return candidate


@dataclass
class ReplacementPreparation:
    candidate: dict
    graph: GraphWorkflow
    receipt: dict
    transition_sha256: str
    reconfirm: object
    write_lock: object


def _frozen_authority(work_directory, host, request):
    node_id, ref, sha = request["nodeId"], request["ref"], request["sha256"]
    if (type(node_id) is not str or not INSTANCE_ID.fullmatch(node_id)
            or type(sha) is not str or not SHA256.fullmatch(sha)):
        raise ValidationError("无效的替换目标身份。")
    ref_parts(ref)
    if not _index_revision(request["workRevision"]).startswith("stored:"):
        raise ValidationError("替换需要已保存的独立模块草稿版本。")
    work = TemplateDraftWorkStore(work_directory)
    entry, source, model = work._base(request["id"],request["snapshotSha256"])
    origin = entry["origin"]
    if origin["workspace"] != request["workspace"] or origin["host"] != host or origin["path"] != [node_id]:
        raise ValidationError("仅支持原来源工作区中原捕获的顶层实例。")
    overrides = request["overrides"]
    model._validate_overrides(overrides,set())
    if not overrides:
        raise ValidationError("替换需要非空的固定草稿提案。")
    derived = derive_local_module(model,overrides)
    if derived.ref != ref or derived.sha256 != sha:
        raise ValidationError("模块副本身份与当前固定提案不一致。")
    return work,entry,source,model,derived


def _replacement_identity(entry, derived, request):
    origin = entry["origin"]
    return dict(id=entry["id"],snapshotSha256=entry["snapshot_sha256"],workRevision=request["workRevision"],
                nodeId=request["nodeId"],sourceRef=origin["ref"],sourceSha256=origin["sha256"],
                ref=derived.ref,sha256=derived.sha256,overrides=copy.deepcopy(request["overrides"]))


def transition_sha256(doc, request):
    # The random writer generation is the only preview/commit difference.
    # Bind every other raw graph, history, receipt, pending and executable
    # field without exposing that private envelope to the browser.
    intent = {key:request[key] for key in ("workspace","id","snapshotSha256","workRevision",
                                          "overrides","nodeId","ref","sha256")}
    intent["baseRevision"] = request["revision"]
    return digest(dict(domain="template-work-replace-transition-v1",intent=intent,
                       candidate={key:value for key,value in doc.items() if key!="generation"}))


def prepare_template_replacement(store, doc, graph, host, work_directory, module_directory, request):
    """Freeze one independently verified current-work replacement intent."""
    if doc.get("pending") is not None:
        raise ValidationError("请先处理当前未应用的参数草稿。")
    work, entry, source, model, derived = _frozen_authority(work_directory,host,request)
    revision, node_id, ref = request["workRevision"], request["nodeId"], request["ref"]
    raw_work, state = work._read(entry["id"],model)
    if raw_work is None or _revision(raw_work) != revision:
        raise TemplateDraftConflict("独立模块草稿已变化或尚未保存。")
    if not _same(request["overrides"],state["overrides"]):
        raise ValidationError("替换必须使用当前已保存的非空精确草稿提案。")
    library = TemplateDraftModuleLibrary(module_directory)
    snapshot = library._snapshot()
    if library._missing(snapshot,derived) or ref not in snapshot.bodies:
        raise ValidationError("请先另存并核对该精确本地模块副本。")
    raw, updated = _build_candidate(doc,graph,host,node_id,model,derived,state["overrides"])
    candidate = _history_candidate(store,doc,graph,host,raw)

    def reconfirm():
        # No library→workspace lock reversal. Recheck the actual independent
        # indexed immutable base, current work bytes and all installed raw
        # manifests; the graph embeds these exact verified contents.
        work._confirm_base(entry,source)
        work._confirm_raw(entry["id"],raw_work)
        library._reconfirm(snapshot)
        work._confirm_raw(entry["id"],raw_work)

    @contextmanager
    def write_lock():
        # Current-work authority must remain valid until the graph CAS and
        # actual readback complete. Existing lock order is work→library,
        # graph→library and journal→graph; this adds work→graph only. Never
        # hold a library mutex here or re-enter the graph lock.
        directory = _safe_path(work._workdir(entry["id"]))
        if directory == _safe_path(store.directory):
            raise ValidationError("模块工作草稿与原工作流不能共享锁目录。")
        # A persisted work edit already initialized this independent mutex.
        # Refuse a missing/empty/corrupt lock instead of creating a new one.
        _check_lock(directory/".modules.lock")
        with work._locked(entry["id"]):
            yield

    return ReplacementPreparation(candidate,updated,_replacement_identity(entry,derived,request),
                                  transition_sha256(candidate,request),reconfirm,write_lock)

def prove_template_replacement(doc, graph, host, work_directory, request):
    """Independent current-state proof; never a replay or causal history claim."""
    # A matching graph alone does not prove that the exact undo/history
    # survived. The frozen preview digest binds the full actual envelope.
    actual = transition_sha256(doc,request)
    if (actual != request["transitionSha256"] or doc["schema"] < 2 or doc.get("pending") is not None
            or doc.get("redo") != [] or not doc.get("undo")):
        raise TemplateDraftConflict("当前工作流不是预期的可撤销替换状态。")
    try:
        work,entry,source,model,derived = _frozen_authority(work_directory,host,request)
        newest=doc["undo"][-1]
        if doc["schema"] >= 3:
            old_raw,old_layout = newest["graph"],newest["layout"]
        else:
            old_raw,old_layout = newest,empty_layout()
        if not _same(old_layout,doc.get("layout",empty_layout())):
            raise ValidationError("替换前后的标注不一致。")
        old_graph = require_host(GraphWorkflow.parse(old_raw),host)
        expected,updated = _build_candidate(dict(graph=old_raw),old_graph,host,request["nodeId"],
                                            model,derived,request["overrides"])
        if not _same(expected,doc["graph"]) or not _same(updated.document(),graph.document()):
            raise ValidationError("当前工作流与最新撤销来源不能重建精确替换。")
        # Once committed, proof uses the frozen source and embedded copy,
        # independently of later working-draft edits or library changes.
        work._confirm_base(entry,source)
    except (ValidationError,ValueError) as exc:
        raise TemplateDraftConflict("当前替换证明未确认。") from exc
    return _replacement_identity(entry,derived,request),dict(graph=old_graph.document(),layout=old_layout),actual
