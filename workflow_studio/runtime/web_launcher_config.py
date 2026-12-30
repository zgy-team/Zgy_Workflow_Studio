"""Explicit local deployment trust for the independently launched Web workbench.

The deployment file is outside the editable workflow data tree. Nothing in a
Web request, module manifest, environment variable or publisher's response can
choose its location, key or cache.
"""
from pathlib import Path
import json
import re

from . import web_candidate as candidate, web_release
from .web_resource_snapshot import SignedResourceConfig


def read_deployment(root):
    """Read only a deployment-owned file from the trusted checkout root."""
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts:
        raise ValueError("Trusted checkout root required")
    # This helper checks ancestors without following local symlinks/junctions.
    try:
        store = candidate._prepare_store(root, ".studio-publisher", create=False)
        raw = candidate._bounded_file(store / "trust.json", 512)
    except FileNotFoundError:
        return None
    parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=candidate._unique_keys)
    if (not isinstance(parsed, dict) or set(parsed) != {"schema", "publicKey"}
            or type(parsed["schema"]) is not int or parsed["schema"] != 1
            or not isinstance(parsed["publicKey"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", parsed["publicKey"])
            or raw != web_release.canonical(parsed)):
        raise ValueError("Invalid Web publisher deployment")
    return SignedResourceConfig(root / "config" / "workflow_studio" / "web_resource_cache",
                                bytes.fromhex(parsed["publicKey"]))


def deployment_status(root):
    """Project configuration state without exposing local paths or key bytes."""
    try:
        config = read_deployment(root)
    except (ValueError, OSError, RecursionError):
        return "publisher_invalid", None
    if config is None:
        return "publisher_unconfigured", None
    try:
        from cryptography.exceptions import UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:
        return "verification_unavailable", None
    try:
        Ed25519PublicKey.from_public_bytes(config.public_key)
    except (RuntimeError, ValueError, UnsupportedAlgorithm):
        return "verification_unavailable", None
    return "configured", config
