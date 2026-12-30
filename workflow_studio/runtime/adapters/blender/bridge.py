"""Blender-native read-only local bridge; all bpy reads on the host thread."""
from pathlib import Path
from ...bridge.protocol import BridgeError,make_snapshot,new_id
from ...bridge.service import BridgeServer

_CONNECTION=None
_READER=None
_HANDLER=None

class BlenderReader:
    def __init__(self,bpy):
        self.bpy=bpy;self.scene_id=new_id();self.identity=None
    def scene_changed(self,*_):self.scene_id=new_id();self.identity=None
    def read(self):
        bpy=self.bpy;scene=bpy.context.scene;layer=bpy.context.view_layer
        if scene is None or layer is None:raise BridgeError("host_read","No active Blender scene")
        raw=bpy.data.filepath or ""
        identity=(raw,scene.as_pointer(),layer.as_pointer())
        if self.identity is not None and identity!=self.identity:self.scene_id=new_id()
        self.identity=identity
        # Context may be outside a 3D view; selection is the active view layer.
        selected=bpy.context.selected_objects
        if selected is None:selected=[o for o in layer.objects if o.select_get(view_layer=layer)]
        return make_snapshot(self.scene_id,Path(raw).name+" / "+scene.name if raw else scene.name,raw,
            bool(bpy.data.is_dirty),str(bpy.context.mode),float(scene.frame_current)+float(scene.frame_subframe),
            [scene.frame_start,scene.frame_end],float(scene.render.fps)/scene.render.fps_base,(o.name for o in selected))

def check_blender_targets(checks):
    """Read only candidate eligibility against the active view layer.
    Mirrors live FBX and native OBJ resolver checks, never toggles selection.
    """
    import bpy
    from ...bridge.protocol import parse_target_checks
    parse_target_checks(checks)
    layer=bpy.context.view_layer
    if layer is None or bpy.context.mode!="OBJECT":
        raise BridgeError("host_read","Target check requires Object Mode")
    result=[]
    for row in checks:
        obj=layer.objects.get(row["name"])
        if obj is None or obj.name!=row["name"]:status="missing"
        elif not obj.visible_get(view_layer=layer):status="hidden"
        elif obj.hide_select:status="unselectable"
        elif row["format"]=="obj-snapshot" and obj.type!="MESH":status="not_mesh"
        else:status="eligible"
        result.append(dict(row,status=status))
    return result

def _tick():
    if not _CONNECTION or not _CONNECTION.running:return None
    pump_once();return .15

def start(*,manual_pump=False):
    """Explicit entry. manual_pump is only for isolated native validation."""
    global _CONNECTION,_READER,_HANDLER
    import bpy
    if bpy.app.background and not manual_pump:raise BridgeError("host_read","Enable the connection in interactive Blender")
    if _CONNECTION and _CONNECTION.running:return _CONNECTION
    if _CONNECTION:stop()
    _READER=BlenderReader(bpy)
    from ...scene_report import inspect_blender_live_counts
    server=BridgeServer("blender",str(bpy.app.version_string),_READER.read,inspector=inspect_blender_live_counts,target_checker=check_blender_targets)
    _CONNECTION=server
    try:
        @bpy.app.handlers.persistent
        def changed(*_):
            if _READER:_READER.scene_changed()
        _HANDLER=changed;bpy.app.handlers.load_post.append(_HANDLER)
        if not manual_pump:bpy.app.timers.register(_tick,first_interval=.15,persistent=True)
        server.start();return server
    except BaseException:stop();raise

def pump_once():
    if _CONNECTION:_CONNECTION.pump()

def connection():return _CONNECTION

def stop():
    global _CONNECTION,_READER,_HANDLER
    import bpy
    server=_CONNECTION;_READER=None
    if bpy.app.timers.is_registered(_tick):bpy.app.timers.unregister(_tick)
    if _HANDLER is not None and _HANDLER in bpy.app.handlers.load_post:bpy.app.handlers.load_post.remove(_HANDLER)
    _HANDLER=None
    if server:server.stop()
    _CONNECTION=None
