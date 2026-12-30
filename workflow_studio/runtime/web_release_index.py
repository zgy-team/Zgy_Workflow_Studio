"""Bounded official release discovery: publisher declarations, never installation.

GitHub release metadata is an unauthenticated discovery hint, not a source of
identity, core compatibility or trust. Each candidate is separately signed by
the fixed publisher. This index never retrieves ZIPs, writes cache, or selects.
"""
from copy import deepcopy
from http.client import HTTPException
import json
import time
from threading import Lock

from . import web_download as download, web_candidate, web_release

_INDEX_LIMIT = 1024 * 1024
_LIST_LIMIT = 20
_CANDIDATE_LIMIT = 6
_INDEX_TTL = 60
_INDEX_DEADLINE = 45


def _hints(raw):
    if type(raw) is not bytes or not 0 < len(raw) <= _INDEX_LIMIT:
        raise ValueError("Invalid release index bytes")
    entries = json.loads(raw.decode("utf-8"), object_pairs_hook=web_candidate._unique_keys)
    if not isinstance(entries, list) or len(entries) > _LIST_LIMIT:
        raise ValueError("Unexpected official release index shape")
    found = set()
    for row in entries:
        if (not isinstance(row, dict) or type(row.get("tag_name")) is not str
                or not 0 < len(row["tag_name"]) <= 128
                or type(row.get("draft")) is not bool or type(row.get("prerelease")) is not bool):
            raise ValueError("Unexpected release metadata shape")
        version = row["tag_name"]
        # Ignore all caller/publisher-supplied URLs, asset names, notes, IDs
        # and dates. Only the portable stable resource tag can initiate lookup.
        if row["draft"] or row["prerelease"] or not web_release.RESOURCE_VERSION.fullmatch(version):
            continue
        if version in found:
            raise ValueError("Ambiguous duplicate Web release metadata")
        found.add(version)
    versions = sorted(found, key=lambda v: int(v.split("-")[1]), reverse=True)
    return versions[:_CANDIDATE_LIMIT], len(entries) == _LIST_LIMIT or len(versions) > _CANDIDATE_LIMIT


def _inspect(config, core_version):
    deadline = time.monotonic() + _INDEX_DEADLINE
    try:
        listing = download._fetch(download._INDEX_URL, _INDEX_LIMIT, index=True, deadline=deadline)
        versions, truncated = _hints(listing)
    except (ValueError, OSError, HTTPException, RuntimeError, RecursionError):
        return {"state": "index_unavailable", "entries": [], "truncated": False}
    entries = []
    for version in versions:
        entry = {"resourceVersion": version, "state": "unverified"}
        if time.monotonic() < deadline:
            try:
                manifest, _, declaration = download.read_signed_manifest(
                    config, resource_version=version, deadline=deadline)
                state = ("verified_incompatible_api" if declaration["native_api"] != config.native_api
                         else "verified_incompatible_core" if declaration["core_version"] != core_version
                         else "verified_compatible_manifest")
                entry.update(state=state, manifestSha256=web_release.digest(manifest),
                             coreVersion=declaration["core_version"], nativeApi=declaration["native_api"],
                             kitVersion=declaration["kit_version"], kitCommit=declaration["kit_commit"],
                             archiveSize=declaration["archive_size"])
            except (ValueError, OSError, HTTPException, RuntimeError, RecursionError):
                pass
        else:
            truncated = True
        entries.append(entry)
    return {"state": "checked", "entries": entries, "truncated": truncated}


class OfficialReleaseIndex:
    """Transient per-publisher/core cache, bounded and never returned stale.

    Only compatible *manifest* entries may be considered for explicit prepare.
    Even those must be independently reverified and pinned to the same digest
    before downloading bytes, staging, or offering selection. Caller owns the
    trusted configuration. No input resource URL/key is accepted by read().
    """
    def __init__(self, config, *, core_version):
        download._validate_config(config)
        if type(core_version) is not str or not web_release.VERSION.fullmatch(core_version):
            raise ValueError("Exact core version required")
        self._config = config
        self._core = core_version
        self._lock = Lock()
        self._value = None
        self._expires = 0

    def read(self, *, force=False):
        if type(force) is not bool:
            raise ValueError("Explicit refresh flag required")
        with self._lock:
            now = time.monotonic()
            if force or self._value is None or now >= self._expires:
                # Invalidate before any network attempt, not after success.
                self._value = None
                self._expires = 0
                result = _inspect(self._config, self._core)
                self._value = result
                # Do not advertise a cached network failure as usable; caller
                # must explicitly check again. No cached result survives TTL.
                self._expires = time.monotonic() + _INDEX_TTL if result["state"] == "checked" else 0
            value = deepcopy(self._value)
            value["validForSeconds"] = max(0, min(_INDEX_TTL, int(self._expires - time.monotonic())))
            return value
