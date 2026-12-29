"""Generic full-scene FBX adapter, isolated Maya background process."""
import zipfile
from ...runner import Adapter,Capabilities
from ...model import ValidationError
from .timeline import saved_timeline


class SceneFbxAdapter(Adapter):
    capabilities=Capabilities("maya",(".ma",".mb"),("fbx","zip"),"Full scene FBX; not Hair Ctrl")
    def validate(self,job):
        super().validate(job)
        if job.host!="maya" or "fbx" not in job.formats or job.targets or job.options:
            raise ValidationError("Scene FBX exports the complete scene; no selection or Hair/reference options")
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
        path=stage/(job.name+".fbx")
        mel.eval("FBXResetExport")
        mel.eval("FBXExportAnimationOnly -v false")
        mel.eval("FBXExportBakeComplexAnimation -v true")
        mel.eval("FBXExportBakeComplexStart -v %d"%start)
        mel.eval("FBXExportBakeComplexEnd -v %d"%end)
        mel.eval("FBXExportBakeComplexStep -v 1")
        mel.eval("FBXExportBakeResampleAnimation -v true")
        mel.eval("FBXExportEmbeddedTextures -v false")
        # File paths enter MEL only after quotation / escaping; export-all (no -s).
        escaped=str(path).replace("\\","/").replace('"','\\"')
        print("[FBX] full scene %s..%s"%(start,end),flush=True)
        mel.eval('FBXExport -f "'+escaped+'"')
        if not path.is_file() or path.is_symlink() or path.stat().st_size<=0:raise RuntimeError("FBX export missing")
        if "zip" in job.formats:
            with zipfile.ZipFile(stage/(job.name+".zip"),"w",zipfile.ZIP_DEFLATED,allowZip64=True) as archive:
                archive.write(path,path.name)
