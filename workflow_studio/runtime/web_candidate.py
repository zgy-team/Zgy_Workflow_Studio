"""Offline publisher-authenticated Web candidate storage; no loading or activation."""
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import zipfile
import zlib
from typing import Callable

from . import web_release

MAX_MANIFEST = 128 * 1024


@dataclass(frozen=True)
class NativeManifestVerifier:
    """Explicit trusted native-parent exchange, never deserialized from a request.

    Transport validates the private parent's framing, session/request binding
    and obtains the exact reply. The runtime rechecks its digest and literal
    boolean before trusting the manifest. A failure never falls back to import.
    """
    public_key: bytes
    exchange: Callable[[bytes, bytes], dict]

    def __post_init__(self):
        if type(self.public_key) is not bytes or len(self.public_key) != 32 or not callable(self.exchange):
            raise ValueError("Fixed native publisher key and exchange required")


def _validate_verifier(key, verifier):
    if verifier is not None and (type(verifier) is not NativeManifestVerifier
                                 or type(key) is not bytes or len(key) != 32
                                 or verifier.public_key != key):
        raise ValueError("Native verifier does not belong to this pinned publisher")


def _verify_signature(manifest, signature, key, *, verifier=None):
    if (type(manifest) is not bytes or not 0 < len(manifest) <= MAX_MANIFEST
            or type(signature) is not bytes or len(signature) != 64
            or type(key) is not bytes or len(key) != 32):
        raise ValueError("Expected bounded manifest, raw signature and pinned public key")
    _validate_verifier(key, verifier)
    if verifier is not None:
        try:
            reply = verifier.exchange(manifest, signature)
        except Exception as exc:
            # Private IPC failure is not permission to try another verifier
            # or expose pipe diagnostics to the untrusted resource/UI.
            raise RuntimeError("Native publisher verification unavailable") from exc
        if (type(reply) is not dict or set(reply) != {"manifestSha256", "verified"}
                or type(reply["manifestSha256"]) is not str
                or reply["manifestSha256"] != web_release.digest(manifest)
                or type(reply["verified"]) is not bool):
            raise ValueError("Invalid native publisher signature reply")
        if not reply["verified"]:
            raise ValueError("Web publisher signature mismatch")
        return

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


def _prepare_store(root, name="candidates", create=True):
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts or root.anchor.startswith(("//", "\\\\")):
        raise ValueError("An absolute local application cache directory is required")
    store = root / name
    # The launcher owns this private cache. Do not redirect writes through links,
    # including a junction on Windows. Do not chmod or clean existing directories.
    for directory in (*reversed(store.parents), store):
        try:
            _ordinary(directory, stat.S_ISDIR)
        except FileNotFoundError:
            if not create:
                raise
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


def _authenticate(manifest, archive, signature, trusted_public_key, expected_version, native_api, *, verifier=None):
    if (type(manifest) is not bytes or not 0 < len(manifest) <= MAX_MANIFEST
            or type(archive) is not bytes or not 0 < len(archive) <= web_release.MAX_ARCHIVE
            or type(signature) is not bytes or len(signature) != 64
            or type(trusted_public_key) is not bytes or len(trusted_public_key) != 32):
        raise ValueError("Expected bounded release bytes, a raw signature and a pinned public key")
    if (type(expected_version) is not str or not web_release.valid_resource_version(expected_version)
            or type(native_api) is not int or native_api <= 0):
        raise ValueError("An exact frontend version and native API are required")
    _verify_signature(manifest, signature, trusted_public_key, verifier=verifier)
    try:
        # Reject ambiguous manifests before using values. The release verifier
        # checks archive and individual files against this exact signed document.
        parsed = json.loads(manifest.decode("utf-8"), object_pairs_hook=_unique_keys)
        if web_release.canonical(parsed) != manifest:
            raise ValueError("Signed Web manifest is not canonical")
        if not isinstance(parsed, dict) or parsed.get("version") != expected_version:
            raise ValueError("Unexpected signed frontend version")
        return web_release.verify(manifest, archive, expected_manifest_sha256=web_release.digest(manifest),
                           native_api=native_api)
    except (RecursionError, zipfile.BadZipFile, EOFError, zlib.error) as exc:
        raise ValueError("Malformed signed Web candidate") from exc


def stage_signed_candidate(manifest, archive, signature, *, trusted_public_key,
                           expected_version, cache_root, native_api=web_release.NATIVE_API, verifier=None):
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
    _authenticate(manifest, archive, signature, trusted_public_key, expected_version, native_api, verifier=verifier)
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


