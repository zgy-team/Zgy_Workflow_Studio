"""Bounded operation identity receipts; no file access or replay decisions."""
from hashlib import sha256
import json
import re

from workflow_studio.model import ValidationError

RECEIPT_LIMIT = 128
_HEX32 = re.compile(r"[0-9a-f]{32}\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_REVISION = re.compile(r"(?:stored|new):[0-9a-f]{64}\Z")


def _matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def validate_identity(gesture_id, base_revision, digest=None):
    if not _matches(_HEX32, gesture_id) or not _matches(_REVISION, base_revision):
        raise ValidationError("手势标识或基础版本无效")
    if digest is not None and not _matches(_HEX64, digest):
        raise ValidationError("手势请求摘要无效")


def request_digest(workspace, gesture_id, base_revision, operation):
    """Bind immutable request identity, including its exact operation and workspace.

    Caller validates the workspace and operation against the semantic whitelist.
    Numeric representation is part of this digest; no silent rebase is permitted.
    """
    validate_identity(gesture_id, base_revision)
    if type(workspace) is not str or not workspace or len(workspace) > 128 or not isinstance(operation, dict):
        raise ValidationError("手势请求无效")
    try:
        payload = json.dumps(dict(workspace=workspace, id=gesture_id, baseRevision=base_revision,
                                  operation=operation), ensure_ascii=True, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("ascii")
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise ValidationError("手势请求无法编码") from exc
    if len(payload) > 256 * 1024:
        raise ValidationError("手势请求过大")
    return sha256(payload).hexdigest()


def validate_receipts(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= RECEIPT_LIMIT:
        raise ValidationError("手势回执数量无效")
    ids, generations = set(), set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "baseRevision", "requestDigest", "resultGeneration"}:
            raise ValidationError("手势回执字段无效")
        validate_identity(row["id"], row["baseRevision"])
        if not _matches(_HEX64, row["requestDigest"]):
            raise ValidationError("手势回执摘要无效")
        if (not _matches(_HEX32, row["resultGeneration"]) or row["id"] in ids
                or row["resultGeneration"] in generations):
            raise ValidationError("手势回执标识或结果代次无效")
        ids.add(row["id"])
        generations.add(row["resultGeneration"])


def find_receipt(doc, gesture_id, request_digest):
    if not _matches(_HEX32, gesture_id) or not _matches(_HEX64, request_digest):
        raise ValidationError("手势回执查询标识无效")
    for row in doc.get("receipts", []):
        if row["id"] == gesture_id:
            if row["requestDigest"] != request_digest:
                raise ValidationError("同一手势标识对应不同请求")
            return dict(row)
    return None


def receipt_status(doc, receipt):
    return "current" if doc.get("generation") == receipt["resultGeneration"] else "historical"


def append_receipt(doc, gesture, generation):
    if not isinstance(gesture, dict) or set(gesture) != {"id", "baseRevision", "requestDigest"}:
        raise ValidationError("手势标识字段无效")
    validate_identity(gesture["id"], gesture["baseRevision"])
    # Validate even when the prior list is empty.
    if not _matches(_HEX64, gesture["requestDigest"]):
        raise ValidationError("手势请求摘要无效")
    if find_receipt(doc, gesture["id"], gesture["requestDigest"]) is not None:
        raise ValidationError("手势已经持久化，请查询回执")
    rows = [dict(row) for row in doc.get("receipts", [])]
    rows.append(dict(gesture, resultGeneration=generation))
    result = rows[-RECEIPT_LIMIT:]
    validate_receipts(result)
    return result
