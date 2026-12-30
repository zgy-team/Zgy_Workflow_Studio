"""Bounded local queue. Only server-built, revalidated plans may be claimed."""
import hashlib
import json
import os
import re
import secrets
import time
from contextlib import contextmanager

from .authoring import RevisionConflict
from .graph import GraphWorkflow
from .module_paths import decode_json, read_bytes, safe_path
from .runtime.model import ValidationError
from .runtime.task_profile import _replace
from .storage import _module_lock

MAX_ITEMS = 32
MAX_BYTES = 1024 * 1024
LIVE = {"pending", "running"}
TERMINAL = {"succeeded", "cancelled", "failed", "unknown"}
PUBLIC = ("id", "workspace", "revision", "status", "runId", "outputs", "message")
_HEX = re.compile(r"[a-f0-9]{32}\Z")


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _checksum(doc):
    # This detects accidental disk/document corruption, not malicious edits
    # by a process which can already write private local workspace files.
    return hashlib.sha256(_encode({key: doc[key] for key in
                                   ("schema", "revision", "items")})).hexdigest()


def approval_digest(plan, graph, host, program, source_root, output_root):
    nodes = [[n.path, n.ref, [str(n.source.path), n.source.identity] if n.source else None,
              [[a.type, str(a.path)] for a in n.artifacts], n.draft] for n in plan.nodes]
    return hashlib.sha256(_encode([graph.document(), nodes, host, str(program),
                                   str(source_root), str(output_root)])).hexdigest()


class WebQueue:
    def __init__(self, directory):
        self.directory = directory / "queue"
        self.path = self.directory / "queue.json"

    def read(self):
        raw = read_bytes(self.path, MAX_BYTES, missing=True)
        if raw is None:
            return {"schema": 1, "revision": "0", "items": []}
        doc = decode_json(raw)
        if (not isinstance(doc, dict) or set(doc) != {"schema", "revision", "items", "checksum"}
                or type(doc["schema"]) is not int or doc["schema"] != 1
                or not isinstance(doc["revision"], str) or not _HEX.fullmatch(doc["revision"])
                or not isinstance(doc["items"], list) or len(doc["items"]) > MAX_ITEMS):
            raise ValidationError("队列文件损坏，不会覆盖或运行")
        try:
            valid = doc["checksum"] == _checksum(doc)
        except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError) as exc:
            raise ValidationError("队列内容无法校验，不会覆盖或运行") from exc
        if not valid:
            raise ValidationError("队列内容校验失败，不会覆盖或运行")
        seen = set()
        runs = set()
        claimed = 0
        for item in doc["items"]:
            if (not isinstance(item, dict) or set(item) != set(PUBLIC) | {"graph", "digest", "host"}
                    or not all(isinstance(item[k], str) for k in ("id","status","message","workspace","revision","host","digest"))
                    or not _HEX.fullmatch(item["id"]) or item["id"] in seen
                    or item["status"] not in LIVE | TERMINAL or item["host"] not in {"maya","blender"}
                    or not re.fullmatch(r"[a-f0-9]{64}", item["digest"])
                    or not isinstance(item["graph"], dict) or not isinstance(item["outputs"], list)
                    or not all(isinstance(p, str) for p in item["outputs"])
                    or not (item["runId"] is None or isinstance(item["runId"], str) and _HEX.fullmatch(item["runId"]))):
                raise ValidationError("队列项无效，不会覆盖或运行")
            ident = item["runId"]
            claimed += item["status"] == "running"
            if (claimed > 1 or (item["status"] == "pending" and ident is not None)
                    or (item["status"] == "succeeded" and ident is None)
                    or (ident is not None and ident in runs)):
                raise ValidationError("队列生命周期不一致，需人工核实")
            seen.add(item["id"])
            if ident is not None:
                runs.add(ident)
        return doc

    @contextmanager
    def edit(self, revision=None):
        # The shared module lock is nonblocking. Briefly retry acquisition only,
        # never replay a mutation after it may have reached disk.
        until = time.monotonic() + 1
        while True:
            guard = _module_lock(self.directory)
            try:
                guard.__enter__()
                break
            except RuntimeError as exc:
                if time.monotonic() >= until:
                    raise RevisionConflict("队列正被更新，请刷新后重试") from exc
                time.sleep(.015)
        try:
            doc = self.read()
            if revision is not None and doc["revision"] != revision:
                raise RevisionConflict("队列已变化，请刷新后重新确认")
            # Structural validation does not access scene files; preserve any
            # invalid original graph before changing queue state. The approved
            # plan and live scene are independently checked on actual launch.
            for item in doc["items"]:
                try:
                    GraphWorkflow.parse(item["graph"])
                except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
                    raise ValidationError("队列图快照无效，不会覆盖或运行") from exc
            yield doc
            doc["revision"] = secrets.token_hex(16)
            doc["checksum"] = _checksum(doc)
            raw = _encode(doc)
            if len(raw) > MAX_BYTES or len(doc["items"]) > MAX_ITEMS:
                raise ValidationError("队列已满，请先移除旧项")
            _replace(safe_path(self.path), raw)
        finally:
            guard.__exit__(None, None, None)

    def append(self, entry):
        with self.edit() as doc:
            self.check_destinations(doc, entry["outputs"])
            doc["items"].append(entry)

    @staticmethod
    def check_destinations(doc, outputs):
        # Compare paths using the host OS's case semantics.
        destinations = {os.path.normcase(os.path.realpath(p)) for p in outputs}
        for item in doc["items"]:
            if item["status"] in LIVE and any(os.path.normcase(os.path.realpath(p)) in destinations
                                               for p in item["outputs"]):
                raise RevisionConflict("队列中已有任务使用同一输出，请更换文件名")

    @staticmethod
    def item(doc, ident):
        for item in doc["items"]:
            if item["id"] == ident:
                return item
        raise RevisionConflict("未找到队列项，请刷新列表")
