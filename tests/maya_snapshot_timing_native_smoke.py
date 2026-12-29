"""Real isolated Maya: typed workflow -> OBJ at chosen frame + timing report."""
import tempfile,sys,json,subprocess,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.templates import build
from workflow_studio.compiler import compile_workflow
from workflow_studio.runtime.runner import run
from workflow_studio.runtime.model import Job
def main():
    import maya.standalone
    maya.standalone.initialize(name="python")
    try:
        from maya import cmds
        with tempfile.TemporaryDirectory(prefix="studio_obj_maya_") as td:
            d=Path(td).resolve();out=d/"output";out.mkdir()
            cmds.file(new=True,force=True);cmds.currentUnit(time="ntsc")
            cmds.polyCube(name="SelectedMesh")
            cmds.polySphere(name="ExcludedMesh")
            cmds.group(empty=True,name="EmptyGroup")
            cmds.instance("ExcludedMesh",name="InstancedMesh")
            cmds.polyCube(name="ExcludedChild");cmds.parent("ExcludedChild","SelectedMesh")
            cmds.setKeyframe("SelectedMesh",attribute="translateX",time=1001,value=1)
            cmds.setKeyframe("SelectedMesh",attribute="translateX",time=1003,value=9)
            cmds.setKeyframe("SelectedMesh",attribute="translateX",time=1005,value=15)
            cmds.playbackOptions(minTime=1001,maxTime=1003,animationStartTime=1001,animationEndTime=1003)
            source=d/"fixture.ma";cmds.file(rename=str(source));cmds.file(save=True,type="mayaAscii")
            before=hashlib.sha256(source.read_bytes()).hexdigest()
            def invoke(template,**ctx):
                plan=compile_workflow(build(template,dict(source=str(source),directory=str(out),**ctx)))
                job=d/(template+".json");job.write_text(json.dumps(plan.tasks[0].draft),encoding="utf8")
                proc=subprocess.run([sys.executable,str(ROOT/"run_workflow_task.py"),"run",str(job)],cwd=str(d),timeout=150)
                assert proc.returncode==0
                return plan.outputs[0].path
            obj=invoke("maya-obj",targets=["|SelectedMesh"],frames=[1003,1003])
            points=[tuple(map(float,line.split()[1:4])) for line in obj.read_text().splitlines() if line.startswith("v ")]
            assert len(points)==8 and min(v[0] for v in points)==8.5 and max(v[0] for v in points)==9.5,points
            assert not list(out.glob("*.mtl"))
            report=json.loads(invoke("maya-timing",frames=[1001,1003]).read_text(encoding="utf8"))
            assert report["playback_range"]==[1001,1003] and report["fps"]==30,report
            assert report["animation_extent"]==[1001,1005] and report["extent_outside_comparison"] is True,report
            draft=compile_workflow(build("maya-obj",dict(source=str(source),directory=str(out),targets=["|SelectedMesh"],frames=[1003,1003]))).tasks[0].draft
            for target in ("|Missing","|EmptyGroup","|InstancedMesh"):
                try:run(Job.parse(dict(draft,name="invalid",targets=[target])))
                except ValueError:pass
                else:raise AssertionError("Invalid target accepted: "+target)
                assert not (out/"invalid.obj").exists()
            try:run(Job.parse(draft))
            except FileExistsError:pass
            else:raise AssertionError("Existing output overwritten")
            assert hashlib.sha256(source.read_bytes()).hexdigest()==before
            print("MAYA OBJ + TIMING exact selected geometry, chosen frame, key extent and source unchanged")
    finally:maya.standalone.uninitialize()
if __name__=="__main__":main()
