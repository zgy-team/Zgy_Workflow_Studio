"""Blender native batch operators share the durable scheduler without Qt."""
import hashlib,shutil,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import bpy
import workflow_studio_blender as addon
import workflow_studio.native_run as native
from workflow_studio import Registry,Workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.storage import save_workflow
from workflow_studio.graph import migrate_workflow,save_graph
from workflow_studio.runtime.durable import verify_full
def main():
    with tempfile.TemporaryDirectory(prefix="zgy_blender_batch_") as td:
        d=Path(td);scene=d/"a.blend";scene2=d/"b.blend";out=d/"out";out.mkdir()
        bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.mesh.primitive_cube_add();bpy.context.object.name="Body"
        bpy.ops.wm.save_as_mainfile(filepath=str(scene));shutil.copyfile(scene,scene2)
        sha={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (scene,scene2)}
        reg=Registry()
        def step(id,kind,**params):return reg.normalize(ModuleInstance(id,"builtin."+kind+"@1.0.0",params)).document()
        wf=Workflow.parse(dict(schema=1,name="Native batch",steps=[step("source","blender.scene.source",source=str(scene)),
           step("out","context.output",directory=str(out),name="native"),step("sel","blender.context.selection",targets=["Body"]),
           step("frames","blender.context.frames",frames=[1,3]),step("abc","blender.export.abc"),step("fbx","blender.export.fbx")],composites=[]))
        path=d/"workflow.json";save_graph(path,migrate_workflow(wf))
        native.ROOT=d
        def setup():
            addon.register();wm=bpy.context.window_manager;wm.zgws_root=str(ROOT);wm.zgws_workflow=str(path)
        def poll(condition,timeout=150):
            deadline=time.monotonic()+timeout
            while not condition() and time.monotonic()<deadline:addon._batch_tick();time.sleep(.05)
            assert condition(),"Timeout"
        setup()
        try:
            assert bpy.ops.zgws.batch_files(directory=str(d),files=[{"name":"a.blend"},{"name":"b.blend"}])=={"FINISHED"}
            assert len(addon._BATCH.store.rows())==4
            assert bpy.ops.zgws.batch_run()=={"FINISHED"}
            poll(lambda:addon._BATCH.child is not None)
            assert bpy.ops.zgws.batch_pause()=={"FINISHED"}
            poll(lambda:not addon._BATCH.busy)
            first=addon._BATCH.store.rows()[0];assert first["state"]=="succeeded"
            proof=first["attempt"]
            first_hash={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in first["expected"]}
        finally:addon.unregister()
        setup()
        try:
            assert bpy.ops.zgws.batch_refresh()=={"FINISHED"}
            assert addon._BATCH.store.rows()[0]["attempt"]==proof
            assert bpy.ops.zgws.batch_run()=={"FINISHED"}
            poll(lambda:not addon._BATCH.busy)
            assert addon._BATCH.state=="succeeded",addon._BATCH.message
            rows=addon._BATCH.store.rows();assert len(rows)==4 and all(r["state"]=="succeeded" for r in rows)
            for row in rows:verify_full(row["attempt"],addon._BATCH.store.attempt_path(row["attempt"])/"receipt.json",row["expected"])
            assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in first_hash.items())
            assert all(hashlib.sha256(p.read_bytes()).hexdigest()==h for p,h in sha.items())
            assert len(list(out.rglob("*.abc")))==2 and len(list(out.rglob("*.fbx")))==2
            assert not list(out.rglob(".zgy-batch-*"))
        finally:addon.unregister()
        assert not hasattr(bpy.types.WindowManager,"zgws_batch_task")
    print("NATIVE BLENDER BATCH: file picker operator, pause, unregister/re-register, durable resume and four real exports",flush=True)
if __name__=="__main__":main()
