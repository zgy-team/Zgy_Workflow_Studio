"""Private output-only viewer framing. No pairing or command fields."""
import math
from ...version import __version__
from .protocol import MAX_FRAME,canonical,decode,_id,BridgeError,TARGET_FORMATS,TARGET_STATUSES

class ViewerError(RuntimeError):
    pass


def _fields(value,keys):
    if not isinstance(value,dict) or set(value)!=set(keys):raise ViewerError("Invalid viewer shape")

def _num(v):
    return type(v) in (int,float) and math.isfinite(v) and abs(v)<=1e9

def _count(v,maximum):
    return type(v) is int and 0<=v<=maximum


def validate_view(view):
    if view is None:return None
    if not isinstance(view,dict):raise ViewerError("Invalid output view")
    kind=view.get("kind")
    if kind=="disconnected":_fields(view,("kind",));return view
    if view.get("host") not in ("blender","maya"):raise ViewerError("Invalid output host")
    if kind=="paired":
        _fields(view,("kind","host","report","targets"))
        if any(type(view[k]) is not bool for k in ("report","targets")) or (view["targets"] and not view["report"]) or (view["host"]=="maya" and (view["targets"] or view["report"])):
            raise ViewerError("Invalid host capabilities")
    elif kind=="snapshot":
        _fields(view,("kind","host","mode","saved","dirty","frame","playback","fps","selection_count","selection_truncated"))
        times=view["playback"]
        if (view["mode"] not in ("object","other") or type(view["saved"]) is not bool or
            (view["dirty"] is not None and type(view["dirty"]) is not bool) or not _num(view["frame"])
            or not isinstance(times,list) or len(times)!=2 or not all(_num(v) for v in times) or times[0]>times[1]
            or not _num(view["fps"]) or not 0<view["fps"]<=1e6 or not _count(view["selection_count"],100_000_000)
            or type(view["selection_truncated"]) is not bool):raise ViewerError("Invalid timing view")
    elif kind=="report":
        _fields(view,("kind","host","meshes","cameras","armatures","libraries"))
        if view["host"]!="blender" or not all(_count(view[k],100_000) for k in ("meshes","cameras","armatures","libraries")):
            raise ViewerError("Invalid count view")
    elif kind=="targets":
        _fields(view,("kind","host","checks"));checks=view["checks"]
        if view["host"]!="blender" or not isinstance(checks,list) or not 1<=len(checks)<=128:raise ViewerError("Invalid targets view")
        for i,row in enumerate(checks,1):
            _fields(row,("index","format","status"))
            if (type(row["index"]) is not int or row["index"]!=i or not isinstance(row["format"],str) or row["format"] not in TARGET_FORMATS
                or not isinstance(row["status"],str) or row["status"] not in TARGET_STATUSES or (row["status"]=="not_mesh" and row["format"]!="obj-snapshot")):
                raise ViewerError("Invalid target result")
    else:raise ViewerError("Unsupported view")
    return view


def read_frame(stream):
    raw=stream.readline(MAX_FRAME+2)
    if not raw:return None
    if len(raw)>MAX_FRAME+1 or not raw.endswith(b"\n"):raise ViewerError("Invalid private frame")
    try:return decode(raw[:-1])
    except BridgeError:raise ViewerError("Invalid private frame") from None


def write_frame(stream,frame):
    stream.write(canonical(frame)+b"\n");stream.flush()


def hello(frame):
    _fields(frame,("kind","nonce","window","version"))
    if frame["kind"]!="host-view-start" or frame["version"]!=__version__:raise ViewerError("Invalid viewer start")
    _id(frame["nonce"]);_id(frame["window"])
    return frame


def project(frame,scope,previous):
    _fields(frame,("kind","nonce","window","version","sequence","view"))
    if (frame["kind"]!="project" or frame["nonce"]!=scope["nonce"] or frame["window"]!=scope["window"] or frame["version"]!=scope["version"] or frame["version"]!=__version__ or
        type(frame["sequence"]) is not int or frame["sequence"]!=previous+1 or frame["sequence"]>100_000):
        raise ViewerError("Invalid output scope")
    return validate_view(frame["view"])


def ack(scope,kind,sequence):
    return dict(kind=kind,nonce=scope["nonce"],window=scope["window"],version=scope["version"],sequence=sequence)


def user_closed(scope):
    return dict(kind="user-closed",nonce=scope["nonce"],window=scope["window"],version=scope["version"])
