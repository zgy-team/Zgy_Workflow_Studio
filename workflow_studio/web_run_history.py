"""Durable index into native ledgers. A crash never becomes permission to rerun."""
import json
import os
import re
from pathlib import Path

from .authoring import RevisionConflict
from .runtime.model import ValidationError
from .runtime.task_profile import _bytes, _replace

TERMINAL = {"succeeded", "failed", "cancelled", "unknown"}


def _read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValidationError("运行记录不可读或超出限制")
    with path.open(encoding="utf8") as stream:
        record = json.load(stream)
    if not isinstance(record, dict):
        raise ValidationError("运行记录不是有效对象")
    return record


class RunHistory:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.marker = self.directory / "active.json"
        self.latest = self.directory / "latest.json"
        self.owned = False

    @property
    def blocked(self):
        return not self.owned and os.path.lexists(self.marker)

    def reserve(self):
        if self.directory.is_symlink():
            raise ValidationError("运行目录不能是符号链接")
        self.directory.mkdir(parents=True, exist_ok=True)
        try:
            with self.marker.open("xb") as stream:
                stream.write(_bytes({"schema": 1, "runId": None}))
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            raise RevisionConflict("已有执行记录尚未结束。请先核实后台进程及输出，不会自动重发。") from None
        self.owned = True

    def bind(self, run_id, workspace, revision):
        info = {"runId": run_id, "workspace": workspace, "revision": revision}
        # Complete worker metadata and journal before a child may start.
        _replace(self.directory / run_id / "web.json", _bytes(info))
        _replace(self.marker, _bytes(info))
        _replace(self.latest, _bytes(info))

    def release(self):
        if self.owned:
            self.marker.unlink()
            self.owned = False

    def read(self, requested=None):
        if not requested:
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
        if not re.fullmatch("[a-f0-9]{32}", requested):
            raise ValidationError("无效的运行记录编号")
        folder = self.directory / requested
        if folder.is_symlink() or not folder.is_dir():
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
        if state not in TERMINAL:
            state = "unknown"
        msg = ("上次执行状态待核实，不会自动重试" if state == "unknown"
               else "已读取本地运行记录")
        return requested, info.get("workspace"), info.get("revision"), state, msg, ledger["nodes"]
