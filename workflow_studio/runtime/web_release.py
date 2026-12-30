"""Build and verify a data-only Web frontend bundle. Never loads or executes it."""
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import zipfile

SCHEMA = 1
RESOURCE_SCHEMA = 2
NATIVE_API = 1
MAX_ARCHIVE = 16 * 1024 * 1024
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_FILES = 128
VERSION = re.compile(r"0\.1\.(?:0|[1-9][0-9]{0,5})-dev\Z")
RESOURCE_VERSION = re.compile(r"web-[1-9][0-9]{0,8}\Z")
KIT_VERSION = re.compile(r"1\.(?:0|[1-9][0-9]{0,3})\.(?:0|[1-9][0-9]{0,3})\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
ASSET = re.compile(r"assets/[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\.(?:js|css|svg|png|woff2)\Z")
ROOT_FILES = {"index.html", "UI-KIT-LICENSE.txt", "UI-KIT-NOTICE.txt", "VUE-LICENSE.txt"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode("utf8")


def valid_path(name):
    return isinstance(name, str) and (name in ROOT_FILES or ASSET.fullmatch(name) is not None)


def valid_resource_version(value):
    """Recognize disjoint legacy product-version IDs and standalone resources."""
    return type(value) is str and (VERSION.fullmatch(value) or RESOURCE_VERSION.fullmatch(value)) is not None


def core_version(manifest):
    return manifest["core_version"] if manifest["schema"] == RESOURCE_SCHEMA else manifest["version"]


def _validate_manifest(m, native_api):
    keys = {"schema", "native_api", "version", "kit_version", "commit", "archive", "archive_size", "archive_sha256", "files"}
    if not isinstance(m, dict) or type(m.get("schema")) is not int or m["schema"] not in (SCHEMA, RESOURCE_SCHEMA):
        raise ValueError("Invalid Web manifest schema")
    v2 = m["schema"] == RESOURCE_SCHEMA
    if set(m) != keys | ({"core_version", "kit_commit"} if v2 else set()):
        raise ValueError("Invalid Web manifest shape")
    if type(m["native_api"]) is not int or m["native_api"] != native_api:
        raise ValueError("Incompatible Web/native protocol")
    if not isinstance(m["version"], str) or not (RESOURCE_VERSION if v2 else VERSION).fullmatch(m["version"]):
        raise ValueError("Invalid frontend version")
    if v2 and (type(m["core_version"]) is not str or not VERSION.fullmatch(m["core_version"])
               or type(m["kit_commit"]) is not str or not COMMIT.fullmatch(m["kit_commit"])):
        raise ValueError("Invalid core or UI Kit source identity")
    if not isinstance(m["kit_version"], str) or not KIT_VERSION.fullmatch(m["kit_version"]):
        raise ValueError("Invalid UI Kit version")
    if not isinstance(m["commit"], str) or not COMMIT.fullmatch(m["commit"]):
        raise ValueError("Invalid build commit")
    if m["archive"] != "studio-web-" + m["version"] + ".zip":
        raise ValueError("Unexpected Web archive name")
    if type(m["archive_size"]) is not int or not 0 < m["archive_size"] <= MAX_ARCHIVE:
        raise ValueError("Invalid archive size")
    if not isinstance(m["archive_sha256"], str) or not SHA.fullmatch(m["archive_sha256"]):
        raise ValueError("Invalid archive digest")
    if not isinstance(m["files"], list) or not 1 <= len(m["files"]) <= MAX_FILES:
        raise ValueError("Invalid file count")
    seen = set()
    total = 0
    for row in m["files"]:
        if not isinstance(row, dict) or set(row) != {"path", "size", "sha256"} or not valid_path(row["path"]):
            raise ValueError("Invalid Web asset path")
        name = row["path"].casefold()
        if name in seen:
            raise ValueError("Duplicate Web asset")
        seen.add(name)
        if type(row["size"]) is not int or not 0 < row["size"] <= MAX_FILE or not isinstance(row["sha256"], str) or not SHA.fullmatch(row["sha256"]):
            raise ValueError("Invalid file size or digest")
        total += row["size"]
    if total > MAX_TOTAL or "index.html" not in seen or not any(x.startswith("assets/") and x.endswith(".js") for x in seen):
        raise ValueError("Incomplete or oversized Web bundle")


def verify(manifest, archive, *, expected_manifest_sha256, native_api=NATIVE_API):
    """Verify against an independently supplied, trusted manifest digest.

    Release authentication (signature/trusted channel) is the caller's
    responsibility. No downloads, extraction, activation or code execution.
    """
    if not isinstance(expected_manifest_sha256, str) or not SHA.fullmatch(expected_manifest_sha256):
        raise ValueError("A trusted manifest digest is required")
    if len(manifest) > 128 * 1024 or digest(manifest) != expected_manifest_sha256:
        raise ValueError("Manifest digest mismatch")
    if len(archive) > MAX_ARCHIVE:
        raise ValueError("Archive too large")
    m = json.loads(manifest)
    _validate_manifest(m, native_api)
    if len(archive) != m["archive_size"] or digest(archive) != m["archive_sha256"]:
        raise ValueError("Archive integrity mismatch")
    expected = {row["path"]: row for row in m["files"]}
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        info = z.infolist()
        if len(info) != len(expected) or len({x.filename for x in info}) != len(info):
            raise ValueError("Archive file count/duplicates mismatch")
        for entry in info:
            row = expected.get(entry.filename)
            kind = stat.S_IFMT(entry.external_attr >> 16)
            if row is None or entry.is_dir() or kind not in (0, stat.S_IFREG) or entry.flag_bits & 1 or entry.file_size != row["size"]:
                raise ValueError("Unexpected archive entry")
            if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError("Unsupported compression")
            with z.open(entry) as stream:
                data = stream.read(row["size"] + 1)
            if len(data) != row["size"] or digest(data) != row["sha256"]:
                raise ValueError("Asset integrity mismatch")
            if entry.filename == "index.html" and m["schema"] == RESOURCE_SCHEMA:
                # Schema 2 requires independent resource, core and Kit identities
                # to agree with the bytes, not only with an advertised version.
                from .web_identity import check_html
                check_html(data, m)
    return m


def build(folder, version, kit_version, commit, *, core_version=None, kit_commit=None):
    if (core_version is None) != (kit_commit is None):
        raise ValueError("Independent Web resources require exact core and Kit source identities")
    extra = {} if core_version is None else {"core_version": core_version, "kit_commit": kit_commit}
    schema = SCHEMA if not extra else RESOURCE_SCHEMA
    folder = Path(folder)
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("Missing Web build")
    out = io.BytesIO()
    rows = []
    total = 0
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(folder.rglob("*")):
            if path.is_symlink():
                raise ValueError("Symlink not allowed")
            if path.is_dir():
                if path.relative_to(folder).as_posix() != "assets":
                    raise ValueError("Unexpected directory")
                continue
            name = path.relative_to(folder).as_posix()
            if not valid_path(name) or not 0 < path.stat().st_size <= MAX_FILE or len(rows) >= MAX_FILES:
                raise ValueError("Unexpected or oversized Web build file: " + name)
            data = path.read_bytes()
            total += len(data)
            if total > MAX_TOTAL:
                raise ValueError("Web bundle too large")
            rows.append({"path": name, "size": len(data), "sha256": digest(data)})
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(entry, data)
    archive = out.getvalue()
    manifest = canonical(dict(
        schema=schema, native_api=NATIVE_API, version=version, kit_version=kit_version,
        commit=commit, archive="studio-web-" + version + ".zip",
        archive_size=len(archive), archive_sha256=digest(archive), files=rows, **extra
    ))
    verify(manifest, archive, expected_manifest_sha256=digest(manifest))
    return manifest, archive
