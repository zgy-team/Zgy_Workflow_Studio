"""Data-only module identity, bounded JSON and filesystem path validation."""
from pathlib import Path
import json
import os
import re
import stat
from workflow_studio.runtime.model import ValidationError, _pairs

MODULE_REF=re.compile(r"[a-z][a-z0-9.-]{0,90}@(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")
SHA256=re.compile(r"[0-9a-f]{64}\Z")
DCCS=frozenset(("maya","blender","common","multi"))
BUILTIN_DCCS=frozenset(("maya","blender","common","legacy"))
_RESERVED={"CON","PRN","AUX","NUL"}|{"COM%d"%n for n in range(10)}|{"LPT%d"%n for n in range(10)}


def ref_parts(ref, *, public=False):
    """A ref is an immutable identity and an unambiguous path component.

    Reject Windows-normalized/reserved names on every platform. Existing safe
    legacy refs stay compatible; version strings are canonical, not float/int
    filenames reconstructed from untrusted paths.
    """
    if not isinstance(ref,str) or len(ref)>128 or not MODULE_REF.fullmatch(ref):
        raise ValidationError("Invalid module reference")
    module_id,version=ref.rsplit("@",1)
    if len(module_id)>90 or module_id.endswith(".") or ".." in module_id or module_id.split(".",1)[0].upper() in _RESERVED:
        raise ValidationError("Module reference is not a portable path component")
    if len(version)>32 or (public and (ref.startswith(("builtin.","local.")) or any(len(p)>6 for p in version.split(".")))):
        raise ValidationError("Invalid public module reference" if public else "Invalid module version")
    return module_id,version


def manifest_path(root,dcc,ref,*,builtin=False):
    allowed=BUILTIN_DCCS if builtin else DCCS
    if not isinstance(dcc,str) or dcc not in allowed:raise ValidationError("Invalid module DCC")
    module_id,version=ref_parts(ref)
    if builtin!=module_id.startswith("builtin."):raise ValidationError("Module namespace is not allowed in this storage")
    return Path(root)/dcc/module_id/version/"manifest.json"


def safe_path(path):
    path=Path(path).absolute()
    if ".." in path.parts:raise ValidationError("Module cache cannot use parent traversal")
    for part in (path,*path.parents):
        try:info=part.lstat()
        except FileNotFoundError:continue
        except OSError as exc:raise ValidationError("Module cache path is not accessible") from exc
        if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400:
            raise ValidationError("Module cache cannot use symlinks or reparse points")
    return path


def read_bytes(path,limit,*,missing=False):
    path=safe_path(path)
    try:
        info=path.lstat()
        if not stat.S_ISREG(info.st_mode):raise ValidationError("Module document must be a regular file")
        if info.st_size>limit:raise ValidationError("Module document exceeds size limit")
        with path.open("rb") as f:raw=f.read(limit+1)
    except FileNotFoundError as exc:
        if missing:return None
        raise ValidationError("Missing indexed module document") from exc
    except OSError as exc:raise ValidationError("Cannot read module document") from exc
    if len(raw)>limit:raise ValidationError("Module document exceeds size limit")
    return raw


def decode_json(raw):
    try:
        return json.loads(raw.decode("utf-8-sig"),object_pairs_hook=_pairs,
                          parse_constant=lambda _:(_ for _ in ()).throw(ValidationError("Invalid JSON constant")))
    except (UnicodeError,ValueError,RecursionError) as exc:
        raise ValidationError("Invalid module JSON") from exc


def dcc_scope(registry,ref):
    tags=registry.dcc_tags(ref)
    if tags=={"common"}:return "common"
    if tags=={"maya"}:return "maya"
    if tags=={"blender"}:return "blender"
    return "multi"
