"""Workflow and module library storage; local private documents only."""
from pathlib import Path
from contextlib import contextmanager
import json
import stat
import copy
from export_workbench.model import ValidationError, read_document, _pairs
from export_workbench.editor_model import _bytes, _replace, ROOT
from .model import Registry, Workflow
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


def _safe_path(path):
    path=Path(path).absolute()
    for part in (path,*path.parents):
        try:info=part.lstat()
        except FileNotFoundError:continue
        if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400:
            raise ValidationError("Module cache cannot use symlinks or reparse points")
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


class ModuleLibrary:
    def __init__(self,directory=None):
        self.directory=Path(directory) if directory is not None else ROOT/"config"/"workflow_studio"
        self.path=self.directory/"modules.json"
        self.signature=None
        self.loaded=False

    def _raw(self):
        _safe_path(self.path)
        try:
            with self.path.open("rb") as f:
                raw=f.read(1024*1024+1)
            if len(raw)>1024*1024:raise ValidationError("Module library exceeds 1 MiB")
            return raw
        except FileNotFoundError:
            return None

    def load(self):
        self.loaded=False
        raw=self._raw()
        if raw is None:
            self.signature=None
            self.loaded=True
            return []
        document=_library_document(raw)
        registry=Registry(document["modules"])
        for ref in registry.composites:
            registry.enabled(ref)
        self.signature=hashlib.sha256(raw).digest()
        self.loaded=True
        return copy.deepcopy(document["modules"])

    def save(self, manifests):
        if not self.loaded:raise RuntimeError("Load module library successfully before saving")
        registry=Registry(manifests)
        for ref in registry.composites:registry.enabled(ref)
        # Serialize editor, CLI and online install writers in a dedicated
        # directory; old version references remain usable after updates.
        with _module_lock(self.directory):
            raw=self._raw()
            sig=hashlib.sha256(raw).digest() if raw is not None else None
            if sig!=self.signature:
                raise RuntimeError("Module library changed, reload before saving")
            if raw is not None:
                old=Registry(_library_document(raw)["modules"])
                for ref, comp in old.composites.items():
                    if ref not in registry.composites:
                        raise ValidationError("Do not remove installed versions during an update")
                    if registry.composites[ref].sha256!=comp.sha256:
                        raise ValidationError("Immutable module version conflict")
            data=_bytes(dict(schema=1,modules=manifests))
            if len(data)>1024*1024:raise ValidationError("Module library exceeds 1 MiB")
            if data==raw:return
            _safe_path(self.path)
            _replace(self.path,data)
            self.signature=hashlib.sha256(data).digest()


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
        from export_workbench.editor_model import host_specs
        from zgy_ui.theme import THEME_IDS
        if not isinstance(state,dict) or set(state)!={"schema","theme","executables","workflow","raw_fields"} or type(state["schema"]) is not int or state["schema"]!=1:
            raise ValidationError("Invalid workspace schema")
        if state["theme"] not in THEME_IDS:
            raise ValidationError("Invalid workspace theme")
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
        return dict(schema=1,theme=state["theme"],executables=dict(paths),workflow=wf.document(),raw_fields=copy.deepcopy(fields))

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
