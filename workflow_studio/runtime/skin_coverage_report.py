"""Blender base-vertex deform-group weight coverage advisory, bounded report job."""
from .model import ValidationError
from .runner import Adapter, Capabilities
from .mesh_budget_report import validate_request as explicit_mesh_targets, write_report

FORMAT = "skin-coverage-report"
SCOPE = "base_vertex_positive_deform_group_weights_not_evaluated"
MAX_VERTICES = 1000000
MAX_MODIFIERS = 4096
MAX_GROUPS = 4096
MAX_BONES = 32768
MAX_WEIGHTS = 4000000
SUM_TOLERANCE = 0.001
INFLUENCE_ADVISORY = 4
REASONS = ("applicable", "no_armature_modifier", "multiple_armature_modifiers",
           "disabled_armature_modifier", "missing_armature_target",
           "unsupported_binding_mode", "no_deform_bones")
COUNTS = ("vertices", "armature_bones", "deform_bones", "vertex_groups",
          "matched_deform_groups", "weight_entries", "positive_deform_entries",
          "zero_positive_vertices", "sum_outside_tolerance_vertices", "over_four_vertices")


def validate_request(targets, frames):
    try:
        explicit_mesh_targets(targets, frames)
    except ValidationError as exc:
        raise ValidationError("Base skin coverage requires 1–128 distinct mesh objects without frame range") from exc


class SkinCoverageReportAdapter(Adapter):
    def __init__(self):
        self.capabilities = Capabilities("blender", (".blend",), (FORMAT,), "Base vertex deform weight coverage advisory", (FORMAT,))

    def validate(self, job):
        super().validate(job)
        if job.host != "blender" or job.formats != (FORMAT,) or job.options:
            raise ValidationError("Base skin coverage is an independent Blender job without options")
        validate_request(job.targets, job.frames)

    def files(self, job):
        return [job.name + ".json"]

    def export(self, job, stage):
        from .adapters.blender.skin_coverage_report import inspect
        report = inspect(job)
        report.update(schema=1, host="blender", source_name=job.source.name, execution_mode="background")
        write_report(stage / self.files(job)[0], report)
