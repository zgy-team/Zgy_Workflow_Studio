"""Versioned, completion-time artifact witness for a fixed read-only slice.

No graph path strings are turned into runtime authority: the trusted runner
passes its exact, already verified child receipt while that receipt still exists.
The proof is local provenance, not a signature or an import/execute capability.
"""
from dataclasses import dataclass, asdict
import hashlib
import os
from pathlib import Path
import re
import stat
import time

from ..module_paths import decode_json, safe_path
from .model import ValidationError

MAX_FILE = 32 * 1024 * 1024
MAX_RUN = 64 * 1024 * 1024
MAX_ENTRIES = 8
MAX_RECEIPT = 65536
CHUNK = 1024 * 1024
HEX32 = re.compile(r"[0-9a-f]{32}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
# Exact existing primary output ports; no new catalog node or optional attached
# outputs. The immutable module manifests supply the fixed spec digests.
PRODUCERS = {
    "builtin.blender.export.fbx@1.0.0": (
        "fbx", ".fbx", "FBX", "FBX", "4802e592069a2ebbab8f1be3866366134c9fcd77e1f73d8ee67f0b8250e851ef"),
    "builtin.blender.export.obj-snapshot@1.0.0": (
        "obj-snapshot", ".obj", "OBJ", "FileSet", "a5f304ed72de1ffc0f53185c5a1778eb3a16bda131bbbc90a67eb345c8564c7c"),
}


def require(ok, message="产物运行凭据不一致，无法验证"):
    if not ok:
        raise ValidationError(message)


def identity(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def root_identity(root):
    root = safe_path(root)
    require(root.is_absolute() and str(root.resolve(strict=True)) == str(root)
            and root != Path(root.anchor), "授权产物目录不安全")
    # Known UNC and mapped network drives are outside this bounded local slice.
    if os.name == "nt":
        import ctypes
        require(not root.anchor.startswith("\\\\"), "暂不验证网络目录")
        get_type = ctypes.WinDLL("kernel32", use_last_error=True).GetDriveTypeW
        get_type.argtypes = [ctypes.c_wchar_p]
        get_type.restype = ctypes.c_uint
        require(get_type(root.anchor) in (2, 3, 6), "暂不验证网络或未知类型的目录")
    info = root.lstat()
    require(stat.S_ISDIR(info.st_mode), "授权产物目录不可用")
    if os.name == "nt":
        from .windows_artifact_identity import record_path
        ident, _, directory = record_path(root)
        require(directory, "授权产物目录不可用")
        return ident[:2]
    return [info.st_dev, info.st_ino]


def identity_length():
    return 6 if os.name == "nt" else 5


def _regular(path, limit, expected=None):
    path = safe_path(path)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
            "产物不是独立普通文件，无法验证")
    require(str(path.resolve(strict=True)) == str(path), "产物路径不是精确本地路径")
    if os.name == "nt":
        from .windows_artifact_identity import record_path
        ident, links, directory = record_path(path)
        require(not directory and links == 1, "产物不是独立普通文件，无法验证")
    else:
        ident = identity(info)
    require(0 < ident[2] <= limit and ident[2] == info.st_size, "文件为空、已变化或超过验证大小上限")
    require(expected is None or ident == expected, "产物文件身份已变化")
    return path, info, ident


def _same_fd(fd, ident):
    if os.name == "nt":
        from .windows_artifact_identity import record_fd
        observed, links, directory = record_fd(fd)
        return not directory and links == 1 and observed == ident
    info = os.fstat(fd)
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and identity(info) == ident


def _same_path(path, ident):
    _, _, observed = _regular(path, ident[2], expected=ident)
    return observed == ident


class PrivateEvidenceDirectory:
    """Normalize only an existing, owned Windows evidence directory, never output paths."""
    NAMES = frozenset(("receipt.json", "web.json", "ledger.json", "artifact-integrity.json"))

    def __init__(self, directory):
        self.original = safe_path(directory)
        self.path = self.original
        self.ident = None
        if os.name == "nt":
            from .windows_artifact_identity import record_path
            original, _, is_dir = record_path(self.original)
            require(is_dir, "私有凭据目录不可用")
            self.ident = original[:2]
            self.path = safe_path(self.original.resolve(strict=True))
            self.check()

    def check(self):
        if os.name != "nt":
            return
        from .windows_artifact_identity import record_path
        original = safe_path(self.original)
        canonical = safe_path(self.path)
        require(str(original.resolve(strict=True)) == str(canonical)
                and str(canonical.resolve(strict=True)) == str(canonical), "私有凭据目录已变化")
        a, _, ad = record_path(original)
        b, _, bd = record_path(canonical)
        require(ad and bd and a[:2] == b[:2] == self.ident, "私有凭据目录身份已变化")
        safe_path(original)
        safe_path(canonical)

    def _paths(self, name):
        require(name in self.NAMES, "无效私有凭据文件名")
        self.check()
        return safe_path(self.original / name), safe_path(self.path / name)

    def _file(self, name, expected=None):
        original, canonical = self._paths(name)
        ident = expected
        if os.name == "nt":
            from .windows_artifact_identity import record_path
            require(str(original.resolve(strict=True)) == str(canonical), "私有凭据路径已变化")
            a, al, ad = record_path(original)
            b, bl, bd = record_path(canonical)
            require(not ad and not bd and al == bl == 1 and a == b
                    and (expected is None or a == expected), "私有凭据文件身份已变化")
            safe_path(original)
            safe_path(canonical)
            self.check()
            ident = a
        return canonical, ident

    def file(self, name, expected=None):
        return self._file(name, expected)[0]

    def digest(self, name, limit, *, expected=None, retain=False, deadline=None):
        path, ident = self._file(name, expected)
        # Bind the identity already observed at BOTH private spellings to the
        # actual opened descriptor, and bind the canonical directory itself.
        result = digest_regular(path, limit, expected=ident, retain=retain, deadline=deadline,
                                root=self.path if os.name == "nt" else None, root_id=self.ident)
        self._file(name, result[0])
        return result

    def new_seal(self):
        original, canonical = self._paths("artifact-integrity.json")
        require(not os.path.lexists(original) and not os.path.lexists(canonical), "已有产物完整性凭据")
        return canonical


def digest_regular(path, limit, *, expected=None, retain=False, root=None, root_id=None, deadline=None):
    """Never parse payload or follow links; recheck exact open/file/root identity."""
    if root is not None:
        root = safe_path(root)
        path = safe_path(path)
        require(root in path.parents and root_identity(root) == root_id, "产物不在本次授权输出目录")
    path, initial, ident = _regular(path, limit, expected)
    if deadline is None:
        deadline = time.monotonic() + 3
    size = initial.st_size
    h = hashlib.sha256()
    blocks = [] if retain else None
    count = 0
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) |
                 getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as stream:
        require(_same_fd(fd, ident), "文件打开时身份已变化")
        while count < size:
            require(time.monotonic() < deadline, "读取超过本次验证时间预算")
            chunk = stream.read(min(CHUNK, size - count))
            require(bool(chunk), "读取时文件已缩短")
            count += len(chunk)
            h.update(chunk)
            if retain:
                blocks.append(chunk)
        require(not stream.read(1) and _same_fd(fd, ident)
                and _same_path(path, ident), "读取时文件已变化")
    if root is not None:
        require(root_identity(root) == root_id, "读取时授权目录已变化")
    require(time.monotonic() < deadline, "读取超过本次验证时间预算")
    return ident, h.hexdigest(), b"".join(blocks) if retain else None


