"""Explicit official-release downloader, data only. No selection or activation."""
from http.client import HTTPSConnection
import io
import json
import re
import ssl
import time
from urllib.parse import urlsplit
import zipfile

from . import web_candidate as candidate, web_release
from .web_resource_snapshot import SignedResourceConfig
from .web_identity import check_html

_ORIGIN = "github.com"
_ASSET_HOSTS = {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}
_PREFIX = "/zgy-team/Zgy_Workflow_Studio/releases/download/"
_REDIRECTS = (301, 302, 303, 307, 308)
_MAX_REDIRECTS = 3
_TIMEOUT = 5
_DEADLINE = 45
_INDEX_PATH = "/repos/zgy-team/Zgy_Workflow_Studio/releases?per_page=20&page=1"
_INDEX_URL = "https://api.github.com" + _INDEX_PATH


def _url(version, asset):
    return "https://" + _ORIGIN + _PREFIX + version + "/" + asset


def _target(url, initial):
    if not isinstance(url, str) or not 0 < len(url) <= 8192 or any(ord(c) < 33 or ord(c) > 126 for c in url):
        raise ValueError("Invalid official release URL")
    split = urlsplit(url)
    hosts = {_ORIGIN} if initial else _ASSET_HOSTS
    if (split.scheme != "https" or split.hostname not in hosts
            or split.netloc != split.hostname or split.fragment
            or not split.path.startswith("/") or split.path.startswith("//")
            or "\\" in url):
        raise ValueError("Unexpected official release origin")
    if initial and (not split.path.startswith(_PREFIX) or split.query):
        raise ValueError("Unexpected release asset path")
    return split.hostname, split.path + ("?" + split.query if split.query else "")


def _fetch(url, limit, *, connection_factory=HTTPSConnection, index=False, deadline=None):
    """Bound each public request and redirect. No proxy, cookies or credentials."""
    local_deadline = time.monotonic() + _DEADLINE
    deadline = min(local_deadline, deadline) if deadline is not None else local_deadline
    if index and url != _INDEX_URL:
        raise ValueError("Unexpected official release index URL")
    for hop in range(1 if index else _MAX_REDIRECTS + 1):
        host, path = ("api.github.com", _INDEX_PATH) if index else _target(url, hop == 0)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Official release download deadline exceeded")
        connection = connection_factory(host, timeout=min(_TIMEOUT, remaining),
                                        context=ssl.create_default_context())
        try:
            headers = {"Accept-Encoding": "identity", "User-Agent": "ZgyWorkflowStudio-Release"}
            if index:
                headers["Accept"] = "application/vnd.github+json"
            connection.request("GET", path, headers=headers)
            with connection.getresponse() as response:
                if response.status in _REDIRECTS:
                    locations = response.headers.get_all("Location", [])
                    if index or hop == _MAX_REDIRECTS or len(locations) != 1:
                        raise ValueError("Unexpected release redirect")
                    url = locations[0]
                    continue
                if response.status != 200:
                    raise ValueError("Official release asset unavailable (HTTP %s)" % response.status)
                encodings = response.headers.get_all("Content-Encoding", [])
                if encodings and encodings != ["identity"]:
                    raise ValueError("Unexpected release response encoding")
                lengths = response.headers.get_all("Content-Length", [])
                transfers = response.headers.get_all("Transfer-Encoding", [])
                if transfers and (lengths or len(transfers) != 1 or transfers[0].lower() != "chunked"):
                    raise ValueError("Unexpected release response framing")
                if lengths and (len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,12}", lengths[0])
                                or not 0 < int(lengths[0]) <= limit):
                    raise ValueError("Release asset exceeds its signed size limit")
                output = bytearray()
                while True:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Official release download deadline exceeded")
                    block = response.read1(min(65536, limit + 1 - len(output)))
                    if not block:
                        break
                    output.extend(block)
                    if len(output) > limit:
                        raise ValueError("Release asset exceeds its size limit")
                if not output or (lengths and len(output) != int(lengths[0])):
                    raise ValueError("Incomplete release asset")
                return bytes(output)
        finally:
            connection.close()
    raise ValueError("Release redirect limit exceeded")


