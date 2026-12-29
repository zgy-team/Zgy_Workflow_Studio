"""Bounded transform sampling, read-only, source or current in-memory scene."""
import json,math
from .model import ValidationError
from .runner import Adapter,Capabilities

MAX_SAMPLES=20000

def validate_request(targets,frames):
    if not targets or len(set(targets))!=len(targets):
        raise ValidationError("Transform sampling requires distinct explicit targets")
    if frames is None or frames[0]>frames[1] or len(targets)*(frames[1]-frames[0]+1)>MAX_SAMPLES:
        raise ValidationError("Specify an integer range of at most 20000 object-frame samples")

def finite(values):
    values=[float(x) for x in values]
    if not all(math.isfinite(x) for x in values):raise ValidationError("Non-finite transform value")
    return values

def adapter(host):
    if host=="maya":
        from .adapters.maya import transform_report
    elif host=="blender":
        from .adapters.blender import transform_report
    else:raise ValidationError("Unsupported transform sampling host")
    return transform_report

class TransformReportAdapter(Adapter):
    def __init__(self,host,extensions):
        self.capabilities=Capabilities(host,extensions,("transform-report",),"Explicit object transform samples",("transform-report",))
    def validate(self,job):
        super().validate(job)
        if job.formats!=("transform-report",) or job.options:
            raise ValidationError("Transform report is an independent command with no extra options")
        validate_request(job.targets,job.frames)
        if job.host=="maya" and any(not x.startswith("|") for x in job.targets):
            raise ValidationError("Maya transform sampling requires full DAG paths")
    def files(self,job):return [job.name+".json"]
    def export(self,job,stage):
        report=adapter(job.host).inspect(job)
        report.update(schema=1,host=job.host,source_name=job.source.name,execution_mode="background")
        with (stage/self.files(job)[0]).open("x",encoding="utf8") as f:
            json.dump(report,f,ensure_ascii=False,allow_nan=False,separators=(",",":"))