def exact_receipt(raw, token, path):
    require(isinstance(token, str) and HEX32.fullmatch(token), "后台任务编号无效")
    value = decode_json(raw)
    return (value == {"schema": 1, "run_id": token, "outputs": [str(path)]}
            and type(value["schema"]) is int)


@dataclass(frozen=True)
class RuntimeArtifactRef:
    schema: int
    runId: str
    workspace: str
    revision: str
    nodeIndex: int
    producerPath: list
    producerRef: str
    moduleSha256: str
    port: str
    artifactType: str
    kind: str
    path: str
    outputRoot: str
    rootIdentity: list
    identity: list
    sha256: str
    taskToken: str
    receiptIdentity: list
    receiptText: str
    receiptSha256: str

    def document(self):
        return asdict(self)


class ArtifactWitness:
    """One successful Web run only; optional evidence cannot alter its verdict."""

    def __init__(self, run_id, workspace, revision, output_root):
        self.run_id, self.workspace, self.revision = run_id, workspace, revision
        self.output_root = Path(output_root)
        try:
            self.root_id = root_identity(self.output_root)
        except (OSError, ValueError):
            self.root_id = None
        self.entries = {}
        self.attempted = 0
        self.budget = MAX_RUN

    def capture(self, index, node, request):
        if node.ref not in PRODUCERS or self.attempted >= MAX_ENTRIES or str(index) in self.entries:
            return
        self.attempted += 1
        stage = "producer"
        try:
            fmt, suffix, kind, artifact_type, module_hash = PRODUCERS[node.ref]
            require(node.executor == "export.cli" and node.draft["host"] == "blender"
                    and node.draft["formats"] == [fmt] and node.draft["options"] == {}
                    and len(node.artifacts) == len(request.outputs) == 1)
            artifact = node.artifacts[0]
            path = Path(artifact.path)
            require(artifact.type == artifact_type and path.suffix.lower() == suffix
                    and path == request.outputs[0] and path.is_absolute())
            stage = "output-root"
            root_id = root_identity(self.output_root)
            require(self.root_id is not None and root_id == self.root_id, "本次授权产物目录已变化")
            root = safe_path(self.output_root)
            path = safe_path(path)
            require(root in path.parents)
            # Charge all bytes before reading, including failed attempts.
            stage = "output-path"
            _, _, initial_id = _regular(path, min(MAX_FILE, self.budget))
            self.budget -= initial_id[2]
            stage = "receipt"
            require(request.receipt == request.directory / "receipt.json"
                    and str(request.receipt) == str(request.directory / "receipt.json"))
            private = PrivateEvidenceDirectory(request.directory)
            deadline = time.monotonic() + 3
            receipt_id, receipt_sha, raw = private.digest("receipt.json", MAX_RECEIPT, retain=True, deadline=deadline)
            stage = "receipt-binding"
            require(exact_receipt(raw, request.token, path), "后台原始回执不匹配")
            stage = "output-digest"
            output_id, digest, _ = digest_regular(path, initial_id[2], expected=initial_id,
                                                 root=root, root_id=root_id, deadline=deadline)
            # The receipt itself must still be the exact witnessed file when
            # the output digest completes, before the runner cleans it up.
            stage = "receipt-readback"
            require(_same_path(private.file("receipt.json", expected=receipt_id), receipt_id), "后台原始回执已变化")
            value = RuntimeArtifactRef(1, self.run_id, self.workspace, self.revision, index,
                                       list(node.path), node.ref, module_hash, "file", artifact_type,
                                       kind, str(path), str(root), root_id, output_id, digest,
                                       request.token, receipt_id, raw.decode("utf8"), receipt_sha)
            self.entries[str(index)] = value.document()
        except (ValueError, OSError, KeyError, TypeError, AttributeError, UnicodeError):
            # Fixed diagnostic only; never retain raw exceptions, path,
            # receipt token or file contents on unsuccessful capture.
            self.entries[str(index)] = {"error": "产物不可安全读取、凭据不匹配或超出验证预算",
                                        "stage": stage}


