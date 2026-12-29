"""Completion proof between the portable CLI and graphical process controller."""
import json
import os
from pathlib import Path
import re
from .model import read_document


def validate_request(token, path):
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{32}", token):
        raise ValueError("Invalid run id")
    target = Path(path)
    if not target.is_absolute() or target.suffix.lower() != ".json" or not target.parent.is_dir() or os.path.lexists(target):
        raise ValueError("Receipt must be a new absolute JSON file")
    return target


def write_receipt(token, path, outputs):
    target = validate_request(token, path)
    value = {"schema": 1, "run_id": token, "outputs": [str(Path(p).absolute()) for p in outputs]}
    with open(target, "xb") as out:
        out.write(json.dumps(value, ensure_ascii=False).encode("utf-8"))
        out.flush()
        os.fsync(out.fileno())


def verified(token, path, expected):
    """A successful exit alone is not proof. Require exact receipt and files."""
    try:
        p = Path(path)
        if p.is_symlink() or p.stat().st_size > 65536:
            return False
        value = read_document(p)
        wanted = [str(Path(x).absolute()) for x in expected]
        if (not isinstance(value, dict) or set(value) != {"schema","run_id","outputs"}
                or type(value["schema"]) is not int or value["schema"] != 1
                or value["run_id"] != token or value["outputs"] != wanted):
            return False
        return all(not x.is_symlink() and x.is_file() and x.stat().st_size>0 for x in map(Path, wanted))
    except (OSError, ValueError, TypeError):
        return False
