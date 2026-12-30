"""Bounded Blender object-level base polygon material assignment advisory."""
from .model import ValidationError
from .runner import Adapter, Capabilities
from .mesh_budget_report import validate_request as explicit_mesh_targets, write_report

FORMAT = "mesh-material-report"
SCOPE = "base_polygon_effective_object_material_slots_not_evaluated"
MAX_POLYGONS = 1000000
MAX_SLOTS = 1024
COUNTS = ("polygons", "assigned_faces", "empty_slot_faces", "no_slot_faces",
          "out_of_range_faces", "slots", "empty_slots", "unused_slots", "object_link_slots")


def validate_request(targets, frames):
    try:
        explicit_mesh_targets(targets, frames)
    except ValidationError as exc:
        raise ValidationError("Base material assignment requires 1–128 distinct mesh objects without frame range") from exc


class MeshMaterialReportAdapter(Adapter):
    def __init__(self):
        self.capabilities = Capabilities("blender", (".blend",), (FORMAT,), "Base polygon material assignment advisory", (FORMAT,))

    def validate(self, job):
        super().validate(job)
        if job.host != "blender" or job.formats != (FORMAT,) or job.options:
            raise ValidationError("Base material assignment is an independent Blender job without options")
        validate_request(job.targets, job.frames)

    def files(self, job):
        return [job.name + ".json"]

    def export(self, job, stage):
        from .adapters.blender.mesh_material_report import inspect
        report = inspect(job)
        report.update(schema=1, host="blender", source_name=job.source.name, execution_mode="background")
        write_report(stage / self.files(job)[0], report)
