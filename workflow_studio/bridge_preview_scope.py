"""Shared exact local connection and graph semantics for read-only Qt previews."""
import json


def semantic_basis(graph):
    """Stable graph semantics, excluding only canvas node positions/title."""
    raw = graph.document()
    nodes = [{k: row[k] for k in ("id", "ref", "params")} for row in raw["nodes"]]
    edges = sorted(raw["edges"], key=lambda e: (e["source"], e["output"], e["target"], e["input"]))
    composites = sorted(raw["composites"], key=lambda c: (c["module_id"], c["version"]))
    return json.dumps(dict(nodes=sorted(nodes, key=lambda n: n["id"]), edges=edges, composites=composites),
                      ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def connection_identity(record):
    """Hub-local ID is unique to each pairing; an endpoint is not a session."""
    if not isinstance(record, dict):
        return None
    ident, host, endpoint, version = (record.get(k) for k in ("id", "host", "endpoint_id", "dcc_version"))
    caps = record.get("capabilities")
    if (host not in ("maya", "blender") or
            not all(isinstance(v, str) and v for v in (ident, endpoint, version)) or
            not isinstance(caps, (list, tuple)) or
            not all(isinstance(v, str) for v in caps) or "scene.snapshot" not in caps):
        return None
    return ident, host, endpoint, version, tuple(caps)
