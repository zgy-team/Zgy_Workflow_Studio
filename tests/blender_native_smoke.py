"""Run inside Blender --background, testing native operators and actual child exports."""
import sys,time,tempfile,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import bpy
import workflow_studio_blender as addon
from workflow_studio import Registry,Workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.storage import save_workflow

def main():
    with tempfile.TemporaryDirectory(prefix="zgy_native_blender_") as td:
        d=Path(td);scene=d/"sample.blend"
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.mesh.primitive_cube_add();bpy.context.object.name="Body"
        bpy.ops.wm.save_as_mainfile(filepath=str(scene))
        original=hashlib.sha256(scene.read_bytes()).hexdigest()
        registry=Registry()
        def s(kind,**params):
            a=registry.instance("builtin."+kind+"@1.0.0")
            return registry.normalize(ModuleInstance(a.id,a.ref,params)).document()
        wf=Workflow.parse(dict(schema=1,name="Blender native",steps=[
            s("scene.source",host="blender",source=str(scene)),s("context.output",directory=str(d),name="sample"),
            s("context.selection",targets=["Body"]),s("context.frames",frames=[1,3]),s("export.abc"),s("export.fbx")],composites=[]))
        path=d/"wf.json";save_workflow(path,wf.document())
        assert bpy.ops.preferences.addon_enable(module="workflow_studio_blender")=={"FINISHED"}
        try:
            prefs=bpy.context.preferences.addons["workflow_studio_blender"].preferences
            prefs.core_root=str(ROOT);prefs.zgws_workflow=str(path)
            # Catalog worker uses only the test registry and isolated library.
            from workflow_studio.registry import CatalogClient
            import workflow_studio.storage as storage
            from unittest.mock import patch
            original_library=storage.ModuleLibrary
            addon._CATALOG=CatalogClient(lambda path,limit:(ROOT/"registry"/path).read_bytes())
            with patch.object(storage,"ModuleLibrary",side_effect=lambda:original_library(d/"module-cache")):
                assert bpy.ops.zgws.catalog()=={"FINISHED"}
                deadline=time.monotonic()+10
                while addon._CATALOG_BUSY and time.monotonic()<deadline:addon._catalog_tick();time.sleep(.01)
                assert not addon._CATALOG_BUSY and len(addon._CATALOG_ROWS)==3
                assert all("Blender" in row for row in addon._CATALOG_ROWS)
                bpy.context.window_manager.zgws_module_ref="zgy.blender.fbx-delivery@1.0.0"
                assert bpy.ops.zgws.install_module()=={"FINISHED"}
                deadline=time.monotonic()+10
                while addon._CATALOG_BUSY and time.monotonic()<deadline:addon._catalog_tick();time.sleep(.01)
                assert len(original_library(d/"module-cache").load())==1
                bpy.context.window_manager.zgws_module_ref="zgy.maya.abc-delivery@1.0.0"
                try:assert bpy.ops.zgws.install_module()=={"CANCELLED"}
                except RuntimeError as exc:assert "Blender/Common" in str(exc)
            print("BLENDER CATALOG DCC FILTER / PINNED INSTALL OK",flush=True)
            assert bpy.ops.zgws.preflight()=={"FINISHED"}
            wrong=wf.document();wrong["steps"][0]["params"]["host"]="maya"
            wrongpath=d/"wrong.json";save_workflow(wrongpath,wrong)
            prefs.zgws_workflow=str(wrongpath)
            for op in (bpy.ops.zgws.preflight,bpy.ops.zgws.run):
                try:result=op()
                except RuntimeError as exc:assert "only executes blender" in str(exc)
                else:assert result=={"CANCELLED"}
            prefs.zgws_workflow=str(path)
            import workflow_studio.native_run as native
            native.ROOT=d
            assert bpy.ops.zgws.run()=={"FINISHED"}
            until=time.monotonic()+180
            while addon._RUN.busy and time.monotonic()<until:
                addon._tick();time.sleep(.05)
            assert addon._RUN.state=="succeeded",addon._RUN.message
            assert len(list(d.glob("*.abc")))==1 and len(list(d.glob("*.fbx")))==1
            assert hashlib.sha256(scene.read_bytes()).hexdigest()==original
            try:bpy.ops.zgws.run()
            except RuntimeError:pass
            else:raise AssertionError("Expected output conflict")
            doc=wf.document();doc["steps"][1]["params"]["name"]="cancelled"
            cancelpath=d/"cancel.json";save_workflow(cancelpath,doc)
            prefs.zgws_workflow=str(cancelpath)
            assert bpy.ops.zgws.run()=={"FINISHED"}
            addon._tick();assert addon._RUN.child is not None
            assert bpy.ops.zgws.cancel()=={"FINISHED"}
            until=time.monotonic()+15
            while addon._RUN.busy and time.monotonic()<until:addon._tick();time.sleep(.03)
            assert addon._RUN.state in {"cancelled","unknown"},addon._RUN.state
            assert addon._RUN.ledger["nodes"][-1]["state"]=="skipped"
            assert not (d/"cancelled_fbx.fbx").exists()
        finally:assert bpy.ops.preferences.addon_disable(module="workflow_studio_blender")=={"FINISHED"}
        assert not hasattr(bpy.types.WindowManager,"zgws_workflow")
        addon.register();addon.unregister()
        print("NATIVE BLENDER REGISTER / OPERATORS / TWO VERIFIED CHILD EXPORTS / UNREGISTER OK",flush=True)
if __name__=="__main__":main()
