# -*- coding: utf-8 -*-
"""Optional real Maya smoke. Run with mayapy; creates and removes only temporary scenes."""
import hashlib
import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds
from workflow_studio.runtime.adapters.maya.engine import reference_swap

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def make_rig(path, render=False):
    cmds.file(new=True, force=True)
    cmds.createNode("transform",name="ctrl")
    if render:
        cmds.polyCube(name="renderGeo")
    cmds.file(rename=str(path))
    cmds.file(save=True,type="mayaAscii")

try:
    with tempfile.TemporaryDirectory(prefix="abc-reference-smoke-") as td:
        directory = Path(td)
        source, render, animation, snapshot = [directory / n for n in
            ("anim_rig.ma","render_rig.ma","shot.ma","scene.mb")]
        make_rig(source)
        make_rig(render,True)
        cmds.file(new=True,force=True)
        cmds.file(str(source),reference=True,namespace="actor")
        cmds.file(str(source),reference=True,namespace="other")
        cmds.setKeyframe("actor:ctrl",attribute="translateX",time=1,value=1)
        cmds.setKeyframe("actor:ctrl",attribute="translateX",time=10,value=9)
        cmds.file(rename=str(animation))
        cmds.file(save=True,type="mayaAscii")
        before = {str(p):digest(p) for p in (source,render,animation)}
        cmds.select("actor:ctrl",replace=True)
        req = dict(reference_swap.pick(cmds),path=str(render))
        reference_swap.prepare(cmds,req)
        expected = [cmds.getAttr("actor:ctrl.translateX",time=f) for f in (1,5,10)]
        other_rn = cmds.referenceQuery("other:ctrl",referenceNode=True,topReference=True)
        cmds.file(str(snapshot),exportAll=True,force=True,type="mayaBinary",preserveReferences=True,exportUnloadedReferences=True)
        cmds.file(str(snapshot),open=True,force=True,prompt=False)
        reference_swap.apply(cmds,req,str(snapshot))
        assert cmds.objExists("actor:renderGeo")
        assert not cmds.objExists("other:renderGeo")
        assert cmds.referenceQuery(other_rn,filename=True,withoutCopyNumber=True).replace("\\","/") == str(source).replace("\\","/")
        assert [cmds.getAttr("actor:ctrl.translateX",time=f) for f in (1,5,10)] == expected
        assert {str(p):digest(p) for p in (source,render,animation)} == before
        cmds.file(new=True,force=True)
        print("Maya reference swap smoke passed: same-file references, animation values, original hashes unchanged.")
finally:
    maya.standalone.uninitialize()
