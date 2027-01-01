"""Explicit immutable local copy of an independently edited template draft.

The existing installed module index remains the sole commit authority.
No source graph, snapshot, working revision, permission or execution is
changed. Proof reads a frozen override intent, never the current work state.
"""
import base64
import copy
import hashlib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from workflow_studio.catalog import canonical, digest
from workflow_studio.graph import GraphWorkflow, GraphNode
from workflow_studio.graph_composite import project_composite
from workflow_studio.host_context import require_host
from workflow_studio.model import Composite, Registry, ModuleInstance, ValidationError
from workflow_studio.module_paths import decode_json, dcc_scope, manifest_path
from workflow_studio.runtime.task_profile import _bytes, _replace
from workflow_studio.sample_composites import authoring_registry
from workflow_studio.storage import (
    ModuleLibrary, MAX_LIBRARY, MAX_LIBRARY_INDEX, _checked_registry,
    _index_document, _module_lock, _safe_path,
)
from .template_draft_store import (
    TemplateDraftConflict, _check_lock, _read_file, _revision, _index_revision,
)
from .template_draft_work_store import TemplateDraftWorkStore

_DOMAIN = "template-work-module-v1"


def _ref(raw):
    return raw["module_id"] + "@" + raw["version"]


def _sha(raw):
    return None if raw is None else hashlib.sha256(raw).hexdigest()


def _b64(raw):
    return None if raw is None else base64.b64encode(raw).decode("ascii")


@dataclass(frozen=True)
class DerivedModule:
    ref: str
    sha256: str
    # Sorted immutable closure records, each independently checked.
    manifests: tuple
    entries: tuple


def derive_local_module(model, overrides):
    """Pure deterministic reconstruction from the frozen snapshot and intent."""
    if type(overrides) is not list or not overrides:
        raise ValidationError("另存模块需要已修改的非空默认参数。")
    model._validate_overrides(overrides, set())
    model._check_candidate(overrides)
    identity = digest(dict(domain=_DOMAIN, id=model.base["id"],
                           snapshotSha256=model.base["snapshot_sha256"], overrides=overrides))
    raw = copy.deepcopy(model.definition)
    raw["module_id"] = "local.graph." + identity
    raw["version"] = "1.0.0"
    suffix = " · 副本 " + identity[:8]
    raw["name"] = raw["name"][:100-len(suffix)] + suffix
    if raw["visibility"] != "private" or _ref(raw) == model.ref:
        raise ValidationError("模块副本身份必须与原私有定义不同。")
    steps = {step["id"]:step for step in raw["steps"]}
    for op in overrides:
        steps[op["stepId"]]["params"][op["field"]] = op["value"]
    raw["sha256"] = digest({k:v for k,v in raw.items() if k!="sha256"})
    registry = Registry([raw] + model.dependencies)
    instance = registry.normalize(ModuleInstance("template", _ref(raw), {}))
    try:
        require_host(GraphWorkflow("Derived local template", (GraphNode(instance,0,0),), (),
                                  tuple([raw] + model.dependencies)), model.host)
    except ValueError as exc:
        raise ValidationError("模块副本与原宿主不兼容。") from exc
    _, projected = project_composite(registry, instance)
    actual = {child.id:child.params for child in projected}
    for op in overrides:
        value = actual[op["stepId"]][op["field"]]
        if type(value) is not type(op["value"]) or value != op["value"]:
            raise ValidationError("模块副本有效默认值未通过核对。")
    manifests = sorted(registry.manifests_for([instance]), key=_ref)
    entries = [dict(ref=_ref(m), sha256=m["sha256"], dcc=dcc_scope(registry,_ref(m))) for m in manifests]
    return DerivedModule(_ref(raw), raw["sha256"], tuple(manifests), tuple(entries))


@dataclass
class LibraryRead:
    index_raw: object
    legacy_raw: object
    index: dict
    manifests: list
    bodies: dict

    def same_bytes(self, other):
        return (self.index_raw == other.index_raw and self.legacy_raw == other.legacy_raw
                and self.bodies == other.bodies)


