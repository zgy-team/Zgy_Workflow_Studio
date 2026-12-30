"""Reserved owner-only close control contract; not a registered pipe/HTTP API.

A negotiated future owner must bind this instance to the exact child attempt
and actual server gate. Current P1/P2/P3 do not instantiate it.
"""
import re
from threading import Lock
from time import monotonic

from .authoring import RevisionConflict
from .authoring.native_close import CloseGateConflict, MAX_CLOSED_ATTEMPTS, NativeCloseGate, _identity
from .model import ValidationError


_HEX32 = re.compile(r"[0-9a-f]{32}\Z")
_KEYS = {"kind", "protocol", "nonce", "action", "closeId"}
_ACTIONS = {"arm", "prepare", "status", "cancel"}


def _hex32(value):
    return type(value) is str and _HEX32.fullmatch(value) is not None


class NativeCloseControl:
    """Single current challenge on an already authenticated private owner.

    Expiry prevents a late prepare; it never releases a potentially sealed
    gate. Only exact cancellation may release/retire a challenge.
    """
    def __init__(self, attempt_nonce, gate, *, timeout=30, clock=monotonic):
        if (not _hex32(attempt_nonce) or type(gate) is not NativeCloseGate
                or type(timeout) not in (int, float) or not 0 < timeout <= 60):
            raise ValueError("Invalid private close context")
        self._nonce = attempt_nonce
        self._gate = gate
        self._timeout = timeout
        self._clock = clock
        self._lock = Lock()
        self._current = None
        self._retired = set()
        self._identity = None
        self._deadline = None
        self._prepared = False

    def dispatch(self, frame):
        # Caller owns bounded private frame reading and transport. No browser
        # token, URL, path, arbitrary command, or external routing is accepted.
        if (type(frame) is not dict or type(frame.get("action")) is not str
                or frame["action"] not in _ACTIONS
                or set(frame) != (_KEYS if frame["action"] == "arm" else _KEYS | {"workspace", "revision"})
                or frame["kind"] != "native-close-control" or type(frame["protocol"]) is not int
                or frame["protocol"] != 1 or frame["nonce"] != self._nonce
                or not _hex32(frame["closeId"]) or frame["closeId"] == self._nonce):
            raise ValidationError("Invalid private close control frame")
        action = frame["action"]
        close_id = frame["closeId"]
        identity = None if action == "arm" else _identity(close_id, frame["workspace"], frame["revision"])
        reply = dict(kind="native-close-result", protocol=1, nonce=self._nonce,
                     action=action, closeId=close_id)
        if identity is not None:
            reply.update(workspace=identity[1], revision=identity[2])
        with self._lock:
            if action == "arm":
                if (self._current is not None or close_id in self._retired
                        or len(self._retired) >= MAX_CLOSED_ATTEMPTS):
                    return dict(reply, status="blocked")
                self._current = close_id
                self._deadline = self._clock() + self._timeout
                self._identity = None
                self._prepared = False
                return dict(reply, status="armed")
            if self._current is None and close_id in self._retired and identity == self._identity:
                return dict(reply, status="released" if action in ("status", "cancel") else "blocked")
            if close_id != self._current or (self._identity is not None and identity != self._identity):
                return dict(reply, status="blocked")
            # Bind the first exact graph identity (including a cancel that
            # overtakes prepare); no later change of revision or workspace.
            self._identity = identity
            if action == "prepare":
                if self._prepared or self._clock() >= self._deadline:
                    return dict(reply, status="blocked")
                # Even if prepare raises after its outcome becomes uncertain,
                # it is never replayed. Only status/cancel on the same tuple.
                self._prepared = True
            methods = {"prepare": self._gate.prepare, "status": self._gate.status,
                       "cancel": self._gate.cancel}
            try:
                result = methods[action](*identity)
            except (CloseGateConflict, ValidationError, RevisionConflict, OSError):
                return dict(reply, status="blocked")
            if action == "cancel" and result["status"] == "released":
                # Preserve exact last identity for read-only status/lost ACK
                # repeat cancel. A new challenge is only armed explicitly.
                self._retired.add(close_id)
                self._current = None
            return dict(reply, status=result["status"])
