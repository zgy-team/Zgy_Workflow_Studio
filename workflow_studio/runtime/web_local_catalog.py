"""Bounded read-only directory of independently authenticated local Web bundles."""
import os

from . import web_candidate as candidate, web_release, web_selection
from .web_resource_snapshot import SignedResourceConfig

MAX_SCAN = 128
MAX_RETURN = 8


def _validate(config, core_version):
    if (type(config) is not SignedResourceConfig or type(config.public_key) is not bytes
            or len(config.public_key) != 32 or type(config.native_api) is not int
            or config.native_api != web_release.NATIVE_API):
        raise ValueError("Fixed publisher and matching native API required")
    candidate._validate_verifier(config.public_key, config.verifier)
    if type(core_version) is not str or not web_release.VERSION.fullmatch(core_version):
        raise ValueError("Exact local core required")


def list_prepared_resources(config, *, core_version):
    """Inspect a fixed store; never fetch, create files, or activate anything."""
    _validate(config, core_version)

    def result(state, entries=(), truncated=False):
        return dict(state=state, entries=list(entries), truncated=truncated)

    try:
        store = candidate._prepare_store(config.cache_root, "prepared", create=False)
    except FileNotFoundError:
        return result("checked")
    except (OSError, ValueError):
        return result("catalog_unavailable")
    ids = []
    try:
        with os.scandir(store) as items:
            for count, item in enumerate(items, 1):
                if count > MAX_SCAN:
                    # Enumeration order must not decide which versions are listed.
                    return result("catalog_over_limit", truncated=True)
                if web_release.RESOURCE_VERSION.fullmatch(item.name):
                    ids.append(item.name)
    except (OSError, ValueError):
        return result("catalog_unavailable")
    ids.sort(key=lambda name: int(name.split("-")[1]), reverse=True)
    entries = []
    for version in ids[:MAX_RETURN]:
        row = dict(version=version, state="local_unverified", prepared=False)
        try:
            _, files, digest, manifest = candidate._verified_payload(
                config.cache_root, version, config.public_key, config.native_api,
                include_manifest=True, verifier=config.verifier)
            if manifest["schema"] != web_release.RESOURCE_SCHEMA:
                raise ValueError("Independent resource required")
            candidate._check_tree(store / version, digest, files)
            row.update(state=("verified_compatible_local" if manifest["core_version"] == core_version
                              else "verified_incompatible_core"), prepared=True,
                       manifestSha256=digest, coreVersion=manifest["core_version"],
                       kitVersion=manifest["kit_version"], kitCommit=manifest["kit_commit"],
                       nativeApi=manifest["native_api"], archiveSize=manifest["archive_size"])
        except (OSError, ValueError, RuntimeError, RecursionError):
            # Never expose paths, exception details or unverified identity data.
            pass
        entries.append(row)
    return result("checked", entries, len(ids) > MAX_RETURN)


def select_local_resource(config, *, resource_version, manifest_sha256, core_version):
    """Explicit next-start preference, independently reverified at selection."""
    _validate(config, core_version)
    if type(resource_version) is not str or not web_release.RESOURCE_VERSION.fullmatch(resource_version):
        raise ValueError("Explicit independent resource required")
    return web_selection.select_prepared_version(
        cache_root=config.cache_root, expected_version=resource_version,
        expected_manifest_sha256=manifest_sha256, expected_core_version=core_version,
        trusted_public_key=config.public_key, native_api=config.native_api, verifier=config.verifier)
