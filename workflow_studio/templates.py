"""Built-in read-only workflow starters. Each load creates a new editable graph."""
from dataclasses import dataclass
from pathlib import Path
from .graph import GraphWorkflow
from .model import Registry,ModuleInstance

@dataclass(frozen=True)
class Template:
    id: str
    host: str
    name: str
    description: str
    format_id: str
    selection: bool=False

TEMPLATES=(
    Template("maya-fbx","maya","场景导出 FBX","完整已保存 Maya 场景 → 动画 FBX；保留源文件，独立后台执行。","fbx"),
    Template("maya-camera","maya","镜头拍屏","使用指定相机和有限帧范围，后台 OGS 镜头预览 PNG ZIP，可选 MP4；不是交互式桌面拍屏。","camera-preview"),
    Template("maya-abc","maya","精确模型导出 ABC","指定模型清单与时间范围，独立导出 Alembic。","abc",True),
    Template("blender-fbx","blender","选中对象导出 FBX","指定 Blender 对象和帧范围，后台动画 FBX。","fbx",True),
    Template("blender-camera","blender","镜头拍屏","指定相机与有限帧范围，后台 Workbench PNG ZIP，可选 MP4。","camera-preview"),
    Template("blender-abc","blender","选中对象导出 ABC","指定 Blender 对象及时间范围，后台 Alembic。","abc",True),
)

def available(host=None):
    return tuple(t for t in TEMPLATES if host is None or t.host==host)

def build(template_id,context=None):
    t=next((t for t in TEMPLATES if t.id==template_id),None)
    if t is None:raise ValueError("未知内置示例")
    context=context or {};reg=Registry();nodes=[];edges=[]
    def node(ident,ref,params,x,y):
        spec=reg.get(ref)
        params=dict(spec.defaults(),**params)
        n=reg.normalize(ModuleInstance(ident,ref,params));nodes.append(dict(n.document(),x=x,y=y))
    def link(a,out,b,inp):edges.append(dict(source=a,output=out,target=b,input=inp))
    host="builtin."+t.host+"."
    scene=context.get("source","")
    node("source",host+"scene.source@1.0.0",dict(host=t.host,source=scene),0,0)
    node("output","builtin.context.output@1.0.0",dict(directory=context.get("directory","")),310,0)
    node("frames",host+"context.frames@1.0.0",dict(frames=context.get("frames")),310,160)
    link("source","scene","output","scene");link("source","scene","frames","scene")
    if t.selection:
        node("selection",host+"context.selection@1.0.0",dict(targets=context.get("targets",[])),310,320)
        link("source","scene","selection","scene")
    is_capture=t.format_id=="camera-preview"
    node("result",host+("capture." if is_capture else "export.")+t.format_id+"@1.0.0",
         dict(camera=context.get("camera","")) if is_capture else {},630,80)
    link("source","scene","result","scene");link("output","destination","result","destination");link("frames","timeline","result","timeline")
    if t.selection:link("selection","selection","result","selection")
    return GraphWorkflow.parse(dict(schema=2,name=t.name,nodes=nodes,edges=edges,composites=[]))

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
        if template_id=="maya-abc":context["targets"]=cmds.ls(selection=True,long=True) or []
        return context,"已绑定当前已保存场景（后续切换场景不会自动改写）。请核对参数并预检。"
    except (RuntimeError,ValueError,TypeError,AttributeError):
        return {},"无法读取当前场景信息，请手动配置模板。"
