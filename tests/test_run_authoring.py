"""Exercise the opt-in Web runner through HTTP, without touching user scenes.

Most cases need only a trusted local test executable. Set ZGY_TEST_BLENDER to the
absolute path of a real Blender binary to additionally export and re-import FBX.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from launch_web_studio import server_for


class WebRunContract(unittest.TestCase):
    workspace = "blender-fbx"
    terminal = {"succeeded", "failed", "cancelled", "unknown"}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="zgy_web_run_test_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sources = self.root / "input"
        self.outputs = self.root / "output"
        self.programs = self.root / "host"
        for folder in (self.sources, self.outputs, self.programs):
            folder.mkdir()
        self.scene = self.sources / "shot.blend"
        self.scene.write_bytes(b"fixture for preflight only")
        self.executable = self.programs / ("blender.exe" if os.name == "nt" else "blender")
        self.executable.touch()
        self.executable.chmod(0o700)

    @contextmanager
    def serving(self, *, enabled=True, authoring=True):
        options = dict(authoring_directory=self.root / "drafts" if authoring else None)
        if enabled:
            options.update(execution=True, execution_source_root=self.sources,
                           execution_output_root=self.outputs, executables={"blender": str(self.executable)})
        previous = getattr(self, "session", None)
        with server_for(**options) as server:
            t = threading.Thread(target=server.serve_forever, kwargs={"poll_interval":.025}, daemon=True)
            t.start()
            try:
                origin = "http://127.0.0.1:%s" % server.server_port
                token = ""
                con = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    con.request("GET", "/")
                    resp = con.getresponse()
                    self.assertEqual(resp.status, 200)
                    html = resp.read().decode()
                finally:
                    con.close()
                if authoring:
                    token = re.search(r'name="studio-session" content="([0-9a-f]{64})"', html)[1]
                self.assertEqual('name="studio-execution" content="enabled"' in html, enabled)
                self.session = (server.server_port, origin, token)
                yield self.session
            finally:
                self.session = previous
                server.shutdown()
                t.join(5)

    def post(self, payload, path="/api/execution", headers=None, session=None):
        port, origin, token = session or self.session
        h = {"Content-Type":"application/json", "Origin":origin, "X-Studio-Session":token}
        h.update(headers or {})
        con = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            con.request("POST", path, json.dumps(dict(api=1, **payload)).encode(), headers=h)
            resp = con.getresponse()
            raw = resp.read()
            return resp.status, (json.loads(raw) if resp.getheader("Content-Type", "").startswith("application/json") else {})
        finally:
            con.close()

    def expect_ok(self, payload, path="/api/execution"):
        code, data = self.post(payload, path)
        self.assertEqual(code, 200, data)
        return data

    def configure(self, source=None, output=None, targets=None):
        path = "/api/authoring"
        state = self.expect_ok(dict(action="load", workspace=self.workspace), path)
        return self.expect_ok(dict(action="edit", workspace=self.workspace, revision=state["revision"], operations=[
            dict(kind="params", id="source", values={"source":str(source or self.scene)}),
            dict(kind="params", id="selection", values={"targets":targets or ["Body"]}),
            dict(kind="params", id="frames", values={"frames":[1,3]}),
            dict(kind="params", id="output", values={"directory":str(output or self.outputs),"name":"take"})
        ]), path)["revision"]

    def request_prepare(self, revision):
        return dict(action="prepare", workspace=self.workspace, revision=revision)

    def prepared_start(self):
        revision = self.configure()
        prepared = self.expect_ok(self.request_prepare(revision))
        self.assertTrue(prepared["outputs"], prepared)
        self.assertEqual(list(self.outputs.iterdir()), [])
        return dict(action="start",workspace=self.workspace,revision=revision,ticket=prepared["ticket"])

    def terminal_state(self, run, timeout=25):
        until = time.monotonic()+timeout
        while time.monotonic() < until:
            state = self.expect_ok(dict(action="status", runId=run))
            if state["status"] in self.terminal:
                return state
            time.sleep(.04)
        self.fail("No terminal state for run %s: %r" % (run, state))

    def test_preview_and_authoring_do_not_implicitly_enable_execution(self):
        for auth in (False, True):
            with self.subTest(authoring=auth), self.serving(enabled=False, authoring=auth):
                code, _ = self.post(self.request_prepare("test"))
                self.assertEqual(code, 404)
        self.assertFalse(any(self.outputs.iterdir()))

    def test_enabled_endpoint_checks_host_origin_session_and_typed_fields(self):
        with self.serving():
            revision = self.configure()
            req = self.request_prepare(revision)
            for header in ({"Origin":"https://other.example"},{"X-Studio-Session":""},{"Host":"other.example"}):
                with self.subTest(header=header):
                    self.assertEqual(self.post(req, headers=header)[0], 403)
            for invalid in (dict(req, executable=str(self.executable)), dict(req, host="blender"),
                            dict(req, revision=False), dict(action="unsupported"), dict(action="cancel")):
                with self.subTest(invalid=invalid):
                    self.assertGreaterEqual(self.post(invalid)[0], 400)
            self.assertFalse(any(self.outputs.iterdir()))

    def test_revision_checked_at_prepare_and_again_at_start(self):
        with self.serving():
            req = self.prepared_start()
            self.configure(targets=["Different"])
            self.assertEqual(self.post(req)[0], 409)
            self.assertEqual(self.post(self.request_prepare(req["revision"]))[0], 409)
            self.assertFalse(any(self.outputs.iterdir()))

    def test_external_scene_change_invalidates_unchanged_graph_confirmation(self):
        with self.serving():
            start = self.prepared_start()
            self.scene.write_bytes(b"changed after confirmation - not the preflight scene")
            self.assertEqual(self.post(start)[0], 409)
            self.assertEqual(list(self.outputs.iterdir()), [])

    def test_previewable_zip_option_is_not_authorized_for_web_execution(self):
        with self.serving():
            revision = self.configure()
            path = "/api/authoring"
            updated = self.expect_ok(dict(action="edit", workspace=self.workspace, revision=revision,
                                          operations=[dict(kind="params", id="result", values={"zip":True})]), path)
            self.assertTrue(self.expect_ok(dict(action="preflight", workspace=self.workspace,
                                                revision=updated["revision"]), path)["ready"])
            code, reply = self.post(self.request_prepare(updated["revision"]))
            self.assertEqual(code, 400, reply)
            self.assertFalse(any(self.outputs.iterdir()))

    def test_preflight_rejects_unapproved_roots_and_existing_outputs(self):
        with self.serving():
            outside_scene = self.root / "other.blend"
            outside_scene.write_bytes(self.scene.read_bytes())
            outside_dir = self.root / "unapproved"
            outside_dir.mkdir()
            for source, output in ((outside_scene,self.outputs),(self.scene,outside_dir)):
                revision = self.configure(source=source, output=output)
                self.assertGreaterEqual(self.post(self.request_prepare(revision))[0], 400)
                self.assertEqual(list(output.iterdir()), [])
            revision = self.configure()
            prepared = self.expect_ok(self.request_prepare(revision))
            output = Path(prepared["outputs"][0])
            # Windows can spell the same temp directory with its 8.3 alias.
            self.assertTrue(output.parent.samefile(self.outputs))
            output.write_bytes(b"do not replace")
            start = dict(action="start", workspace=self.workspace, revision=revision,ticket=prepared["ticket"])
            self.assertGreaterEqual(self.post(start)[0], 400)
            self.assertEqual(output.read_bytes(), b"do not replace")

    @contextmanager
    def controlled_child(self, script):
        # Keep the real HTTP service, planner, launcher, poller and completion
        # verifier. Substitute only the trusted child in these lifecycle tests;
        # the separate Blender case below does not patch production behavior.
        from workflow_studio.native_run import prepare_run
        child = self.programs / "child.py"
        child.write_text(script, encoding="utf8")
        def build(*args, **kwargs):
            request = prepare_run(*args, **kwargs)
            request.program, request.args = sys.executable, [str(child)]
            return request
        with patch("workflow_studio.native_run.prepare_run", side_effect=build):
            yield

    def test_two_simultaneous_starts_do_not_launch_twice_and_cancel_is_visible(self):
        marker = self.programs / "started"
        script = ("from pathlib import Path\nimport time\nwith Path(__file__).with_name('started').open('ab') as f: "
                  "f.write(b'x')\ntime.sleep(20)\n")
        with self.controlled_child(script), self.serving():
            start = self.prepared_start()
            gate = threading.Barrier(2)
            def send():
                gate.wait(timeout=4)
                return self.post(start)
            with ThreadPoolExecutor(max_workers=2) as pool:
                replies = [f.result(timeout=10) for f in [pool.submit(send),pool.submit(send)]]
            accepted = [r["runId"] for code,r in replies if code==200]
            self.assertEqual(len(set(accepted)), 1, replies)
            ident = accepted[0]
            until = time.monotonic()+5
            while (not marker.exists() or marker.stat().st_size == 0) and time.monotonic()<until:
                time.sleep(.03)
            self.assertTrue(marker.exists() and marker.stat().st_size > 0, "Run must progress without status polling")
            self.assertEqual(marker.read_bytes(), b"x")
            state = self.expect_ok(dict(action="status", runId=ident))
            self.assertEqual(state["status"], "running", state)
            self.expect_ok(dict(action="cancel", runId=ident))
            self.assertEqual(self.terminal_state(ident)["status"], "cancelled")
            self.assertEqual(marker.read_bytes(), b"x")
            self.assertFalse(any(self.outputs.iterdir()))

    def test_nonzero_exit_and_missing_receipt_never_report_success(self):
        for code, terminal in ((17,"failed"),(0,"unknown")):
            with self.subTest(exit_code=code), self.controlled_child("raise SystemExit(%d)" % code), self.serving():
                started = self.expect_ok(self.prepared_start())
                state = self.terminal_state(started["runId"])
                self.assertEqual(state["status"], terminal, state)
                self.assertTrue(state.get("message"), state)
                self.assertFalse(state["receipt"]["verified"], state)
                self.assertEqual(state["outputs"], [])
                if code != 0:
                    self.assertEqual(list(self.outputs.iterdir()), [])
                else:
                    stage, = self.outputs.iterdir()
                    self.assertTrue(stage.is_dir())
                    self.assertRegex(stage.name,r"^\.zgy-owned-[0-9a-f]{32}$")
                    marker, = stage.iterdir()
                    self.assertEqual(marker.name,".zgy-owner-"+stage.name[len(".zgy-owned-"):]+".json")
                    self.assertTrue(marker.is_file())
                    self.assertEqual(list(self.outputs.glob("*.fbx")),[])

    def test_separate_servers_sharing_drafts_only_start_one_worker(self):
        marker = self.programs / "one-worker"
        with self.controlled_child("from pathlib import Path\nimport time\nwith Path(__file__).with_name('one-worker').open('ab') as f: f.write(b'x')\ntime.sleep(18)"), self.serving() as first:
            first_req = self.prepared_start()
            with self.serving() as second:
                second_req = self.prepared_start()
                gate = threading.Barrier(2)
                def send(req, endpoint):
                    gate.wait(timeout=4)
                    return self.post(req, session=endpoint)
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(send, r, ep) for r, ep in ((first_req,first),(second_req,second))]
                    replies = [f.result(timeout=10) for f in futures]
                # A concurrent writer may hit the existing draft-store lock
                # (503) before the execution reservation (409); neither may run.
                self.assertEqual(sum(code == 200 for code, _ in replies), 1, replies)
                self.assertTrue(all(code in {200,409,503} for code, _ in replies), replies)
                winner = next(i for i,(code, _) in enumerate(replies) if code == 200)
                ident = replies[winner][1]["runId"]
                until = time.monotonic()+5
                while (not marker.exists() or marker.stat().st_size == 0) and time.monotonic()<until:
                    time.sleep(.03)
                self.assertTrue(marker.exists() and marker.stat().st_size > 0)
                self.assertEqual(marker.read_bytes(), b"x")
                self.assertEqual(self.post(dict(action="cancel", runId=ident), session=(first,second)[winner])[0], 200)
        self.assertEqual(marker.read_bytes(), b"x")

    def test_incomplete_marker_recovers_unknown_and_never_replays(self):
        journal = self.root/"drafts"/".execution"
        journal.mkdir(parents=True)
        marker = journal/"active.json"
        original = b'{"schema":1,"runId":null}'
        marker.write_bytes(original)
        with self.serving():
            state = self.expect_ok(dict(action="status"))
            self.assertEqual((state["status"],state["runId"]), ("unknown",None))
            revision = self.configure()
            self.assertEqual(self.post(self.request_prepare(revision))[0], 409)
            self.assertEqual(self.expect_ok(dict(action="status"))["status"], "unknown")
        self.assertEqual(marker.read_bytes(), original)
        self.assertFalse(any(self.outputs.iterdir()))

    def test_poll_fault_is_durable_unknown_and_never_succeeded(self):
        with self.serving(), patch("workflow_studio.native_run.NativeWorkflowRun.poll", side_effect=RuntimeError("fixture polling fault")):
            run = self.expect_ok(self.prepared_start())["runId"]
            state = self.terminal_state(run)
            self.assertEqual(state["status"], "unknown", state)
            self.assertFalse(state["receipt"]["verified"])
        with self.serving():
            latest = self.expect_ok(dict(action="status"))
            self.assertEqual((latest["runId"],latest["status"]), (run,"unknown"))
            self.assertFalse(latest["receipt"]["verified"])
        self.assertFalse(any(self.outputs.iterdir()))

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"), "set ZGY_TEST_BLENDER for real Blender FBX round-trip")
    def test_blender_binary_round_trip_preserves_source_and_selection(self):
        self.executable = Path(os.environ["ZGY_TEST_BLENDER"]).resolve(strict=True)
        self.assertTrue(self.executable.is_file())
        def host(script, *args):
            env = dict(os.environ, BLENDER_USER_CONFIG=str(self.root/"blender-config"),
                       BLENDER_USER_SCRIPTS=str(self.root/"blender-scripts"),
                       BLENDER_USER_DATAFILES=str(self.root/"blender-data"))
            proc = subprocess.run([str(self.executable), "--background","--factory-startup","--disable-autoexec",
                                   "--threads","1","--python-exit-code","17","--python-expr",script,"--",
                                   *map(str,args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  env=env, cwd=self.root, timeout=90)
            self.assertEqual(proc.returncode, 0, proc.stdout.decode(errors="replace")[-2400:])
        host("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
             "bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='Body';"
             "bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='Exclude';"
             "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])", self.scene)
        before = hashlib.sha256(self.scene.read_bytes()).digest()
        with self.serving():
            started = self.expect_ok(self.prepared_start())
            state = self.terminal_state(started["runId"], timeout=120)
            self.assertEqual(state["status"], "succeeded", state)
            self.assertEqual(hashlib.sha256(self.scene.read_bytes()).digest(), before)
            outputs = list(self.outputs.glob("*.fbx"))
            self.assertEqual(len(outputs), 1)
            self.assertEqual(state["outputs"], [str(outputs[0])], state)
            self.assertTrue(state["receipt"]["verified"], state)
            self.assertEqual(state["progress"], {"done":1, "total":1})
            final_node = next(n for n in state["receipt"]["nodes"] if n["path"] == ["result"])
            self.assertEqual((final_node["state"], final_node["outputs"]), ("succeeded", [str(outputs[0])]))
            with outputs[0].open("rb") as f:
                self.assertTrue(f.read(23).startswith(b"Kaydara FBX Binary"))
            host("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
                 "bpy.ops.import_scene.fbx(filepath=sys.argv[-1]);"
                 "assert {o.name for o in bpy.context.scene.objects if o.type=='MESH'}=={'Body'}",
                 outputs[0])
            self.assertEqual(hashlib.sha256(self.scene.read_bytes()).digest(), before)
        # New random session, same workspace. Status is recovered from disk, not retried.
        with self.serving():
            for payload in (dict(action="status"), dict(action="status",runId=started["runId"])):
                recovered = self.expect_ok(payload)
                self.assertEqual((recovered["runId"],recovered["status"]), (started["runId"],"succeeded"))
                self.assertTrue(recovered["receipt"]["verified"])
                self.assertEqual(recovered["outputs"], [str(outputs[0])])
            self.assertEqual(list(self.outputs.iterdir()), outputs)
