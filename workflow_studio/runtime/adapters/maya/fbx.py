"""Generic scene/explicit-selection FBX adapter, isolated Maya process."""
import zipfile
from ...runner import Adapter,Capabilities
from ...model import ValidationError
from .timeline import saved_timeline


class SceneFbxAdapter(Adapter):
    capabilities=Capabilities("maya",(".ma",".mb"),("fbx","selection-fbx","zip"),"Full scene or explicit selection FBX; not Hair Ctrl")
    def validate(self,job):
        super().validate(job)
        modes=set(job.formats)&{"fbx","selection-fbx"}
        if job.host!="maya" or len(modes)!=1 or job.options:
            raise ValidationError("Select one FBX mode; Hair/reference options are not supported")
        if "fbx" in modes and job.targets:raise ValidationError("Scene FBX exports all scene objects; use Selection FBX for explicit targets")
        if "selection-fbx" in modes and not job.targets:raise ValidationError("Selection FBX requires explicit object targets")
    def files(self,job):
        return [job.name+".fbx"]+([job.name+".zip"] if "zip" in job.formats else [])
    def export(self,job,stage):
        import maya.cmds as cmds
        import maya.mel as mel
        if not cmds.about(batch=True):raise RuntimeError("Scene FBX requires isolated mayapy")
        cmds.file(str(job.source).replace("\\","/"),open=True,force=True,prompt=False,executeScriptNodes=False)
        frames=job.frames
        if frames is None:
            timeline=saved_timeline(cmds)
            lo,hi=timeline["minTime"],timeline["maxTime"]
            if int(lo)!=lo or int(hi)!=hi or lo>hi:raise ValidationError("Specify integer FBX frame range")
            frames=(int(lo),int(hi))
        start,end=frames
        if not cmds.pluginInfo("fbxmaya",query=True,loaded=True):cmds.loadPlugin("fbxmaya",quiet=True)
        selected="selection-fbx" in job.formats
        if selected:
            resolved=[]
            for target in job.targets:
                if not target.startswith("|"):raise ValidationError("Maya Selection FBX requires full DAG paths")
                matches=cmds.ls(target,long=True) or []
                if len(matches)!=1 or matches[0]!=target or not cmds.objectType(target,isAType="transform"):
                    raise ValidationError("FBX target missing, ambiguous or not a transform: "+target)
                resolved.append(target)
            cmds.select(resolved,replace=True,noExpand=True)
            if set(cmds.ls(selection=True,long=True) or [])!=set(resolved):raise ValidationError("Maya selection did not match the explicit targets")
        path=stage/(job.name+".fbx")
        mel.eval("FBXResetExport")
        mel.eval("FBXExportAnimationOnly -v false")
        mel.eval("FBXExportBakeComplexAnimation -v true")
        mel.eval("FBXExportBakeComplexStart -v %d"%start)
        mel.eval("FBXExportBakeComplexEnd -v %d"%end)
        mel.eval("FBXExportBakeComplexStep -v 1")
        mel.eval("FBXExportBakeResampleAnimation -v true")
        mel.eval("FBXExportEmbeddedTextures -v false")
        # Paths are quoted/escaped; -s only when exact selection was validated.
        escaped=str(path).replace("\\","/").replace('"','\\"')
        print("[FBX] %s %s..%s"%("selection" if selected else "full scene",start,end),flush=True)
        mel.eval('FBXExport -f "'+escaped+'"'+(' -s' if selected else ''))
        if not path.is_file() or path.is_symlink() or path.stat().st_size<=0:raise RuntimeError("FBX export missing")
        if "zip" in job.formats:
            with zipfile.ZipFile(stage/(job.name+".zip"),"w",zipfile.ZIP_DEFLATED,allowZip64=True) as archive:
                archive.write(path,path.name)