def _validate_config(config):
    if (not isinstance(config, SignedResourceConfig)
            or type(config.public_key) is not bytes or len(config.public_key) != 32
            or type(config.native_api) is not int or config.native_api != web_release.NATIVE_API):
        raise ValueError("Configured publisher and matching native API required")
    candidate._validate_verifier(config.public_key, config.verifier)


def read_signed_manifest(config, *, resource_version, deadline=None):
    """Authenticate only the declaration; NOT proof of any downloaded ZIP."""
    _validate_config(config)
    if type(resource_version) is not str or not web_release.RESOURCE_VERSION.fullmatch(resource_version):
        raise ValueError("Explicit independent Web version required")
    extra = {} if deadline is None else {"deadline": deadline}
    manifest = _fetch(_url(resource_version, "studio-web-manifest.json"), candidate.MAX_MANIFEST, **extra)
    signature = _fetch(_url(resource_version, "studio-web-manifest.sig"), 64, **extra)
    if type(manifest) is not bytes or not 0 < len(manifest) <= candidate.MAX_MANIFEST or type(signature) is not bytes or len(signature) != 64:
        raise ValueError("Invalid release manifest or signature length")
    candidate._verify_signature(manifest, signature, config.public_key, verifier=config.verifier)
    try:
        parsed = json.loads(manifest.decode("utf-8"), object_pairs_hook=candidate._unique_keys)
        if manifest != web_release.canonical(parsed):
            raise ValueError("Noncanonical release manifest")
        # Validate the signed declaration against its own exact API, then let
        # the index report incompatibility without confusing it with forgery.
        if (not isinstance(parsed, dict) or type(parsed.get("native_api")) is not int
                or not 1 <= parsed["native_api"] <= 65535):
            raise ValueError("Invalid release native API")
        web_release._validate_manifest(parsed, parsed["native_api"])
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("Invalid release manifest") from exc
    if parsed["schema"] != web_release.RESOURCE_SCHEMA or parsed["version"] != resource_version:
        raise ValueError("Release is incompatible with the selected resource")
    # Match prepare's portable filename restriction even when only the
    # signed declaration is inspected; avoid offering an impossible package.
    for row in parsed["files"]:
        stem = row["path"].rsplit("/", 1)[-1].split(".", 1)[0].upper()
        if stem in {"CON", "PRN", "AUX", "NUL"} or (
                len(stem) == 4 and stem[:3] in {"COM", "LPT"} and stem[3] in "123456789"):
            raise ValueError("Reserved Web resource file name")
    return manifest, signature, parsed


def download_and_prepare(config, *, resource_version, core_version, expected_manifest_sha256=None):
    """Only the exact requested resource ID and optional previously observed digest."""
    _validate_config(config)
    if type(core_version) is not str or not web_release.VERSION.fullmatch(core_version):
        raise ValueError("Exact core version required")
    if expected_manifest_sha256 is not None and (type(expected_manifest_sha256) is not str
            or not web_release.SHA.fullmatch(expected_manifest_sha256)):
        raise ValueError("Exact indexed manifest SHA-256 required")
    manifest, signature, parsed = read_signed_manifest(config, resource_version=resource_version)
    digest = web_release.digest(manifest)
    if expected_manifest_sha256 is not None and digest != expected_manifest_sha256:
        raise ValueError("Signed manifest changed since release check")
    if parsed["native_api"] != config.native_api or parsed["core_version"] != core_version:
        raise ValueError("Release is incompatible with the selected resource/core")
    archive = _fetch(_url(resource_version, parsed["archive"]), parsed["archive_size"])
    web_release.verify(manifest, archive, expected_manifest_sha256=digest,
                       native_api=config.native_api)
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        check_html(zipped.read("index.html"), parsed)
    options = dict(cache_root=config.cache_root, expected_version=resource_version,
                   trusted_public_key=config.public_key, native_api=config.native_api, verifier=config.verifier)
    candidate.stage_signed_candidate(manifest, archive, signature, **options)
    candidate.prepare_signed_candidate(**options)
    return {"version": resource_version, "coreVersion": core_version,
            "kitVersion": parsed["kit_version"], "kitCommit": parsed["kit_commit"],
            "manifestSha256": digest}