class TemplateDraftModuleLibrary:
    """Strict append-only access to the *existing* standard module library."""

    def __init__(self, directory):
        if directory is None:
            raise ValidationError("未配置本地模块库。")
        self.library = ModuleLibrary(directory)
        self.directory = self.library.directory
        self.root = self.library.root
        self.path = self.library.path

    def _raw_index(self):
        return _read_file(self.path, MAX_LIBRARY_INDEX, missing=True)

    def _raw_legacy(self):
        return _read_file(self.library.legacy_path, MAX_LIBRARY, missing=True)

    def _snapshot(self):
        raw = self._raw_index()
        legacy = self._raw_legacy()
        if raw is None:
            if legacy is not None:
                raise ValidationError("请先通过原模块中心显式迁移旧模块库；本操作不会迁移旧配置。")
            return LibraryRead(None,None,dict(schema=1,legacy_sha256=None,entries=[]),[],{})
        index = _index_document(raw)
        if index["legacy_sha256"] != _sha(legacy):
            raise ValidationError("模块库旧备份身份已变化，原文件保留。")
        if legacy is not None:
            backup = _read_file(self.library._legacy_backup_path(index["legacy_sha256"]), MAX_LIBRARY)
            if backup != legacy:
                raise ValidationError("模块库不可变旧备份无法核对。")
        total = 0
        manifests, bodies = [], {}
        for entry in index["entries"]:
            path = manifest_path(self.root, entry["dcc"], entry["ref"])
            body = _read_file(path, MAX_LIBRARY-total)
            total += len(body)
            manifest = decode_json(body)
            parsed = Composite.parse(manifest)
            if parsed.ref != entry["ref"] or parsed.sha256 != entry["sha256"]:
                raise ValidationError("模块清单与已安装索引不一致。")
            manifests.append(manifest)
            bodies[parsed.ref] = body
        _, expected = _checked_registry(manifests)
        if expected != index["entries"]:
            raise ValidationError("模块库宿主或闭包无法核对。")
        authoring_registry(manifests)
        return LibraryRead(raw,legacy,index,manifests,bodies)

    def _confirm(self, snapshot):
        try:
            actual = self._raw_index()
            legacy = self._raw_legacy()
            backup = None if legacy is None else _read_file(
                self.library._legacy_backup_path(snapshot.index["legacy_sha256"]),MAX_LIBRARY)
        except (ValidationError,OSError) as exc:
            raise TemplateDraftConflict("模块库读回未确认。") from exc
        if actual != snapshot.index_raw or legacy != snapshot.legacy_raw or backup != legacy:
            raise TemplateDraftConflict("模块库在操作中已变化，请重新读取。")
        return actual

    def _reconfirm(self, previous):
        # Source/work confirmation can take time. Do not reuse stale body
        # evidence merely because the index itself is unchanged: read all
        # exact indexed manifests again, and return this actual proof.
        try:
            actual=self._snapshot()
            if not previous.same_bytes(actual):
                raise TemplateDraftConflict("模块库索引或清单在读回期间已变化。")
            self._confirm(actual)
            return actual
        except (ValidationError,OSError) as exc:
            raise TemplateDraftConflict("模块库读回未确认。") from exc

    @contextmanager
    def _locked(self):
        lock = self.directory/".modules.lock"
        _check_lock(lock,missing=True)
        try:
            # The existing common module/library mutex, not a second lock
            # that would race Qt or older cooperating installed writers.
            with _module_lock(self.directory):
                _check_lock(lock)
                yield
        except RuntimeError as exc:
            if isinstance(exc,TemplateDraftConflict):
                raise
            raise TemplateDraftConflict("模块库正在写入或已变化，请重新读取核对。") from exc

    @staticmethod
    def _missing(snapshot, derived):
        old = {_ref(m):m for m in snapshot.manifests}
        indexed = {row["ref"]:row for row in snapshot.index["entries"]}
        missing = []
        for manifest, record in zip(derived.manifests,derived.entries):
            ident=record["ref"]
            if ident in old:
                if indexed[ident] != record or canonical(old[ident]) != canonical(manifest):
                    raise ValidationError("模块库已有相同版本但不同内容，保留原模块。")
            else:
                missing.append((manifest,record))
        return missing

    @staticmethod
    def _proof(snapshot, derived, status, *, added=None):
        # The independent second filesystem read verified all actual raw
        # bytes; retain those bytes for unchanged-file checks. Transport each
        # *actual parsed full manifest* in Python canonical JSON, not its
        # arbitrary historical whitespace/BOM/number spelling. This is a
        # semantic manifest proof incl sha256, not a claim of raw body bytes.
        # _checked_registry's pretty aggregate 1 MiB bound also bounds the
        # smaller compact canonical closure before base64 expansion.
        checked={_ref(manifest):manifest for manifest in snapshot.manifests}
        closure = [] if status=="not-found" else [
            dict(**record,body_base64=_b64(canonical(checked[record["ref"]])))
            for record in derived.entries]
        result=dict(ref=derived.ref,sha256=derived.sha256,status=status,
                    indexRevision=_revision(snapshot.index_raw),index_base64=_b64(snapshot.index_raw),
                    closure=closure)
        if added is not None:
            result["added"]=added
        return result

    def proof(self, derived, confirm_base):
        snapshot=self._snapshot()
        missing=self._missing(snapshot,derived)
        found=derived.ref in snapshot.bodies
        if found and missing:
            raise ValidationError("模块副本依赖闭包不完整。")
        confirm_base()
        confirmed=self._reconfirm(snapshot)
        return self._proof(confirmed,derived,"available" if found else "not-found")

    def save(self, derived, confirm_work):
        # Legacy-only/corrupt input must be refused without even initializing
        # a new installed-library lock. Re-read the real prefix under its lock.
        self._snapshot()
        with self._locked():
            confirm_work()
            old=self._snapshot()
            missing=self._missing(old,derived)
            if derived.ref in old.bodies:
                if missing:
                    raise ValidationError("模块副本依赖闭包不完整。")
                confirm_work()
                confirmed=self._reconfirm(old)
                return self._proof(confirmed,derived,"already-saved",added=0)
            manifests=old.manifests+[manifest for manifest,_ in missing]
            _, entries=_checked_registry(manifests)
            authoring_registry(manifests)
            prefix=old.index["entries"]
            expected_tail=[record for _,record in missing]
            if entries[:len(prefix)] != prefix or entries[len(prefix):] != expected_tail:
                raise ValidationError("模块库必须保留旧索引顺序并追加精确缺失闭包。")
            index=_bytes(dict(schema=1,legacy_sha256=old.index["legacy_sha256"],entries=entries))
            if len(index)>MAX_LIBRARY_INDEX:
                raise ValidationError("模块库索引超出容量限制。")
            _index_document(index)
            additions={record["ref"]:_bytes(manifest) for manifest,record in missing}
            if sum(map(len,old.bodies.values()))+sum(map(len,additions.values()))>MAX_LIBRARY:
                raise ValidationError("模块库清单超出容量限制。")
            for manifest,record in missing:
                path=manifest_path(self.root,record["dcc"],record["ref"])
                data=additions[record["ref"]]

                def verify_orphan():
                    actual=_read_file(path, MAX_LIBRARY)
                    parsed=Composite.parse(decode_json(actual))
                    if actual!=data or parsed.ref!=record["ref"] or parsed.sha256!=record["sha256"]:
                        raise ValidationError("未索引模块副本内容不一致，不会覆盖。")

                ModuleLibrary._publish_file(path,data,verify_orphan)
                verify_orphan()
            # Staged documents are invisible until the sole atomic index
            # commit. Do not overwrite, truncate, migrate or delete orphans.
            confirm_work()
            if not old.same_bytes(self._snapshot()):
                raise TemplateDraftConflict("模块库原索引或文件在提交前已变化。")
            self._confirm(old)
            # The prefix read deliberately ignores unindexed directories.
            # Re-read every newly staged addition *after* confirming work and
            # prefix, immediately before the sole index commit. An altered,
            # missing, or linked orphan must never become an indexed version.
            try:
                for _,record in missing:
                    path=manifest_path(self.root,record["dcc"],record["ref"])
                    if _read_file(path,MAX_LIBRARY)!=additions[record["ref"]]:
                        raise TemplateDraftConflict("未索引模块副本在提交前已变化。")
            except (ValidationError,OSError) as exc:
                raise TemplateDraftConflict("未索引模块副本无法确认，旧索引保留。") from exc
            _replace(_safe_path(self.path),index)
            try:
                committed=self._snapshot()
                expected_bodies=dict(old.bodies)
                expected_bodies.update(additions)
                if (committed.index_raw!=index or committed.legacy_raw!=old.legacy_raw
                        or committed.bodies!=expected_bodies or self._missing(committed,derived)):
                    raise TemplateDraftConflict("模块副本提交结果未确认。")
                confirm_work()
                confirmed=self._reconfirm(committed)
            except (ValidationError,OSError) as exc:
                # The index may already be committed. No rollback or replay;
                # the independently frozen proof is the only recovery route.
                raise TemplateDraftConflict("模块副本提交结果未确认。") from exc
            return self._proof(confirmed,derived,"saved",added=len(missing))


