"""Workflow and module library storage; local private documents only."""
from pathlib import Path
from contextlib import contextmanager
import json
import stat
import copy
import tempfile
from workflow_studio.runtime.model import ValidationError, read_document, _pairs
from .paths import PROJECT_ROOT as ROOT
from .runtime.task_profile import _bytes, _replace
from .model import Registry, Workflow, Composite, MAX_COMPOSITES
from .module_paths import DCCS,SHA256,ref_parts,manifest_path,read_bytes,decode_json,dcc_scope,safe_path as _safe_path
import hashlib
import os


def save_workflow(path, document, replace=False):
    path=Path(path)
    if path.suffix.lower()!=".json":
        raise ValidationError("Workflow document requires .json")
    data=_bytes(Workflow.parse(document).document())
    if replace:
        _replace(path,data)
    else:
        with path.open("xb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
    return path


def _library_document(raw):
    try:
        doc=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=_pairs,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValidationError("Invalid JSON constant")))
    except (UnicodeError,ValueError,RecursionError) as exc:raise ValidationError("Invalid module library JSON") from exc
    if (not isinstance(doc,dict) or set(doc)!={"schema","modules"} or
        type(doc["schema"]) is not int or doc["schema"]!=1 or not isinstance(doc["modules"],list)):
        raise ValidationError("Invalid module library schema")
    return doc


@contextmanager
def _module_lock(directory):
    directory=_safe_path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    path=_safe_path(directory/".modules.lock")
    try:
        if not stat.S_ISREG(path.lstat().st_mode):raise ValidationError("Module library lock is not a regular file")
    except FileNotFoundError:pass
    with path.open("a+b") as f:
        f.seek(0,os.SEEK_END)
        if f.tell()==0:f.write(b"\0");f.flush()
        f.seek(0)
        if os.name=="nt":
            import msvcrt
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:raise RuntimeError("Module library is being updated; retry after reloading") from exc
            try:yield
            finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            try:fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as exc:raise RuntimeError("Module library is being updated; retry after reloading") from exc
            try:yield
            finally:fcntl.flock(f.fileno(),fcntl.LOCK_UN)


MAX_LIBRARY=1024*1024
MAX_LIBRARY_INDEX=256*1024


