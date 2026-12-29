"""Portable, strict versioned export jobs. No host SDK or Qt dependency."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import json
import re


class ValidationError(ValueError):
    pass


ID = re.compile(r"[a-z][a-z0-9-]{0,31}\Z")
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % n for n in range(1, 10)} | {"LPT%d" % n for n in range(1, 10)}
FIELDS = {"schema", "host", "source", "output_dir", "name", "formats", "targets", "frames", "options"}


def _strings(value, name, allow_empty=False):
    if not isinstance(value, list) or (not value and not allow_empty):
        raise ValidationError(name + " must be a nonempty array")
    if any(not isinstance(item, str) or not item.strip() or item != item.strip() or "\x00" in item for item in value):
        raise ValidationError(name + " contains an invalid string")
    if len(set(value)) != len(value):
        raise ValidationError(name + " contains duplicates")
    return tuple(value)


def _path(value, name, directory=False):
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValidationError(name + " must be an absolute path")
    p = Path(value)
    if not p.is_absolute():
        raise ValidationError(name + " must be an absolute path")
    if not (p.is_dir() if directory else p.is_file()):
        raise ValidationError(name + " does not exist")
    return p.resolve()


@dataclass(frozen=True)
class Job:
    host: str
    source: Path
    output_dir: Path
    name: str
    formats: tuple
    targets: tuple
    frames: tuple | None
    options: dict

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, dict) or set(raw) - FIELDS:
            raise ValidationError("Unknown job fields (schema 1)")
        if type(raw.get("schema")) is not int or raw["schema"] != 1:
            raise ValidationError("Unsupported job schema")
        host = raw.get("host")
        if not isinstance(host, str) or not ID.fullmatch(host):
            raise ValidationError("Invalid host id")
        name = raw.get("name")
        if (not isinstance(name, str) or not name or len(name) > 100 or name != name.strip()
                or name.endswith(".") or name in (".", "..")
                or any(c in name for c in '<>:"/\\|?*') or any(ord(c) < 32 for c in name)
                or name.split(".")[0].upper() in RESERVED):
            raise ValidationError("Invalid portable output name")
        formats = _strings(raw.get("formats"), "formats")
        if any(not ID.fullmatch(fmt) for fmt in formats):
            raise ValidationError("Invalid format id")
        if set(formats) == {"zip"}:
            raise ValidationError("ZIP requires at least one export format")
        frames = raw.get("frames")
        if frames is not None:
            if (not isinstance(frames, list) or len(frames) != 2 or any(type(x) is not int for x in frames)
                    or frames[0] > frames[1] or any(abs(x) > 1000000 for x in frames)):
                raise ValidationError("frames must be [start, end] (inclusive)")
            frames = tuple(frames)
        options = raw.get("options", {})
        if not isinstance(options, dict) or any(not isinstance(key, str) for key in options):
            raise ValidationError("options must be an object")
        return cls(host, _path(raw.get("source"), "source"), _path(raw.get("output_dir"), "output_dir", True),
                   name, formats, _strings(raw.get("targets", []), "targets", True), frames, dict(options))


def _pairs(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValidationError("Duplicate JSON key: " + k)
        result[k] = v
    return result


def read_document(filename):
    """Strict JSON read shared by the runner and the draft editor."""
    with open(filename, "rb") as f:
        raw = f.read(1024*1024+1)
    if len(raw) > 1024*1024:
        raise ValidationError("JSON document exceeds 1 MiB")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_pairs,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValidationError("Invalid JSON constant: " + value)))


def load_job(filename):
    return Job.parse(read_document(filename))
