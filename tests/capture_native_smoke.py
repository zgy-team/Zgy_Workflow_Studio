"""Native Blender camera preview through a pinned composed graph."""
import bpy,sys,tempfile,time,hashlib,math,json,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio import Registry,Workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.graph import migrate_workflow,save_graph
from workflow_studio.graph_composite import compose_graph
import workflow_studio_blender as addon
with tempfile.TemporaryDirectory(prefix="zgy_native_camera_") as td:
 d=Path(td);source=d/"scene.blend"
 bpy.ops.wm.read_factory_settings(use_empty=True)
 bpy.ops.mesh.primitive_cube_add();cube=bpy.context.object
 for f,x in ((101,-1),(103,1)):
  cube.location.x=x;cube.keyframe_insert(data_path="location",frame=f)
 bpy.ops.object.camera_add(location=(0,-8,2),rotation=(math.radians(77),0,0));cam=bpy.context.object;cam.name="CaptureCamera"
 bpy.context.scene.camera=cam;bpy.context.scene.render.fps=30
 bpy.ops.wm.save_as_mainfile(filepath=str(source));sha=hashlib.sha256(source.read_bytes()).hexdigest()
 reg=Registry()
 def step(kind,**params):
  inst=reg.instance("builtin."+kind+"@1.0.0")
  return reg.normalize(ModuleInstance(inst.id,inst.ref,params)).document()
 wf=Workflow.parse(dict(schema=1,name="Capture",steps=[step("blender.scene.source",host="blender",source=str(source)),
  step("context.output",directory=str(d),name="native"),step("blender.context.frames",frames=[101,103]),
  step("blender.capture.camera-preview",name="native",camera="CaptureCamera",width=320,height=180,fps=25)],composites=[]))
 graph=migrate_workflow(wf);manifest,graph=compose_graph(graph,{n.id for n in graph.nodes},"Private Preview")
 path=d/"graph.json";save_graph(path,graph)
 addon.register()
 try:
  wm=bpy.context.window_manager;wm.zgws_root=str(ROOT);wm.zgws_workflow=str(path)
  assert bpy.ops.zgws.preflight()=={"FINISHED"}
  import workflow_studio.native_run as native
  native.ROOT=d
  assert bpy.ops.zgws.run()=={"FINISHED"}
  until=time.monotonic()+180
  while addon._RUN.busy and time.monotonic()<until:addon._tick();time.sleep(.03)
  assert addon._RUN.state=="succeeded",addon._RUN.message
  with zipfile.ZipFile(d/"native_preview.zip") as z:
   m=json.loads(z.read("manifest.json"));assert m["fps"]==25 and len({r["pixel_sha256"] for r in m["frames"]})==3
  assert hashlib.sha256(source.read_bytes()).hexdigest()==sha
 finally:addon.unregister()
 print("Native Blender graph composite camera preview, three distinct decoded frames, exact receipt",flush=True)
