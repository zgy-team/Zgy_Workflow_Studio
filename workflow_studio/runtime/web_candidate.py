"""Offline publisher-authenticated Web candidate storage; no loading or activation."""
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import zipfile
import zlib

from . import web_release

MAX_MANIFEST = 128 * 1024


def _verify_signature(manifest, signature, key):
    # Optional for old host runtimes. Never fall back to an unsigned digest.
    try:
        from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError as exc:
        raise RuntimeError("Signed Web staging requires the cryptography Ed25519 backend") from exc
    try:
        Ed25519PublicKey.from_public_bytes(key).verify(signature, manifest)
    except InvalidSignature as exc:
        raise ValueError("Web publisher signature mismatch") from exc
    except UnsupportedAlgorithm as exc:
        raise RuntimeError("Ed25519 is unavailable; signed Web staging is disabled") from exc


def _unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate key in signed Web manifest")
    return obj


def _ordinary(path, predicate):
    mode = path.lstat()
    if (not predicate(mode.st_mode)
            or getattr(mode, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)):
        raise ValueError("Unexpected file type in Web candidate cache")
    return mode


def _prepare_store(root):
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts or root.anchor.startswith(("//", "\\\\")):
        raise ValueError("An absolute local application cache directory is required")
    store = root / "candidates"
    # The launcher owns this private cache. Do not redirect writes through links,
    # including a junction on Windows. Do not chmod or clean existing directories.
    for directory in (*reversed(store.parents), store):
        try:
            _ordinary(directory, stat.S_ISDIR)
        except FileNotFoundError:
            directory.mkdir(mode=0o700, exist_ok=True)
            _ordinary(directory, stat.S_ISDIR)
    return store


def _compare_existing(target, contents):
    _ordinary(target, stat.S_ISDIR)
    with os.scandir(target) as entries:
        names = set()
        for entry in entries:
            if entry.name not in contents:
                raise ValueError("Unexpected file in existing Web candidate")
            names.add(entry.name)
    if names != set(contents):
        raise ValueError("Incomplete existing Web candidate")
    for name, data in contents.items():
        path = target / name
        info = _ordinary(path, stat.S_ISREG)
        if info.st_nlink != 1 or info.st_size != len(data):
            raise ValueError("Conflicting or damaged immutable Web candidate")
        with path.open("rb") as stream:
            # Existing files must match all authenticated bytes, not merely a marker.
            if stream.read(len(data) + 1) != data:
                raise ValueError("Conflicting or damaged immutable Web candidate")


def stage_signed_candidate(manifest, archive, signature, *, trusted_public_key,
                           expected_version, cache_root, native_api=web_release.NATIVE_API):
    """Stage verified, inert bytes in an explicitly supplied, launcher-owned cache.

    The trusted launcher supplies an out-of-band pinned raw Ed25519 key, the
    exact version it selected and its native API. There is no enabled default
    key, UI/HTTP route, network access, extraction, or activation. A distinct
    manifest for a version cannot replace an already published candidate.
    Publication is atomically visible to cooperating readers on a local
    filesystem; this is not a power-loss durability guarantee or a security
    boundary against unrelated writers in that user's private directory.
    A future activator must independently verify before use.
    """
    if (type(manifest) is not bytes or not 0 < len(manifest) <= MAX_MANIFEST
            or type(archive) is not bytes or not 0 < len(archive) <= web_release.MAX_ARCHIVE
            or type(signature) is not bytes or len(signature) != 64
            or type(trusted_public_key) is not bytes or len(trusted_public_key) != 32):
        raise ValueError("Expected bounded release bytes, a raw signature and a pinned public key")
    if (type(expected_version) is not str or not web_release.VERSION.fullmatch(expected_version)
            or type(native_api) is not int or native_api <= 0):
        raise ValueError("An exact frontend version and native API are required")
    _verify_signature(manifest, signature, trusted_public_key)
    try:
        # Reject ambiguous manifests before using values. The release verifier
        # checks archive and individual files against this exact signed document.
        parsed = json.loads(manifest.decode("utf-8"), object_pairs_hook=_unique_keys)
        if web_release.canonical(parsed) != manifest:
            raise ValueError("Signed Web manifest is not canonical")
        if not isinstance(parsed, dict) or parsed.get("version") != expected_version:
            raise ValueError("Unexpected signed frontend version")
        web_release.verify(manifest, archive, expected_manifest_sha256=web_release.digest(manifest),
                           native_api=native_api)
    except (RecursionError, zipfile.BadZipFile, EOFError, zlib.error) as exc:
        raise ValueError("Malformed signed Web candidate") from exc

    store = _prepare_store(cache_root)
    target = store / expected_version
    contents = {"manifest.json": manifest, "manifest.sig": signature, "bundle.zip": archive}
    if os.path.lexists(target):
        _compare_existing(target, contents)
        return target

    staging = Path(tempfile.mkdtemp(prefix=".stage-", dir=str(store)))
    try:
        for name, data in contents.items():
            with (staging / name).open("xb") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
        # A published directory is always nonempty. Concurrent cooperating
        # publishers cannot overwrite it on POSIX or Windows: verify the winner.
        try:
            staging.rename(target)
        except OSError:
            if not os.path.lexists(target):
                raise
            _compare_existing(target, contents)
        return target
    finally:
        if staging.exists():
            shutil.rmtree(staging)
