"""Bounded Blender base-mesh connectivity advisory; no mesh validation mutation."""
from .model import ValidationError
from .runner import Adapter, Capabilities
from .mesh_budget_report import validate_request as explicit_mesh_targets, write_report

FORMAT = "mesh-topology-report"
SCOPE = "base_mesh_edge_corner_incidence_not_manifold_or_evaluated"
MAX_ELEMENTS = 1000000
COUNTS = ("vertices", "edges", "face_corners", "isolated_vertices", "unused_edges",
          "one_corner_edges", "two_corner_edges", "excess_corner_edges")


def validate_request(targets, frames):
    try:
        explicit_mesh_targets(targets, frames)
    except ValidationError as exc:
        raise ValidationError("Base topology requires 1–128 distinct mesh objects without frame range") from exc


class MeshTopologyReportAdapter(Adapter):
    def __init__(self):
        self.capabilities = Capabilities("blender", (".blend",), (FORMAT,), "Base topology connectivity advisory", (FORMAT,))

    def validate(self, job):
        super().validate(job)
        if job.host != "blender" or job.formats != (FORMAT,) or job.options:
            raise ValidationError("Base topology is an independent Blender job without options")
        validate_request(job.targets, job.frames)

    def files(self, job):
        return [job.name + ".json"]

    def export(self, job, stage):
        from .adapters.blender.mesh_topology_report import inspect
        report = inspect(job)
        report.update(schema=1, host="blender", source_name=job.source.name, execution_mode="background")
        write_report(stage / self.files(job)[0], report)
