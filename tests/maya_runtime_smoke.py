"""Real portable CLI Maya ABC+CSV+ZIP single job and source hash readback."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    assert Path(sys.executable).stem.lower().startswith("mayapy")
    import maya.standalone
    maya.standalone.initialize(name="python")
    try:
        import maya.cmds as cmds
        with tempfile.TemporaryDirectory(prefix="zgy_maya_workbench_") as td:
            root=Path(td)
            source=root/"synthetic.ma";out=root/"exports";out.mkdir()
            cmds.file(new=True,force=True)
            cmds.polyCube(name="RequiredBody")
            cmds.polyCube(name="ExcludedMesh")
            control=cmds.createNode("transform",name="AttributeFixture")
            cmds.addAttr(control,longName="value",attributeType="double",keyable=True)
            cmds.setKeyframe(control,attribute="value",time=1001,value=1,inTangentType="linear",outTangentType="linear")
            cmds.setKeyframe(control,attribute="value",time=1003,value=5,inTangentType="linear",outTangentType="linear")
            head=cmds.createNode("transform",name="HairHeadFixture")
            pose=cmds.createNode("transform",name="HairPoseFixture")
            cmds.setKeyframe(head,attribute="translateX",time=1000,value=0)
            cmds.setKeyframe(head,attribute="translateX",time=1003,value=3)
            cmds.playbackOptions(minTime=1001,maxTime=1003)
            cmds.file(rename=str(source));cmds.file(save=True,type="mayaAscii")
            original=hashlib.sha256(source.read_bytes()).hexdigest()
            raw=dict(schema=1,host="maya",source=str(source),output_dir=str(out),name="shot",
                     targets=["|RequiredBody"],formats=["abc","csv","hair-fbx","zip"],frames=[1001,1003],
                     options={"csv_node":"AttributeFixture","csv_step":1,"hair_target":"HairHeadFixture","hair_ctrl_name":"HairBakeFixture","controllers":["HairPoseFixture"]})
            profile=root/"job.json";profile.write_text(json.dumps(raw),encoding="utf8")
            result=subprocess.run([sys.executable,str(ROOT/"run_workflow_task.py"),"run",str(profile)],
                                  cwd=str(root),timeout=180)
            assert result.returncode==0,result.returncode
            assert hashlib.sha256(source.read_bytes()).hexdigest()==original
            assert {x.name for x in out.iterdir()}=={"shot.abc","shot.csv","shot_hair_contrl.fbx","shot_info.txt","shot.zip"}
            with open(out/"shot.csv",encoding="utf-8-sig",newline="") as f:
                rows=list(csv.reader(f))
            assert [r[:2] for r in rows]==[["frame","value"],["1001","1.0"],["1002","3.0"],["1003","5.0"]],rows
            with zipfile.ZipFile(out/"shot.zip") as z:
                assert set(z.namelist())=={"shot.abc","shot.csv","shot_hair_contrl.fbx","shot_info.txt"} and z.testzip() is None
            cmds.file(new=True,force=True)
            if not cmds.pluginInfo("AbcImport",query=True,loaded=True):cmds.loadPlugin("AbcImport",quiet=True)
            cmds.AbcImport(str(out/"shot.abc"),mode="import")
            meshes={p.rsplit("|",1)[0].rsplit("|",1)[-1] for p in cmds.ls(type="mesh",long=True) or []}
            assert meshes=={"RequiredBody"},meshes
            cmds.file(new=True,force=True)
            if not cmds.pluginInfo("fbxmaya",query=True,loaded=True):cmds.loadPlugin("fbxmaya",quiet=True)
            cmds.file(str(out/"shot_hair_contrl.fbx"),i=True,type="FBX",ignoreVersion=True)
            nodes=cmds.ls("HairBakeFixture",long=True) or []
            assert len(nodes)==1,nodes
            times=cmds.keyframe(nodes[0],q=True,tc=True) or []
            assert min(times)<=1001 and max(times)>=1003,times
            print("[OK] Maya portable CLI ABC/FBX readback, CSV timeline, ZIP and unchanged source")
    finally:
        maya.standalone.uninitialize()


if __name__=="__main__":
    main()
