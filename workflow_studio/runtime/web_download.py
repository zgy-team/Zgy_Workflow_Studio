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


def _fetch(url, limit, *, connection_factory=HTTPSConnection):
    """Bound each public request and redirect. No proxy, cookies or credentials."""
    deadline = time.monotonic() + _DEADLINE
    for hop in range(_MAX_REDIRECTS + 1):
        host, path = _target(url, hop == 0)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Official release download deadline exceeded")
        connection = connection_factory(host, timeout=min(_TIMEOUT, remaining),
                                        context=ssl.create_default_context())
        try:
            connection.request("GET", path, headers={"Accept-Encoding": "identity",
                                                       "User-Agent": "ZgyWorkflowStudio-Release"})
            with connection.getresponse() as response:
                if response.status in _REDIRECTS:
                    locations = response.headers.get_all("Location", [])
                    if hop == _MAX_REDIRECTS or len(locations) != 1:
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


def download_and_prepare(config, *, resource_version, core_version):
    """Only the caller's exact requested resource ID. Never edits pending.json."""
    if (not isinstance(config, SignedResourceConfig)
            or type(config.public_key) is not bytes or len(config.public_key) != 32
            or type(config.native_api) is not int or config.native_api != web_release.NATIVE_API):
        raise ValueError("Configured publisher and matching native API required")
    if type(resource_version) is not str or not web_release.RESOURCE_VERSION.fullmatch(resource_version):
        raise ValueError("Explicit independent Web version required")
    if type(core_version) is not str or not web_release.VERSION.fullmatch(core_version):
        raise ValueError("Exact core version required")
    manifest = _fetch(_url(resource_version, "studio-web-manifest.json"), candidate.MAX_MANIFEST)
    signature = _fetch(_url(resource_version, "studio-web-manifest.sig"), 64)
    if len(signature) != 64:
        raise ValueError("Invalid release signature length")
    candidate._verify_signature(manifest, signature, config.public_key)
    try:
        parsed = json.loads(manifest.decode("utf-8"), object_pairs_hook=candidate._unique_keys)
        if manifest != web_release.canonical(parsed):
            raise ValueError("Noncanonical release manifest")
        web_release._validate_manifest(parsed, config.native_api)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("Invalid release manifest") from exc
    if (parsed["schema"] != web_release.RESOURCE_SCHEMA or parsed["version"] != resource_version
            or parsed["core_version"] != core_version):
        raise ValueError("Release is incompatible with the selected resource/core")
    archive = _fetch(_url(resource_version, parsed["archive"]), parsed["archive_size"])
    digest = web_release.digest(manifest)
    web_release.verify(manifest, archive, expected_manifest_sha256=digest,
                       native_api=config.native_api)
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        check_html(zipped.read("index.html"), parsed)
    options = dict(cache_root=config.cache_root, expected_version=resource_version,
                   trusted_public_key=config.public_key, native_api=config.native_api)
    candidate.stage_signed_candidate(manifest, archive, signature, **options)
    candidate.prepare_signed_candidate(**options)
    return {"version": resource_version, "coreVersion": core_version,
            "kitVersion": parsed["kit_version"], "kitCommit": parsed["kit_commit"],
            "manifestSha256": digest}
