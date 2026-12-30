"""Bounded Blender base-mesh counts, independent save-safe report job."""
import json
from .model import ValidationError
from .runner import Adapter, Capabilities

FORMAT = "mesh-budget-report"
MAX_OBJECTS = 128
MAX_NAME_BYTES = 256
MAX_REPORT_BYTES = 256*1024
COUNTS = ("vertices", "edges", "polygons", "face_corners")
SCOPE = "base_mesh_data_not_evaluated_or_exported"


def bounded_name(name):
    if not isinstance(name, str) or not name:
        return False
    try:
        return len(name.encode("utf8")) <= MAX_NAME_BYTES
    except UnicodeError:
        return False


def validate_request(targets, frames):
    if (not isinstance(targets, (tuple, list)) or not 1 <= len(targets) <= MAX_OBJECTS
            or any(not bounded_name(name) or not name.strip() or name != name.strip()
                   or any(c in name for c in "\x00\r\n")
                   for name in targets) or len(set(targets)) != len(targets)):
        raise ValidationError("Mesh budget requires 1–128 distinct explicit Blender mesh object names")
    if frames is not None:
        raise ValidationError("Mesh budget reads base data; frame range is unsupported")


def write_report(path, report):
    try:
        payload = json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf8")
    except UnicodeError as exc:
        raise ValidationError("Mesh budget report contains invalid Unicode") from exc
    if not 0 < len(payload) <= MAX_REPORT_BYTES:
        raise ValidationError("Mesh budget report exceeds the 256 KiB limit")
    with path.open("xb") as stream:
        stream.write(payload)


class MeshBudgetReportAdapter(Adapter):
    def __init__(self):
        self.capabilities = Capabilities("blender", (".blend",), (FORMAT,), "Base mesh counts, no evaluation", (FORMAT,))

    def validate(self, job):
        super().validate(job)
        if job.host != "blender" or job.formats != (FORMAT,) or job.options:
            raise ValidationError("Base mesh budget is an independent Blender job without options")
        validate_request(job.targets, job.frames)

    def files(self, job):
        return [job.name + ".json"]

    def export(self, job, stage):
        from .adapters.blender.mesh_budget_report import inspect
        report = inspect(job)
        report.update(schema=1, host="blender", source_name=job.source.name, execution_mode="background")
        write_report(stage / self.files(job)[0], report)
