"""Synthetic trace boundary calculation, independent of real browser timing."""
import json
from pathlib import Path
import tempfile
import unittest

from tools import summarize_canvas_trace as trace


class CanvasTraceSummaryTests(unittest.TestCase):
    def fixture(self):
        events = [{"ph": "M", "name": "thread_name", "pid": 7, "tid": 3,
                   "args": {"name": "CrRendererMain"}}]
        for idx, stage in enumerate(trace.STAGES):
            start = (idx + 1) * 10000
            for suffix, ts in (("start", start), ("end", start + 1000)):
                events.append({"ph": "I", "name": f"studio-{stage}-{suffix}", "pid": 7,
                               "tid": 3, "ts": ts})
        events.extend([
            {"ph": "X", "name": "Paint", "pid": 7, "tid": 3, "ts": 9900, "dur": 400},
            {"ph": "X", "name": "PrePaint", "pid": 7, "tid": 3, "ts": 10200, "dur": 300},
            {"ph": "X", "name": "Paint", "pid": 7, "tid": 9, "ts": 10000, "dur": 1000},
            {"ph": "X", "name": "RasterTask", "pid": 7, "tid": 9, "ts": 10800, "dur": 300},
        ])
        return events

    def summarize(self, events):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.json"
            path.write_text(json.dumps({"traceEvents": events}), encoding="utf8")
            return trace.summarize(path)

    def test_clip_union_and_thread_scope(self):
        drag = self.summarize(self.fixture())["stages"]["drag"]
        self.assertEqual(drag["main"]["paint"], {"unionMs": 0.5, "events": 2})
        self.assertIsNone(drag["main"]["RunTask"]["unionMs"])
        self.assertEqual(drag["rasterPerThreadUnionMs"], {"unknown:9": 0.2})
        self.assertEqual(drag["wallMs"], 1.0)

    def test_duplicate_and_missing_stage_are_rejected(self):
        events = self.fixture()
        with self.assertRaises(ValueError):
            self.summarize(events + [events[1]])
        with self.assertRaises(ValueError):
            self.summarize(events[:1] + events[2:])
