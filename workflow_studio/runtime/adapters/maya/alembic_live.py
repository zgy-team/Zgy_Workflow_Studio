"""Non-mutating Maya current-scene Alembic export, using the exact model contract."""
from ...model import ValidationError
from .engine import abc_selection
from .engine.abc_config import ABC_JOB_FLAGS

def resolve_targets(targets):
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    plan=abc_selection.resolve(cmds,targets)
    for shape in plan["shapes"]:
        selection=om.MSelectionList()
        selection.add(shape)
        if selection.getDagPath(0).isInstanced():
            raise ValidationError("Instanced geometry is not supported by current scene ABC: "+shape)
    return plan

def export_current(task,path):
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    if not cmds.pluginInfo("AbcExport",query=True,loaded=True):
        cmds.loadPlugin("AbcExport",quiet=True)
    plan=resolve_targets(task.targets)
    output=str(path).replace(chr(92),"/")
    if '"' in output or any('"' in node for node in plan["roots"]):
        raise ValidationError("Invalid Alembic output path")
    selection=om.MSelectionList()
    for shape in plan["shapes"]:selection.add(shape)
    original=om.MGlobal.getActiveSelectionList()
    try:
        om.MGlobal.setActiveSelectionList(selection,om.MGlobal.kReplaceList)
        actual=cmds.ls(selection=True,long=True) or []
        if len(actual)!=len(plan["shapes"]) or set(actual)!=set(plan["shapes"]):
            raise ValidationError("Alembic selected shapes do not match exact targets")
        roots=" ".join('-root "{}"'.format(node) for node in plan["roots"])
        command='-frameRange {} {} -selection {} -file "{}" {}'.format(*task.frames,roots,output," ".join(ABC_JOB_FLAGS))
        cmds.AbcExport(j=command)
    finally:
        om.MGlobal.setActiveSelectionList(original,om.MGlobal.kReplaceList)
