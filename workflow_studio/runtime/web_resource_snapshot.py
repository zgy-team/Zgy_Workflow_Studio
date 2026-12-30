"""Launcher-only, read-only serving snapshot of an authenticated selected bundle."""
from dataclasses import dataclass
from html.parser import HTMLParser
import io
import re
from types import MappingProxyType
import zipfile

from . import web_candidate as candidate, web_release
from .web_selection import read_selected_version


@dataclass(frozen=True)
class SignedResourceConfig:
    cache_root: object
    public_key: bytes
    native_api: int = web_release.NATIVE_API


@dataclass(frozen=True)
class ResourceSnapshot:
    version: str
    kit_version: str
    manifest_sha256: str
    files: object


class _Identity(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.head = False
        self.started = self.closed = 0
        self.identities = {}
        self.references = []

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.started += 1
            self.head = True
        fields = dict(attrs)
        if tag == "base":
            raise ValueError("Base URLs are not supported")
        if tag in ("script", "link"):
            ref = fields.get("src" if tag == "script" else "href")
            if (len(fields) != len(attrs) or not isinstance(ref, str)
                    or not ref.startswith("./") or not web_release.ASSET.fullmatch(ref[2:])):
                raise ValueError("Resource reference is not a local build asset")
            self.references.append(ref[2:])
        if tag != "meta":
            return
        if any(key == "http-equiv" and value and value.lower().strip() == "refresh" for key, value in attrs):
            raise ValueError("Publisher HTML refresh is not supported")
        names = [value for key, value in attrs if key == "name" and value]
        if not any(name.lower().startswith("studio-") for name in names):
            return
        if len(attrs) != len(fields) or len(names) != 1:
            raise ValueError("Ambiguous Studio identity")
        name = names[0]
        if (not self.head or name not in {
                "studio-product-version", "studio-ui-kit-version", "studio-ui-kit-commit"}
                or name in self.identities or set(fields) != {"name", "content"}):
            raise ValueError("Unexpected Studio identity")
        self.identities[name] = fields["content"]

    def handle_endtag(self, tag):
        if tag == "head":
            self.closed += 1
            self.head = False


def _check_html(data, manifest):
    text = data.decode("utf-8")
    parser = _Identity()
    parser.feed(text)
    parser.close()
    # The HTTP host inserts its own session/core tags at the actual canonical
    # head end. A second apparent close in a comment/script is not accepted.
    if (parser.started != 1 or parser.closed != 1 or text.count("</head>") != 1
            or len(re.findall(r"</head\s*>", text, flags=re.I)) != 1):
        raise ValueError("Invalid Studio document head")
    expected = {
        "studio-product-version": manifest["version"],
        "studio-ui-kit-version": manifest["kit_version"],
    }
    for name, value in expected.items():
        if parser.identities.get(name) != value or (
                '<meta name="' + name + '" content="' + value + '">' not in text):
            raise ValueError("Signed Studio build identity mismatch")
    declared = {row["path"] for row in manifest["files"]}
    if not all(ref in declared for ref in parser.references):
        raise ValueError("HTML references an undeclared resource")
    commit = parser.identities.get("studio-ui-kit-commit")
    if not isinstance(commit, str) or not web_release.COMMIT.fullmatch(commit):
        raise ValueError("Missing UI Kit build commit")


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
                                     native_api=config.native_api)
    if selected is None:
        return None
    if selected["version"] != core_version:
        raise ValueError("Selected Web build cannot use this core")
    archive, rows, digest = candidate._verified_payload(
        config.cache_root, core_version, config.public_key, config.native_api)
    if digest != selected["manifestSha256"]:
        raise ValueError("Selected Web identity changed")
    store = candidate._prepare_store(config.cache_root, "prepared", create=False)
    candidate._check_tree(store / core_version, digest, rows)
    # Require the exact authenticated manifest digest again. This binds the
    # HTML Kit identity to the same signed manifest without trusting cache paths.
    path = candidate._prepare_store(config.cache_root, create=False) / core_version / "manifest.json"
    manifest_bytes = candidate._bounded_file(path, candidate.MAX_MANIFEST)
    manifest = web_release.verify(manifest_bytes, archive,
                                  expected_manifest_sha256=digest, native_api=config.native_api)
    files = {}
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        for row in rows:
            with zipped.open(row["path"]) as src:
                data = src.read(row["size"] + 1)
            if len(data) != row["size"] or web_release.digest(data) != row["sha256"]:
                raise ValueError("Web resource snapshot integrity mismatch")
            files[row["path"]] = data
    _check_html(files["index.html"], manifest)
    return ResourceSnapshot(core_version, manifest["kit_version"], digest, MappingProxyType(files))
