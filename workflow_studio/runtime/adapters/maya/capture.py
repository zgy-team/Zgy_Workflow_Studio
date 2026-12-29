"""Maya isolated Viewport 2.0 OGS camera render, not interactive playblast."""
from pathlib import Path
import shutil

def render_frames(job,stage,camera,width,height):
    import maya.cmds as cmds
    if not cmds.about(batch=True):raise RuntimeError("Camera preview requires isolated mayapy")
    cmds.file(str(job.source).replace("\\","/"),open=True,force=True,prompt=False,executeScriptNodes=False)
    shapes=cmds.ls(type="camera",long=True) or []
    candidates=[]
    for shape in shapes:
        parent=(cmds.listRelatives(shape,parent=True,fullPath=True) or [None])[0]
        if parent and camera in (shape,parent,shape.rsplit("|",1)[-1],parent.rsplit("|",1)[-1]):candidates.append(parent)
    if len(candidates)!=1:raise ValueError("Camera name must identify exactly one Maya camera")
    cam=candidates[0]
    # All render writes stay in the worker's isolated output stage.
    cmds.workspace(str(stage).replace("\\","/"),openWorkspace=True)
    cmds.workspace(fileRule=["images","images"])
    cmds.setAttr("defaultRenderGlobals.imageFormat",32)
    cmds.setAttr("defaultRenderGlobals.imageFilePrefix","capture",type="string")
    def render(frame,path):
        cmds.currentTime(frame,edit=True,update=True)
        if cmds.currentTime(q=True)!=frame:raise ValueError("Maya rejected requested frame")
        rendered=Path(cmds.ogsRender(camera=cam,width=width,height=height,currentFrame=True)).resolve()
        try:rendered.relative_to(stage.resolve())
        except ValueError:raise RuntimeError("OGS wrote outside the isolated render stage")
        if rendered.is_symlink() or not rendered.is_file():raise RuntimeError("OGS render output missing")
        shutil.copyfile(rendered,path)
        rendered.unlink()
    import maya.api.OpenMaya as om
    render.source_fps=om.MTime(1,om.MTime.kSeconds).asUnits(om.MTime.uiUnit())
    render.camera_identity=cam
    return render
