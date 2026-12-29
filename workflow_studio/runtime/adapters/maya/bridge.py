"""Maya-native read-only local bridge; use Maya's idle timer, not Qt."""
from pathlib import Path
from ...bridge.protocol import BridgeError,make_snapshot,new_id
from ...bridge.service import BridgeServer

_CONNECTION=None
_CALLBACKS=[]
_READER=None

class MayaReader:
    def __init__(self,cmds,om):
        self.cmds=cmds;self.om=om;self.scene_id=new_id();self.path=None
    def scene_changed(self,*_):self.scene_id=new_id();self.path=None
    def read(self):
        cmds=self.cmds;om=self.om
        raw=cmds.file(q=True,sceneName=True) or ""
        if self.path is not None and self.path!=raw:self.scene_id=new_id()
        self.path=raw
        return make_snapshot(self.scene_id,Path(raw).name if raw else "Untitled Maya scene",raw,
            bool(cmds.file(q=True,modified=True)),"maya",cmds.currentTime(q=True),
            [cmds.playbackOptions(q=True,minTime=True),cmds.playbackOptions(q=True,maxTime=True)],
            om.MTime(1,om.MTime.kSeconds).asUnits(om.MTime.uiUnit()),cmds.ls(selection=True,long=True) or [])

def start(*,manual_pump=False):
    """Explicit entry. manual_pump is only for isolated native validation."""
    global _CONNECTION,_READER
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    if cmds.about(batch=True) and not manual_pump:raise BridgeError("host_read","Enable the connection in interactive Maya")
    if _CONNECTION and _CONNECTION.running:return _CONNECTION
    if _CONNECTION:stop()
    _READER=MayaReader(cmds,om)
    server=BridgeServer("maya",str(cmds.about(version=True)),_READER.read)
    _CONNECTION=server
    try:
        _CALLBACKS.append(om.MSceneMessage.addCallback(om.MSceneMessage.kAfterNew,_READER.scene_changed))
        _CALLBACKS.append(om.MSceneMessage.addCallback(om.MSceneMessage.kAfterOpen,_READER.scene_changed))
        if not manual_pump:
            _CALLBACKS.append(om.MTimerMessage.addTimerCallback(.15,lambda *_:pump_once()))
            _CALLBACKS.append(om.MSceneMessage.addCallback(om.MSceneMessage.kMayaExiting,lambda *_:stop()))
        server.start();return server
    except BaseException:stop();raise

def pump_once():
    if _CONNECTION:_CONNECTION.pump()

def connection():return _CONNECTION

def stop():
    global _CONNECTION,_READER
    import maya.api.OpenMaya as om
    server=_CONNECTION;_READER=None
    for ident in _CALLBACKS[:]:
        try:om.MMessage.removeCallback(ident)
        except (RuntimeError,ValueError):pass
    _CALLBACKS.clear()
    if server:server.stop()
    _CONNECTION=None
