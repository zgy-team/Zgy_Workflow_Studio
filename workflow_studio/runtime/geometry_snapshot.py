"""Single-frame, explicit mesh selection OBJ. No changes to source scenes."""
from .runner import Adapter,Capabilities
from .model import ValidationError

class GeometrySnapshotAdapter(Adapter):
    def __init__(self,host,extensions):
        self.capabilities=Capabilities(host,extensions,("obj-snapshot",),"Explicit meshes at one frame; geometry only",("obj-snapshot",))
    def validate(self,job):
        super().validate(job)
        if job.formats!=("obj-snapshot",) or job.options or not job.targets:
            raise ValidationError("OBJ snapshot requires explicit mesh targets and no other format or options")
        if job.frames is None or job.frames[0]!=job.frames[1]:
            raise ValidationError("OBJ snapshot requires one explicit frame (start equals end)")
        if job.host=="maya" and any(not name.startswith("|") for name in job.targets):
            raise ValidationError("Maya OBJ snapshot needs full DAG transform paths")
    def files(self,job):return [job.name+".obj"]
    def export(self,job,stage):
        if job.host=="maya":
            from .adapters.maya.geometry_snapshot import export
        elif job.host=="blender":
            from .adapters.blender.geometry_snapshot import export
        else:raise ValidationError("Unsupported OBJ host")
        path=stage/self.files(job)[0]
        export(job,path)
        verify_obj(path)

def verify_obj(path):
    # Refuse an empty file or material dependencies. Native exporters must produce geometry.
    if not path.is_file() or path.is_symlink():raise RuntimeError("OBJ snapshot missing")
    with path.open("rb") as stream:
        vertex=face=False
        for line in stream:
            if line.startswith(b"v "):vertex=True
            elif line.startswith(b"f "):face=True
            elif line.startswith(b"mtllib "):raise RuntimeError("Unexpected OBJ material dependency")
            if vertex and face:break
        if not vertex or not face:raise RuntimeError("OBJ snapshot contains no polygon geometry")