class TemplateDraftModuleStore:
    """Coordinate immutable source, per-draft work lock, then library lock."""

    def __init__(self, draft_directory, module_directory):
        self.work=TemplateDraftWorkStore(draft_directory)
        self.library=TemplateDraftModuleLibrary(module_directory)

    def save(self, ident, snapshot_sha256, revision):
        revision=_index_revision(revision)
        entry,source,model=self.work._base(ident,snapshot_sha256)
        raw,state=self.work._read(ident,model)
        if raw is None or _revision(raw)!=revision:
            raise TemplateDraftConflict("独立模块草稿已变化或尚未保存，请重新读取。")
        derived=derive_local_module(model,state["overrides"])

        def confirm_work():
            self.work._confirm_base(entry,source)
            self.work._confirm_raw(ident,raw)

        if _safe_path(self.work._workdir(ident)) == _safe_path(self.library.directory):
            raise ValidationError("模块库与工作草稿锁不能为同一目录。")
        with self.work._locked(ident):
            confirm_work()
            result=self.library.save(derived,confirm_work)
        return dict(id=entry["id"],snapshotSha256=entry["snapshot_sha256"],revision=revision,**result)

    def proof(self, ident, snapshot_sha256, overrides):
        entry,source,model=self.work._base(ident,snapshot_sha256)
        derived=derive_local_module(model,overrides)
        # Never open state.json or acquire its lock; a later local edit cannot
        # invalidate the identity of this separately frozen save intent.
        result=self.library.proof(derived,lambda:self.work._confirm_base(entry,source))
        return dict(id=entry["id"],snapshotSha256=entry["snapshot_sha256"],**result)
