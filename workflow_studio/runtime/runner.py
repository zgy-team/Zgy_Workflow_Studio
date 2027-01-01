"""Registry, planning and exclusive publication shared by all adapters."""
from dataclasses import asdict, dataclass
from pathlib import Path
import os
import tempfile
from .model import Job, ValidationError


@dataclass(frozen=True)
class OptionSpec:
    key: str
    kind: str
    label: str
    description: str
    formats: tuple = ()
    required_for: tuple = ()
    default: object = None
    minimum: float = 0
    maximum: float = 1000000


@dataclass(frozen=True)
class Capabilities:
    host: str
    scene_extensions: tuple
    formats: tuple
    notes: str
    target_formats: tuple = ()
    options: tuple = ()


class Adapter:
    """Extension boundary. Implement capabilities, validate, files and export."""
    capabilities = None

    def validate(self, job):
        caps = self.capabilities
        if job.source.suffix.lower() not in caps.scene_extensions:
            raise ValidationError("Source type is not supported by " + caps.host)
        unsupported = set(job.formats) - set(caps.formats)
        if unsupported:
            raise ValidationError("Unsupported formats: " + ", ".join(sorted(unsupported)))

    def files(self, job):
        raise NotImplementedError

    def export(self, job, stage):
        raise NotImplementedError


def registry():
    from .adapters.maya import MayaAdapter
    from .adapters.blender import BlenderAdapter
    adapters = (MayaAdapter(), BlenderAdapter())
    return {a.capabilities.host: a for a in adapters}


def capabilities(host=None):
    adapters = registry()
    if host and host not in adapters:
        raise ValidationError("Unknown host: " + str(host))
    from .capture import OPTIONS,FORMAT
    records=[]
    for key,a in adapters.items():
        if host and key!=host:continue
        cap=asdict(a.capabilities);cap["formats"]+= (FORMAT,"scene-report","obj-snapshot","timing-report","transform-report");cap["options"]+=tuple(asdict(p) for p in OPTIONS);cap["target_formats"]+=("obj-snapshot","transform-report")
        if key=="blender":
            cap["formats"]+=("mesh-budget-report","mesh-topology-report","mesh-material-report","skin-coverage-report","armature-action-report");cap["target_formats"]+=("mesh-budget-report","mesh-topology-report","mesh-material-report","skin-coverage-report","armature-action-report")
        if key=="maya":
            cap["formats"]+=("fbx","selection-fbx");cap["target_formats"]+=("selection-fbx",)
            cap["notes"]+=" / 通用场景 FBX 走独立模块。"
        records.append(cap)
    return records


def plan(job, adapters=None):
    if not isinstance(job, Job):
        raise TypeError("Expected Job")
    adapters = registry() if adapters is None else adapters
    adapter = adapters.get(job.host)
    if adapter is not None and job.host=="maya" and set(job.formats)&{"fbx","selection-fbx"}:
        from .adapters.maya.fbx import SceneFbxAdapter
        adapter=SceneFbxAdapter()
    if adapter is not None and "scene-report" in job.formats:
        from .scene_report import SceneReportAdapter
        adapter=SceneReportAdapter(job.host,adapter.capabilities.scene_extensions)
    if adapter is not None and "obj-snapshot" in job.formats:
        from .geometry_snapshot import GeometrySnapshotAdapter
        adapter=GeometrySnapshotAdapter(job.host,adapter.capabilities.scene_extensions)
    if adapter is not None and "timing-report" in job.formats:
        from .timeline_report import TimelineReportAdapter
        adapter=TimelineReportAdapter(job.host,adapter.capabilities.scene_extensions)
    if adapter is not None and "transform-report" in job.formats:
        from .transform_report import TransformReportAdapter
        adapter=TransformReportAdapter(job.host,adapter.capabilities.scene_extensions)
    if adapter is not None and "mesh-budget-report" in job.formats:
        from .mesh_budget_report import MeshBudgetReportAdapter
        adapter=MeshBudgetReportAdapter()
    if adapter is not None and "armature-action-report" in job.formats:
        from .armature_action_report import ArmatureActionReportAdapter
        adapter=ArmatureActionReportAdapter()
    if adapter is not None and "skin-coverage-report" in job.formats:
        from .skin_coverage_report import SkinCoverageReportAdapter
        adapter=SkinCoverageReportAdapter()
    if adapter is not None and "mesh-material-report" in job.formats:
        from .mesh_material_report import MeshMaterialReportAdapter
        adapter=MeshMaterialReportAdapter()
    if adapter is not None and "mesh-topology-report" in job.formats:
        from .mesh_topology_report import MeshTopologyReportAdapter
        adapter=MeshTopologyReportAdapter()
    if adapter is not None and "camera-preview" in job.formats:
        from .capture import CaptureAdapter
        if job.formats!=("camera-preview",):raise ValidationError("Camera preview must be an independent job")
        adapter=CaptureAdapter(job.host,adapter.capabilities.scene_extensions)
    if adapter is None:
        raise ValidationError("Unsupported host: " + job.host)
    adapter.validate(job)
    names = tuple(adapter.files(job))
    if not names or any(not isinstance(n, str) for n in names) or len({n.casefold() for n in names}) != len(names):
        raise ValidationError("Invalid or duplicate planned filenames")
    if any(not isinstance(n, str) or Path(n).name != n or "/" in n or "\\" in n or n in (".", "..") for n in names):
        raise ValidationError("Unsafe planned filename")
    return adapter, names


def run(job, adapters=None, *, durable_proofs=None, batch_token=None, managed_token=None):
    """Stage on the target filesystem. Never replace existing output files."""
    adapter, names = plan(job, adapters)
    outputs = [job.output_dir / name for name in names]
    if any(os.path.lexists(p) for p in outputs):
        raise FileExistsError("Planned output already exists; choose a new name")
    managed=None
    if managed_token is not None:
        from contextlib import nullcontext
        from .managed_stage import ManagedStage,supported
        if batch_token is not None or durable_proofs is not None or not supported(job):
            raise ValidationError("Managed stage supports only independent Blender FBX/OBJ without options")
        managed=ManagedStage.borrow(job.output_dir,managed_token,names)
        staging=nullcontext(managed.path)
    elif batch_token is not None:
        if durable_proofs is None:raise ValueError("Batch stage requires durable proof")
        from .durable import stage_directory
        staging=stage_directory(job.output_dir,batch_token)
    else:staging=tempfile.TemporaryDirectory(prefix=".zgy-export-",dir=str(job.output_dir))
    with staging as td:
        stage = Path(td)
        adapter.export(job, stage)
        if managed is not None:managed.check_publish()
        for name in names:
            path = stage / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size <= 0:
                raise RuntimeError("Export did not produce a complete file: " + name)
        proofs=None
        if durable_proofs is not None:
            from .durable import hash_staged
            proofs=hash_staged(stage,names,outputs)
        published = []
        try:
            for name, dst in zip(names, outputs):
                src = stage / name
                # Atomic no-replace publication on filesystems supporting hard links.
                try:
                    os.link(src, dst)
                except FileExistsError:
                    raise
                except OSError as exc:
                    raise RuntimeError("Cannot publish safely; output filesystem must support exclusive hard links. Choose a compatible local directory.") from exc
                published.append((src, dst))
        except BaseException:
            for src, dst in reversed(published):
                try:
                    if os.path.samefile(src, dst):
                        dst.unlink()
                except OSError:
                    pass
            raise
        if proofs is not None:durable_proofs.extend(proofs)
    return tuple(outputs)
