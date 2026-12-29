"""Validated, versioned data-only builtin workflow assets."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re,copy
from .catalog import digest
from .graph import GraphWorkflow
from .host_context import require_host
from .module_paths import read_bytes,decode_json

BUILTIN_WORKFLOWS=Path(__file__).resolve().parent/"workflows"
INDEX_SHA256="cd07e34431c45059f347051522231a14c7ae503c4d7efa7b390ef743ad12159c"

@dataclass(frozen=True)
class Template:
    id:str
    host:str
    name:str
    description:str
    format_id:str
    selection:bool
    version:str
    nodes:int
    edges:int

def _read(path):
    return decode_json(read_bytes(path,1024*1024))

def load_catalog(root=BUILTIN_WORKFLOWS):
    root=Path(root);index=_read(root/"index.json")
    if not isinstance(index,dict) or set(index)!={"schema","entries"} or index["schema"]!=1 or digest(index)!=INDEX_SHA256:
        raise ValueError("内置工作流目录摘要不匹配")
    result={}
    for entry in index["entries"]:
        ident=entry["id"];host=entry["dcc"];version=entry["version"]
        if host not in ("maya","blender") or not re.fullmatch(r"[a-z][a-z0-9-]{1,63}",ident) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",version) or ident in result:
            raise ValueError("内置工作流身份不合法")
        folder=root/host/ident/version
        manifest=_read(folder/"manifest.json");raw=_read(folder/"workflow.json")
        if digest(manifest)!=entry["manifest_sha256"] or digest(raw)!=manifest["graph_sha256"] or (manifest["id"],manifest["dcc"],manifest["version"])!=(ident,host,version):
            raise ValueError("内置工作流摘要或身份不匹配")
        graph=require_host(GraphWorkflow.parse(raw),host)
        if graph.name!=manifest["name"] or not graph.nodes or graph.composites:raise ValueError("内置工作流结构无效")
        # Source, target list and output path are caller-owned, not published.
        for node in graph.nodes:
            params=node.instance.params
            if any(params.get(k) for k in ("source","directory","targets","camera","ffmpeg")):raise ValueError("内置工作流不能包含本机路径或对象")
        spec=Template(ident,host,manifest["name"],manifest["description"],manifest["format"],manifest["selection"],version,len(graph.nodes),len(graph.edges))
        result[ident]=(spec,graph.document())
    return result

@lru_cache(maxsize=1)
def _catalog():
    return load_catalog()

def available(host=None):
    return tuple(spec for spec,_ in _catalog().values() if host is None or spec.host==host)

def build(template_id,context=None):
    if template_id not in _catalog():raise ValueError("未知内置工作流")
    _,raw=_catalog()[template_id];raw=copy.deepcopy(raw);context=context or {}
    # Bind only known optional runtime parameters on the copied graph.
    allowed={"source":("source",),"output":("directory",),"frames":("frames",),"selection":("targets",),"result":("camera",)}
    for node in raw["nodes"]:
        for key in allowed.get(node["id"],()):
            if key in node["params"] and key in context:node["params"][key]=copy.deepcopy(context[key])
    return GraphWorkflow.parse(raw)

def current_maya_context(template_id,cmds=None):
    """Bind only a saved, unmodified source. Never save, change, or execute Maya."""
    if not template_id.startswith("maya-"):return {},"请填写源场景与输出目录。"
    if cmds is None:
        try:import maya.cmds as cmds
        except ImportError:return {},"请填写源场景与输出目录。"
    try:
        if cmds.about(batch=True):return {},"请填写源场景与输出目录。"
        if cmds.file(query=True,modified=True):
            return {},"当前场景有未保存修改；请先保存，再重新载入示例或手动填写路径。"
        raw=cmds.file(query=True,sceneName=True)
        source=Path(raw) if raw else None
        if source is None or not source.is_file() or source.suffix.lower() not in (".ma",".mb"):
            return {},"当前场景尚未保存；请保存后再绑定。"
        context=dict(source=str(source),directory=str(source.parent))
        if template_id=="maya-camera":
            start,end=cmds.playbackOptions(query=True,minTime=True),cmds.playbackOptions(query=True,maxTime=True)
            if int(start)==start and int(end)==end and 1<=end-start+1<=500:context["frames"]=[int(start),int(end)]
            panel=cmds.getPanel(withFocus=True)
            if panel and cmds.getPanel(typeOf=panel)=="modelPanel":
                camera=cmds.modelPanel(panel,query=True,camera=True)
                if camera:context["camera"]=camera
        if template_id in ("maya-abc","maya-selection-fbx","maya-obj","maya-transforms"):context["targets"]=cmds.ls(selection=True,long=True) or []
        if template_id in ("maya-obj","maya-transforms"):
            frame=cmds.currentTime(query=True)
            if int(frame)==frame and abs(frame)<=1000000:context["frames"]=[int(frame),int(frame)]
        return context,"已绑定当前已保存场景（后续切换场景不会自动改写）。请核对参数并预检。"
    except (RuntimeError,ValueError,TypeError,AttributeError):
        return {},"无法读取当前场景信息，请手动配置模板。"