def check_entry(entry, *, run_id, workspace, revision, index, node, root, deadline=None):
    """Rebind persisted local witness to exact successful ledger before any read."""
    require(isinstance(entry, dict) and "error" not in entry, "此产物没有可核对的完整性凭据")
    require(set(entry) == set(RuntimeArtifactRef.__dataclass_fields__) and type(entry["schema"]) is int
            and entry["schema"] == 1 and entry["runId"] == run_id and entry["workspace"] == workspace
            and entry["revision"] == revision and type(entry["nodeIndex"]) is int and entry["nodeIndex"] == index
            and entry["producerPath"] == node["path"] and entry["producerRef"] == node["ref"])
    require(node["ref"] in PRODUCERS and node["state"] == "succeeded" and len(node["outputs"]) == 1)
    _, suffix, kind, artifact_type, module_hash = PRODUCERS[node["ref"]]
    root = safe_path(root)
    path = Path(entry["path"])
    require(entry["moduleSha256"] == module_hash and entry["port"] == "file"
            and entry["artifactType"] == artifact_type and entry["kind"] == kind
            and entry["path"] == node["outputs"][0] and path.suffix.lower() == suffix
            and path.is_absolute() and str(safe_path(path)) == entry["path"]
            and root in path.parents and entry["outputRoot"] == str(root))
    require(isinstance(entry["rootIdentity"], list) and len(entry["rootIdentity"]) == 2
            and all(type(v) is int for v in entry["rootIdentity"])
            and root_identity(root) == entry["rootIdentity"], "授权目录身份已变化")
    for key, limit in (("identity", MAX_FILE), ("receiptIdentity", MAX_RECEIPT)):
        ident = entry[key]
        require(isinstance(ident, list) and len(ident) == identity_length() and all(type(v) is int for v in ident)
                and 0 < ident[2] <= limit)
    require(all(isinstance(entry[k], str) and HEX64.fullmatch(entry[k]) for k in ("sha256","receiptSha256"))
            and isinstance(entry["receiptText"], str))
    raw = entry["receiptText"].encode("utf8")
    require(len(raw) == entry["receiptIdentity"][2] and hashlib.sha256(raw).hexdigest() == entry["receiptSha256"]
            and exact_receipt(raw, entry["taskToken"], path))
    ident, digest, _ = digest_regular(path, MAX_FILE, expected=entry["identity"],
                                     root=root, root_id=entry["rootIdentity"], deadline=deadline)
    require(digest == entry["sha256"], "产物内容摘要已变化")
    return dict(kind=kind, port="file", artifactType=artifact_type, bytes=ident[2], sha256=digest, verified=True)