def _names(folder, expected):
    """Check only expected direct children, including directory spelling on Windows."""
    _ordinary(folder, stat.S_ISDIR)
    seen = set()
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.name not in expected:
                raise ValueError("Unexpected entry in immutable Web resources")
            seen.add(entry.name)
    if seen != set(expected):
        raise ValueError("Incomplete immutable Web resources")


def _bounded_file(path, limit):
    info = _ordinary(path, stat.S_ISREG)
    if info.st_nlink != 1 or not 0 < info.st_size <= limit:
        raise ValueError("Invalid cached Web resource size or link count")
    with path.open("rb") as stream:
        data = stream.read(info.st_size + 1)
    if len(data) != info.st_size:
        raise ValueError("Cached Web resource changed during read")
    return data


def _check_tree(version_dir, identity, rows):
    _names(version_dir, {identity})
    folder = version_dir / identity
    _names(folder, {"assets"} | {row["path"] for row in rows if "/" not in row["path"]})
    _names(folder / "assets", {row["path"].split("/")[1] for row in rows if "/" in row["path"]})
    for row in rows:
        data = _bounded_file(folder / row["path"], row["size"])
        if len(data) != row["size"] or web_release.digest(data) != row["sha256"]:
            raise ValueError("Prepared Web resource no longer matches the signed manifest")
    return folder


def _verified_payload(cache_root, expected_version, trusted_public_key, native_api, *, include_manifest=False, verifier=None):
    if type(expected_version) is not str or not web_release.valid_resource_version(expected_version):
        raise ValueError("An exact frontend version is required")
    candidate = _prepare_store(cache_root, create=False) / expected_version
    _names(candidate, {"manifest.json", "manifest.sig", "bundle.zip"})
    manifest = _bounded_file(candidate / "manifest.json", MAX_MANIFEST)
    signature = _bounded_file(candidate / "manifest.sig", 64)
    archive = _bounded_file(candidate / "bundle.zip", web_release.MAX_ARCHIVE)
    verified = _authenticate(manifest, archive, signature, trusted_public_key,
                             expected_version, native_api, verifier=verifier)
    rows = verified["files"]
    # Accept the same portable file names on all hosts. Windows special device
    # names (including e.g. AUX.backup.js) are not ordinary filesystem assets.
    for row in rows:
        stem = row["path"].rsplit("/", 1)[-1].split(".", 1)[0].upper()
        if stem in {"CON", "PRN", "AUX", "NUL"} or (
                len(stem) == 4 and stem[:3] in {"COM", "LPT"} and stem[3] in "123456789"):
            raise ValueError("Reserved Web resource file name")
    identity = web_release.digest(manifest)
    if include_manifest:
        return archive, rows, identity, verified
    return archive, rows, identity


def prepare_signed_candidate(*, cache_root, expected_version, trusted_public_key,
                             native_api=web_release.NATIVE_API, verifier=None):
    """Re-verify a staged bundle and atomically prepare its files without activating it.

    The caller owns a private local cache. An existing version may never be
    replaced: repeated calls check its full digest-pinned directory and bytes.
    The returned path is not permission to execute its contents.
    """
    archive, rows, identity = _verified_payload(
        cache_root, expected_version, trusted_public_key, native_api, verifier=verifier)
    store = _prepare_store(cache_root, "prepared")
    target = store / expected_version
    if os.path.lexists(target):
        return _check_tree(target, identity, rows)

    staging = Path(tempfile.mkdtemp(prefix=".prepare-", dir=str(store)))
    try:
        folder = staging / identity
        folder.mkdir(mode=0o700)
        (folder / "assets").mkdir(mode=0o700)
        # Only construct destination paths from the authenticated allowlist;
        # never extract using ZIP paths, attributes, timestamps or permissions.
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            for row in rows:
                with zipped.open(row["path"]) as src:
                    data = src.read(row["size"] + 1)
                if len(data) != row["size"] or web_release.digest(data) != row["sha256"]:
                    raise ValueError("Prepared asset integrity mismatch")
                with (folder / row["path"]).open("xb") as out:
                    out.write(data)
                    out.flush()
                    os.fsync(out.fileno())
        _check_tree(staging, identity, rows)
        try:
            staging.rename(target)
        except OSError:
            if not os.path.lexists(target):
                raise
            return _check_tree(target, identity, rows)
        return target / identity
    finally:
        if staging.exists():
            shutil.rmtree(staging)
