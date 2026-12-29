"""Real isolated full-scene Maya FBX export, readback and unchanged source."""
import sys,tempfile,hashlib,json,subprocess,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.templates import build
from workflow_studio.compiler import compile_workflow

def main():
    import maya.standalone
    maya.standalone.initialize(name="python")
    try:
        import maya.cmds as cmds
        with tempfile.TemporaryDirectory(prefix="zgy_generic_fbx_") as td:
            d=Path(td);out=d/"exports";out.mkdir()
            cmds.file(new=True,force=True);cmds.currentUnit(time="ntsc")
            cmds.polyCube(name="AnimatedFixture");cmds.polySphere(name="OtherFixture")
            for frame,x in ((1001,1),(1003,5)):
                cmds.setKeyframe("AnimatedFixture",attribute="translateX",time=frame,value=x,inTangentType="linear",outTangentType="linear")
            cmds.playbackOptions(minTime=1001,maxTime=1003,animationStartTime=1001,animationEndTime=1003)
            cam=cmds.rename(cmds.camera(name="TemplateCamera")[0],"TemplateCamera");cmds.setAttr(cam+".translateZ",18);cmds.setAttr(cam+".translateX",2.5)
            source=d/"scene.ma";cmds.file(rename=str(source));cmds.file(save=True,type="mayaAscii")
            original=hashlib.sha256(source.read_bytes()).hexdigest()
            graph=build("maya-fbx",dict(source=str(source),directory=str(out)))
            plan=compile_workflow(graph);assert len(plan.tasks)==1 and len(plan.outputs)==1
            job=plan.tasks[0].draft;assert job["formats"]==["fbx"] and job["frames"] is None
            path=d/"job.json";path.write_text(json.dumps(job),encoding="utf-8")
            r=subprocess.run([sys.executable,str(ROOT/"run_workflow_task.py"),"run",str(path)],cwd=str(d),timeout=120)
            assert r.returncode==0
            assert hashlib.sha256(source.read_bytes()).hexdigest()==original
            fbx=plan.outputs[0].path;assert fbx.is_file()
            cmds.file(new=True,force=True);cmds.currentUnit(time="ntsc")
            if not cmds.pluginInfo("fbxmaya",query=True,loaded=True):cmds.loadPlugin("fbxmaya",quiet=True)
            cmds.file(str(fbx),i=True,type="FBX",ignoreVersion=True)
            assert cmds.objExists("AnimatedFixture") and cmds.objExists("OtherFixture")
            times=cmds.keyframe("AnimatedFixture",attribute="translateX",q=True,tc=True) or []
            assert min(times)==1001 and max(times)==1003,times
            for f,v in ((1001,1),(1002,3),(1003,5)):
                cmds.currentTime(f,edit=True);assert abs(cmds.getAttr("AnimatedFixture.translateX")-v)<.001
            print("SCENE FBX: full scene + 1001..1003 keys/value + unchanged input")
            if "--capture" in sys.argv:
                from workflow_studio.graph import GraphWorkflow
                graph=build("maya-camera",dict(source=str(source),directory=str(out),frames=[1001,1003],camera="TemplateCamera"))
                data=graph.document()
                for node in data["nodes"]:
                    if node["id"]=="result":node["params"].update(width=320,height=180)
                preview=compile_workflow(GraphWorkflow.parse(data))
                profile=d/"camera.json";profile.write_text(json.dumps(preview.tasks[0].draft),encoding="utf-8")
                result=subprocess.run([sys.executable,str(ROOT/"run_workflow_task.py"),"run",str(profile)],cwd=str(d),timeout=180)
                assert result.returncode==0
                with zipfile.ZipFile(preview.outputs[0].path) as archive:
                    manifest=json.loads(archive.read("manifest.json"))
                    assert len(manifest["frames"])==3 and len({f["pixel_sha256"] for f in manifest["frames"]})==3
                assert hashlib.sha256(source.read_bytes()).hexdigest()==original
                print("TEMPLATE CAMERA: 3 verified distinct PNG frames, source unchanged")
    finally:maya.standalone.uninitialize()
if __name__=="__main__":main()
