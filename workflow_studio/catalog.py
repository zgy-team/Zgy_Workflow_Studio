"""Trusted built-in modules and typed ports; no host SDK imports."""
from dataclasses import asdict, dataclass, replace
import copy
import hashlib
import json
from export_workbench.editor_model import host_specs

VERSION = "1.0.0"
MODULE_KINDS = ("host","source","directory","string","strings","frames","boolean","options","integer","number")
ARTIFACT_TYPES = ("Scene","Selection","FrameRange","OutputLocation","GeometryCache","FBX","CSV","Video","Report","FileSet")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",",":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


@dataclass(frozen=True)
class ParameterSpec:
    key: str
    kind: str
    label: str
    default: object = None
    description: str = ""
    parameterize: bool = False


@dataclass(frozen=True)
class PortSpec:
    name: str
    artifact: str
    required: bool = True


@dataclass(frozen=True)
class ModuleSpec:
    module_id: str
    version: str
    label: str
    description: str
    category: str
    hosts: tuple
    inputs: tuple
    outputs: tuple
    parameters: tuple
    executor: str
    capabilities: tuple
    implemented: bool = True
    format_id: str = ""
    suffix: str = ""

    @property
    def ref(self):
        return self.module_id+"@"+self.version

    @property
    def sha256(self):
        return digest(asdict(self))

    def defaults(self):
        return {parameter.key:copy.deepcopy(parameter.default) for parameter in self.parameters}


# These modules really do not call a DCC API. Keep their existing ID.
COMMON_IDS={"builtin.context.output","builtin.media.transcode","builtin.files.organize","builtin.archive.zip"}


def legacy_spec(spec):
    """Old preview references remain resolvable but are not new shelf items."""
    return (isinstance(spec,ModuleSpec) and spec.module_id.startswith("builtin.")
            and not spec.module_id.startswith(("builtin.maya.","builtin.blender."))
            and spec.module_id not in COMMON_IDS)


