"""Real local bridge traffic through the private native panel worker.

This is the display-free contract. The separate Tk smoke exercises real controls.
"""
import time
import unittest

from tools.host_view_native_panel import PanelWorker, render_view
from workflow_studio.runtime.bridge.protocol import make_snapshot, new_id
from workflow_studio.runtime.bridge.service import BridgeServer


class SyntheticPanelHost:
    """Disposable synthetic DCC on this test's owning thread only."""
    def __init__(self):
        self.ident = new_id()
        self.lower = 101
        self.reads = 0
        self.reports = 0
        self.checks = 0
        self.server = BridgeServer("blender", "synthetic-panel", self.read,
                                   inspector=self.report, target_checker=self.check).start()

    def read(self):
        self.reads += 1
        return make_snapshot(self.ident, "PrivatePanelScene", "Z:/fixture-panel-private.blend",
                             True, "OBJECT", self.lower + 1.5, [self.lower, self.lower + 4], 30,
                             ["PrivatePanelMesh"])

    def report(self):
        self.reports += 1
        return dict(meshes=4, cameras=1, armatures=0, libraries=0, fps=30,
                    playback=[self.lower, self.lower + 4])

    def check(self, rows):
        self.checks += 1
        return [dict(row, status="eligible" if row["name"] == "PrivatePanelMesh" else "missing")
                for row in rows]

    def change(self):
        self.ident = new_id()
        self.lower = 111

    def pending(self):
        with self.server._lock:
            return self.server._pending is not None

    def pump(self):
        self.server.pump()

    def close(self):
        self.server.stop()


def wait_until(predicate, *, tick=lambda: None, timeout=6):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        tick()
        if predicate():
            return
        time.sleep(.01)
    raise AssertionError("Panel condition did not complete within bound")


def result_of(worker, action, *, tick=lambda: None, **kwargs):
    assert worker.submit(action, **kwargs), "Fixed panel action was not admitted"
    wait_until(lambda: not worker.results.empty(), tick=tick)
    return worker.take_result()


def assert_redacted(result, forbidden):
    # Only the safe fixed PanelResult projection is consumed. This test checks
    # output locally; no raw private token/identifiers are sent to a renderer.
    rendered = render_view(result.view)
    for value in forbidden:
        assert value not in rendered and value not in repr(result), "Unexpected private projection"
    return rendered


class NativePanelWorkerTests(unittest.TestCase):
    def test_real_paired_bridge_freshness_and_redacted_panel_results(self):
        host = SyntheticPanelHost()
        clock = [time.monotonic()]
        worker = PanelWorker(clock=lambda: clock[0])
        try:
            code = host.server.pairing.code()
            forbidden = (code, host.ident, "PrivatePanelScene", "PrivatePanelMesh", "fixture-panel-private.blend")
            self.assertFalse(worker.submit("arbitrary", code=code))
            self.assertFalse(worker.submit("read", code=code))
            invoke = lambda action, **kw: result_of(worker, action, tick=host.pump, **kw)
            self.assertIsNone(invoke("read").view)
            paired = invoke("pair", host="blender", code=code)
            self.assertEqual(paired.view, dict(kind="paired", host="blender", report=True, targets=True))
            self.assertIsNone(invoke("report").view)
            snapshot = invoke("read")
            self.assertEqual(snapshot.view["frame"], 102.5)
            self.assertEqual(snapshot.view["playback"], [101., 105.])
            self.assertEqual(snapshot.view["selection_count"], 1)
            self.assertIn("102.5", assert_redacted(snapshot, forbidden))
            report = invoke("report")
            self.assertEqual(report.view["meshes"], 4)
            self.assertEqual(report.view["cameras"], 1)
            assert_redacted(report, forbidden)
            for action, fmt in (("fbx", "fbx"), ("obj", "obj-snapshot")):
                checked = invoke(action)
                self.assertEqual(checked.view["checks"], [dict(index=1, format=fmt, status="eligible")])
                assert_redacted(checked, forbidden)
            self.assertEqual(host.checks, 2)
            self.assertIsNone(invoke("clear").view)
            self.assertIsNone(invoke("report").view)
            self.assertEqual(host.reports, 1)
            invoke("read")
            clock[0] += 31
            self.assertIsNone(invoke("fbx").view)
            self.assertEqual(host.checks, 2)
            invoke("read")
            host.change()
            stale = invoke("report")
            self.assertIsNone(stale.view)
            self.assertIn("重新读取", stale.status)
            self.assertEqual(host.reports, 1)
            self.assertEqual(invoke("read").view["playback"], [111., 115.])
            # Failed explicit re-pair must revoke the previous endpoint.
            failed = invoke("pair", host="blender", code="not-a-pair-code")
            self.assertIsNone(failed.view)
            self.assertFalse(failed.host)
            self.assertIsNone(invoke("read").view)
            self.assertIsNotNone(invoke("pair", host="blender", code=code).view)
            detached = invoke("disconnect")
            self.assertFalse(detached.host)
            self.assertIsNone(invoke("read").view)
            del code
        finally:
            worker.request_close()
            worker.thread.join(timeout=8)
            host.close()
        self.assertFalse(worker.thread.is_alive())
        self.assertTrue(worker.closed_ok.is_set())

    def test_maya_snapshot_only_never_claims_blender_capabilities(self):
        ident = new_id()
        def read():
            return make_snapshot(ident, "PrivateMaya", "", False, "OBJECT", 12.5, [1., 24.], 24., [])
        host = BridgeServer("maya", "synthetic-maya", read).start()
        worker = PanelWorker()
        try:
            invoke = lambda action, **kw: result_of(worker, action, tick=host.pump, **kw)
            paired = invoke("pair", host="maya", code=host.pairing.code())
            self.assertEqual(paired.view, dict(kind="paired", host="maya", report=False, targets=False))
            snapshot = invoke("read")
            self.assertEqual(snapshot.view["host"], "maya")
            self.assertEqual(snapshot.view["frame"], 12.5)
            self.assertIsNone(invoke("report").view)
            self.assertIsNone(invoke("fbx").view)
            self.assertIsNone(invoke("obj").view)
            self.assertFalse(invoke("disconnect").host)
        finally:
            worker.request_close()
            worker.thread.join(timeout=8)
            host.stop()
        self.assertTrue(worker.closed_ok.is_set())
        self.assertFalse(worker.thread.is_alive())

    def test_close_during_real_inflight_read_discards_late_result(self):
        host = SyntheticPanelHost()
        worker = PanelWorker()
        try:
            paired = result_of(worker, "pair", tick=host.pump,
                               host="blender", code=host.server.pairing.code())
            self.assertEqual(paired.host, "blender")
            self.assertTrue(worker.submit("read"))
            # The actual socket request is blocked waiting for this host main
            # thread. Don't pump until after the close has been requested.
            wait_until(host.pending, timeout=2)
            self.assertFalse(worker.submit("report"))
            worker.request_close()
            self.assertTrue(worker.thread.is_alive())
            self.assertFalse(worker.submit("report"))
            host.pump()
            worker.thread.join(timeout=8)
            self.assertTrue(worker.results.empty(), "Late read result escaped retired owner")
            self.assertTrue(worker.closed_ok.is_set())
            self.assertFalse(worker.thread.is_alive())
        finally:
            worker.request_close()
            worker.thread.join(timeout=8)
            host.close()
