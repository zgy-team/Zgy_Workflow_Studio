"""Launcher-only, read-only serving snapshot of an authenticated selected bundle."""
from dataclasses import dataclass
import io
from types import MappingProxyType
from typing import Optional
import zipfile

from . import web_candidate as candidate, web_release
from .web_selection import read_selected_version
from .web_identity import check_html


@dataclass(frozen=True)
class SignedResourceConfig:
    cache_root: object
    public_key: bytes
    native_api: int = web_release.NATIVE_API
    verifier: Optional[candidate.NativeManifestVerifier] = None


@dataclass(frozen=True)
class ResourceSnapshot:
    version: str
    kit_version: str
    manifest_sha256: str
    files: object
    resource_version: str = ""
    kit_commit: str = ""


def load_selected_snapshot(config, *, core_version):
    """Return None or immutable verified bytes; never write a selection or cache.

    Config must come from the trusted launcher, not HTTP/browser arguments.
    The private cache is checked, but served bytes are from the authenticated
    in-memory archive, not from a previously verified mutable file path.
    """
    if not isinstance(config, SignedResourceConfig):
        raise TypeError("Explicit launcher resource configuration required")
    if type(config.native_api) is not int or config.native_api != web_release.NATIVE_API:
        raise ValueError("Selected Web native API must match this runtime")
    if not isinstance(core_version, str) or not web_release.VERSION.fullmatch(core_version):
        raise ValueError("Exact core version required")
    selected = read_selected_version(cache_root=config.cache_root,
                                     trusted_public_key=config.public_key,
                                     native_api=config.native_api, verifier=config.verifier)
    if selected is None:
        return None
    if selected.get("coreVersion", selected["version"]) != core_version:
        raise ValueError("Selected Web build cannot use this core")
    resource_version = selected["version"]
    archive, rows, digest, manifest = candidate._verified_payload(
        config.cache_root, resource_version, config.public_key, config.native_api, include_manifest=True, verifier=config.verifier)
    if digest != selected["manifestSha256"]:
        raise ValueError("Selected Web identity changed")
    store = candidate._prepare_store(config.cache_root, "prepared", create=False)
    candidate._check_tree(store / resource_version, digest, rows)
    # The manifest in memory belongs to the exact authenticated archive and
    # selected digest, not an independently reread mutable manifest file.
    if web_release.core_version(manifest) != core_version:
        raise ValueError("Signed resource requires another exact core")
    files = {}
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        for row in rows:
            with zipped.open(row["path"]) as src:
                data = src.read(row["size"] + 1)
            if len(data) != row["size"] or web_release.digest(data) != row["sha256"]:
                raise ValueError("Web resource snapshot integrity mismatch")
            files[row["path"]] = data
    kit_commit = check_html(files["index.html"], manifest)
    return ResourceSnapshot(core_version, manifest["kit_version"], digest, MappingProxyType(files),
                            resource_version, kit_commit)
