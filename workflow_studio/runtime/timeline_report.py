"""Advisory timing report; never silently chooses new export bounds."""
import json,math
from .runner import Adapter,Capabilities
from .model import ValidationError

MAX_ROWS=1024

def describe(rows,scope,playback,requested,fps):
    lo=hi=None;sample=[];count=0
    for name,start,end in rows:
        start,end=float(start),float(end)
        if not math.isfinite(start) or not math.isfinite(end) or start>end:
            raise ValidationError("Invalid animation extent: "+name)
        lo=start if lo is None else min(lo,start)
        hi=end if hi is None else max(hi,end)
        count+=1
        if len(sample)<MAX_ROWS:sample.append({"name":name,"first":start,"last":end})
    extent=[lo,hi] if lo is not None else None
    chosen=list(requested) if requested is not None else playback
    outside=None if extent is None or chosen is None else (lo<chosen[0] or hi>chosen[1])
    return dict(fps=fps,playback_range=playback,requested_range=list(requested) if requested is not None else None,
                comparison_range=chosen,requested_outside_playback=(requested[0]<playback[0] or requested[1]>playback[1]) if requested is not None and playback is not None else None,
                animation_extent=extent,extent_outside_comparison=outside,
                extent_scope=scope,animation_sources=count,sample=sample,truncated=count>MAX_ROWS,
                advisory_only=True)

class TimelineReportAdapter(Adapter):
    def __init__(self,host,extensions):
        self.capabilities=Capabilities(host,extensions,("timing-report",),"Animation range advisory; no source mutation")
    def validate(self,job):
        super().validate(job)
        if job.formats!=("timing-report",) or job.targets or job.options:
            raise ValidationError("Timing report is an independent scene inspection")
    def files(self,job):return [job.name+".json"]
    def export(self,job,stage):
        if job.host=="maya":
            from .adapters.maya.timeline_report import inspect
        elif job.host=="blender":
            from .adapters.blender.timeline_report import inspect
        else:raise ValidationError("Unsupported timing report host")
        info=inspect(job,describe)
        info.update(schema=1,host=job.host,source_name=job.source.name)
        with (stage/self.files(job)[0]).open("x",encoding="utf8") as fh:
            json.dump(info,fh,indent=2,ensure_ascii=False,allow_nan=False)
