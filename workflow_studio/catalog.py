"""Validated, immutable built-in data declarations; no host SDK imports."""
from dataclasses import asdict, dataclass, fields, replace
from functools import lru_cache
import copy
import hashlib
import json
import math
from pathlib import Path
import re
from workflow_studio.runtime.model import ValidationError
from .module_paths import BUILTIN_DCCS,SHA256,ref_parts,manifest_path,read_bytes,decode_json

VERSION = "1.0.0"
MODULE_KINDS = ("host","source","directory","string","strings","frames","boolean","options","integer","number")
ARTIFACT_TYPES = ("Scene","Selection","FrameRange","OutputLocation","GeometryCache","FBX","CSV","Video","Report","FileSet")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",",":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


@dataclass(frozen=True)
class ParameterSpec:
    key: str
    kind: str
    label: str
    default: object = None
    description: str = ""
    parameterize: bool = False


@dataclass(frozen=True)
class PortSpec:
    name: str
    artifact: str
    required: bool = True


@dataclass(frozen=True)
class ModuleSpec:
    module_id: str
    version: str
    label: str
    description: str
    category: str
    hosts: tuple
    inputs: tuple
    outputs: tuple
    parameters: tuple
    executor: str
    capabilities: tuple
    implemented: bool = True
    format_id: str = ""
    suffix: str = ""

    @property
    def ref(self):
        return self.module_id+"@"+self.version

    @property
    def sha256(self):
        return digest(asdict(self))

    def defaults(self):
        return {parameter.key:copy.deepcopy(parameter.default) for parameter in self.parameters}


# These modules really do not call a DCC API. Keep their existing ID.
COMMON_IDS={"builtin.context.output","builtin.media.transcode","builtin.files.organize","builtin.archive.zip"}


def legacy_spec(spec):
    """Old preview references remain resolvable but are not new shelf items."""
    return (isinstance(spec,ModuleSpec) and spec.module_id.startswith("builtin.")
            and not spec.module_id.startswith(("builtin.maya.","builtin.blender."))
            and spec.module_id not in COMMON_IDS)


BUILTIN_ROOT=Path(__file__).resolve().parent/"modules"
# Trust root: reviewed builtin index is shipped together with trusted code.
# SHA256 is of canonical JSON, so formatting/line endings cannot alter identity.
BUILTIN_INDEX_SHA256="cada8f277443c9d5e54d46ddce5d4066744c139ebec9807bdeb5f737994d9376"
MAX_INDEX=256*1024
MAX_MANIFEST=128*1024
MAX_MODULES=512
HOSTS=frozenset(("maya","blender"))
EXECUTORS=frozenset((
    "context.scene","context.output","context.selection","context.frames","context.reference",
    "export.cli","capture.cli","scene.transform","capture.host","inspect.host",
    "media.worker","files.worker","archive.worker",
))
IMPLEMENTED_EXECUTORS=frozenset((
    "context.scene","context.output","context.selection","context.frames","context.reference","export.cli","capture.cli",
))
CAPABILITIES=frozenset((
    "scene.read","scene.transform","selection.read","timeline.read","host.process",
    "artifact.read","artifact.write","report.write",
))
_KEY=re.compile(r"[a-z][a-z0-9_]{0,63}\Z")


def _text(value,limit,blank=False):
    if not isinstance(value,str) or len(value)>limit or "\x00" in value or (not blank and not value.strip()):
        raise ValidationError("Invalid builtin text field")
    return value


def _names(value,allowed,*,empty=False):
    if (not isinstance(value,list) or (not value and not empty) or
            any(not isinstance(v,str) or v not in allowed for v in value) or len(value)!=len(set(value))):
        raise ValidationError("Invalid builtin enumeration")
    return tuple(value)


def _default(kind,value):
    if kind=="host":return isinstance(value,str) and value in HOSTS
    if kind in ("source","directory","string"):return isinstance(value,str) and not any(c in value for c in ("\x00","\n","\r"))
    if kind=="strings":return isinstance(value,list) and all(isinstance(v,str) and v.strip() and not any(c in v for c in ("\x00","\n","\r")) for v in value)
    if kind=="frames":return value is None or (isinstance(value,list) and len(value)==2 and all(type(v) is int and abs(v)<=1000000 for v in value))
    if kind=="boolean":return type(value) is bool
    if kind=="options":return isinstance(value,dict) and all(isinstance(k,str) for k in value)
    if kind=="integer":return type(value) is int and abs(value)<=1000000
    if kind=="number":return type(value) in (int,float) and abs(value)<=1000000 and math.isfinite(value)
    return False


def _ports(value):
    if not isinstance(value,list) or len(value)>128:raise ValidationError("Invalid builtin ports")
    result=[]
    for raw in value:
        if (not isinstance(raw,dict) or set(raw)!={f.name for f in fields(PortSpec)} or
                not isinstance(raw["name"],str) or not _KEY.fullmatch(raw["name"]) or
                not isinstance(raw["artifact"],str) or raw["artifact"] not in ARTIFACT_TYPES or
                type(raw["required"]) is not bool):
            raise ValidationError("Invalid builtin typed port")
        result.append(PortSpec(**raw))
    if len({p.name for p in result})!=len(result):raise ValidationError("Duplicate builtin port")
    return tuple(result)


