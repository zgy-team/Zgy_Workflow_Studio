"""An offline desktop preference, never a resource loader or an activation flag."""
import json
import os
import stat
import tempfile
import time

from . import web_candidate as candidate
from . import web_release


def _validate_trust(key, api, verifier=None):
    if type(key) is not bytes or len(key) != 32 or type(api) is not int or api < 1:
        raise ValueError("Pinned publisher key and positive native API required")
    candidate._validate_verifier(key, verifier)


def _verified(cache_root, version, digest, key, api, *, verifier=None):
    if type(digest) is not str or not web_release.SHA.fullmatch(digest):
        raise ValueError("An exact manifest SHA-256 is required")
    _, rows, identity, manifest = candidate._verified_payload(cache_root, version, key, api, include_manifest=True, verifier=verifier)
    if identity != digest:
        raise ValueError("Prepared version does not match the selected manifest")
    store = candidate._prepare_store(cache_root, "prepared", create=False)
    candidate._check_tree(store / version, identity, rows)
    result = {"version": version, "manifestSha256": identity, "nativeApi": api}
    if manifest["schema"] == web_release.RESOURCE_SCHEMA:
        result.update(coreVersion=manifest["core_version"], kitVersion=manifest["kit_version"],
                      kitCommit=manifest["kit_commit"])
    return result


def read_selected_version(*, cache_root, trusted_public_key, native_api=web_release.NATIVE_API, verifier=None):
    """Return a reverified selection, None if absent. A broken selection is an error."""
    _validate_trust(trusted_public_key, native_api, verifier)
    try:
        store = candidate._prepare_store(cache_root, "selection", create=False)
    except FileNotFoundError:
        return None
    path = store / "pending.json"
    # Unlike immutable bundle evidence, the preference can be atomically
    # replaced by another cooperating writer. Size and bytes must belong to
    # the *same open file*, not a path stat sampled before the replacement.
    try:
        candidate._ordinary(path, stat.S_ISREG)
    except FileNotFoundError:
        return None
    with path.open("rb") as src:
        info = os.fstat(src.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink not in (0, 1)
                or not 0 < info.st_size <= 1024):
            raise ValueError("Invalid desktop selection file type, size or link count")
        raw = src.read(1025)
        if len(raw) != info.st_size:
            raise ValueError("Desktop frontend selection changed during read")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=candidate._unique_keys)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("Invalid desktop frontend selection") from exc
    if (not isinstance(data, dict) or type(data.get("schema")) is not int
            or data["schema"] not in (1, 2)):
        raise ValueError("Invalid desktop frontend selection schema")
    fields = {"schema", "version", "nativeApi", "manifestSha256"}
    if data["schema"] == 2:
        fields |= {"coreVersion", "kitVersion", "kitCommit"}
    if (set(data) != fields or type(data["nativeApi"]) is not int or data["nativeApi"] != native_api
            or web_release.canonical(data) != raw):
        raise ValueError("Invalid or incompatible desktop frontend selection")
    checked = _verified(cache_root, data["version"], data["manifestSha256"], trusted_public_key, native_api, verifier=verifier)
    # Prevent relabeling resource/core/Kit or using a legacy selection schema
    # to drop signed identity fields. Identity is always read from the bundle.
    expected = dict(checked, schema=2 if "coreVersion" in checked else 1)
    if data != expected:
        raise ValueError("Desktop selection identity differs from authenticated resources")
    return checked


def _publish_pending(tmp, target):
    """Retry only Windows sharing/access errors during the final atomic swap.

    An ordinary open reader on Windows can deny delete-sharing briefly.
    Never remove the destination or retry a write, fsync, verification, or
    other failure. Permanent permission failures propagate unchanged.
    """
    delays = (0.01, 0.02, 0.04, 0.08, 0.16)
    for attempt in range(len(delays) + 1):
        try:
            os.replace(tmp, target)
            return
        except PermissionError as exc:
            if (getattr(exc, "winerror", None) not in (5, 32, 33)
                    or attempt == len(delays)):
                raise
            time.sleep(delays[attempt])


def select_prepared_version(*, cache_root, expected_version, expected_manifest_sha256,
                            trusted_public_key, native_api=web_release.NATIVE_API, expected_core_version=None, verifier=None):
    """Record an exact pending preference; cooperating writers use last publication wins.

    Only an already prepared bundle is eligible. Verify the current selection too
    so a broken preference is never silently replaced. No route, path, execution,
    or permission to activate is returned. This local cache is launcher-owned.
    """
    _validate_trust(trusted_public_key, native_api, verifier)
    chosen = _verified(cache_root, expected_version, expected_manifest_sha256, trusted_public_key, native_api, verifier=verifier)
    if ("coreVersion" in chosen or expected_core_version is not None) and (
            type(expected_core_version) is not str or not web_release.VERSION.fullmatch(expected_core_version)
            or chosen.get("coreVersion", chosen["version"]) != expected_core_version):
        raise ValueError("Selected Web resource does not match the expected core version")
    old = read_selected_version(cache_root=cache_root, trusted_public_key=trusted_public_key, native_api=native_api, verifier=verifier)
    if chosen == old:
        return chosen
    store = candidate._prepare_store(cache_root, "selection")
    fd, tmp = tempfile.mkstemp(prefix=".pending-", dir=str(store))
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(web_release.canonical(dict(chosen, schema=2 if "coreVersion" in chosen else 1)))
            out.flush()
            os.fsync(out.fileno())
        _publish_pending(tmp, store / "pending.json")
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)
    return chosen
