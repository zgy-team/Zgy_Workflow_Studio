"""Versioned graph edits, per-template draft persistence and read-only preflight.

The graph parser/registry/compiler stay the sole semantic authority. No
arbitrary filesystem paths, subprocesses, scripts or execution commands are
accepted by this service.
"""
import base64
import copy
import hashlib
import json
from pathlib import Path
from contextlib import contextmanager
from threading import BoundedSemaphore

from workflow_studio import templates
from workflow_studio.compiler import PlanError
from .favorites import favorites
from .appearance import appearance
from .clipboard import GraphClipboard
from .node_search import node_choices
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_compiler import compile_graph
from workflow_studio.graph_composite import compose_graph, expand_instance
from .store import AuthoringStore
from .gesture_receipts import find_receipt, receipt_status, request_digest
from .journal import (JournalStore, check_before, validate_entry, validate_append_continuity,
                      session_id, MAX_SEQUENCE, MAX_ENTRIES, MAX_BATCH_ENTRIES)
from .layout import IDENT as NOTE_ID, empty_layout, edit_layout
from .inspection import inspect_composite, graph_module_specs
from .template_draft import capture_template_draft, MAX_TEMPLATE_DRAFT_BYTES
from .template_draft_store import (TemplateDraftStore, TemplateDraftConflict, _index_revision,
                                   _read_file as _read_template_draft_file)
from .template_draft_work_store import TemplateDraftWorkStore
from .template_draft_module import TemplateDraftModuleStore
from .template_draft_replace import prepare_template_replacement, prove_template_replacement
from .installed import (installed_registry, catalog_entries, pinned_manifests,
                        embedded_closure, save_local_closure)
from workflow_studio.host_context import require_host
from workflow_studio.model import ModuleInstance, Registry, ValidationError, MAX_STEPS, MAX_DEPTH, INSTANCE_ID
from workflow_studio.module_paths import SHA256, ref_parts
from workflow_studio.runtime.task_profile import _bytes
from workflow_studio.sample_composites import authoring_registry, is_sample

API = 1
MAX_OPERATIONS = 64


class RevisionConflict(RuntimeError):
    pass


class InsertChoicesBusy(RuntimeError):
    """Both real compatibility calculations are still active."""


def _shape(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValidationError("Invalid authoring request fields")


def _node(raw, ident):
    if not isinstance(ident, str):
        raise ValidationError("Invalid node identity")
    node = next((n for n in raw["nodes"] if n["id"] == ident), None)
    if node is None:
        raise ValidationError("Unknown graph node")
    return node


def _group_edit(raw, op):
    """Apply one relative move or induced-subgraph copy to the private candidate."""
    duplicate = op["kind"] == "duplicate"
    _shape(op, ("kind", "ids", "dx", "dy") + (("newIds",) if duplicate else ()))
    ids = op["ids"]
    if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_STEPS
            or not all(isinstance(i, str) for i in ids) or len(set(ids)) != len(ids)):
        raise ValidationError("请选择不重复的有效节点")
    if any(type(op[k]) not in (int, float) or not -200000 <= op[k] <= 200000 for k in ("dx", "dy")):
        raise ValidationError("无效的画布位移")
    nodes = {n["id"]: n for n in raw["nodes"]}
    if any(i not in nodes for i in ids):
        raise ValidationError("选区包含不存在的节点")
    if duplicate:
        dest = op["newIds"]
        if (len(nodes) + len(ids) > MAX_STEPS or not isinstance(dest, list) or len(dest) != len(ids)
                or not all(isinstance(i, str) for i in dest) or len(set(dest)) != len(dest)
                or any(i in nodes for i in dest)):
            raise ValidationError("无法复制选区：检查节点数量与新节点标识")
        mapping = dict(zip(ids, dest))
        # The validated original retains the exact ref, instance values and pinned manifests.
        raw["edges"] += [dict(e, source=mapping[e["source"]], target=mapping[e["target"]])
                         for e in raw["edges"] if e["source"] in mapping and e["target"] in mapping]
    for i in ids:
        row = nodes[i]
        if duplicate:
            row = dict(copy.deepcopy(row), id=mapping[i])
            raw["nodes"].append(row)
        if any(type(row[k]) not in (int, float) for k in ("x", "y")):
            raise ValidationError("无效的节点位置")
        row["x"] += op["dx"]
        row["y"] += op["dy"]


def _fixed_parameter_batch(graph, ops, host):
    """Only two exact built-in parameter batches gain stronger history guards."""
    if (host not in ("maya", "blender") or not isinstance(ops, list)
            or not 2 <= len(ops) <= MAX_OPERATIONS or not isinstance(ops[0], dict)):
        return None
    first = ops[0].get("values")
    if not isinstance(first, dict) or len(first) != 1:
        return None
    field = next(iter(first))
    if field == "frames":
        ref = "builtin." + host + ".context.frames@1.0.0"
    elif field == "directory":
        ref = "builtin.context.output@1.0.0"
    else:
        return None
    nodes = {n.id: n.instance for n in graph.nodes}
    seen = set()
    for op in ops:
        if not isinstance(op, dict) or set(op) != {"kind", "id", "values"} or op["kind"] != "params":
            return None
        ident, params = op["id"], op["values"]
        if (not isinstance(ident, str) or ident in seen or ident not in nodes or nodes[ident].ref != ref
                or not isinstance(params, dict) or set(params) != {field}):
            return None
        value = params[field]
        if field == "frames":
            if value is not None and (not isinstance(value, list) or len(value) != 2
                    or any(type(v) is not int or abs(v) > 1000000 for v in value) or value[0] > value[1]):
                return None
        elif not isinstance(value, str) or any(c in value for c in ("\0", "\r", "\n")):
            return None
        if value != first[field]:
            return None
        seen.add(ident)
    spec = Registry(graph.composites).get(ref)
    if field == "directory" and (spec.sha256 != "d43a10a8e6d035bfb27d6e83cb4d939c84d87bde2177e67a9384c145692b1607"
            or host not in spec.hosts or [(p.key, p.kind) for p in spec.parameters] != [("directory", "directory"), ("name", "string")]):
        return None
    return field if [p.key for p in spec.parameters if p.kind == field] == [field] else None


def _fixed_frame_batch(graph, ops, host):
    return _fixed_parameter_batch(graph, ops, host) == "frames"


