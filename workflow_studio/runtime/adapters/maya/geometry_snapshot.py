"""Maya native shape-only OBJ export at an explicit frame."""
from ...model import ValidationError

def export(job,path):
    import maya.cmds as cmds
    if not cmds.about(batch=True):raise RuntimeError("OBJ snapshot requires isolated mayapy")
    cmds.file(str(job.source).replace("\\","/"),open=True,force=True,prompt=False,executeScriptNodes=False)
    export_current(job,path)

def resolve_targets(job):
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    shapes=[]
    for name in job.targets:
        matches=cmds.ls(name,long=True) or []
        if matches!=[name] or not cmds.objectType(name,isAType="transform"):
            raise ValidationError("Missing or ambiguous mesh transform: "+name)
        direct=[s for s in cmds.listRelatives(name,shapes=True,noIntermediate=True,fullPath=True) or [] if cmds.nodeType(s)=="mesh"]
        if not direct:raise ValidationError("No direct mesh shape: "+name)
        for shape in direct:
            selection=om.MSelectionList();selection.add(shape)
            if selection.getDagPath(0).isInstanced():
                raise ValidationError("Instanced mesh needs a unique non-instanced export target: "+shape)
            shapes.append(shape)
    return shapes

def export_current(job,path):
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    shapes=resolve_targets(job)
    cmds.currentTime(job.frames[0],edit=True)
    if cmds.currentTime(query=True)!=job.frames[0]:raise ValidationError("Maya could not evaluate requested frame")
    if not cmds.pluginInfo("objExport",query=True,loaded=True):cmds.loadPlugin("objExport",quiet=True)
    selection=om.MSelectionList()
    for shape in shapes:selection.add(shape)
    om.MGlobal.setActiveSelectionList(selection,om.MGlobal.kReplaceList)
    if set(cmds.ls(selection=True,long=True) or [])!=set(shapes):
        raise ValidationError("Maya selection differs from the requested direct mesh shapes")
    cmds.file(str(path).replace("\\","/"),force=True,type="OBJexport",
              options="groups=1;ptgroups=0;materials=0;smoothing=1;normals=1",exportSelected=True)
