"""Unexposed native-close reservation contract.

The future native/sidecar bridge must bind close IDs to the current trusted
window attempt and wrap every authoring/resource operation in activity().
This module does not expose HTTP, IPC, write graph data or terminate a process.
"""
from contextlib import contextmanager
from threading import Lock
import re

from workflow_studio.model import ValidationError
from .gesture_receipts import validate_identity

MAX_CLOSED_ATTEMPTS = 128
_WORKSPACE = re.compile(r"[a-z][a-z0-9-]{0,127}\Z")


class CloseGateConflict(RuntimeError):
    pass


def _identity(close_id, workspace, revision):
    validate_identity(close_id, revision)
    if type(workspace) is not str or not _WORKSPACE.fullmatch(workspace):
        raise ValidationError("关闭工作区标识无效")
    return close_id, workspace, revision


def _result(identity, status):
    close_id, workspace, revision = identity
    return dict(api=1, closeId=close_id, workspace=workspace, revision=revision, status=status)


class NativeCloseGate:
    """One sidecar admission gate, no automatic release or replay.

    Mutex ordering is admission gate then graph snapshot lock during prepare;
    ordinary requests increment an active count before releasing admission
    mutex and must leave activity() after their mutation/response computation.
    A seal is accepted only if every previously admitted operation exited.
    """
    def __init__(self, verify_checkpoint):
        self._verify_checkpoint = verify_checkpoint
        self._lock = Lock()
        self._active = 0
        self._sealed = None
        self._retired = {}

    @contextmanager
    def activity(self):
        with self._lock:
            if self._sealed is not None:
                raise CloseGateConflict("关闭检查已冻结编辑")
            self._active += 1
        try:
            yield
        finally:
            with self._lock:
                self._active -= 1

    def prepare(self, close_id, workspace, revision):
        identity = _identity(close_id, workspace, revision)
        with self._lock:
            if close_id in self._retired:
                raise CloseGateConflict("关闭请求已取消")
            if self._sealed is not None:
                raise CloseGateConflict("已有关闭请求，请核对原请求")
            if len(self._retired) >= MAX_CLOSED_ATTEMPTS:
                raise CloseGateConflict("关闭请求容量已达上限，保留当前窗口")
            if self._active:
                raise CloseGateConflict("仍有工作流请求处理，保留当前窗口")
            # Hold admission closed during graph snapshot verification. A
            # competing activity begins only after the seal is installed or
            # this verification failed. No graph mutation can be requested here.
            if self._verify_checkpoint(workspace, revision) is not True:
                raise CloseGateConflict("无法核对关闭时的工作流版本")
            self._sealed = identity
            return _result(identity, "sealed")

    def status(self, close_id, workspace, revision):
        identity = _identity(close_id, workspace, revision)
        with self._lock:
            if self._sealed == identity:
                return _result(identity, "sealed")
            if self._sealed is not None:
                raise CloseGateConflict("关闭请求身份不同")
            retired = self._retired.get(close_id)
            if retired is not None and retired != identity:
                raise CloseGateConflict("关闭请求身份不同")
            return _result(identity, "released" if retired else "not-sealed")

    def cancel(self, close_id, workspace, revision):
        identity = _identity(close_id, workspace, revision)
        with self._lock:
            if self._sealed is not None and self._sealed != identity:
                raise CloseGateConflict("关闭请求身份不同")
            retired = self._retired.get(close_id)
            if retired is not None:
                if retired != identity:
                    raise CloseGateConflict("关闭请求身份不同")
                return _result(identity, "released")
            if len(self._retired) >= MAX_CLOSED_ATTEMPTS:
                raise CloseGateConflict("关闭请求容量已达上限，保留当前窗口")
            # Even if prepare has not reached the server yet, retire this exact
            # challenge before acknowledging cancellation. A delayed prepare
            # cannot re-seal the page after editing has resumed.
            self._retired[close_id] = identity
            self._sealed = None
            return _result(identity, "released")