def edit_graph(graph, operations, host, *, installed=None):
    """Validate all edits as one transaction; input graph remains untouched."""
    if host not in ("maya", "blender"):
        raise ValidationError("Unknown authoring DCC")
    if not isinstance(operations, list) or not 1 <= len(operations) <= MAX_OPERATIONS:
        raise ValidationError("Invalid edit batch")
    checked = require_host(GraphWorkflow.parse(graph.document() if isinstance(graph, GraphWorkflow) else graph), host)
    raw = copy.deepcopy(checked.document())
    for op in operations:
        if not isinstance(op, dict) or not isinstance(op.get("kind"), str):
            raise ValidationError("Invalid operation")
        kind = op["kind"]
        if kind == "rename":
            _shape(op, ("kind", "name"))
            raw["name"] = op["name"]
        elif kind == "move":
            _shape(op, ("kind", "id", "x", "y"))
            row = _node(raw, op["id"])
            row.update(x=op["x"], y=op["y"])
        elif kind in ("translate", "duplicate"):
            _group_edit(raw, op)
        elif kind == "params":
            _shape(op, ("kind", "id", "values"))
            if not isinstance(op["values"], dict):
                raise ValidationError("Parameters must be an object")
            _node(raw, op["id"])["params"].update(copy.deepcopy(op["values"]))
        elif kind in ("add", "add-installed"):
            keys = ("kind", "id", "ref", "params", "x", "y")
            _shape(op, keys + ("sha256",) if kind == "add-installed" else keys)
            extra = []
            if kind == "add-installed":
                if installed is None:
                    raise ValidationError("Installed catalog unavailable")
                extra = pinned_manifests(installed, op, host)
            reg = authoring_registry(raw["composites"] + extra)
            instance = reg.normalize(ModuleInstance.parse({k: op[k] for k in ("id", "ref", "params")}))
            if not reg.visible(instance.ref) or not reg.enabled(instance.ref) or not reg.dcc_tags(instance.ref) <= {host, "common"}:
                raise ValidationError("Module is not available for this DCC")
            if len(raw["nodes"]) >= MAX_STEPS:
                raise ValidationError("Graph node limit")
            raw["nodes"].append(dict(instance.document(), x=op["x"], y=op["y"]))
            known = {m["module_id"] + "@" + m["version"] for m in raw["composites"]}
            for manifest in reg.manifests_for([instance]):
                ref = manifest["module_id"] + "@" + manifest["version"]
                if ref not in known:
                    raw["composites"].append(manifest)
                    known.add(ref)
        elif kind == "remove":
            _shape(op, ("kind", "id"))
            row = _node(raw, op["id"])
            raw["nodes"].remove(row)
            raw["edges"] = [e for e in raw["edges"] if op["id"] not in (e["source"], e["target"])]
        elif kind == "remove-many":
            # One explicit bounded selection, one graph transaction/history
            # step. Validate the entire set before touching the candidate.
            _shape(op, ("kind", "ids"))
            ids = op["ids"]
            if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_STEPS
                    or not all(isinstance(ident, str) and INSTANCE_ID.fullmatch(ident) for ident in ids)
                    or len(set(ids)) != len(ids)):
                raise ValidationError("请选择有效且不重复的节点")
            selected = set(ids)
            if not selected <= {n["id"] for n in raw["nodes"]}:
                raise ValidationError("选区包含不存在的节点")
            raw["nodes"] = [n for n in raw["nodes"] if n["id"] not in selected]
            raw["edges"] = [e for e in raw["edges"] if e["source"] not in selected and e["target"] not in selected]
        elif kind == "connect":
            _shape(op, ("kind", "source", "output", "target", "input", "replace"))
            if type(op["replace"]) is not bool or not all(isinstance(op[k], str) for k in ("source", "output", "target", "input")):
                raise ValidationError("Invalid connection fields")
            _node(raw, op["source"])
            _node(raw, op["target"])
            edge = {k: op[k] for k in ("source", "output", "target", "input")}
            previous = next((e for e in raw["edges"] if (e["target"], e["input"]) == (edge["target"], edge["input"])), None)
            if previous == edge:
                continue
            if previous is not None:
                if not op["replace"]:
                    raise ValidationError("Input already connected; explicit replacement required")
                raw["edges"].remove(previous)
            raw["edges"].append(edge)
        elif kind == "disconnect":
            _shape(op, ("kind", "source", "output", "target", "input"))
            edge = {k: op[k] for k in ("source", "output", "target", "input")}
            if edge not in raw["edges"]:
                raise ValidationError("Connection no longer exists")
            raw["edges"].remove(edge)
        else:
            raise ValidationError("Unknown authoring operation")
    # Validate the whole candidate after every requested change is applied.
    # No persisted state changes on any parse, host or cycle failure.
    return require_host(GraphWorkflow.parse(raw), host)



def _splice_operations(operations):
    """Recognize the existing picker's exact ordered four-operation splice."""
    if (not isinstance(operations, list) or len(operations) != 4
            or not all(isinstance(op, dict) for op in operations)):
        return False
    old, add, incoming, outgoing = operations
    edge_keys = {"source", "output", "target", "input"}
    add_keys = {"kind", "id", "ref", "params", "x", "y"}
    if (old.get("kind") != "disconnect" or set(old) != edge_keys | {"kind"}
            or add.get("kind") not in ("add", "add-installed")
            or set(add) != add_keys | ({"sha256"} if add.get("kind") == "add-installed" else set())
            or add.get("params") != {} or not isinstance(add.get("id"), str)):
        return False
    for edge in (incoming, outgoing):
        if (edge.get("kind") != "connect" or set(edge) != edge_keys | {"kind", "replace"}
                or edge.get("replace") is not False):
            return False
    return (incoming["source"] == old["source"] and incoming["output"] == old["output"]
            and incoming["target"] == outgoing["source"] == add["id"]
            and outgoing["target"] == old["target"] and outgoing["input"] == old["input"])


def _splice_choice(graph, installed, add, choice):
    """Bind the actual picker row to its immutable source, ref and digest."""
    _shape(choice, ("source", "ref", "sha256"))
    ref, sha = choice["ref"], choice["sha256"]
    if (choice["source"] not in ("builtin", "embedded", "installed")
            or not isinstance(ref, str) or not isinstance(sha, str) or ref != add["ref"]):
        raise ValidationError("插入节点的来源或摘要已变化，请重新选择")
    if choice["source"] == "installed":
        module = installed.composites.get(ref) if installed is not None else None
        if add["kind"] != "add-installed" or add["sha256"] != sha or module is None or module.sha256 != sha:
            raise ValidationError("插入节点的版本或摘要已变化，请重新选择")
        return
    if add["kind"] != "add":
        raise ValidationError("插入节点来源不一致")
    base = authoring_registry(graph.composites)
    module = base.get(ref)
    source = ("embedded" if ref in base.composites and not is_sample(ref, module.sha256) else "builtin")
    if source != choice["source"] or module.sha256 != sha:
        raise ValidationError("插入节点来源或摘要已变化，请重新选择")


