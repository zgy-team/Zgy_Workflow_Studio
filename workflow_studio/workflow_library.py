"""Local named workflow snapshots; never uploads paths or executes on listing."""
from dataclasses import dataclass
import hashlib,re,unicodedata
from pathlib import Path
from .graph import GraphWorkflow
from .host_context import require_host
from .module_paths import safe_path,decode_json,read_bytes
from .runtime.task_profile import _bytes,_replace
from .storage import _module_lock

@dataclass(frozen=True)
class SavedWorkflow:
    ident:str
    graph:GraphWorkflow
    digest:str
    name:str

class WorkflowLibrary:
    def __init__(self,config,host=None):
        if host not in (None,"maya","blender"):raise ValueError("Invalid workflow host")
        self.host=host
        self.directory=Path(config)/"workflows"/(host or "standalone")

    @staticmethod
    def identity(name):
        name=unicodedata.normalize("NFC",name).strip()
        if not name:raise ValueError("请输入工作流名称")
        return hashlib.sha256(name.casefold().encode("utf-8")).hexdigest()

    def _path(self,ident):
        if not isinstance(ident,str) or not re.fullmatch(r"[0-9a-f]{64}",ident):raise ValueError("Invalid workflow ID")
        return safe_path(self.directory/(ident+".json"))

    def _validate(self,graph):
        value=GraphWorkflow.parse(graph.document() if isinstance(graph,GraphWorkflow) else graph)
        if self.host:require_host(value,self.host)
        if not value.nodes:raise ValueError("空工作流不能加入运行库")
        return value

    def load(self,ident):
        data=read_bytes(self._path(ident),1024*1024,missing=True)
        if data is None:raise FileNotFoundError(ident)
        graph=self._validate(decode_json(data))
        if self.identity(graph.name)!=ident:raise ValueError("Workflow identity differs from name")
        return SavedWorkflow(ident,graph,hashlib.sha256(data).hexdigest(),graph.name)

    def list(self):
        directory=safe_path(self.directory)
        if not directory.is_dir():return [],[]
        items=[];issues=[]
        for path in sorted(directory.glob("*.json")):
            try:items.append(self.load(path.stem))
            except (ValueError,OSError,RuntimeError) as exc:issues.append((path.name,str(exc)))
        return sorted(items,key=lambda x:x.name.casefold()),issues

    def save(self,graph,expected=None):
        graph=self._validate(graph);ident=self.identity(graph.name);data=_bytes(graph.document())
        with _module_lock(self.directory):
            path=self._path(ident)
            try:old=self.load(ident)
            except FileNotFoundError:old=None
            if old is not None:
                if expected!=old.digest:raise FileExistsError("使用已有名称；需要确认覆盖该工作流快照")
            elif expected is not None:raise RuntimeError("工作流已在其他窗口移除")
            _replace(path,data)
            return SavedWorkflow(ident,graph,hashlib.sha256(data).hexdigest(),graph.name)


def append_workflow(base,incoming,host=None):
    """Copy a workflow into the draft as an independent connected subgraph.
    No source snapshot is edited and no cross-branch links are invented.
    """
    import uuid,copy
    base=GraphWorkflow.parse(base.document());incoming=GraphWorkflow.parse(incoming.document())
    if host:require_host(base,host);require_host(incoming,host)
    raw=base.document();addition=incoming.document()
    manifests={}
    for item in raw["composites"]+addition["composites"]:
        key=(item["module_id"],item["version"])
        if key in manifests and manifests[key]["sha256"]!=item["sha256"]:raise ValueError("同一模块版本内容冲突，未追加工作流")
        manifests[key]=item
    raw["composites"]=list(manifests.values())
    ids={n["id"] for n in raw["nodes"]}
    mapping={}
    left=min((n["x"] for n in addition["nodes"]),default=0)
    top=min((n["y"] for n in addition["nodes"]),default=0)
    dx=max((n["x"] for n in raw["nodes"]),default=-340)+340-left
    dy=min((n["y"] for n in raw["nodes"]),default=0)-top
    for node in addition["nodes"]:
        new="g_"+uuid.uuid4().hex
        while new in ids:new="g_"+uuid.uuid4().hex
        ids.add(new);mapping[node["id"]]=new
        raw["nodes"].append(dict(node,id=new,x=node["x"]+dx,y=node["y"]+dy))
    for edge in addition["edges"]:
        raw["edges"].append(dict(edge,source=mapping[edge["source"]],target=mapping[edge["target"]]))
    if not base.nodes:raw["name"]=incoming.name
    return GraphWorkflow.parse(raw)
