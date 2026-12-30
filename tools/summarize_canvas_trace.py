"""Summarize the synthetic CDP canvas trace. Local diagnostics only.

Each category is a union of intervals on the marked renderer thread. Groups
may overlap and must not be summed as CPU time. Raster runs on multiple threads.
Absent categories are reported as unobserved, not zero measured cost.
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

MAX_TRACE = 128 * 1024 * 1024
STAGES = ("drag", "pan", "zoom", "wire", "groupDrag", "noteDrag")
MAIN_GROUPS = {
    "RunTask": {"RunTask", "ThreadControllerImpl::RunTask"},
    "eventDispatch": {"EventDispatch", "FunctionCall", "EvaluateScript", "EvaluateModule"},
    "styleLayout": {"UpdateLayoutTree", "Layout"},
    "paint": {"Paint", "PrePaint"},
    "composite": {"CompositeLayers", "Layerize", "Commit"},
}


def union_ms(intervals):
    total, end = 0, None
    for start, stop in sorted(intervals):
        if end is not None and stop <= end:
            continue
        total += stop - (start if end is None else max(start, end))
        end = stop
    return round(total / 1000, 3)


def interval(event, start, stop):
    if event.get("ph") != "X" or event.get("dur", 0) <= 0:
        return None
    a, b = max(start, event["ts"]), min(stop, event["ts"] + event["dur"])
    return (a, b) if b > a else None


def summarize(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > MAX_TRACE:
        raise ValueError("Missing or oversized trace")
    events = json.loads(path.read_text(encoding="utf8"))["traceEvents"]
    threads = {(e["pid"], e["tid"]): e.get("args", {}).get("name") for e in events
               if e.get("ph") == "M" and e.get("name") == "thread_name"}
    expected = {"studio-" + stage + "-" + suffix for stage in STAGES for suffix in ("start", "end")}
    markers = {}
    for event in events:
        name = event.get("name")
        if name not in expected or "ts" not in event:
            continue
        if name in markers:
            raise ValueError("Repeated trace mark: " + name)
        markers[name] = event["ts"], event["pid"], event["tid"]
    if set(markers) != expected:
        raise ValueError("Missing real browser marks")
    result = {}
    for stage in STAGES:
        start, pid, tid = markers["studio-" + stage + "-start"]
        stop, p2, t2 = markers["studio-" + stage + "-end"]
        if (pid, tid) != (p2, t2) or stop <= start:
            raise ValueError("Inconsistent trace mark thread or order")
        main = {}
        for group, names in MAIN_GROUPS.items():
            spans = []
            for event in events:
                if event.get("name") in names and (event.get("pid"), event.get("tid")) == (pid, tid):
                    span = interval(event, start, stop)
                    if span:
                        spans.append(span)
            main[group] = {"unionMs": union_ms(spans) if spans else None, "events": len(spans)}
        raster, frames = defaultdict(list), Counter()
        for event in events:
            if event.get("pid") != pid or "ts" not in event or event["ts"] >= stop:
                continue
            thread = threads.get((pid, event["tid"])) or "unknown"
            name = event.get("name")
            if name in ("DrawFrame", "BeginFrame", "ActivateLayerTree") and event["ts"] >= start:
                frames[thread + ":" + name] += 1
            if name in ("RasterTask", "Rasterize", "TileManager::PrepareTiles"):
                span = interval(event, start, stop)
                if span:
                    raster[(thread, event["tid"])].append(span)
        result[stage] = {
            "wallMs": round((stop - start) / 1000, 3),
            "mainThreadName": threads.get((pid, tid)),
            "main": main,
            "rasterPerThreadUnionMs": {
                f"{thread}:{ident}": union_ms(spans) for (thread, ident), spans in raster.items()
            },
            "frames": dict(frames),
        }
    return {"eventCount": len(events), "stages": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    paths = parser.parse_args().files
    if len({p.stem for p in paths}) != len(paths):
        parser.error("Trace filenames must have distinct stems")
    print(json.dumps({p.stem: summarize(p) for p in paths}, indent=2))


if __name__ == "__main__":
    main()
