"""Stored legacy active Action pose transform key coverage (not evaluation)."""
from .model import ValidationError
from .runner import Adapter, Capabilities
from .mesh_budget_report import validate_request as explicit_targets, write_report

FORMAT = "armature-action-report"
SCOPE = "legacy_active_action_pose_transform_stored_keys_not_evaluated"
CHANNELS = {"location": 3, "rotation_euler": 3, "rotation_quaternion": 4,
            "rotation_axis_angle": 4, "scale": 3}
CHANNEL_COUNTS = ("curves", "keyed_curves", "sampled_curves", "empty_curves", "muted_curves",
                  "keyframes", "samples", "keyed_bones", "keyed_deform_bones")
COUNTS = ("action_curves", "action_points", "other_curves", "invalid_index_curves", "keyed_bones", "keyed_deform_bones",
          "transform_keyframes", "transform_samples")
REASONS = ("applicable", "no_animation_data", "no_active_action", "unsupported_action_model")
MAX_BONES = 8192
MAX_CONSTRAINTS = 16384
MAX_NLA_TRACKS = 1024
MAX_DRIVERS = 8192
MAX_CURVES = 16384
MAX_POINTS = 2000000


def validate_request(targets, frames):
    try:
        explicit_targets(targets, frames)
    except ValidationError as exc:
        raise ValidationError("Armature Action coverage requires 1–128 distinct armature object names without frame range") from exc


class ArmatureActionReportAdapter(Adapter):
    def __init__(self):
        self.capabilities = Capabilities("blender", (".blend",), (FORMAT,), "Stored legacy active Action transform key coverage", (FORMAT,))

    def validate(self, job):
        super().validate(job)
        if job.host != "blender" or job.formats != (FORMAT,) or job.options:
            raise ValidationError("Armature Action coverage is an independent Blender job without options")
        validate_request(job.targets, job.frames)

    def files(self, job):
        return [job.name + ".json"]

    def export(self, job, stage):
        from .adapters.blender.armature_action_report import inspect
        report = inspect(job)
        report.update(schema=1, host="blender", source_name=job.source.name, execution_mode="background")
        write_report(stage / self.files(job)[0], report)
