# -*- coding: utf-8 -*-
"""Phase-aware, best-effort export ETA. Never changes the actual export/progress.

Counted phases learn throughput from advancing counters; opaque Maya commands
are estimated only after a successful, comparable export. Optional project-local
history is a disposable cache, independent of preferences and resume state.
"""
import hashlib
import json
import math
import os
import statistics
import tempfile
import time

_SCHEMA = 1
_MAX_PROFILES = 24
_MAX_RUNS = 5
_MAX_PHASES = 80


def _duration(seconds):
    # Round estimates *up* to avoid false precision and a premature zero.
    seconds = max(1, int(math.ceil(seconds)))
    if seconds < 60:
        return "{}秒".format(seconds)
    if seconds < 3600:
        return "{}分{:02d}秒".format(seconds // 60, seconds % 60)
    return "{}小时{:02d}分".format(seconds // 3600, seconds % 3600 // 60)


def _read(path):
    if not path:
        return {}
    try:
        with open(path, "r", encoding="utf-8") as stream:
            value = json.load(stream)
        if value.get("schema") != _SCHEMA or not isinstance(value.get("profiles"), dict):
            return {}
        return value["profiles"]
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def _valid_run(run):
    if not isinstance(run, list) or not 0 < len(run) <= _MAX_PHASES:
        return False
    for item in run:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str):
            return False
        value = item.get("seconds")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 604800:
            return False
    return True


def _write(path, profiles):
    path = os.path.abspath(os.fspath(path))
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".eta_", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"schema": _SCHEMA, "profiles": profiles}, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _counter(event):
    done, total = event.get("done"), event.get("total")
    if (type(done) is int and type(total) is int and total > 0 and 0 <= done <= total):
        return done, total
    return None, None


def _key(event, total):
    stage = str(event.get("stage") or "处理中")[:80]
    detail = str(event.get("detail") or "")[:120]
    # Verbose ABC progress changes "帧 ###" on every event; don't reset its rate.
    # CSV is one sampling phase, regardless of its progress text.
    if total is not None and stage in ("ABC", "CSV"):
        detail = "采样"
    elif stage in ("校验文件","复制文件"):
        detail = os.path.splitext(detail)[1]
    return "{}|{}|{}".format(stage, detail, "count" if total is not None else "opaque")


class ExportETA:
    """One estimator per job. update(event) -> Chinese display string.

    history_path/profile may both be omitted for an estimate of counted phases
    alone. Provide a stable profile (scene/config/frame range etc.) to learn
    comparable complete-job timings. Raw profile identity is never persisted.
    Calls should be on the same UI thread; errors in the optional cache must
    never break an export. finish(success=False) does not train history.
    """
    def __init__(self, history_path=None, profile=None, clock=None):
        self.clock = clock or time.monotonic
        self.history_path = history_path if history_path and profile is not None else None
        self.profile = hashlib.sha256(str(profile).encode("utf-8")).hexdigest() if self.history_path else None
        data = _read(self.history_path).get(self.profile, [])
        self.history = [r for r in data if _valid_run(r)][-_MAX_RUNS:] if isinstance(data, list) else []
        self.phases = []
        self.phase = None
        self.ended = False

    def _close_phase(self, now):
        if self.phase:
            self.phases.append({
                "key": self.phase["key"],
                "seconds": max(0., now - self.phase["started"]),
                "total": self.phase["total"],
            })

    def _matching_runs(self):
        prefix = [p["key"] for p in self.phases] + [self.phase["key"]]
        return [r for r in self.history if len(r) >= len(prefix)
                and [p["key"] for p in r[:len(prefix)]] == prefix]

    def update(self, event):
        if self.ended:
            return "已结束"
        try:
            return self._update(event or {})
        except (TypeError, ValueError, OverflowError, AttributeError):
            return "剩余时间暂无法估算"

    def _update(self, event):
        now = float(self.clock())
        done, total = _counter(event)
        key = _key(event, total)
        p = self.phase
        if (p is None or p["key"] != key or p["total"] != total
                or (done is not None and p["done"] is not None and done < p["done"])):
            self._close_phase(now)
            p = self.phase = dict(key=key, started=now, total=total, done=done,
                                  advanced=now, rate=None, advances=0)
        elif done is not None and done > p["done"]:
            elapsed = now - p["advanced"]
            delta = done - p["done"]
            if elapsed >= 0.01:
                sample = elapsed / delta
                # EWMA damps frame/constraint cost variability, preserving response to slow frames.
                p["rate"] = sample if p["rate"] is None else p["rate"] * .7 + sample * .3
                p["advances"] += 1
            p["done"] = done
            p["advanced"] = now

        age = max(0., now - p["started"])
        runs = self._matching_runs()
        idx = len(self.phases)
        samples = []
        for r in runs:
            entry = r[idx]
            seconds = entry["seconds"]
            other_total = entry.get("total")
            if total is not None and type(other_total) is int and other_total > 0:
                seconds *= total / other_total
            samples.append(seconds)
        estimated = statistics.median(samples) if samples else None
        future = statistics.median(sum(value["seconds"] for value in r[idx + 1:]) for r in runs) if runs else None
        if done is not None:
            if done >= total:
                # Count reached 100%, but an opaque flush/cleanup can still take time.
                return "本阶段采样完成，等待下一阶段"
            rate = p["rate"]
            if rate is None:
                if estimated is None:
                    return "正在采集速度，剩余时间待估算"
                remaining = max(0., estimated * (total - done) / total)
            else:
                if now - p["advanced"] > max(8., rate * 3):
                    return "等待进度更新，剩余时间暂无法估算"
                remaining = rate * (total - done)
        else:
            if estimated is None:
                return "本阶段耗时待测，剩余时间暂无法估算"
            if age >= estimated:
                return "本阶段超过历史耗时，等待实际完成"
            remaining = estimated - age
        if future is not None:
            # Historical suffix is conditional on a matching stage sequence and user-provided profile.
            return "预计剩余约{}（历史参考）".format(_duration(max(1., remaining + future)))
        return "本阶段预计剩余约{}".format(_duration(max(1., remaining)))

    def finish(self, success=True):
        if self.ended:
            return
        self.ended = True
        if not success or not self.history_path:
            return
        try:
            self._close_phase(float(self.clock()))
            if not _valid_run(self.phases):
                return
            profiles = _read(self.history_path)
            existing = profiles.pop(self.profile, [])
            existing = [r for r in existing if _valid_run(r)] if isinstance(existing, list) else []
            profiles[self.profile] = (existing + [self.phases])[-_MAX_RUNS:]
            while len(profiles) > _MAX_PROFILES:
                profiles.pop(next(iter(profiles)))
            _write(self.history_path, profiles)
        except (OSError, TypeError, ValueError, OverflowError):
            pass