def _parameters(value):
    if not isinstance(value,list) or len(value)>128:raise ValidationError("Invalid builtin parameters")
    result=[]
    for raw in value:
        if (not isinstance(raw,dict) or set(raw)!={f.name for f in fields(ParameterSpec)} or
                not isinstance(raw["key"],str) or not _KEY.fullmatch(raw["key"]) or
                not isinstance(raw["kind"],str) or raw["kind"] not in MODULE_KINDS or
                type(raw["parameterize"]) is not bool or not _default(raw["kind"],raw["default"])):
            raise ValidationError("Invalid builtin typed parameter")
        _text(raw["label"],150);_text(raw["description"],500,True)
        result.append(ParameterSpec(**copy.deepcopy(raw)))
    if len({p.key for p in result})!=len(result):raise ValidationError("Duplicate builtin parameter")
    return tuple(result)


def parse_manifest(document,entry):
    """Validate schema and map exactly back to the preexisting ModuleSpec ABI."""
    if (not isinstance(document,dict) or set(document)!={"schema","dcc","availability","sha256","spec"} or
            type(document["schema"]) is not int or document["schema"]!=1):
        raise ValidationError("Invalid builtin manifest schema")
    raw=document["spec"]
    if not isinstance(raw,dict) or set(raw)!={f.name for f in fields(ModuleSpec)}:
        raise ValidationError("Invalid builtin ModuleSpec schema")
    if (not isinstance(raw["module_id"],str) or not isinstance(raw["version"],str) or
            raw["module_id"]+"@"+raw["version"]!=entry["ref"]):
        raise ValidationError("Builtin manifest reference mismatch")
    if document["dcc"]!=entry["dcc"] or document["sha256"]!=entry["sha256"]:
        raise ValidationError("Builtin manifest index mismatch")
    if not isinstance(document["sha256"],str) or not SHA256.fullmatch(document["sha256"]) or digest(raw)!=document["sha256"]:
        raise ValidationError("Builtin manifest digest mismatch")
    if (not isinstance(raw["executor"],str) or raw["executor"] not in EXECUTORS or
            type(raw["implemented"]) is not bool or
            (raw["implemented"] and raw["executor"] not in IMPLEMENTED_EXECUTORS) or
            document["availability"]!=("implemented" if raw["implemented"] else "planned")):
        raise ValidationError("Invalid builtin executor availability")
    for name,limit,blank in (("label",150,False),("description",1000,True),("category",80,False),
                            ("format_id",64,True),("suffix",64,True)):
        _text(raw[name],limit,blank)
    if not re.fullmatch(r"[a-z0-9-]*",raw["format_id"]) or not re.fullmatch(r"[a-z0-9_-]*",raw["suffix"]):
        raise ValidationError("Invalid builtin format/suffix")
    hosts=_names(raw["hosts"],HOSTS)
    dcc=document["dcc"]
    module_id=raw["module_id"]
    expected=("common" if module_id in COMMON_IDS else
              "maya" if module_id.startswith("builtin.maya.") else
              "blender" if module_id.startswith("builtin.blender.") else "legacy")
    if dcc!=expected or (dcc in HOSTS and hosts!=(dcc,)) or (dcc=="common" and set(hosts)!=HOSTS):
        raise ValidationError("Builtin DCC does not match its immutable identity/hosts")
    spec=ModuleSpec(**dict(raw,hosts=hosts,inputs=_ports(raw["inputs"]),outputs=_ports(raw["outputs"]),
                           parameters=_parameters(raw["parameters"]),capabilities=_names(raw["capabilities"],CAPABILITIES,empty=True)))
    if spec.sha256!=entry["sha256"]:raise ValidationError("Builtin ModuleSpec hash changed during decoding")
    return spec


def read_builtin_index(root,*,expected_sha=BUILTIN_INDEX_SHA256):
    raw=decode_json(read_bytes(Path(root)/"index.json",MAX_INDEX))
    if (not isinstance(raw,dict) or set(raw)!={"schema","entries"} or type(raw["schema"]) is not int or
            raw["schema"]!=1 or not isinstance(raw["entries"],list) or not 0<len(raw["entries"])<=MAX_MODULES):
        raise ValidationError("Invalid builtin index schema")
    if digest(raw)!=expected_sha:raise ValidationError("Builtin index trust-root mismatch")
    seen=set()
    for entry in raw["entries"]:
        if not isinstance(entry,dict) or set(entry)!={"ref","dcc","sha256"}:
            raise ValidationError("Invalid builtin index entry")
        module_id,_=ref_parts(entry["ref"])
        if (not module_id.startswith("builtin.") or entry["ref"] in seen or
                not isinstance(entry["dcc"],str) or entry["dcc"] not in BUILTIN_DCCS or
                not isinstance(entry["sha256"],str) or not SHA256.fullmatch(entry["sha256"])):
            raise ValidationError("Invalid/duplicate builtin index identity")
        seen.add(entry["ref"])
    return raw


def load_builtin_catalog(root=BUILTIN_ROOT,*,expected_sha=BUILTIN_INDEX_SHA256):
    """Only read explicitly indexed data manifests; never discover or run code."""
    index=read_builtin_index(root,expected_sha=expected_sha)
    result={}
    for entry in index["entries"]:
        path=manifest_path(root,entry["dcc"],entry["ref"],builtin=True)
        result[entry["ref"]]=parse_manifest(decode_json(read_bytes(path,MAX_MANIFEST)),entry)
    return result


@lru_cache(maxsize=1)
def _builtin_snapshot():
    # One checked snapshot per process, never silently reload edited code/data.
    return load_builtin_catalog()


def builtins():
    # PortSpec and scalar ParameterSpec are frozen. Clone the spec and only
    # nested mutable defaults, avoiding a full deepcopy of every immutable
    # field on frequent canvas Registry construction.
    return {ref:replace(spec,parameters=tuple(
        replace(p,default=copy.deepcopy(p.default)) if isinstance(p.default,(dict,list)) else p
        for p in spec.parameters)) for ref,spec in _builtin_snapshot().items()}
