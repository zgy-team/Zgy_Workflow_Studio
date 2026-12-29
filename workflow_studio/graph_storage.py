"""Workspace-local graph draft including incomplete parameter text."""
from pathlib import Path
import hashlib,json
from workflow_studio.runtime.model import ValidationError,_pairs
from workflow_studio.runtime.task_profile import _bytes,_replace
from .storage import _safe_path,_module_lock
from .graph import GraphWorkflow

class GraphStore:
    def __init__(self,directory):
        self.directory=Path(directory);self.path=self.directory/"workspace.json";self.signature=None;self.loaded=False
    def _raw(self):
        path=_safe_path(self.path)
        try:
            with path.open("rb") as f:data=f.read(1024*1024+1)
            if len(data)>1024*1024:raise ValidationError("Graph workspace exceeds 1 MiB")
            return data
        except FileNotFoundError:return None
    def load(self):
        self.loaded=False
        raw=self._raw()
        if raw is None:self.loaded=True;return None
        doc=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=_pairs,parse_constant=lambda v:(_ for _ in ()).throw(ValidationError("Invalid constant")))
        self.validate(doc);self.signature=hashlib.sha256(raw).digest();self.loaded=True;return doc
    @staticmethod
    def validate(doc):
        if not isinstance(doc,dict) or set(doc)!={"schema","graph","executables","pending"} or type(doc["schema"]) is not int or doc["schema"]!=1:raise ValidationError("Invalid graph workspace")
        graph=GraphWorkflow.parse(doc["graph"])
        if not isinstance(doc["executables"],dict) or set(doc["executables"])-{"maya","blender"} or any(not isinstance(v,str) or "\x00" in v for v in doc["executables"].values()):raise ValidationError("Invalid executable settings")
        pending=doc["pending"]
        if pending is not None:
            if not isinstance(pending,dict) or set(pending)!={"id","text"} or pending["id"] not in {n.id for n in graph.nodes} or not isinstance(pending["text"],str):raise ValidationError("Invalid pending parameter draft")
        return graph
    def save(self,doc):
        if not self.loaded:raise RuntimeError("Workspace read failed; original preserved")
        self.validate(doc);data=_bytes(doc)
        with _module_lock(self.directory):
            raw=self._raw();sig=hashlib.sha256(raw).digest() if raw is not None else None
            if sig!=self.signature:raise RuntimeError("Graph workspace changed in another window")
            if raw!=data:_replace(self.path,data);self.signature=hashlib.sha256(data).digest()
