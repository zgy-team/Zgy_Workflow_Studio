"""Bounded read-only scene inspection through an isolated DCC process."""
import json
from .runner import Adapter,Capabilities
from .model import ValidationError

MAX_NAMES=1024
def _names(values):
    values=sorted(set(values))
    return {"count":len(values),"names":values[:MAX_NAMES],"truncated":len(values)>MAX_NAMES}

class SceneReportAdapter(Adapter):
    def __init__(self,host,extensions):
        self.capabilities=Capabilities(host,extensions,("scene-report",),"Saved scene inspection report, no source changes")
    def validate(self,job):
        super().validate(job)
        if job.formats!=("scene-report",) or job.targets or job.frames is not None or job.options:
            raise ValidationError("Scene report is an independent read-only job")
    def files(self,job):return [job.name+".json"]
    def export(self,job,stage):
        if job.host=="maya":report=self._maya(job)
        elif job.host=="blender":report=self._blender(job)
        else:raise ValidationError("Unsupported report host")
        report.update(schema=1,host=job.host,source_name=job.source.name)
        with (stage/self.files(job)[0]).open("x",encoding="utf-8") as fh:json.dump(report,fh,ensure_ascii=False,indent=2,allow_nan=False)
        print("[REPORT] scene metadata verified",flush=True)
    def _maya(self,job):
        import maya.cmds as cmds
        if not cmds.about(batch=True):raise RuntimeError("Scene report requires mayapy")
        cmds.file(str(job.source).replace("\\","/"),open=True,force=True,prompt=False,executeScriptNodes=False)
        return inspect_maya_current(False)
    def _blender(self,job):
        import bpy
        if not bpy.app.background:raise RuntimeError("Scene report requires background Blender")
        bpy.ops.wm.open_mainfile(filepath=str(job.source),load_ui=False,use_scripts=False)
        return inspect_blender_current(False)

def inspect_maya_current(live=True):
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    from .adapters.maya.timeline import saved_timeline
    try:timeline={"status":"live","current":{"minTime":cmds.playbackOptions(q=True,minTime=True),"maxTime":cmds.playbackOptions(q=True,maxTime=True)}} if live else {"status":"verified","saved":saved_timeline(cmds)}
    except ValidationError:timeline={"status":"ambiguous","saved":None}
    shapes=[]
    for shape in cmds.ls(type="mesh",long=True) or []:
        if not cmds.getAttr(shape+".intermediateObject"):
            shapes.extend(cmds.listRelatives(shape,parent=True,fullPath=True) or [])
    cameras=[]
    for shape in cmds.ls(type="camera",long=True) or []:cameras.extend(cmds.listRelatives(shape,parent=True,fullPath=True) or [])
    return dict(fps=om.MTime(1,om.MTime.kSeconds).asUnits(om.MTime.uiUnit()),timeline=timeline,
                meshes=_names(shapes),cameras=_names(cameras),joints=len(cmds.ls(type="joint",long=True) or []),
                references=len(cmds.file(query=True,reference=True) or []))
def inspect_blender_current(live=True):
    import bpy
    scene=bpy.context.scene;objects=list(scene.objects)
    return dict(fps=scene.render.fps/scene.render.fps_base,timeline={"status":"live" if live else "verified","current" if live else "saved":{"minTime":scene.frame_start,"maxTime":scene.frame_end}},
                meshes=_names(o.name for o in objects if o.type=="MESH"),cameras=_names(o.name for o in objects if o.type=="CAMERA"),
                armatures=sum(o.type=="ARMATURE" for o in objects),libraries=len(bpy.data.libraries))


# The paired live bridge never creates the potentially large name inventory
# used by exported offline reports. Count only a bounded active scene.
MAX_LIVE_INSPECTION_OBJECTS=10000
def inspect_blender_live_counts():
    import bpy
    from .bridge.protocol import BridgeError
    scene=bpy.context.scene
    if scene is None or len(scene.objects)>MAX_LIVE_INSPECTION_OBJECTS:
        raise BridgeError("report_limit","Live scene inspection exceeds its object limit")
    counts={"meshes":0,"cameras":0,"armatures":0}
    keys={"MESH":"meshes","CAMERA":"cameras","ARMATURE":"armatures"}
    for index,obj in enumerate(scene.objects):
        if index>=MAX_LIVE_INSPECTION_OBJECTS:
            raise BridgeError("report_limit","Live scene inspection exceeds its object limit")
        key=keys.get(obj.type)
        if key is not None:counts[key]+=1
    return dict(counts,libraries=len(bpy.data.libraries),
                fps=scene.render.fps/scene.render.fps_base,
                playback=[scene.frame_start,scene.frame_end])
