"""Workspace-local, bounded recovery journals. No executable content or replay."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from workflow_studio.model import ValidationError
from workflow_studio.runtime.model import _pairs
from workflow_studio.runtime.task_profile import _replace
from workflow_studio.storage import _module_lock, _safe_path
from .gesture_receipts import validate_identity

SESSION = re.compile(r"[0-9a-f]{32}\Z")
MAX_SESSIONS = 128
MAX_ENTRIES = 128
MAX_BATCH_ENTRIES = 16
MAX_BYTES = 256 * 1024
MAX_SEQUENCE = 2**53 - 1
DUMMY_REVISION = "new:" + "0" * 64
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def _canonical(doc):
    return json.dumps(doc, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _shape(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValidationError("恢复日志字段无效")


def session_id(value):
    if type(value) is not str or not SESSION.fullmatch(value):
        raise ValidationError("恢复会话标识无效")
    return value


def _sequence(value):
    if type(value) is not int or not 1 <= value <= MAX_SEQUENCE:
        raise ValidationError("恢复日志序号无效")


def _coords(rows, ids):
    if not isinstance(rows, list) or len(rows) != len(ids):
        raise ValidationError("手势坐标列表不完整")
    for row, ident in zip(rows, ids):
        _shape(row, ("id", "x", "y"))
        if row["id"] != ident or any(type(row[k]) not in (int, float) or not -100000 <= row[k] <= 100000 for k in ("x", "y")):
            raise ValidationError("手势坐标或对象无效")


def validate_entry(workspace, entry, digest):
    _shape(entry, ("sequence", "gestureId", "operation", "before", "after", "revision", "attempted"))
    _sequence(entry["sequence"])
    revision = DUMMY_REVISION if entry["revision"] is None else entry["revision"]
    validate_identity(entry["gestureId"], revision)
    if type(entry["attempted"]) is not bool or (entry["attempted"] and entry["revision"] is None):
        raise ValidationError("恢复日志派发状态无效")
    op = entry["operation"]
    digest(dict(workspace=workspace, gestureId=entry["gestureId"], revision=revision, operation=op))
    ids = op["ids"] if op["kind"] == "translate" else [op["id"]]
    _coords(entry["before"], ids)
    _coords(entry["after"], ids)
    for before, after in zip(entry["before"], entry["after"]):
        expected = ((before["x"] + op["dx"], before["y"] + op["dy"]) if op["kind"] == "translate" else (op["x"], op["y"]))
        if (after["x"], after["y"]) != expected or (before["x"], before["y"]) == expected:
            raise ValidationError("手势恢复坐标与原操作不符")


def validate_append_continuity(prefix, entries):
    """Only compare objects actually touched by an earlier pending intent.

    Existing old journals retain their original validation semantics; new
    batch rows must continue the last recorded projection of each object.
    A missing prior object is not assumed to match the current graph; the
    ordinary graph-pinned dispatch verifies its before-image later.
    """
    latest = {}
    for row in prefix:
        namespace = row["operation"]["kind"]
        for point in row["after"]:
            latest[(namespace, point["id"])] = (point["x"], point["y"])
    for row in entries:
        namespace = row["operation"]["kind"]
        for point in row["before"]:
            key = (namespace, point["id"])
            if key in latest and latest[key] != (point["x"], point["y"]):
                raise ValidationError("批量手势与队列中的预期位置不连续")
        for point in row["after"]:
            latest[(namespace, point["id"])] = (point["x"], point["y"])


def check_before(entry, graph, layout):
    rows = graph["nodes"] if entry["operation"]["kind"] == "translate" else layout["notes"]
    actual = {row["id"]: (row["x"], row["y"]) for row in rows}
    for row in entry["before"]:
        if actual.get(row["id"]) != (row["x"], row["y"]):
            raise ValidationError("恢复手势的原位置已变化，不会自动重播")


class JournalStore:
    def __init__(self, directory, workspace, digest):
        self.directory = Path(directory) / workspace / "gesture-journals"
        self.workspace = workspace
        self.digest = digest

    def locked(self):
        return _module_lock(self.directory)

    def _path(self, session):
        return _safe_path(self.directory / (session_id(session) + ".json"))

    def _empty(self, session):
        return dict(schema=1, workspace=self.workspace, sessionId=session, nextSequence=1, entries=[], continuationRevision=None, halted=False)

    def _validate(self, doc, session):
        _shape(doc, ("schema", "workspace", "sessionId", "nextSequence", "entries", "continuationRevision", "halted"))
        if type(doc["schema"]) is not int or doc["schema"] != 1 or doc["workspace"] != self.workspace or doc["sessionId"] != session:
            raise ValidationError("恢复日志身份无效")
        _sequence(doc["nextSequence"])
        if type(doc["halted"]) is not bool:
            raise ValidationError("恢复日志停止状态无效")
        if doc["continuationRevision"] is not None:
            validate_identity(session, doc["continuationRevision"])
        if doc["halted"] and doc["continuationRevision"] is not None:
            raise ValidationError("停止日志不能继续固定版本")
        rows = doc["entries"]
        if not isinstance(rows, list) or len(rows) > MAX_ENTRIES or doc["nextSequence"] <= len(rows):
            raise ValidationError("恢复日志容量或序号无效")
        ids = set()
        for offset, row in enumerate(rows):
            validate_entry(self.workspace, row, self.digest)
            if row["sequence"] != doc["nextSequence"] - len(rows) + offset or row["gestureId"] in ids:
                raise ValidationError("恢复日志有重复或乱序手势")
            if offset and row["revision"] is not None:
                raise ValidationError("仅队首允许固定派发版本")
            ids.add(row["gestureId"])

    def read(self, session):
        path = self._path(session)
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                raise ValidationError("恢复日志不是普通文件")
            with path.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
        except FileNotFoundError:
            return self._empty(session), None
        if len(raw) > MAX_BYTES:
            raise ValidationError("恢复日志超过容量")
        try:
            envelope = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                                  parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid constant")))
            _shape(envelope, ("document", "sha256"))
            doc = envelope["document"]
            checksum = envelope["sha256"]
            # Detect accidental valid-JSON corruption across process restarts.
            # Not an authentication mechanism against same-user file tampering.
            if (type(checksum) is not str or not SHA256.fullmatch(checksum)
                    or hashlib.sha256(_canonical(doc)).hexdigest() != checksum
                    or _canonical(envelope) + b"\n" != raw):
                raise ValidationError("恢复日志校验失败，原文件保留")
            self._validate(doc, session)
        except (UnicodeError, ValueError, TypeError, OverflowError, RecursionError) as exc:
            raise ValidationError("恢复日志已损坏，原文件保留") from exc
        return doc, hashlib.sha256(raw).hexdigest()

    def sessions(self):
        result = []
        for path in _safe_path(self.directory).glob("*.json"):
            if SESSION.fullmatch(path.stem):
                if len(result) >= MAX_SESSIONS:
                    raise ValidationError("恢复会话超过容量，需人工检查")
                result.append(path.stem)
        return sorted(result)

    def write(self, session, doc, previous):
        # Caller holds workspace journal lock across read, check and replace.
        if previous is None and len(self.sessions()) >= MAX_SESSIONS:
            raise ValidationError("恢复会话已达上限，保留已有日志")
        self._validate(doc, session)
        try:
            raw = _canonical(dict(document=doc, sha256=hashlib.sha256(_canonical(doc)).hexdigest())) + b"\n"
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValidationError("恢复日志无法编码") from exc
        if len(raw) > MAX_BYTES:
            raise ValidationError("恢复日志超过容量")
        _replace(self._path(session), raw)
        self._sync_directory()
        return hashlib.sha256(raw).hexdigest()

    def _sync_directory(self):
        # Process-crash guarantee; POSIX directory sync also persists the rename.
        # Windows uses the existing fsync + atomic replacement implementation.
        if os.name != "nt":
            fd = os.open(str(self.directory), os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)

    def close(self, session):
        self._path(session).unlink()
        self._sync_directory()
