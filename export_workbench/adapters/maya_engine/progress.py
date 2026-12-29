# -*- coding: utf-8 -*-
"""真实工作阶段与采样进度。观察失败不得影响导出。"""
import contextlib
import json
import re
import time
import threading

PREFIX = b"[ABCEXP_PROGRESS] "
_listener = None
_last = None
_last_time = 0.0


@contextlib.contextmanager
def listen(callback):
    global _listener, _last, _last_time
    previous = (_listener, _last, _last_time)
    _listener, _last, _last_time = callback, None, 0.0
    try:
        yield
    finally:
        _listener, _last, _last_time = previous


def report(stage, done=None, total=None, detail="", start=None, end=None):
    global _last, _last_time
    if _listener is None:
        return
    event = dict(stage=stage, done=done, total=total, detail=detail, start=start, end=end)
    now = time.monotonic()
    # Limit disk / UI updates during fast Python sampling but always report phase and completion.
    if _last and _last["stage"] == stage and _last["detail"] == detail and done not in (0, total):
        if now - _last_time < 0.08:
            return
    _last, _last_time = event, now
    try:
        _listener(event)
    except Exception:
        pass


def log_event(event):
    print(PREFIX.decode("ascii") + json.dumps(event, ensure_ascii=True), flush=True)


class LogProgress:
    """Read appended worker bytes only. Parse exact markers and verbose ABC frame lines."""
    def __init__(self):
        self.offset = 0
        self.pending = b""
        self.latest = None

    def line(self, line):
        line = line.strip()
        if line.startswith(PREFIX):
            try:
                value = json.loads(line[len(PREFIX):])
                if isinstance(value, dict) and isinstance(value.get("stage"), str):
                    if (self.latest and value.get("stage") == self.latest.get("stage") == "ABC"
                            and value.get("start") == self.latest.get("start")
                            and value.get("end") == self.latest.get("end")
                            and (value.get("done") or 0) < (self.latest.get("done") or 0)):
                        return
                    self.latest = value
            except (ValueError, UnicodeError):
                pass
        elif self.latest and self.latest.get("stage") == "ABC" and re.fullmatch(rb"-?\d+(?:\.0+)?", line):
            start, end = self.latest.get("start"), self.latest.get("end")
            if isinstance(start, int) and isinstance(end, int):
                frame = int(float(line))
                if start <= frame <= end:
                    done = frame - start + 1
                    previous = self.latest.get("done") or 0
                    if done >= previous:
                        self.latest = dict(self.latest, done=done, total=end - start + 1, detail="帧 {}".format(frame))

    def read(self, path):
        try:
            with open(path, "rb") as handle:
                handle.seek(self.offset)
                chunk = handle.read(262144)
                self.offset = handle.tell()
        except OSError:
            return self.latest
        if chunk:
            data = self.pending + chunk
            lines = data.split(b"\n")
            self.pending = lines.pop()[-65536:]
            for line in lines:
                self.line(line)
        return self.latest


@contextlib.contextmanager
def observe_abc(start, end):
    """Best-effort live frame reports from Maya command output; no change to evaluation."""
    token = None
    if _listener is None:
        yield
        return
    try:
        from maya.api import OpenMaya as om
        last_frame = [start - 1]
        def output(message, *_args):
            try:
                if threading.current_thread() is not threading.main_thread():
                    return
                value = str(message).strip()
                if not re.fullmatch(r"-?\d+(?:\.0+)?", value):
                    return
                frame = int(float(value))
                if start <= frame <= end and frame > last_frame[0]:
                    last_frame[0] = frame
                    report("ABC", frame - start + 1, end - start + 1, "帧 {}".format(frame), start, end)
            except Exception:
                pass
        token = om.MCommandMessage.addCommandOutputCallback(output)
    except Exception:
        pass
    try:
        yield
    finally:
        if token is not None:
            try:
                om.MMessage.removeCallback(token)
            except Exception:
                pass