def _signature(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def _entries(registry):
    entries=[]
    for ref,comp in registry.composites.items():
        ref_parts(ref)
        dcc=dcc_scope(registry,ref)
        entries.append({"ref":ref,"dcc":dcc,"sha256":comp.sha256})
    return entries


def _checked_registry(manifests):
    if not isinstance(manifests,(list,tuple)):
        raise ValidationError("Module library manifests must be an array")
    # Preserve the prior aggregate bound, including all nested graph metadata.
    _bytes(dict(schema=1,modules=manifests))
    registry=Registry(manifests)
    for ref in registry.composites:registry.enabled(ref)
    entries=_entries(registry)
    return registry,entries


def _index_document(raw):
    doc=decode_json(raw)
    if (not isinstance(doc,dict) or set(doc)!={"schema","legacy_sha256","entries"} or
            type(doc["schema"]) is not int or doc["schema"]!=1 or not isinstance(doc["entries"],list) or
            len(doc["entries"])>MAX_COMPOSITES):
        raise ValidationError("Invalid installed module index")
    legacy=doc["legacy_sha256"]
    if legacy is not None and (not isinstance(legacy,str) or not SHA256.fullmatch(legacy)):
        raise ValidationError("Invalid legacy module backup digest")
    seen=set()
    for entry in doc["entries"]:
        if not isinstance(entry,dict) or set(entry)!={"ref","dcc","sha256"}:
            raise ValidationError("Invalid installed module entry")
        module_id,_=ref_parts(entry["ref"])
        if (module_id.startswith("builtin.") or entry["ref"] in seen or
                not isinstance(entry["dcc"],str) or entry["dcc"] not in DCCS or
                not isinstance(entry["sha256"],str) or not SHA256.fullmatch(entry["sha256"])):
            raise ValidationError("Invalid/duplicate installed module identity")
        seen.add(entry["ref"])
    return doc


class ModuleLibrary:
    """Explicit, immutable module versions under a private project directory.

    directory remains the caller's config/workflow_studio root. path is the
    authoritative index; legacy_path is the original aggregate backup.
    Loading alone does not create directories, migrate, execute, or fetch.
    """
    def __init__(self,directory=None):
        self.directory=Path(directory) if directory is not None else ROOT/"config"/"workflow_studio"
        self.root=self.directory/"module_library"
        self.path=self.root/"index.json"
        self.legacy_path=self.directory/"modules.json"
        self.signature=None
        self.loaded=False

    def _raw(self):
        return read_bytes(self.path,MAX_LIBRARY_INDEX,missing=True)

    def _legacy_backup_path(self,sha):
        if not isinstance(sha,str) or not SHA256.fullmatch(sha):raise ValidationError("Invalid legacy backup identity")
        return self.root/"legacy_backup"/sha/"modules.json"

    def _snapshot(self):
        index_raw=self._raw()
        legacy_raw=read_bytes(self.legacy_path,MAX_LIBRARY,missing=True)
        legacy_sha=_signature(legacy_raw)
        signature=(_signature(index_raw),legacy_sha)
        if index_raw is None:
            manifests=[] if legacy_raw is None else _library_document(legacy_raw)["modules"]
            _checked_registry(manifests)
            return manifests,signature,None
        index=_index_document(index_raw)
        # Do not silently ignore an old executable writing modules.json after
        # migration, or a corrupted/deleted backup. Keep both files untouched.
        if index["legacy_sha256"]!=legacy_sha:
            raise ValidationError("Legacy module backup changed after migration; preserve both and resolve before editing")
        if legacy_sha is not None:
            backup=read_bytes(self._legacy_backup_path(legacy_sha),MAX_LIBRARY)
            if _signature(backup)!=legacy_sha or backup!=legacy_raw:
                raise ValidationError("Immutable legacy module backup is invalid")
        manifests=[];total=0
        for entry in index["entries"]:
            path=manifest_path(self.root,entry["dcc"],entry["ref"])
            raw=read_bytes(path,MAX_LIBRARY-total)
            total+=len(raw)
            manifest=decode_json(raw)
            parsed=Composite.parse(manifest)
            if parsed.ref!=entry["ref"] or parsed.sha256!=entry["sha256"]:
                raise ValidationError("Installed module manifest/index digest mismatch")
            manifests.append(manifest)
        _,expected=_checked_registry(manifests)
        if expected!=index["entries"]:
            raise ValidationError("Installed module DCC or index identity does not match dependency closure")
        return manifests,signature,index_raw

    def load(self):
        self.loaded=False
        manifests,signature,_=self._snapshot()
        self.signature=signature
        self.loaded=True
        return copy.deepcopy(manifests)

    @staticmethod
    def _publish_file(path,data,validate_existing):
        path=_safe_path(path)
        version_dir=path.parent
        if version_dir.exists():
            validate_existing();return
        parent=_safe_path(version_dir.parent)
        parent.mkdir(parents=True,exist_ok=True)
        _safe_path(parent)
        # Publish a complete same-volume directory, not a partially written
        # final document. Interrupted unindexed versions are never discovered;
        # a later save can reuse only an identical validated orphan.
        stage=Path(tempfile.mkdtemp(prefix=".stage-",dir=str(parent)))
        staged=stage/path.name
        try:
            with staged.open("xb") as f:
                f.write(data);f.flush();os.fsync(f.fileno())
            _safe_path(version_dir)
            if version_dir.exists():
                validate_existing()
            else:
                os.rename(str(stage),str(version_dir))
                validate_existing()
        finally:
            if stage.exists():
                try:staged.unlink()
                except FileNotFoundError:pass
                stage.rmdir()

    def _publish_manifest(self,entry,manifest):
        path=_safe_path(manifest_path(self.root,entry["dcc"],entry["ref"]))
        def validate_existing():
            existing=Composite.parse(decode_json(read_bytes(path,MAX_LIBRARY)))
            if existing.ref!=entry["ref"] or existing.sha256!=entry["sha256"]:
                raise ValidationError("Immutable installed module conflict")
        self._publish_file(path,_bytes(manifest),validate_existing)

    def _publish_backup(self,sha,raw):
        if _signature(raw)!=sha:raise RuntimeError("Legacy module backup changed; reload before saving")
        path=_safe_path(self._legacy_backup_path(sha))
        def validate_existing():
            existing=read_bytes(path,MAX_LIBRARY)
            if _signature(existing)!=sha or existing!=raw:
                raise ValidationError("Immutable legacy module backup conflict")
        self._publish_file(path,raw,validate_existing)

    def save(self, manifests):
        if not self.loaded:raise RuntimeError("Load module library successfully before saving")
        registry,entries=_checked_registry(manifests)
        # The same OS lock as legacy ModuleLibrary and graph workspace.
        # CAS includes the legacy backup and authoritative index. Existing
        # indexed versions are fully validated under the lock before mutation.
        with _module_lock(self.directory):
            old_manifests,signature,old_index=self._snapshot()
            if signature!=self.signature:
                raise RuntimeError("Module library changed, reload before saving")
            old=Registry(old_manifests)
            for ref,comp in old.composites.items():
                if ref not in registry.composites:
                    raise ValidationError("Do not remove installed versions during an update")
                if registry.composites[ref].sha256!=comp.sha256:
                    raise ValidationError("Immutable module version conflict")
            data=_bytes(dict(schema=1,legacy_sha256=signature[1],entries=entries))
            if len(data)>MAX_LIBRARY_INDEX:raise ValidationError("Installed module index exceeds size limit")
            if data==old_index:return
            _safe_path(self.root).mkdir(parents=True,exist_ok=True)
            if signature[1] is not None:
                self._publish_backup(signature[1],read_bytes(self.legacy_path,MAX_LIBRARY))
            for entry in entries:
                self._publish_manifest(entry,registry.composites[entry["ref"]].raw)
            # All exact versions verified; index is the sole commit point.
            # Legacy aggregate is never renamed, reset, or rewritten.
            # Detect older clients or external manual edits that did not use
            # the shared lock. Never advance the pointer over a newer backup.
            if (_signature(self._raw()),_signature(read_bytes(self.legacy_path,MAX_LIBRARY,missing=True)))!=signature:
                raise RuntimeError("Module library changed during staging; reload before saving")
            _safe_path(self.path)
            _replace(self.path,data)
            self.signature=(_signature(data),signature[1])


class WorkspaceStore:
    """Workspace-local drafts, executable paths, and theme; never legacy config."""
    def __init__(self,directory=None):
        self.directory=Path(directory) if directory is not None else ROOT/"config"/"workflow_studio"
        self.path=self.directory/"workspace.json"
        self.signature=None
        self.loaded=False

    @staticmethod
    def defaults():
        return dict(schema=1,theme="liquid-dark",executables={},workflow=dict(schema=1,name="新建工作流",steps=[],composites=[]),raw_fields={})

    @staticmethod
    def validate(state):
        from workflow_studio.runtime.task_profile import host_specs
        from zgy_ui.theme import THEME_IDS
        if not isinstance(state,dict) or set(state)!={"schema","theme","executables","workflow","raw_fields"} or type(state["schema"]) is not int or state["schema"]!=1:
            raise ValidationError("Invalid workspace schema")
        theme_id=state["theme"]
        if not isinstance(theme_id,str):raise ValidationError("Invalid workspace theme")
        if theme_id not in THEME_IDS:
            theme_id={"daiqing-light":"daiqing-dark","liquid-light":"liquid-dark"}.get(theme_id)
            if theme_id not in THEME_IDS:raise ValidationError("Invalid workspace theme")
        paths=state["executables"]
        if not isinstance(paths,dict) or set(paths)-set(host_specs()) or any(not isinstance(p,str) or "\x00" in p for p in paths.values()):
            raise ValidationError("Invalid workspace executable")
        wf=Workflow.parse(state["workflow"])
        fields=state["raw_fields"]
        ids={step.id:step for step in wf.steps}
        reg=Registry(wf.composites)
        if not isinstance(fields,dict) or set(fields)-set(ids):
            raise ValidationError("Invalid workspace field draft")
        for ident,values in fields.items():
            spec=reg.get(ids[ident].ref)
            keys={p.key for p in spec.parameters if p.kind in {"strings","frames","options","integer","number"}}
            if not isinstance(values,dict) or set(values)-keys or any(not isinstance(v,str) or "\x00" in v for v in values.values()):
                raise ValidationError("Invalid workspace field draft")
        return dict(schema=1,theme=theme_id,executables=dict(paths),workflow=wf.document(),raw_fields=copy.deepcopy(fields))

    def _raw(self):
        if self.path.is_symlink() or self.directory.is_symlink():
            raise ValidationError("Workspace cannot use symlinks")
        try:
            with self.path.open("rb") as f:raw=f.read(1024*1024+1)
            if len(raw)>1024*1024:raise ValidationError("Workspace exceeds 1 MiB")
            return raw
        except FileNotFoundError:return None

    def load(self):
        self.loaded=False
        raw=self._raw()
        result=self.defaults() if raw is None else self.validate(read_document(self.path))
        self.signature=None if raw is None else hashlib.sha256(raw).digest()
        self.loaded=True
        return result

    def save(self,state):
        if not self.loaded:raise RuntimeError("Workspace read failed; original retained")
        valid=self.validate(state);raw=self._raw()
        signature=None if raw is None else hashlib.sha256(raw).digest()
        if signature!=self.signature:raise RuntimeError("Workspace changed in another window")
        data=_bytes(valid)
        if raw==data:return
        self.directory.mkdir(parents=True,exist_ok=True)
        _replace(self.path,data);self.signature=hashlib.sha256(data).digest()
