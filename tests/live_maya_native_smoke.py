"""Current, unsaved Maya edits in the SAME isolated host; no source file access."""
import tempfile,sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.templates import build
from workflow_studio.live import compile_live,run_live,current_binding
from workflow_studio.graph import GraphWorkflow
def main():
    import maya.standalone
    maya.standalone.initialize(name="python")
    try:
        import maya.cmds as cmds
        with tempfile.TemporaryDirectory(prefix="studio_live_maya_") as td:
            root=Path(td).resolve()
            cmds.file(new=True,force=True);cmds.polySphere(name="OnlySaved")
            path=root/"saved.ma";cmds.file(rename=str(path));cmds.file(save=True,type="mayaAscii")
            original=hashlib.sha256(path.read_bytes()).hexdigest()
            cmds.polyCube(name="UnsavedMesh");cmds.setKeyframe("UnsavedMesh",attribute="translateX",time=12,value=10)
            cmds.currentTime(12);cmds.playbackOptions(minTime=10,maxTime=30)
            cmds.select("UnsavedMesh")
            binding=current_binding("maya");assert binding.dirty
            opts=dict(source=str(root/"nonexistent.ma"),directory=str(root))
            obj=build("maya-obj",opts);plan=compile_live(obj,"maya")
            assert plan.tasks[0].targets==("|UnsavedMesh",) and plan.tasks[0].frames==(12,12)
            # Force host to evaluate another frame and restore time and active selection.
            cmds.setKeyframe("UnsavedMesh",attribute="translateX",time=15,value=20);cmds.currentTime(12)
            obj=build("maya-obj",dict(opts,frames=[15,15]))
            plan=compile_live(obj,"maya");out=run_live(obj,"maya",expected=plan)[0]
            points=[tuple(map(float,l.split()[1:4])) for l in out.read_text().splitlines() if l.startswith("v ")]
            assert len(points)==8 and min(v[0] for v in points)==19.5 and max(v[0] for v in points)==20.5,points
            after=current_binding("maya")
            assert after.selection==binding.selection and after.frame==12 and after.dirty
            report=json.loads(run_live(build("maya-report",opts),"maya")[0].read_text(encoding="utf8"))
            assert report["execution_mode"]=="current_scene" and report["unsaved_changes"]
            assert "|UnsavedMesh" in report["meshes"]["names"] and report["timeline"]["current"]["minTime"]==10
            timing=json.loads(run_live(build("maya-timing",opts),"maya")[0].read_text(encoding="utf8"))
            assert timing["playback_status"]=="live" and timing["playback_range"]==[10,30]
            assert timing["animation_extent"]==[12,15]
            import maya.mel as mel
            cmds.loadPlugin("fbxmaya",quiet=True) if not cmds.pluginInfo("fbxmaya",q=True,loaded=True) else None
            mel.eval("FBXExportBakeComplexAnimation -v false")
            saved_export_setting=mel.eval("FBXExportBakeComplexAnimation -q")
            full=run_live(build("maya-fbx",dict(opts,frames=[12,15])),"maya")[0]
            selected=run_live(build("maya-selection-fbx",dict(opts,frames=[12,15])),"maya")[0]
            assert full.stat().st_size>0 and selected.stat().st_size>0 and mel.eval("FBXExportBakeComplexAnimation -q")==saved_export_setting
            assert current_binding("maya").selection==binding.selection and current_binding("maya").frame==12
            # Explicit mismatch: ABC is not yet verified in current scene mode.
            try:run_live(build("maya-abc",opts),"maya")
            except ValueError:pass
            else:raise AssertionError("Unsupported live FBX allowed")
            assert hashlib.sha256(path.read_bytes()).hexdigest()==original
            assert cmds.objExists("UnsavedMesh") and cmds.file(q=True,sceneName=True).replace("\\","/")==str(path).replace("\\","/")
            cmds.file(new=True,force=True);mel.eval('FBXImport -f "'+str(selected).replace("\\","/")+'"')
            assert cmds.objExists("UnsavedMesh") and not cmds.objExists("OnlySaved")
            cmds.file(new=True,force=True);cmds.polyCube(name="NeverSaved");cmds.select("NeverSaved")
            report=json.loads(run_live(build("maya-report",dict(directory=str(root))),"maya")[0].read_text(encoding="utf8"))
            assert "NeverSaved" in str(report["meshes"]) and report["source_name"]=="untitled"
            assert not cmds.file(q=True,sceneName=True)
            print("LIVE MAYA current unsaved edits, no file open/save, time/selection preserved, report + OBJ PASS")
    finally:maya.standalone.uninitialize()
if __name__=="__main__":main()
