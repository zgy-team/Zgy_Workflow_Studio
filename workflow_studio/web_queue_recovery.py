"""Seal a completed native run before committing its Web queue transition.

This is evidence of the original native receipt decision, not a second export
or a byte-for-byte integrity guarantee for files changed by another tool.
"""
import hashlib
import json
import os
from pathlib import Path
import stat

from .authoring import RevisionConflict
from .module_paths import safe_path
from .runtime.model import ValidationError
from .runtime.task_profile import _bytes, _replace
from .web_run_history import _read, _safe

VERIFIABLE = {"succeeded", "failed", "cancelled"}


def binding(item, run_id):
    return dict(runId=run_id, workspace=item["workspace"], revision=item["revision"],
                queueId=item["id"], approvalDigest=item["digest"])


def _record(folder, item, run_id, source_root, output_root, programs):
    info = binding(item, run_id)
    if _read(folder / "web.json") != info:
        raise ValidationError("运行编号、队列项或工作流修订不匹配")
    ledger = _read(folder / "ledger.json")
    state, nodes = ledger.get("state"), ledger.get("nodes")
    if (type(ledger.get("schema")) is not int or ledger["schema"] != 1
            or not isinstance(state, str) or state not in VERIFIABLE or not isinstance(nodes, list)
            or not nodes or item["host"] not in programs):
        raise ValidationError("没有可核实的已结束运行")
    paths, files, results = [], [], []
    allowed = {"validated","succeeded","failed","cancelled","skipped"}
    for node in nodes:
        if (not isinstance(node,dict) or not isinstance(node.get("outputs"),list)
                or not isinstance(node.get("state"), str) or node["state"] not in allowed):
            raise ValidationError("节点结果不完整，不会恢复")
        outputs, result = node["outputs"], node["state"]
        if ((result == "validated" and outputs) or (result == "succeeded" and not outputs)
                or state == "succeeded" and result != ("succeeded" if outputs else "validated")):
            raise ValidationError("节点状态与运行终态不一致")
        results.append(result)
        for value in outputs:
            if not isinstance(value, str) or not Path(value).is_absolute():
                raise ValidationError("运行产物路径无效")
            path = safe_path(value)
            if output_root not in path.parents:
                raise ValidationError("运行产物不在已授权输出目录内")
            paths.append(value)
            if result == "succeeded":
                s = path.lstat()
                if not stat.S_ISREG(s.st_mode) or s.st_size <= 0:
                    raise ValidationError("已验证产物缺失或不再是普通文件")
                # Cheap identity check, deliberately no whole-file rehash on
                # the control thread and no opening large production exports.
                files.append([value, s.st_size, s.st_mtime_ns, s.st_dev, s.st_ino])
    if (not paths or paths != item["outputs"] or
            (state == "failed") != ("failed" in results) or
            ("cancelled" in results and state != "cancelled")):
        raise ValidationError("运行回执与原队列项的产物或终态不一致")
    native = json.dumps(ledger, ensure_ascii=False, sort_keys=True, separators=(",",":"),
                        allow_nan=False).encode("utf-8")
    return dict(schema=1, binding=info, status=state, artifacts=files,
                sourceRoot=str(source_root), outputRoot=str(output_root),
                program=str(programs[item["host"]]), ledgerDigest=hashlib.sha256(native).hexdigest())


def seal(directory, item, run_id, status, ledger, source_root, output_root, programs):
    folder = _safe(directory / run_id)
    record = _record(folder, item, run_id, source_root, output_root, programs)
    target = _safe(folder / "queue-receipt.json")
    if (record["status"] != status or _read(folder / "ledger.json") != ledger
            or os.path.lexists(target)):
        raise ValidationError("运行终态无法封存，保留记录供核对")
    _replace(target, _bytes(record))


def reconcile(history, queue, request, source_root, output_root, programs):
    """Caller holds the coordinator OS lease; never poll/launch a child here."""
    with queue.edit(request["queueRevision"]) as doc:
        item = queue.item(doc, request["id"])
        run_id = item["runId"]
        if not run_id or run_id != request["runId"] or item["status"] not in VERIFIABLE | {"running"}:
            raise RevisionConflict("此队列项没有对应的可核对派发记录")
        expected = binding(item, run_id)
        marker = _safe(history.marker)
        if _read(marker) != expected:
            raise RevisionConflict("活动记录不属于此队列项，保留原始保护")
        folder = _safe(history.directory / run_id)
        seal_path = _safe(folder / "queue-receipt.json")
        if not seal_path.is_file():
            raise ValidationError("没有已封存的终态回执；保留原记录，不解锁或重跑")
        recorded = _read(seal_path)
        actual = _record(folder, item, run_id, source_root, output_root, programs)
        if (recorded != actual or item["status"] not in {"running", actual["status"]}):
            raise RevisionConflict("回执或产物已变化，不能自动确定结果")
        item.update(status=actual["status"], message="已核对原运行的终态回执；未重新执行")
    # Commit terminal BEFORE deleting the exact old marker. If interrupted
    # between these operations this same action can finish the second step.
    if _read(marker) != expected:
        raise RevisionConflict("活动记录发生变化，保留原始保护")
    marker.unlink()