def builtins():
    P=ParameterSpec;I=PortSpec;M=ModuleSpec
    caps=host_specs()
    hosts=tuple(caps)
    scene=I("scene","Scene")
    output=I("destination","OutputLocation")
    selection=I("selection","Selection")
    frames=I("timeline","FrameRange",False)
    specs=[
        M("builtin.scene.source",VERSION,"打开源场景","明确指定宿主与可信场景文件；预检不会打开场景。","上下文",hosts,(),(scene,),
          (P("host","host","宿主","maya"),P("source","source","源场景","",parameterize=True)),
          "context.scene",("scene.read",)),
        M("builtin.context.output",VERSION,"输出位置","配置已有目录与输出基名。","上下文",hosts,(scene,),(output,),
          (P("directory","directory","输出目录","",parameterize=True),P("name","string","基名","",parameterize=True)),
          "context.output",("artifact.write",)),
        M("builtin.context.selection",VERSION,"选取对象","精确名单，每行一个对象；不自动导出全场景。","上下文",hosts,(scene,),(selection,),
          (P("targets","strings","对象名单",[],parameterize=True),),"context.selection",("selection.read",)),
        M("builtin.context.frames",VERSION,"时间范围","手动闭区间；空值表示源场景时间轴。","上下文",hosts,(scene,),(I("timeline","FrameRange"),),
          (P("frames","frames","帧范围",None,parameterize=True),),"context.frames",("timeline.read",)),
    ]
    format_types={"abc":("Alembic / ABC","GeometryCache","_abc"),
                  "fbx":("动画 FBX","FBX","_fbx"),
                  "hair-fbx":("Hair Ctrl / FBX","FBX","_hair"),
                  "csv":("逐帧 CSV","CSV","_csv")}
    for fmt,(label,artifact,suffix) in format_types.items():
        supported=tuple(host for host,cap in caps.items() if fmt in cap["formats"])
        requires_selection=all(fmt in caps[host]["target_formats"] for host in supported)
        inputs=(scene,output,PortSpec("selection","Selection",requires_selection),frames)
        specs.append(M("builtin.export."+fmt,VERSION,label,
                       "独立后台导出任务，不共享前一宿主进程的内存场景。","导出",supported,inputs,
                       (I("file",artifact),I("attached","FileSet",False)),
                       (P("name","string","独立输出基名","", "留空使用上下文基名加模块后缀",True),
                        P("zip","boolean","同时打包本节点",False),
                        P("options","options","宿主参数",{},"仅接受宿主能力声明的参数",True)),
                       "export.cli",("scene.read","host.process","artifact.write"),True,fmt,suffix))
    specs.extend((
        M("builtin.scene.reference-swap",VERSION,"替换引用","规划：需同宿主 worker 或私有场景快照，当前请使用原 Maya 界面。","制作",("maya",),(scene,),(scene,),(),"scene.transform",("scene.read","scene.transform"),False),
        M("builtin.scene.bake",VERSION,"烘焙 / 预处理","规划：独立场景快照和控制器处理能力。","制作",hosts,(scene,frames),(scene,),(),"scene.transform",("scene.read","scene.transform"),False),
        M("builtin.capture.playblast",VERSION,"拍屏 / Playblast","规划：仅使用宿主合成测试视口验证；当前未接入真实拍屏。","制作",hosts,(scene,output,frames),(I("video","Video"),),(),"capture.host",("scene.read","host.process","artifact.write"),False),
        M("builtin.inspect.scene",VERSION,"场景检查","规划：节点、绑定与时间轴检查报告。","制作",hosts,(scene,),(I("report","Report"),),(),"inspect.host",("scene.read","report.write"),False),
        M("builtin.media.transcode",VERSION,"视频转码","规划：对流程生成的视频进行独立媒体处理。","后处理",hosts,(I("video","Video"),),(I("video","Video"),),(),"media.worker",("artifact.read","artifact.write"),False),
        M("builtin.files.organize",VERSION,"文件整理","规划：基于前序产物的受控命名与组织。","后处理",hosts,(I("artifacts","FileSet"),),(I("artifacts","FileSet"),),(),"files.worker",("artifact.read","artifact.write"),False),
        M("builtin.archive.zip",VERSION,"组合 ZIP","规划：打包已生成产物，不重复执行导出。","后处理",hosts,(I("artifacts","FileSet"),),(I("archive","FileSet"),),(),"archive.worker",("artifact.read","artifact.write"),False),
    ))
    # Existing preview IDs/digests are left intact. New DCC-specific modules
    # have their own stable identity, parameters and explicitly single host.
    separate=[]
    for original in specs:
        if original.module_id in COMMON_IDS:continue
        for host in original.hosts:
            params=tuple(replace(param,default=host) if param.kind=="host" else param
                         for param in original.parameters)
            separate.append(replace(original,module_id="builtin."+host+"."+original.module_id[len("builtin."):],
                                    hosts=(host,),parameters=params))
    capture=[]
    for host in hosts:
        capture.append(M("builtin."+host+".capture.camera-preview",VERSION,"镜头预览 / PNG · MP4",
                         "独立后台指定相机逐帧渲染，可选 MP4；非交互视口拍屏。",
                         "媒体",(host,),(scene,output,I("timeline","FrameRange")), (I("sequence","FileSet"),),
                         (P("name","string","输出名称","",parameterize=True),
                          P("camera","string","相机名称","",parameterize=True),
                          P("width","integer","宽度",1280),P("height","integer","高度",720),
                          P("fps","integer","播放 FPS",0,"0 跟随源场景；指定其他整数为播放速率。"),
                          P("mp4","boolean","同时生成 MP4",False),
                          P("ffmpeg","string","FFmpeg 路径","","留空使用系统 PATH。",True)),
                         "capture.cli",("scene.read","host.process","artifact.write"),True,"camera-preview","_camera"))
    return {spec.ref:spec for spec in specs+separate+capture}
