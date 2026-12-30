"""Standalone future close-reservation contract; not a production endpoint.

The test-only loopback adapter wraps the real GraphAuthoring service in the
admission counter. Actual Native CloseRequested/broker integration is absent.
"""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Event, Thread
import unittest
import urllib.error
import urllib.request
from uuid import uuid4

from workflow_studio.authoring.native_close import NativeCloseGate, CloseGateConflict, MAX_CLOSED_ATTEMPTS
from workflow_studio.authoring.service import GraphAuthoring, RevisionConflict
from workflow_studio.model import ValidationError

WORKSPACE = "maya-fbx"


class Loopback:
    """No production routing registration. Synthetic isolated authoring only."""
    def __init__(self, service, gate, before_author=lambda request: None):
        token = uuid4().hex
        self.token = token

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                if self.headers.get("X-Test-Session") != token:
                    self.send_error(403)
                    return
                try:
                    request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    if self.path == "/authoring":
                        before_author(request)
                        with gate.activity():
                            result = service.dispatch(request)
                    elif self.path == "/close-test":
                        if set(request) != {"action", "closeId", "workspace", "revision"}:
                            raise ValidationError("invalid test close shape")
                        methods = {"prepare": gate.prepare, "status": gate.status, "cancel": gate.cancel}
                        if request["action"] not in methods:
                            raise ValidationError("invalid test close operation")
                        result = methods[request["action"]](request["closeId"], request["workspace"], request["revision"])
                    else:
                        self.send_error(404)
                        return
                    code = 200
                except (CloseGateConflict, RevisionConflict) as exc:
                    code, result = 409, {"error": str(exc)}
                except (ValidationError, ValueError, TypeError) as exc:
                    code, result = 400, {"error": str(exc)}
                except RuntimeError as exc:
                    code, result = 503, {"error": str(exc)}
                body = json.dumps(result).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, fmt, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.origin = "http://127.0.0.1:" + str(self.server.server_port)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)

    def request(self, path, body):
        req = urllib.request.Request(self.origin + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Test-Session": self.token})
        try:
            with urllib.request.urlopen(req, timeout=8) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as response:
            with response:
                return response.code, json.loads(response.read())

    def author(self, action, **fields):
        return self.request("/authoring", dict(api=1, action=action, workspace=WORKSPACE, **fields))

    def close_call(self, action, identity):
        return self.request("/close-test", dict(action=action, **identity))


class NativeCloseContractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="studio-close-contract-")
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.service = GraphAuthoring(self.directory)
        self.gate = NativeCloseGate(self.service.verify_close_checkpoint)
        self.loop = Loopback(self.service, self.gate)
        self.addCleanup(self.loop.close)

    def identity(self, revision, workspace=WORKSPACE):
        return dict(closeId=uuid4().hex, workspace=workspace, revision=revision)

    def test_active_http_writer_then_exact_checkpoint_and_seal(self):
        _, initial = self.loop.author("load")
        entered, release = Event(), Event()
        original = self.service.dispatch

        def delayed(request):
            if request["action"] == "edit":
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("test edit timed out")
            return original(request)

        self.service.dispatch = delayed
        fields = dict(revision=initial["revision"], operations=[dict(kind="rename", name="已接受编辑")])
        with ThreadPoolExecutor(max_workers=1) as pool:
            writing = pool.submit(self.loop.author, "edit", **fields)
            try:
                self.assertTrue(entered.wait(3))
                close = self.identity(initial["revision"])
                self.assertEqual(self.loop.close_call("prepare", close)[0], 409)
                self.assertEqual(self.loop.close_call("status", close)[1]["status"], "not-sealed")
            finally:
                release.set()
            code, committed = writing.result(timeout=8)
        self.assertEqual(code, 200)
        disk = self.directory / WORKSPACE / "workspace.json"
        raw = disk.read_bytes()
        self.assertEqual(self.loop.close_call("prepare", close)[0], 409, "stale graph revision cannot seal")
        exact = self.identity(committed["revision"])
        code, sealed = self.loop.close_call("prepare", exact)
        self.assertEqual((code, sealed), (200, dict(api=1, **exact, status="sealed")))
        self.assertEqual(self.loop.close_call("status", exact), (200, sealed))
        self.assertEqual(self.loop.close_call("prepare", exact)[0], 409, "prepare is not replayed")
        self.assertEqual(self.loop.close_call("cancel", self.identity(committed["revision"]))[0], 409)
        self.assertEqual(self.loop.author("edit", revision=committed["revision"],
                                        operations=[dict(kind="rename", name="不得执行")])[0], 409)
        self.assertEqual(disk.read_bytes(), raw)
        self.assertEqual(self.loop.close_call("cancel", exact), (200, dict(api=1, **exact, status="released")))
        self.assertEqual(self.loop.close_call("status", exact)[1]["status"], "released")
        self.assertEqual(self.loop.close_call("prepare", exact)[0], 409, "retired nonce cannot re-seal")
        self.assertEqual(self.loop.author("edit", revision=committed["revision"],
                                        operations=[dict(kind="rename", name="继续编辑")])[0], 200)

    def test_prepare_freezes_admission_before_graph_verification(self):
        _, initial = self.loop.author("load")
        entered, release = Event(), Event()

        def verify(workspace, revision):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("test verify timed out")
            return self.service.verify_close_checkpoint(workspace, revision)

        gate = NativeCloseGate(verify)
        admission_requested=Event()
        loop = Loopback(self.service, gate, lambda request: admission_requested.set())
        self.addCleanup(loop.close)
        identity = self.identity(initial["revision"])
        with ThreadPoolExecutor(max_workers=2) as pool:
            preparing = pool.submit(loop.close_call, "prepare", identity)
            try:
                self.assertTrue(entered.wait(3))
                competing = pool.submit(loop.author, "edit", revision=initial["revision"],
                                        operations=[dict(kind="rename", name="竞态修改")])
                self.assertTrue(admission_requested.wait(3))
                self.assertFalse(competing.done())
            finally:
                release.set()
            self.assertEqual(preparing.result(timeout=8)[0], 200)
            self.assertEqual(competing.result(timeout=8)[0], 409)
        self.assertFalse((self.directory / WORKSPACE / "workspace.json").exists())
        self.assertEqual(loop.close_call("cancel", identity)[1]["status"], "released")

    def test_cancel_before_delayed_prepare_and_invalid_workspace(self):
        _, initial = self.loop.author("load")
        close = self.identity(initial["revision"])
        self.assertEqual(self.loop.close_call("status", close)[1]["status"], "not-sealed")
        self.assertEqual(self.loop.close_call("cancel", close)[1]["status"], "released")
        self.assertEqual(self.loop.close_call("prepare", close)[0], 409)
        self.assertEqual(self.loop.close_call("cancel", dict(close, revision="new:"+"a"*64))[0], 409)
        for workspace in ("../escape", "unknown-workspace"):
            invalid=self.identity(initial["revision"],workspace)
            self.assertEqual(self.loop.close_call("prepare", invalid)[0], 400)
        self.assertEqual(self.loop.author("load")[0], 200)
        self.assertFalse((self.directory / WORKSPACE / "workspace.json").exists())

    def test_retired_challenges_are_bounded_not_silently_reused(self):
        _, initial = self.loop.author("load")
        retired = []
        for index in range(MAX_CLOSED_ATTEMPTS):
            close_id=f"{index:032x}"
            retired.append(close_id)
            self.assertEqual(self.gate.cancel(close_id, WORKSPACE, initial["revision"])["status"], "released")
        with self.assertRaises(CloseGateConflict):
            self.gate.prepare(retired[0], WORKSPACE, initial["revision"])
        with self.assertRaises(CloseGateConflict):
            self.gate.prepare(uuid4().hex, WORKSPACE, initial["revision"])
        self.assertEqual(self.loop.author("load")[0], 200)
        self.assertFalse((self.directory / WORKSPACE / "workspace.json").exists())

    def test_activity_failure_releases_admission_and_seal_never_writes(self):
        with self.assertRaises(RuntimeError):
            with self.gate.activity():
                raise RuntimeError("synthetic request failure")
        _, initial = self.loop.author("load")
        identity = self.identity(initial["revision"])
        self.assertEqual(self.loop.close_call("prepare", identity)[1]["status"], "sealed")
        self.assertFalse((self.directory / WORKSPACE / "workspace.json").exists())
        # A different independent authoring service is not silently frozen;
        # the seal is per sidecar admission, never a global graph ownership claim.
        independent = GraphAuthoring(self.directory)
        changed = independent.dispatch(dict(api=1, action="edit", workspace=WORKSPACE,
            revision=initial["revision"], operations=[dict(kind="rename", name="另一窗口")]))
        self.assertNotEqual(changed["revision"], initial["revision"])
        self.assertEqual(self.loop.close_call("status", identity)[1]["status"], "sealed")
        self.assertEqual(self.loop.close_call("cancel", identity)[1]["status"], "released")
        self.assertEqual(self.loop.author("load")[1]["revision"], changed["revision"])


if __name__ == "__main__":
    unittest.main()
