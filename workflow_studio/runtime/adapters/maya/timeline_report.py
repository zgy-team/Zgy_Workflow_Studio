"""Time-input animation curve bounds; not evaluated constraint animation."""
from ...model import ValidationError
from .timeline import saved_timeline

def inspect(job,describe):
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    if not cmds.about(batch=True):raise RuntimeError("Timing report requires isolated mayapy")
    cmds.file(str(job.source).replace("\\","/"),open=True,force=True,prompt=False,executeScriptNodes=False)
    return inspect_current(job,describe,False)

def inspect_current(job,describe,live=True):
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    try:
        if live:playback=[cmds.playbackOptions(q=True,minTime=True),cmds.playbackOptions(q=True,maxTime=True)]
        else:
            saved=saved_timeline(cmds);playback=[saved["minTime"],saved["maxTime"]]
    except ValidationError:playback=None
    def ranges():
        for curve in sorted(set(cmds.ls(type=["animCurveTA","animCurveTL","animCurveTT","animCurveTU"]) or [])):
            count=cmds.keyframe(curve,query=True,keyframeCount=True) or 0
            if count:
                first=cmds.keyframe(curve,query=True,index=(0,0),timeChange=True)
                last=cmds.keyframe(curve,query=True,index=(count-1,count-1),timeChange=True)
                if not first or not last:raise ValidationError("Cannot read key bounds: "+curve)
                yield curve,first[0],last[0]
    result=describe(ranges(),"all_time_input_anim_curves_including_references_not_evaluated_motion",
                    playback,job.frames,om.MTime(1,om.MTime.kSeconds).asUnits(om.MTime.uiUnit()))
    result["playback_status"]=("live" if live else "verified") if playback is not None else "ambiguous"
    return result