def _initial(workspace):
    if workspace in ("maya-blank", "blender-blank"):
        host = workspace.split("-")[0]
        return host, GraphWorkflow.parse(dict(schema=2, name="空白工作流", nodes=[], edges=[], composites=[]))
    for spec in templates.available():
        if spec.id == workspace:
            return spec.host, templates.build(workspace)
    raise ValidationError("Unknown authoring workspace")


def _revision(store, doc):
    return "stored:" + store.signature.hex() if store.signature is not None else "new:" + hashlib.sha256(_bytes(doc)).hexdigest()



def _gesture_digest(request):
    """Validate immutable wire data without depending on the *current* nodes."""
    op = request["operation"]
    kind = op.get("kind") if isinstance(op, dict) else None
    if kind == "translate":
        _shape(op, ("kind", "ids", "dx", "dy"))
        ids = op["ids"]
        if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_STEPS
                or not all(isinstance(i, str) and INSTANCE_ID.fullmatch(i) for i in ids)
                or len(ids) != len(set(ids))):
            raise ValidationError("手势选区无效")
        coords, bound = ("dx", "dy"), 200000
    elif kind == "move-note":
        _shape(op, ("kind", "id", "x", "y"))
        if not isinstance(op["id"], str) or not NOTE_ID.fullmatch(op["id"]):
            raise ValidationError("注释标识无效")
        coords, bound = ("x", "y"), 100000
    else:
        raise ValidationError("手势仅支持移动节点或注释")
    if any(type(op[k]) not in (int, float) or not -bound <= op[k] <= bound for k in coords):
        raise ValidationError("无效的手势坐标")
    if kind == "translate" and op["dx"] == 0 and op["dy"] == 0:
        raise ValidationError("手势没有实际修改")
    return request_digest(request["workspace"], request["gestureId"], request["revision"], op)


def _gesture_result(request, digest, store, doc):
    row = find_receipt(doc, request["gestureId"], digest)
    return dict(api=API, workspace=request["workspace"], revision=_revision(store, doc),
                gestureId=request["gestureId"], requestDigest=digest,
                status=receipt_status(doc, row) if row else "unknown", receipt=row)


