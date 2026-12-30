"""Trusted source panel controller against real local bridge (no display needed)."""
import queue
import threading
import time
import unittest
from unittest.mock import patch

from tools import host_view_companion_launcher as launcher
from tools import host_view_native_panel
from tools.host_view_native_panel import PanelWorker, render_view
from workflow_studio.runtime.bridge.protocol import make_snapshot, new_id
from workflow_studio.runtime.bridge.service import BridgeServer


class NativePanelControllerTests(unittest.TestCase):
    def setUp(self):
        self.panel = None
        self.servers = []
        self.state = {"scene": new_id(), "frame": 102.5}
        self.calls = 0

    def tearDown(self):
        if self.panel is not None:
            self.panel.request_close()
            self.panel.thread.join(timeout=8)
            self.assertFalse(self.panel.thread.is_alive())
            self.assertTrue(self.panel.closed_ok.is_set())
        for server in self.servers:
            server.stop()

    def server(self, host):
        def read():
            self.assertEqual(threading.current_thread(), threading.main_thread())
            self.calls += 1
            return make_snapshot(self.state["scene"], "Private Scene", "Z:/private/test.blend",
                                 True, "OBJECT", self.state["frame"], [101, 105], 30, ["Private Mesh"])
        def report():
            return dict(meshes=4, cameras=1, armatures=0, libraries=0, fps=30, playback=[101,105])
        def targets(rows):
            return [dict(row, status="eligible") for row in rows]
        server = BridgeServer(host, "panel-synthetic", read, **(
            dict(inspector=report, target_checker=targets) if host == "blender" else {})).start()
        self.servers.append(server)
        return server

    def action(self, action, **kwargs):
        self.assertTrue(self.panel.submit(action, **kwargs))
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            for server in self.servers:
                server.pump()
            try:
                result = self.panel.take_result()
                # This is exactly what the native widget consumes.
                self.assertNotIn("Private", repr(result))
                self.assertNotIn("private/test", repr(result))
                self.assertNotIn("ZGY1-", repr(result))
                self.assertNotIn(self.state["scene"], repr(result))
                return result
            except queue.Empty:
                time.sleep(.005)
        self.fail("owner action did not deliver a bounded result")

    def test_pair_read_clear_repair_switch_and_disconnect(self):
        a = self.server("blender")
        b = self.server("maya")
        self.panel = PanelWorker()
        result = self.action("pair", host="blender", code=a.pairing.code())
        self.assertEqual(result.host, "blender")
        self.assertTrue(result.targets and result.report)
        result = self.action("read")
        self.assertEqual(result.view["frame"], 102.5)
        self.assertEqual(result.view["selection_count"], 1)
        self.assertIn("102.5", render_view(result.view))
        self.assertEqual(self.action("report").view["meshes"], 4)
        self.assertEqual(self.action("fbx").view["checks"][0]["status"], "eligible")
        self.assertEqual(self.action("obj").view["checks"][0]["format"], "obj-snapshot")
        cleared = self.action("clear")
        self.assertIsNone(cleared.view)
        self.assertEqual(cleared.expires, 0)
        calls = self.calls
        self.assertIsNone(self.action("report").view)
        self.assertEqual(self.calls, calls)
        self.action("read")
        failed = self.action("pair", host="blender", code="")
        self.assertEqual(failed.host, "")
        self.assertIsNone(failed.view)
        self.assertIsNone(self.action("read").view)
        paired = self.action("pair", host="maya", code=b.pairing.code())
        self.assertEqual(paired.host, "maya")
        self.assertFalse(paired.report or paired.targets)
        self.assertEqual(self.action("read").view["host"], "maya")
        self.assertEqual(self.action("disconnect").host, "")
        self.assertTrue(a.running and b.running)

    def test_close_before_owner_initialization_drops_queued_pairing(self):
        host = self.server("maya")
        entered = threading.Event()
        resume = threading.Event()
        original = host_view_native_panel.HostViewOwner
        def delayed_owner(*args, **kwargs):
            entered.set()
            if not resume.wait(4):
                raise RuntimeError("fixture initialization did not resume")
            return original(*args, **kwargs)
        with patch.object(host_view_native_panel, "HostViewOwner", side_effect=delayed_owner):
            self.panel = PanelWorker()
            try:
                self.assertTrue(entered.wait(2))
                self.assertTrue(self.panel.submit("pair", host="maya", code=host.pairing.code()))
                self.panel.request_close()
                self.assertFalse(self.panel.submit("pair", host="maya", code=host.pairing.code()))
            finally:
                resume.set()
                self.panel.thread.join(timeout=8)
        self.assertTrue(self.panel.closed_ok.is_set())
        self.assertFalse(host.paired)
        self.assertTrue(self.panel.requests.empty())
        with self.assertRaises(queue.Empty):
            self.panel.take_result()

    def test_close_revokes_unconsumed_pairing_projection(self):
        host = self.server("maya")
        self.panel = PanelWorker()
        self.assertTrue(self.panel.submit("pair", host="maya", code=host.pairing.code()))
        deadline = time.monotonic() + 5
        while self.panel.results.empty() and time.monotonic() < deadline:
            time.sleep(.005)
        self.assertTrue(host.paired)
        self.assertFalse(self.panel.results.empty())
        self.assertFalse(self.panel.submit("read"))
        self.panel.request_close()
        with self.assertRaises(queue.Empty):
            self.panel.take_result()
        self.panel.thread.join(timeout=8)
        self.assertTrue(self.panel.closed_ok.is_set())
        self.assertTrue(host.running)

    def test_panel_user_entry_no_binary_build_or_network_prepare(self):
        with patch.object(launcher,"validate_build") as verify, patch.object(launcher,"build") as build, patch(
            "tools.host_view_native_panel.main", return_value=0) as start:
            self.assertEqual(launcher.main(["panel"]), 0)
            start.assert_called_once_with([])
            verify.assert_not_called()
            build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
