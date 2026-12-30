"""Durable index into native ledgers. A crash never becomes permission to rerun."""
import os
import re
import stat
from contextlib import contextmanager
from .storage import _module_lock
from pathlib import Path

from .authoring import RevisionConflict
from .module_paths import decode_json, read_bytes, safe_path
from .runtime.model import ValidationError
from .runtime.task_profile import _bytes, _replace

MAX_RECENT = 100
MAX_PAGE = 20


def _run_id(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{32}", value) is not None


TERMINAL = {"succeeded", "failed", "cancelled", "unknown"}


def _safe(path):
    try:
        return safe_path(path)
    except ValidationError as exc:
        raise ValidationError("运行记录路径不安全或无法访问") from exc


def _read(path):
    try:
        record = decode_json(read_bytes(path, 1024 * 1024))
    except ValidationError as exc:
        raise ValidationError("运行记录不可读、内容无效或超出限制") from exc
    if not isinstance(record, dict):
        raise ValidationError("运行记录不是有效对象")
    return record


class RunHistory:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.marker = self.directory / "active.json"
        self.latest = self.directory / "latest.json"
        self.owned = False
        self._lease = None

    @contextmanager
    def exclusive(self):
        # Held across the complete batch, not only individual writes. The OS
        # releases it on process exit; the durable marker alone is never proof
        # that a *different*, still-live coordinator can be displaced.
        guard = _module_lock(_safe(self.directory / "coordinator"))
        try:
            guard.__enter__()
        except RuntimeError as exc:
            raise RevisionConflict("已有后台服务持有执行权，请稍后刷新") from exc
        try:
            yield
        finally:
            guard.__exit__(None, None, None)

    def detach(self):
        if self._lease:
            self._lease.__exit__(None, None, None)
            self._lease = None
        self.owned = False

    @property
    def blocked(self):
        try:
            marker = _safe(self.marker)
        except ValidationError:
            return True
        return not self.owned and os.path.lexists(marker)

    def reserve(self):
        directory = _safe(self.directory)
        marker = _safe(self.marker)
        _safe(self.latest)
        directory.mkdir(parents=True, exist_ok=True)
        if self.owned or self._lease is not None:
            raise RevisionConflict("本服务已有运行")
        lease = self.exclusive()
        lease.__enter__()
        try:
            with _safe(marker).open("xb") as stream:
                stream.write(_bytes({"schema": 1, "runId": None}))
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            lease.__exit__(None, None, None)
            raise RevisionConflict("已有执行记录尚未结束。请先核实后台进程及输出，不会自动重发。") from None
        except BaseException:
            lease.__exit__(None, None, None)
            raise
        self._lease = lease
        self.owned = True
        try:
            # Fail before allocating a new run directory or replacing the last
            # receipt if the index is damaged; bind rechecks it before writing.
            self._recent()
        except (OSError, ValueError):
            self.release()
            raise

    def _recent(self):
        latest = _safe(self.latest)
        if not os.path.lexists(latest):
            return []
        record = _read(latest)
        # Older versions persisted only the most recent ID. Keep that entry
        # without scanning an unbounded directory on the interaction thread.
        ids = record.get("recent", [record.get("runId")])
        if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_RECENT
                or not all(_run_id(i) for i in ids) or len(set(ids)) != len(ids)
                or ids[0] != record.get("runId")):
            raise ValidationError("最近运行索引损坏，不会覆盖原记录")
        return ids

    def page(self, limit, cursor=None):
        if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
            raise ValidationError("每页运行记录需为 1 至 20 条")
        ids = self._recent()
        if cursor is not None and (not _run_id(cursor) or cursor not in ids):
            raise ValidationError("运行历史游标无效或已过期，请刷新列表")
        start = ids.index(cursor) if cursor is not None else 0
        end = start + limit
        return ids[start:end], ids[end] if end < len(ids) else None

    def bind(self, run_id, workspace, revision, *, queue_item=None):
        info = {"runId": run_id, "workspace": workspace, "revision": revision}
        if queue_item is not None:
            info.update(queueId=queue_item["id"], approvalDigest=queue_item["digest"])
        if not _run_id(run_id):
            raise ValidationError("无效的运行记录编号")
        previous = [i for i in self._recent() if i != run_id]
        # Complete worker metadata and journal before a child may start.
        journal = _safe(self.directory / run_id / "web.json")
        marker = _safe(self.marker)
        latest = _safe(self.latest)
        _safe(self.directory / run_id / "ledger.json")
        _replace(journal, _bytes(info))
        _replace(marker, _bytes(info))
        _replace(latest, _bytes(dict(info, recent=[run_id] + previous[:MAX_RECENT - 1])))

    def release(self):
        if self.owned:
            _safe(self.marker).unlink()
            self.detach()

    def marked_queue(self):
        if not self.blocked:
            return None, None
        try:
            value = _read(_safe(self.marker))
            item_id, run_id = value.get("queueId"), value.get("runId")
            if not (_run_id(item_id) and _run_id(run_id)):
                return None, None
            # Candidate only: do not parse/check all output metadata while
            # listing. Explicit reconciliation enforces the full proof.
            seal = _safe(self.directory / run_id / "queue-receipt.json")
            return (item_id, run_id) if stat.S_ISREG(seal.lstat().st_mode) else (None, None)
        except (ValueError, OSError):
            return None, None

    def protects_item(self, item):
        marker = _safe(self.marker)
        if not os.path.lexists(marker) or item["status"] == "pending":
            return False
        if not self.owned:
            return True  # Preserve all potential terminal evidence until peer/repair finishes.
        try:
            marker_info = _read(marker)
            # A malformed or unbound marker must not lose possible evidence.
            if not _run_id(marker_info.get("runId")):
                return True
            if "queueId" in marker_info and not _run_id(marker_info["queueId"]):
                return True
            return (marker_info.get("queueId") == item["id"]
                    or marker_info["runId"] == item["runId"])
        except (ValueError, OSError):
            return True

    def log_tail(self, run_id):
        if not _run_id(run_id):
            raise ValidationError("无效的运行记录编号")
        folder = _safe(self.directory / run_id)
        if _read(folder / "web.json").get("runId") != run_id:
            raise ValidationError("找不到指定的 Web 运行记录")
        path = _safe(folder / "worker.log")
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                raise ValidationError("运行日志不是普通文件")
            fd = os.open(path, os.O_RDONLY | getattr(os,"O_BINARY",0) |
                         getattr(os,"O_NOFOLLOW",0) | getattr(os,"O_NONBLOCK",0))
        except FileNotFoundError:
            return "", False
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise ValidationError("运行日志不是普通文件")
            limit = 16 * 1024
            stream.seek(max(0,info.st_size-limit))
            raw = stream.read(limit)
        text = raw.decode("utf-8", errors="replace")
        return "".join(c for c in text if c in "\n\t" or c.isprintable()), info.st_size > limit

    def read(self, requested=None):
        if not requested:
            _safe(self.directory)
            interrupted = os.path.lexists(self.marker)
            pointer = self.marker if interrupted else self.latest
            if not os.path.lexists(pointer):
                return None
            try:
                requested = _read(pointer).get("runId")
            except (OSError, ValueError):
                requested = None
            if not requested:
                # Startup interrupted before the run ID was durably stored.
                return None, None, None, "unknown", "运行索引不完整，请核实后台状态；不会自动重试", []
        if not _run_id(requested):
            raise ValidationError("无效的运行记录编号")
        folder = _safe(self.directory / requested)
        if not folder.is_dir():
            raise ValidationError("找不到指定的运行记录")
        info = _read(folder / "web.json")
        ledger = _read(folder / "ledger.json")
        if info.get("runId") != requested or not isinstance(ledger.get("nodes"), list):
            raise ValidationError("无效的运行记录")
        if (not isinstance(info.get("workspace"), str) or not isinstance(info.get("revision"), str)
                or not isinstance(ledger.get("state"), str)):
            raise ValidationError("运行记录缺少状态")
        for node in ledger["nodes"]:
            if (not isinstance(node, dict)
                    or not all(isinstance(node.get(k), str) for k in ("state", "ref", "message"))
                    or not all(isinstance(node.get(k), list) and all(isinstance(v, str) for v in node[k])
                               for k in ("path", "outputs"))):
                raise ValidationError("运行记录缺少有效节点信息")
        state = ledger.get("state")
        if state == "succeeded":
            nodes = ledger["nodes"]
            if not any(n["outputs"] for n in nodes) or not all(
                    n["state"] == ("succeeded" if n["outputs"] else "validated") for n in nodes):
                state = "unknown"
        elif state not in TERMINAL:
            state = "unknown"
        msg = ("上次执行状态待核实，不会自动重试" if state == "unknown"
               else "已读取本地运行记录")
        return requested, info.get("workspace"), info.get("revision"), state, msg, ledger["nodes"]