class GraphAuthoring:
    def __init__(self, directory, *, module_directory=None):
        self.directory = Path(directory)
        self.clipboard = GraphClipboard()
        # A browser abort cannot stop Python parsing/registry IO. Reserve two
        # actual computation slots, independent of client request bookkeeping.
        self._insert_choices_slots = BoundedSemaphore(2)
        self.module_directory = Path(module_directory) if module_directory is not None else None

    def _load(self, workspace):
        host, graph = _initial(workspace)
        # Only known template IDs determine the path; never caller paths.
        store = AuthoringStore(self.directory / workspace)
        doc = store.load()
        if doc is None:
            doc = dict(schema=1, graph=graph.document(), executables={}, pending=None)
        graph = require_host(GraphWorkflow.parse(doc["graph"]), host)
        return host, store, doc, graph

    def _capture_template_draft(self, workspace, revision, path, ref, sha256):
        """Internal only: freeze a definition at an exact persisted source.

        Double-read the original bytes without creating a lock file. This
        confirms the captured revision, not that future edits are impossible.
        No authoring dispatch, library, graph or execution mutation is added.
        """
        host, store, doc, graph = self._load(workspace)
        actual = _revision(store, doc)
        if store.signature is None or actual != revision:
            raise RevisionConflict("模块模板草稿来源未保存或已变化，请重新读取")
        snapshot = capture_template_draft(workspace=workspace, host=host,
            stored_revision=actual, expected_revision=revision, doc=doc, graph=graph,
            path=path, ref=ref, sha256=sha256)
        raw = store._raw()
        if raw is None or hashlib.sha256(raw).digest() != store.signature:
            raise RevisionConflict("模块模板草稿来源已变化，请重新读取")
        return snapshot

    def _template_draft_store(self):
        return TemplateDraftStore(self.directory / "module_drafts")

    def _template_draft_source(self, workspace, revision, path, ref, sha256):
        """Independently capture one exact stored source and its authority."""
        # Known template ID first: never interpret a caller string as a path.
        host, _ = _initial(workspace)
        source = self.directory / workspace / "workspace.json"
        before = _read_template_draft_file(source, MAX_TEMPLATE_DRAFT_BYTES, missing=True)
        actual = None if before is None else "stored:" + hashlib.sha256(before).hexdigest()
        if actual is None or actual != revision:
            raise RevisionConflict("模块模板草稿来源未保存或已变化，请重新读取")
        # The source bytes and known workspace/host establish authority. The
        # independently captured path/ref/pin are checked by the .116 loader;
        # do not derive expected identity from serialized snapshot content.
        expected_origin = dict(workspace=workspace, host=host, revision=actual,
                               path=copy.deepcopy(path), ref=ref, sha256=sha256)
        snapshot = self._capture_template_draft(workspace, revision, path, ref, sha256)
        if _read_template_draft_file(source, MAX_TEMPLATE_DRAFT_BYTES, missing=True) != before:
            raise RevisionConflict("模块模板草稿来源已变化，请重新读取")
        return snapshot, expected_origin

    def _create_template_draft(self, workspace, revision, path, ref, sha256, expected_index_revision):
        """Preserve the private receipt-only contract."""
        snapshot, expected_origin = self._template_draft_source(workspace, revision, path, ref, sha256)
        return self._template_draft_store().create(snapshot, expected_origin, expected_index_revision)

    def _list_template_drafts(self):
        """Internal only: list verified, committed template draft snapshots."""
        return self._template_draft_store().list()

    def _load_template_draft(self, ident, expected_snapshot_sha256):
        """Internal only: read one verified immutable template snapshot."""
        return self._template_draft_store().load(ident, expected_snapshot_sha256)

    def _template_draft_dispatch(self, action, request):
        """Use the existing authoring transport; no blob upload or path API."""
        shapes = {
            "template-draft-list": ("api", "action"),
            "template-draft-create": ("api", "action", "workspace", "revision",
                                      "path", "ref", "sha256", "indexRevision"),
            "template-draft-load": ("api", "action", "id", "snapshotSha256"),
        }
        _shape(request, shapes[action])
        try:
            if action == "template-draft-list":
                result, raw_index = self._template_draft_store().list_with_bytes()
                return dict(api=API, **result,
                            index_base64=None if raw_index is None else base64.b64encode(raw_index).decode("ascii"))
            if action == "template-draft-load":
                entry, data = self._template_draft_store().load_with_bytes(
                    request["id"], request["snapshotSha256"])
                return dict(api=API, entry=entry, snapshot_base64=base64.b64encode(data).decode("ascii"))
            # Reject non-JSON identities and malformed wire scope before
            # opening any source document. A syntactically valid new/stale
            # source revision is still the existing authoritative conflict.
            revision, path = request["revision"], request["path"]
            if (type(request["workspace"]) is not str or type(revision) is not str
                    or revision.partition(":")[0] not in ("stored", "new")
                    or not SHA256.fullmatch(revision.partition(":")[2])
                    or type(path) is not list or not 1 <= len(path) <= MAX_DEPTH
                    or any(type(part) is not str or not INSTANCE_ID.fullmatch(part) for part in path)
                    or type(request["sha256"]) is not str or not SHA256.fullmatch(request["sha256"])):
                raise ValidationError("Invalid template draft source identity")
            ref_parts(request["ref"])
            _index_revision(request["indexRevision"])
            snapshot, expected_origin = self._template_draft_source(
                request["workspace"], revision, path, request["ref"], request["sha256"])
            receipt, data, raw_index = self._template_draft_store().create_with_bytes(
                snapshot, expected_origin, request["indexRevision"])
            return dict(api=API, **receipt, snapshot_base64=base64.b64encode(data).decode("ascii"),
                        index_base64=base64.b64encode(raw_index).decode("ascii"))
        except TemplateDraftConflict as exc:
            # Existing handler maps revision conflicts to HTTP 409. A lost
            # response is not replayed; the client must explicitly read.
            raise RevisionConflict("模块草稿索引已变化或正在写入，请重新读取核对") from exc
        except OSError as exc:
            # Avoid disclosing local paths in an unconfirmed storage failure.
            # The existing handler maps RuntimeError to workspace_unavailable.
            raise RuntimeError("模块草稿存储结果未确认，请重新读取核对") from exc

    def _template_draft_work_dispatch(self, action, request):
        """Edit only independent working default overlays, never a module pin."""
        shapes = {
            "template-draft-work-load": ("api", "action", "id", "snapshotSha256"),
            "template-draft-work-edit": ("api", "action", "id", "snapshotSha256", "revision", "operation"),
        }
        _shape(request, shapes[action])
        store = TemplateDraftWorkStore(self.directory / "module_drafts")
        try:
            if action == "template-draft-work-load":
                result, raw = store.load(request["id"], request["snapshotSha256"])
            else:
                result, raw = store.edit(request["id"], request["snapshotSha256"],
                                         request["revision"], request["operation"])
            return dict(api=API, **result,
                        working_base64=None if raw is None else base64.b64encode(raw).decode("ascii"))
        except TemplateDraftConflict as exc:
            raise RevisionConflict("独立模块草稿已变化或结果未确认，请重新读取核对") from exc
        except OSError as exc:
            raise RuntimeError("独立模块草稿存储结果未确认，请重新读取核对") from exc

    def _template_draft_module_dispatch(self, action, request):
        """Explicit local immutable module save or independent proof only."""
        shapes = {
            "template-draft-work-save-module": ("api", "action", "id", "snapshotSha256", "revision"),
            "template-draft-work-module-proof": ("api", "action", "id", "snapshotSha256", "overrides"),
        }
        _shape(request, shapes[action])
        store = TemplateDraftModuleStore(self.directory / "module_drafts", self.module_directory)
        try:
            if action == "template-draft-work-save-module":
                result = store.save(request["id"], request["snapshotSha256"], request["revision"])
            else:
                result = store.proof(request["id"], request["snapshotSha256"], request["overrides"])
            return dict(api=API, **result)
        except TemplateDraftConflict as exc:
            raise RevisionConflict("模块副本结果未确认或草稿/模块库已变化，请重新读取核对") from exc
        except OSError as exc:
            raise RuntimeError("模块副本存储结果未确认，请核对固定副本证明") from exc

    def _template_replacement_dispatch(self, action, request):
        preview = action == "template-draft-work-replace-preview"
        proof = action == "template-draft-work-replace-proof"
        fields = ("api","action","workspace","revision","id","snapshotSha256",
                  "workRevision","overrides","nodeId","ref","sha256")
        _shape(request, fields if preview else fields + ("transitionSha256",))
        if (not preview and (type(request["transitionSha256"]) is not str
                or not SHA256.fullmatch(request["transitionSha256"]))):
            raise ValidationError("无效的替换预览摘要")
        if not _index_revision(request["revision"]).startswith("stored:"):
            raise ValidationError("替换需要已保存的原工作流版本")
        host, store, doc, graph = self._load(request["workspace"])
        actual_revision = _revision(store,doc)
        if store.signature is None or (actual_revision == request["revision"] if proof
                                      else actual_revision != request["revision"]):
            raise RevisionConflict("原工作流或替换状态尚未确认，请重新读取")

        def confirm_graph():
            actual = _read_template_draft_file(store.path,MAX_TEMPLATE_DRAFT_BYTES,missing=True)
            if actual is None or hashlib.sha256(actual).digest() != store.signature:
                raise RevisionConflict("原工作流已经变化，请重新读取")
            return actual

        def bounded_reply(value):
            # Same compact encoding and cap as the existing authoring HTTP
            # transport. Never commit a candidate whose required independent
            # proof would exceed that bound.
            if len(json.dumps(value,ensure_ascii=False,allow_nan=False,
                              separators=(",",":")).encode("utf8")) > MAX_TEMPLATE_DRAFT_BYTES*2:
                raise ValidationError("替换证明超过响应容量限制")
            return value

        original_bytes = confirm_graph()
        try:
            if proof:
                identity,undo,transition = prove_template_replacement(
                    doc,graph,host,self.directory/"module_drafts",request)
                result = bounded_reply(dict(self._state(host,store,doc,graph),
                    workspace=request["workspace"],baseRevision=request["revision"],replacement=identity,
                    transitionSha256=transition,undo=undo,workspaceSha256=hashlib.sha256(original_bytes).hexdigest()))
                if confirm_graph() != original_bytes:
                    raise RevisionConflict("当前替换证明读回未确认，请重新读取")
                return result

            prepared = prepare_template_replacement(store,doc,graph,host,
                self.directory/"module_drafts",self.module_directory,request)
            if not preview and request["transitionSha256"] != prepared.transition_sha256:
                raise RevisionConflict("当前工作流或草稿与原替换预览不一致")
            response = dict(self._state(host,store,prepared.candidate,prepared.graph),
                            workspace=request["workspace"],baseRevision=request["revision"],
                            replacement=prepared.receipt,transitionSha256=prepared.transition_sha256)
            # A real current proof carries only the newest undo plus ordinary
            # state; preflight its worst-case exact field lengths before CAS.
            bounded_reply(dict(response,undo=dict(graph=graph.document(),layout=doc.get("layout",empty_layout())),
                               workspaceSha256="0"*64))
            if not preview:
                # Pin the current work bytes until actual graph CAS/readback.
                # Work→graph only; library proof is read-only and existing
                # GraphStore.save acquires its workspace mutex exactly once.
                with prepared.write_lock():
                    prepared.reconfirm()
                    confirm_graph()
                    expected = _bytes(prepared.candidate)
                    try:
                        store.save(prepared.candidate)
                    except RuntimeError as exc:
                        raise RevisionConflict("替换结果未确认或工作流已经变化，请重新读取") from exc
                    try:
                        if confirm_graph() != expected:
                            raise RevisionConflict("替换结果未确认，请重新读取")
                    except (ValidationError,OSError) as exc:
                        raise RevisionConflict("替换结果未确认，请重新读取") from exc
                    response["revision"] = _revision(store,prepared.candidate)
            else:
                # Read-only preview is not a write reservation.
                prepared.reconfirm()
                confirm_graph()
            return response
        except TemplateDraftConflict as exc:
            raise RevisionConflict("替换来源、当前草稿或模块库已变化，请重新读取核对") from exc
        except OSError as exc:
            raise RuntimeError("替换结果未确认，请重新读取核对") from exc

    def verify_close_checkpoint(self, workspace, revision):
        """Private read-only close reservation verifier; not dispatchable."""
        _, store, doc, _ = self._load(workspace)
        with store.locked_snapshot() as current:
            if not current or _revision(store, doc) != revision:
                raise RevisionConflict("关闭时的工作流版本已变化")
            return True

    @contextmanager
    def execution_snapshot(self, workspace, revision):
        """Pin one persisted graph while a separately authorized runner validates it."""
        host, store, doc, graph = self._load(workspace)
        if store.signature is None or _revision(store, doc) != revision:
            raise RevisionConflict("草稿尚未保存或已经更改，请重新读取后再预检")
        with store.locked_snapshot() as current:
            if not current:
                raise RevisionConflict("草稿已更改，请重新预检")
            yield host, graph

    def _state(self, host, store, doc, graph):
        registry = Registry(graph.composites)
        return dict(api=API, host=host, revision=_revision(store, doc), graph=graph.document(),
                    layout=doc.get("layout", empty_layout()), canUndo=bool(doc.get("undo")), canRedo=bool(doc.get("redo")),
                    modules=graph_module_specs(graph, registry),
                    moduleLibraryConfigured=self.module_directory is not None,
                    embedded=[dict(entry, canSave=registry.composites[entry["ref"]].raw["visibility"] == "private")
                              for entry in catalog_entries(registry, host) if registry.composites[entry["ref"]].graph])


    def _gesture(self, request, host, store, doc, graph):
        digest = _gesture_digest(request)
        # A query describes one pinned snapshot, including negative/evicted evidence.
        # The lock is released *before* save: the normal CAS must still win.
        with store.locked_snapshot() as current:
            if not current:
                raise RevisionConflict("工作流已更改，请重新核对手势回执")
            result = _gesture_result(request, digest, store, doc)
            if request["action"] == "gesture-receipt" or result["receipt"] is not None:
                return result
            if request["revision"] != result["revision"]:
                raise RevisionConflict("手势基础版本已改变，不会重新应用位移")

        op = request["operation"]
        gesture = dict(id=request["gestureId"], baseRevision=request["revision"], requestDigest=digest)
        if op["kind"] == "translate":
            updated = edit_graph(graph, [op], host).document()
            candidate = store.transition(doc, host, edited=updated, gesture=gesture)
        else:
            layout = edit_layout(doc.get("layout", empty_layout()), op, doc["graph"])
            candidate = store.transition(doc, host, edited=doc["graph"], layout=layout, gesture=gesture)
        try:
            store.save(candidate)
        except RuntimeError as exc:
            # A concurrent identical commit may already have won. Never retry a write.
            _, fresh, latest, _ = self._load(request["workspace"])
            with fresh.locked_snapshot() as current:
                if current:
                    result = _gesture_result(request, digest, fresh, latest)
                    if result["receipt"] is not None:
                        return result
            raise RevisionConflict("手势保存未确认，请查询原手势回执") from exc
        return _gesture_result(request, digest, store, candidate)


    def _journal_proof_state(self, request):
        """Read the receipt and authoritative checkpoint at one graph revision.

        A receipt from another generation, missing/evicted receipt, or changed
        snapshot never carries a checkpoint suitable for advancing a queue.
        HTTP response size retains the ordinary authoring response cap.
        """
        _shape(request, ("api", "action", "workspace", "revision", "gestureId", "operation"))
        host, store, doc, graph = self._load(request["workspace"])
        digest = _gesture_digest(request)
        with store.locked_snapshot() as current:
            if not current:
                raise RevisionConflict("工作流已更改，请重新核对手势回执")
            proof = _gesture_result(request, digest, store, doc)
            state = self._state(host, store, doc, graph) if proof["status"] == "current" else None
            return dict(proof, state=state)

    def _journal(self, request):
        workspace, action = request["workspace"], request["action"]
        _initial(workspace)  # Only known workspace identifiers may reach storage.
        journal = JournalStore(self.directory, workspace, _gesture_digest)
        fields = ("api", "action", "workspace")
        if action == "journal-list":
            _shape(request, fields)
            with journal.locked():
                sessions = []
                for session in journal.sessions():
                    try:
                        doc, token = journal.read(session)
                        count = len(doc["entries"])
                        sessions.append(dict(sessionId=session, status="pending" if count else "empty", count=count))
                    except (ValidationError, OSError):
                        sessions.append(dict(sessionId=session, status="invalid"))
                return dict(api=API, workspace=workspace, sessions=sessions)
        base_fields = fields + ("sessionId",)
        variants = {
            "journal-load": (),
            "journal-append": ("journalRevision", "sequence", "gestureId", "operation", "before", "after"),
            "journal-append-batch": ("journalRevision", "entries"),
            "journal-dispatch": ("journalRevision", "sequence", "revision"),
            "journal-commit": ("journalRevision", "sequence"),
            "journal-commit-with-marker": ("journalRevision", "sequence"),
            "journal-confirm": ("journalRevision", "sequence"),
            "journal-close": ("journalRevision",),
        }
        if action not in variants:
            raise ValidationError("未知恢复日志操作")
        _shape(request, base_fields + variants[action])
        session = session_id(request["sessionId"])
        with journal.locked():
            doc, token = journal.read(session)
            def result():
                return dict(api=API, workspace=workspace, sessionId=session, journalRevision=token,
                            entries=doc["entries"], nextSequence=doc["nextSequence"], halted=doc["halted"])
            if action == "journal-load":
                return result()
            if request["journalRevision"] != token:
                raise RevisionConflict("恢复日志已被修改，请重新读取")
            if action == "journal-close":
                if doc["entries"]:
                    raise ValidationError("未确认手势不能删除")
                if token is not None:
                    journal.close(session)
                return dict(api=API, workspace=workspace, sessionId=session, status="closed")
            if action == "journal-append-batch":
                if doc["halted"]:
                    raise RevisionConflict("恢复日志已经停止，不增加新的手势")
                entries = request["entries"]
                if (not isinstance(entries, list) or not 1 <= len(entries) <= MAX_BATCH_ENTRIES
                        or len(doc["entries"]) + len(entries) > MAX_ENTRIES):
                    raise ValidationError("批量恢复日志数量超出限制")
                if doc["nextSequence"] + len(entries) > MAX_SEQUENCE:
                    raise RevisionConflict("恢复手势序号超出限制")
                candidate_rows = []
                known = {row["gestureId"] for row in doc["entries"]}
                for offset, entry in enumerate(entries):
                    _shape(entry, ("sequence", "gestureId", "operation", "before", "after"))
                    row = copy.deepcopy(entry)
                    row.update(revision=None, attempted=False)
                    validate_entry(workspace, row, _gesture_digest)
                    if row["sequence"] != doc["nextSequence"] + offset:
                        raise RevisionConflict("批量手势序号已变化")
                    if row["gestureId"] in known:
                        raise ValidationError("批量手势标识重复")
                    known.add(row["gestureId"])
                    candidate_rows.append(row)
                validate_append_continuity(doc["entries"], candidate_rows)
                # Keep the existing journal format, size bounds, lock,
                # checksum and one final atomic replacement. No graph edits
                # or history writes are performed during this operation.
                doc["entries"].extend(candidate_rows)
                doc["nextSequence"] += len(candidate_rows)
                token = journal.write(session, doc, token)
                return result()
            sequence = request["sequence"]
            if type(sequence) is not int or not 1 <= sequence <= MAX_SEQUENCE:
                raise ValidationError("恢复序号无效")
            if action == "journal-append":
                if doc["halted"]:
                    raise RevisionConflict("恢复日志已经停止，不增加新的手势")
                if sequence != doc["nextSequence"] or sequence >= MAX_SEQUENCE:
                    raise RevisionConflict("恢复手势序号已变化")
                row = {k: copy.deepcopy(request[k]) for k in ("sequence", "gestureId", "operation", "before", "after")}
                row.update(revision=None, attempted=False)
                validate_entry(workspace, row, _gesture_digest)
                doc["entries"].append(row)
                doc["nextSequence"] += 1
                token = journal.write(session, doc, token)
                return result()
            if not doc["entries"] or doc["entries"][0]["sequence"] != sequence:
                raise RevisionConflict("仅允许处理当前恢复日志队首")
            row = doc["entries"][0]
            # Lock order is always journal then graph. Graph-only actions never
            # acquire a journal lock, so no reverse acquisition is possible.
            if action == "journal-dispatch":
                if doc["halted"]:
                    raise RevisionConflict("历史收据已停止后续手势，不自动重播")
                if doc["continuationRevision"] is not None and request["revision"] != doc["continuationRevision"]:
                    raise RevisionConflict("待保存手势不能切换基础版本")
                if row["revision"] is not None:
                    raise RevisionConflict("手势已固定基础版本，不会重新派发")
                host, store, graph_doc, graph = self._load(workspace)
                with store.locked_snapshot() as current:
                    if not current or request["revision"] != _revision(store, graph_doc):
                        raise RevisionConflict("手势基础版本已改变")
                    check_before(row, graph_doc["graph"], graph_doc.get("layout", empty_layout()))
                    row["revision"] = request["revision"]
                    token = journal.write(session, doc, token)
                return result()
            if row["revision"] is None:
                raise ValidationError("手势尚未固定基础版本")
            wire = dict(api=API, action="gesture-commit", workspace=workspace,
                        revision=row["revision"], gestureId=row["gestureId"], operation=row["operation"])
            if action in ("journal-commit", "journal-commit-with-marker"):
                if row["attempted"]:
                    raise RevisionConflict("手势已经尝试提交，只允许查询精确收据")
                # Persist attempted first. A crash before the graph CAS leaves an
                # unknown rather than automatically issuing another mutation.
                row["attempted"] = True
                token = journal.write(session, doc, token)
                host, store, graph_doc, graph = self._load(workspace)
                receipt = self._gesture(wire, host, store, graph_doc, graph)
                response = dict(receipt, journalRevision=token)
                if action == "journal-commit-with-marker":
                    # Still inside the same journal lock: the attempted
                    # marker and all remaining immutable rows were fsynced
                    # before the graph CAS. This is the exact journal-load
                    # snapshot at that token, not an inferred success flag.
                    response["journal"] = result()
                return response
            if not row["attempted"]:
                raise ValidationError("手势尚未尝试提交")
            _, store, graph_doc, _ = self._load(workspace)
            with store.locked_snapshot() as current:
                if not current:
                    raise RevisionConflict("工作流已改变，请核对原收据")
                proof = _gesture_result(wire, _gesture_digest(wire), store, graph_doc)
                if proof["receipt"] is None:
                    raise RevisionConflict("手势结果未知，恢复日志保留")
                doc["entries"].pop(0)
                doc["halted"] = proof["status"] == "historical"
                doc["continuationRevision"] = proof["revision"] if doc["entries"] and not doc["halted"] else None
                token = journal.write(session, doc, token)
                return dict(result(), confirmation=proof)

    def dispatch(self, request):
        if (isinstance(request, dict) and type(request.get("api")) is int
                and request["api"] == API and request.get("action") == "insert-choices"):
            _shape(request, ("api", "action", "workspace", "revision", "edge"))
            # Acquire before _load/registry work, never wait behind cancelled
            # browser requests. Do not reserve slots for any other action.
            if not self._insert_choices_slots.acquire(blocking=False):
                raise InsertChoicesBusy("兼容连线查询繁忙，请稍后重新选择")
            try:
                return self._dispatch(request)
            finally:
                self._insert_choices_slots.release()
        return self._dispatch(request)

    def _dispatch(self, request):
        if not isinstance(request, dict) or type(request.get("api")) is not int or request.get("api") != API:
            raise ValidationError("Unsupported authoring API")
        action = request.get("action")
        if action in ("template-draft-list", "template-draft-create", "template-draft-load"):
            return self._template_draft_dispatch(action, request)
        if action in ("template-draft-work-load", "template-draft-work-edit"):
            return self._template_draft_work_dispatch(action, request)
        if action in ("template-draft-work-save-module", "template-draft-work-module-proof"):
            return self._template_draft_module_dispatch(action, request)
        if action in ("template-draft-work-replace-preview","template-draft-work-replace-instance",
                      "template-draft-work-replace-proof"):
            return self._template_replacement_dispatch(action,request)
        if action == "journal-proof-state":
            return self._journal_proof_state(request)
        if isinstance(action, str) and action.startswith("journal-"):
            if "workspace" not in request:
                raise ValidationError("恢复日志缺少工作区")
            return self._journal(request)
        if action == "appearance-get":
            _shape(request, ("api", "action"))
            return dict(api=API, appearance=appearance(self.directory))
        if action == "appearance-set":
            fields = set(request) - {"api", "action"}
            if fields not in ({"theme"}, {"quality"}):
                raise ValidationError("每次只能修改一个外观设置")
            field = next(iter(fields))
            return dict(api=API, appearance=appearance(self.directory, change=(field, request[field])))
        if action == "favorites-list":
            _shape(request, ("api", "action"))
            return dict(api=API, pins=favorites(self.directory))
        if action == "favorite-set":
            _shape(request, ("api", "action", "pin", "selected"))
            return dict(api=API, pins=favorites(self.directory, selection=(request["pin"], request["selected"])))
        variants = {
            "gesture-commit": ("api", "action", "workspace", "revision", "gestureId", "operation"),
            "gesture-receipt": ("api", "action", "workspace", "revision", "gestureId", "operation"),
            "load": ("api", "action", "workspace"),
            "inspect": ("api", "action", "workspace", "revision", "path"),
            "palette": ("api", "action", "workspace", "revision"),
            "catalog": ("api", "action", "workspace", "revision"),
            "clipboard-copy": ("api", "action", "workspace", "revision", "ids"),
            "clipboard-paste": ("api", "action", "workspace", "revision", "clipboardToken", "newIds", "x", "y"),
            "save-embedded": ("api", "action", "workspace", "revision", "ref", "sha256"),
            "edit": ("api", "action", "workspace", "revision", "operations"),
            "layout": ("api", "action", "workspace", "revision", "operation"),
            "expand": ("api", "action", "workspace", "revision", "id"),
            "compose": ("api", "action", "workspace", "revision", "ids", "name"),
            "preflight": ("api", "action", "workspace", "revision"),
            "undo": ("api", "action", "workspace", "revision"),
            "redo": ("api", "action", "workspace", "revision"),
            "insert-choices": ("api", "action", "workspace", "revision", "edge"),
            "insert-preview": ("api", "action", "workspace", "revision", "operations", "choice"),
            "choices": ("api", "action", "workspace", "revision", "id", "port", "output"),
        }
        if not isinstance(action, str) or action not in variants:
            raise ValidationError("Unsupported authoring action")
        _shape(request, variants[action])
        host, store, doc, graph = self._load(request["workspace"])
        if action in ("gesture-commit", "gesture-receipt"):
            return self._gesture(request, host, store, doc, graph)
        if action == "load":
            return self._state(host, store, doc, graph)
        if request["revision"] != _revision(store, doc):
            raise RevisionConflict("工作流已在另一个窗口修改，请重新读取")
        if action == "clipboard-copy":
            token, count = self.clipboard.copy(graph, host, request["ids"])
            return dict(api=API, workspace=request["workspace"], revision=request["revision"],
                        host=host, clipboardToken=token, count=count)
        if action == "save-embedded":
            if self.module_directory is None:
                raise ValidationError("未配置本地模块库，请使用项目的编辑模式或指定模块库目录。")
            ref, sha = request["ref"], request["sha256"]
            closure = embedded_closure(graph.composites, host, ref, sha)
            # Lock order: source workspace first, then library CAS. No graph
            # save, installation from the network, or execution is performed.
            with store.locked_snapshot() as current:
                if not current:
                    raise RevisionConflict("工作流已在另一个窗口修改，请重新读取")
                added = save_local_closure(self.module_directory, closure)
            return dict(api=API, revision=request["revision"], ref=ref, sha256=sha,
                        status="saved" if added else "already-saved", added=added)
        if action == "catalog":
            try:
                entries = catalog_entries(installed_registry(self.module_directory, graph.composites), host)
                return dict(api=API, revision=request["revision"], available=True, modules=entries, message="")
            except ValidationError as exc:
                return dict(api=API, revision=request["revision"], available=False, modules=[], message=str(exc))
        if action == "inspect":
            return dict(api=API, revision=request["revision"], **inspect_composite(graph, request["path"]))
        if action in ("palette", "choices", "insert-choices"):
            origin = destination = None
            if action == "choices":
                if type(request["output"]) is not bool or not isinstance(request["port"], str):
                    raise ValidationError("Invalid port selector")
                row = _node(graph.document(), request["id"])
                origin = row["ref"], request["port"], request["output"]
            elif action == "insert-choices":
                edge = request["edge"]
                _shape(edge, ("source", "output", "target", "input"))
                raw = graph.document()
                if edge not in raw["edges"]:
                    raise ValidationError("原连线已不存在，请重新选择")
                origin = _node(raw, edge["source"])["ref"], edge["output"], True
                destination = _node(raw, edge["target"])["ref"], edge["input"], False
            choices, message = node_choices(graph, host, self.module_directory, origin, destination)
            return dict(api=API, revision=request["revision"], choices=choices, message=message)
        if action == "preflight":
            try:
                plan = compile_graph(graph)
            except (PlanError, ValidationError, OSError) as exc:
                return dict(api=API, revision=request["revision"], ready=False, message=str(exc), tasks=[], outputs=[], conflicts=[])
            return dict(api=API, revision=request["revision"], ready=not bool(plan.conflicts),
                        message="预检通过" if not plan.conflicts else "存在输出冲突",
                        tasks=[dict(path=list(t.path), ref=t.ref, label=t.label) for t in plan.tasks],
                        outputs=[dict(type=a.type, path=str(a.path)) for a in plan.outputs],
                        conflicts=[str(c) for c in plan.conflicts])
        if action == "layout":
            updated = graph
            # Keep the exact validated source, even for legacy nodes whose
            # optional defaults are expanded by GraphWorkflow.document().
            current = doc["graph"]
            layout = edit_layout(doc.get("layout", empty_layout()), request["operation"], current)
            candidate = store.transition(doc, host, edited=current, layout=layout)
        elif action == "expand":
            ident = request["id"]
            _node(graph.document(), ident)
            updated, children = expand_instance(graph, ident)
            updated = require_host(updated, host)
            layout = None
            if "layout" in doc:
                layout = copy.deepcopy(doc["layout"])
                for group in layout["groups"]:
                    group["nodeIds"] = [member for node in group["nodeIds"]
                                        for member in (children if node == ident else [node])]
            candidate = store.transition(doc, host, edited=updated.document(), layout=layout)
            if not candidate["undo"]:
                raise ValidationError("草稿空间不足，无法保存可撤销的展开操作")
        elif action == "compose":
            ids, name = request["ids"], request["name"]
            if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_STEPS
                    or not all(isinstance(ident, str) and 0 < len(ident) <= 128 for ident in ids)
                    or len(ids) != len(set(ids))):
                raise ValidationError("请选择有效且不重复的节点")
            if not isinstance(name, str) or not name.strip() or len(name) > 100:
                raise ValidationError("请输入 1 至 100 字的复合节点名称")
            # Reuse the graph contract and persist exactly one history step.
            # No installation or publication side effects.
            _, updated = compose_graph(graph, ids, name.strip())
            updated = require_host(updated, host)
            candidate = store.transition(doc, host, edited=updated.document())
        elif action == "clipboard-paste":
            if doc.get("pending") is not None:
                raise ValidationError("请先处理当前未应用的参数草稿")
            updated = self.clipboard.paste(graph, host, request["clipboardToken"], request["newIds"], request["x"], request["y"])
            candidate = store.transition(doc, host, edited=updated.document())
            if candidate is doc or not candidate["undo"]:
                raise ValidationError("草稿空间不足，无法保存可撤销的粘贴操作")
        elif action in ("edit", "insert-preview"):
            ops = request["operations"]
            splice = _splice_operations(ops)
            batch_field = _fixed_parameter_batch(graph, ops, host) if action == "edit" else None
            if batch_field and doc.get("pending") is not None:
                raise ValidationError("请先处理当前未应用的参数草稿")
            if action == "insert-preview" and not splice:
                raise ValidationError("仅支持已有连线的精确插入预览")
            if (doc.get("pending") is not None and isinstance(ops, list)
                    and any(isinstance(op, dict) and (op.get("kind") == "disconnect"
                        or op.get("kind") == "connect" and op.get("replace") is True) for op in ops)):
                raise ValidationError("请先处理当前未应用的参数草稿")
            installed = None
            if isinstance(ops, list) and 1 <= len(ops) <= MAX_OPERATIONS and any(isinstance(op,dict) and op.get("kind")=="add-installed" for op in ops):
                installed = installed_registry(self.module_directory, graph.composites)
            if action == "insert-preview":
                _splice_choice(graph, installed, ops[1], request["choice"])
            updated = edit_graph(graph, ops, host, installed=installed)
            candidate = store.transition(doc, host, edited=updated.document())
            if batch_field and candidate is not doc and not candidate["undo"]:
                raise ValidationError("草稿空间不足，无法保存可撤销的批量" + ("输出目录" if batch_field == "directory" else "时间范围"))
            if candidate is not doc and any(op["kind"] == "remove-many" for op in ops) and not candidate["undo"]:
                raise ValidationError("草稿空间不足，无法保存可撤销的删除选区操作")
            # Explicit position-only arrangements are one undoable edit.
            # Legacy history capacity may trim its newest undo; never save
            # an irreversible changed layout. Existing no-op edits still
            # return the original document and never require history.
            if candidate is not doc and all(op["kind"] == "move" for op in ops) and not candidate["undo"]:
                raise ValidationError("草稿空间不足，无法保存可撤销的节点排列")
            # A disconnect (including replacement of an occupied input) is a
            # user-visible undoable operation. Legacy schema-2/3 capacity
            # trimming may discard the newly appended snapshot; refuse the
            # entire candidate before any atomic save if that happened.
            if candidate is not doc and any(op["kind"] == "disconnect" or
                    (op["kind"] == "connect" and op.get("replace") is True) for op in ops) and not candidate["undo"]:
                raise ValidationError("草稿空间不足，无法保存可撤销的断线操作")
            if action == "insert-preview":
                # _load read one atomically replaced workspace document. Its
                # revision is the exact preview basis, not a predicted future
                # file signature. No lock file, graph, history, library or
                # journal is written; a later edit must still win the CAS.
                if candidate is doc or not candidate["undo"]:
                    raise ValidationError("无法创建可撤销的插入节点预览")
                return dict(self._state(host, store, candidate, updated),
                            workspace=request["workspace"], revision=request["revision"],
                            baseRevision=request["revision"], operations=copy.deepcopy(ops),
                            choice=copy.deepcopy(request["choice"]))
        else:
            candidate = store.transition(doc, host, action=action)
            updated = require_host(GraphWorkflow.parse(candidate["graph"]), host)
        if candidate is doc:
            return self._state(host, store, doc, graph)
        try:
            store.save(candidate)
        except RuntimeError as exc:
            raise RevisionConflict("草稿提交冲突，请重新读取") from exc
        result = self._state(host, store, candidate, updated)
        if action == "edit" and splice:
            # Additive ACK fields are returned only after the existing atomic
            # save succeeds. Older clients keep consuming the ordinary state.
            result.update(workspace=request["workspace"], baseRevision=request["revision"],
                          operations=copy.deepcopy(ops))
        if action == "clipboard-paste":
            result["pastedIds"] = list(request["newIds"])
            result["workspace"] = request["workspace"]
            result["clipboardToken"] = request["clipboardToken"]
        return result
