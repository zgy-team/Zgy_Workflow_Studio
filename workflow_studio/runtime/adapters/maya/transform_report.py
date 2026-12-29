"""Read native Maya transform channels and evaluated world matrices."""
from ...model import ValidationError
from ...transform_report import validate_request,finite

def resolve_targets(targets):
    import maya.cmds as cmds
    for name in targets:
        if not name.startswith("|") or cmds.ls(name,long=True)!=[name] or not cmds.objectType(name,isAType="transform"):
            raise ValidationError("Missing or ambiguous transform: "+name)
    return tuple(targets)

def inspect_current(task):
    import maya.cmds as cmds
    validate_request(task.targets,task.frames)
    targets=resolve_targets(task.targets);original=cmds.currentTime(q=True)
    rows=[]
    try:
        for frame in range(task.frames[0],task.frames[1]+1):
            cmds.currentTime(frame,edit=True)
            if cmds.currentTime(q=True)!=frame:raise ValidationError("Host rejected sample frame")
            values=[]
            for name in targets:
                channels={key:finite(cmds.getAttr(name+"."+key)[0]) for key in ("translate","rotate","scale")}
                channels["rotate_order"]=int(cmds.getAttr(name+".rotateOrder"))
                values.append(dict(channels=channels,world_matrix=finite(cmds.xform(name,q=True,ws=True,matrix=True))))
            rows.append(values)
    finally:
        if cmds.currentTime(q=True)!=original:cmds.currentTime(original,edit=True)
    return dict(targets=list(targets),first_frame=task.frames[0],last_frame=task.frames[1],
                samples=rows,matrix_layout="maya row-major, translation elements 12..14",
                channel_units=dict(translation=cmds.currentUnit(q=True,linear=True),rotation=cmds.currentUnit(q=True,angle=True)))

def inspect(job):
    import maya.cmds as cmds
    if not cmds.about(batch=True):raise RuntimeError("Transform report requires isolated mayapy")
    cmds.file(str(job.source).replace(chr(92),"/"),open=True,force=True,prompt=False,executeScriptNodes=False)
    return inspect_current(job)
