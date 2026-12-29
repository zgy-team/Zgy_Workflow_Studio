"""Actual isolated Maya selection FBX and inspection report, safe file readback."""
import tempfile,sys,json,subprocess,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
def main():
    import maya.standalone
    maya.standalone.initialize(name="python")
    try:
        from maya import cmds
        with tempfile.TemporaryDirectory(prefix="zgy_basic_maya_") as td:
            d=Path(td);out=d/"exports";out.mkdir()
            cmds.file(new=True,force=True);cmds.currentUnit(time="ntsc")
            cmds.polyCube(name="SelectedBody");cmds.polySphere(name="ExcludedBody")
            cmds.setKeyframe("SelectedBody",attribute="translateX",time=1001,value=2)
            cmds.setKeyframe("SelectedBody",attribute="translateX",time=1003,value=6)
            cmds.playbackOptions(minTime=1001,maxTime=1003,animationStartTime=1001,animationEndTime=1003)
            src=d/"fixture.ma";cmds.file(rename=str(src));cmds.file(save=True,type="mayaAscii")
            digest=hashlib.sha256(src.read_bytes()).hexdigest()
            def run(name,fmt,targets):
                job=dict(schema=1,host="maya",source=str(src),output_dir=str(out),name=name,formats=[fmt],targets=targets,frames=None,options={})
                p=d/(name+".json");p.write_text(json.dumps(job),encoding="utf8")
                process=subprocess.run([sys.executable,str(ROOT/"run_workflow_task.py"),"run",str(p)],cwd=str(d),timeout=150)
                assert process.returncode==0
            run("selection","selection-fbx",["|SelectedBody"])
            run("report","scene-report",[])
            report=json.loads((out/"report.json").read_text(encoding="utf8"))
            assert report["meshes"]["names"]==["|ExcludedBody","|SelectedBody"]
            assert report["timeline"]["saved"]["minTime"]==1001 and report["timeline"]["saved"]["maxTime"]==1003 and report["fps"]==30
            assert hashlib.sha256(src.read_bytes()).hexdigest()==digest
            cmds.file(new=True,force=True);cmds.currentUnit(time="ntsc")
            if not cmds.pluginInfo("fbxmaya",q=True,loaded=True):cmds.loadPlugin("fbxmaya",quiet=True)
            cmds.file(str(out/"selection.fbx"),i=True,type="FBX",ignoreVersion=True)
            assert cmds.objExists("SelectedBody") and not cmds.objExists("ExcludedBody")
            times=cmds.keyframe("SelectedBody",attribute="translateX",q=True,tc=True)
            assert min(times)==1001 and max(times)==1003,times
            print("MAYA BASIC: selected FBX only selected body, 1001..1003; scene report exact; source SHA unchanged")
    finally:maya.standalone.uninitialize()
if __name__=="__main__":main()
