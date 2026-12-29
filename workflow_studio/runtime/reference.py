"""Strict, serializable reference substitution request, independent of Maya SDK."""
from pathlib import Path
import os
from .model import ValidationError

FIELDS={"node","source","namespace","path"}
OPTION="reference_swap"

def _identity(path):
    s=path.stat()
    return [s.st_size,s.st_mtime_ns]

def _rig(value,label):
    if not isinstance(value,str) or not value or value!=value.strip() or any(c in value for c in "\x00\r\n"):
        raise ValidationError(label+" must be an absolute Maya file")
    p=Path(value)
    if not p.is_absolute() or not p.is_file() or p.suffix.lower() not in (".ma",".mb"):
        raise ValidationError(label+" must be an existing absolute Maya .ma/.mb file")
    return p.resolve()

def prepare(params,scene):
    if not isinstance(params,dict) or set(params)!=FIELDS:
        raise ValidationError("Reference replacement requires node, source, namespace and path")
    node,namespace=params["node"],params["namespace"]
    if (not isinstance(node,str) or not node or node!=node.strip() or any(c in node for c in "*?[]|\r\n\x00") or
        not isinstance(namespace,str) or not namespace.startswith(":") or any(c.isspace() or c in "*?[]|/\\\x00" for c in namespace)):
        raise ValidationError("Pick the exact top-level reference node and namespace (for example :actor)")
    source=_rig(params["source"],"Animation rig")
    target=_rig(params["path"],"Render rig")
    scene=Path(scene).resolve()
    if any(os.path.samefile(a,b) for a,b in ((source,target),(source,scene),(target,scene))):
        raise ValidationError("Animation rig, render rig and source scene must be distinct files")
    return dict(node=node,namespace=namespace,source=str(source),path=str(target),
                source_identity=_identity(source),target_identity=_identity(target))

def validate(value,scene):
    if not isinstance(value,dict) or set(value)!=FIELDS|{"source_identity","target_identity"}:
        raise ValidationError("Invalid pinned reference replacement")
    expected=prepare({k:value[k] for k in FIELDS},scene)
    for key in ("source_identity","target_identity"):
        if not isinstance(value[key],list) or len(value[key])!=2 or any(type(v) is not int for v in value[key]) or value[key]!=expected[key]:
            raise ValidationError("Rig file changed after preflight: "+key)
    return expected
