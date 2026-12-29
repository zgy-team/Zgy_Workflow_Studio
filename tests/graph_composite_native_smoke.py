"""Native Blender panel runs schema-2 graph via same compiler."""
import bpy,sys,tempfile,time,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio import Registry,Workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.graph import migrate_workflow,save_graph
import workflow_studio_blender as addon
with tempfile.TemporaryDirectory(prefix="zgy_native_graph_") as td:
    d=Path(td);scene=d/"scene.blend"
    bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.mesh.primitive_cube_add();bpy.context.object.name="Body"
    bpy.ops.wm.save_as_mainfile(filepath=str(scene));sha=hashlib.sha256(scene.read_bytes()).hexdigest()
    reg=Registry()
    def new(kind,**params):
        inst=reg.instance("builtin."+kind+"@1.0.0")
        return reg.normalize(ModuleInstance(inst.id,inst.ref,params)).document()
    wf=Workflow.parse(dict(schema=1,name="Native graph",steps=[new("blender.scene.source",host="blender",source=str(scene)),new("context.output",directory=str(d),name="native"),new("blender.context.selection",targets=["Body"]),new("blender.export.abc"),new("blender.export.fbx")],composites=[]))
    from workflow_studio.graph_composite import compose_graph
    graph=migrate_workflow(wf);manifest,graph=compose_graph(graph,{n.id for n in graph.nodes},"Blender composite")
    path=d/"graph.json";save_graph(path,graph)
    addon.register()
    try:
        wm=bpy.context.window_manager;wm.zgws_root=str(ROOT);wm.zgws_workflow=str(path)
        assert bpy.ops.zgws.preflight()=={"FINISHED"}
        import workflow_studio.native_run as native
        native.ROOT=d
        assert bpy.ops.zgws.run()=={"FINISHED"}
        until=time.monotonic()+150
        while addon._RUN.busy and time.monotonic()<until:addon._tick();time.sleep(.03)
        assert addon._RUN.state=="succeeded",addon._RUN.message
        assert (d/"native_abc.abc").is_file() and (d/"native_fbx.fbx").is_file()
        assert hashlib.sha256(scene.read_bytes()).hexdigest()==sha
    finally:addon.unregister()
    print("Native Blender schema2 preflight / two real tasks / exact receipts OK",flush=True)
