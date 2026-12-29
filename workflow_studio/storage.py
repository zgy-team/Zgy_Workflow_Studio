"""Workflow and module library storage; local private documents only."""
from pathlib import Path
import copy
from export_workbench.model import ValidationError, read_document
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


class ModuleLibrary:
    def __init__(self,directory=None):
        self.directory=Path(directory) if directory is not None else ROOT/"config"/"workflow_studio"
        self.path=self.directory/"modules.json"
        self.signature=None
        self.loaded=False

    def _raw(self):
        if self.path.is_symlink() or self.directory.is_symlink():
            raise ValidationError("Module library cannot use symlinks")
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
        document=read_document(self.path)
        if (not isinstance(document,dict) or set(document)!={"schema","modules"} or
                type(document["schema"]) is not int or document["schema"]!=1 or
                not isinstance(document["modules"],list)):
            raise ValidationError("Invalid module library schema")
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
        # Existing immutable version cannot be replaced by a different digest.
        raw=self._raw()
        sig=hashlib.sha256(raw).digest() if raw is not None else None
        if sig!=self.signature:
            raise RuntimeError("Module library changed, reload before saving")
        if raw is not None:
            old=Registry(read_document(self.path)["modules"])
            for ref, comp in old.composites.items():
                if ref in registry.composites and registry.composites[ref].sha256!=comp.sha256:
                    raise ValidationError("Immutable module version conflict")
        data=_bytes(dict(schema=1,modules=manifests))
        if data==raw:return
        self.directory.mkdir(parents=True,exist_ok=True)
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
