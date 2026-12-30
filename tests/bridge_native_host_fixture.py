"""Child-only native synthetic scene fixture; never uses user scenes/config."""
import hashlib,json,os,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:]
host,folder=args[0],Path(args[1]);target_fixture=len(args)>2 and args[2]=="targets";folder.mkdir(exist_ok=True,parents=True)
if host=="maya":
    import maya.standalone
    maya.standalone.initialize(name="python")
    import maya.cmds as cmds
    from workflow_studio.runtime.adapters.maya import bridge
    def fixture(name,start,end,frame):
        cmds.file(new=True,force=True)
        cmds.currentUnit(time="ntsc");cmds.polyCube(name=name);cmds.polyCube(name="Unselected")
        cmds.playbackOptions(minTime=start,maxTime=end);cmds.currentTime(frame);cmds.select(name)
    def fingerprint():
        return (cmds.file(q=True,sceneName=True),bool(cmds.file(q=True,modified=True)),tuple(cmds.ls(selection=True,long=True) or []),
                cmds.currentTime(q=True),cmds.playbackOptions(q=True,minTime=True),cmds.playbackOptions(q=True,maxTime=True))
    start,end,frame=1001,1005,1002.5
else:
    import bpy
    from workflow_studio.runtime.adapters.blender import bridge
    def fixture(name,start,end,frame):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.mesh.primitive_cube_add();bpy.context.object.name="Unselected"
        if target_fixture:
            bpy.ops.mesh.primitive_cube_add();bpy.context.object.name="HiddenMesh";bpy.context.object.hide_set(True)
            bpy.ops.mesh.primitive_cube_add();bpy.context.object.name="LockedMesh";bpy.context.object.hide_select=True
            bpy.ops.object.camera_add();bpy.context.object.name="Camera"
            bpy.data.objects.new("OutsideLayer",None)
        bpy.ops.mesh.primitive_cube_add();bpy.context.object.name=name
        scene=bpy.context.scene;scene.frame_start=start;scene.frame_end=end;scene.render.fps=30;scene.render.fps_base=1.
        scene.frame_set(int(frame),subframe=frame-int(frame))
    def fingerprint():
        scene=bpy.context.scene
        return (bpy.data.filepath,bool(bpy.data.is_dirty),tuple(o.name for o in bpy.context.selected_objects),
                float(scene.frame_current)+scene.frame_subframe,scene.frame_start,scene.frame_end,
                tuple((o.name,o.type,o.hide_select,o.hide_get(view_layer=bpy.context.view_layer),o.visible_get(view_layer=bpy.context.view_layer))
                    for o in bpy.context.view_layer.objects) if target_fixture else ())
    start,end,frame=101,105,102.5
server=None
try:
    fixture("BridgeBody",start,end,frame);original=fingerprint()
    server=bridge.start(manual_pump=True)
    # Tests exchange a temporary pairing code via a private fixture directory.
    ready=folder/"ready.tmp";ready.write_text(server.pairing.code(),encoding="ascii");ready.replace(folder/"ready")
    changed=False;unhidden=False;acknowledged=False
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        bridge.pump_once()
        if (folder/"change").exists() and not changed:
            assert fingerprint()==original,"Read bridge modified source context"
            fixture("BridgeNext",start+10,end+10,frame+10);original=fingerprint();changed=True
            (folder/"changed").write_text("ok",encoding="ascii")
        if target_fixture and (folder/"unhide").exists() and not unhidden:
            assert fingerprint()==original,"Read bridge modified source context"
            bpy.context.view_layer.objects["HiddenMesh"].hide_set(False)
            original=fingerprint();unhidden=True;(folder/"unhidden").write_text("ok",encoding="ascii")
        if (folder/"stop").exists():
            assert fingerprint()==original,"Read bridge modified source context"
            acknowledged=True;break
        time.sleep(.015)
    assert acknowledged,"Test harness did not stop the native bridge"
finally:
    if server:bridge.stop()
    if host=="maya":maya.standalone.uninitialize()
print("Native read bridge main-thread fixture unchanged:",host,flush=True)
