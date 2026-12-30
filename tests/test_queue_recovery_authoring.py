"""恢复必须证明已经结束，不能把一次状态核对变成第二次导出。

这些测试使用正常 HTTP 入口，先让真实队列/进程生成终态回执，然后
仅回滚临时目录的队列与标记文件，模拟回执已落盘但队列尚未落盘。
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

import test_queue_authoring as queue_fixtures


class QueueRecoveryContract(unittest.TestCase):
    def setUp(self):
        self.q = queue_fixtures.QueueAuthoringTests("runTest")
        self.q.setUp()
        self.addCleanup(self.q.doCleanups)
        self.w = self.q.web
        self.base = self.w.root / "drafts" / ".execution"
        self.queue_file = self.base / "queue" / "queue.json"
        self.marker = self.base / "active.json"

    def call(self, action, **params):
        return self.q.call(action, **params)

    def running(self):
        return self.q.wait(lambda v: any(i["runId"] and i["status"] == "running" for i in v["items"]))

    def fixture(self, name="Primary", cancel=False, failed=False):
        w = self.w
        gate = w.root / (name + ".go")
        # Hold the synthetic child until the queue claim is durably captured.
        child = (w.controlled_child(
            "import time\nfrom pathlib import Path\ngate = Path(%r)\n" % str(gate)
            + "for _ in range(400):\n if gate.exists(): raise SystemExit(13)\n time.sleep(.025)\nraise SystemExit(18)"
        ) if failed else self.q.gated_child(lambda _: gate))
        with w.serving(), child:
            self.q.add(name)
            # Add this *after* start (not part of the approved batch); it must
            # remain pending after both a normal run and a reconciled run.
            self.q.start(self.call("queue"))
            self.running()
            active = self.q.add(name + "Later")
            item = active["items"][0]
            snapshots = self.queue_file.read_bytes(), self.marker.read_bytes()
            if cancel:
                self.call("queuePause", batchId=active["batchId"])
            else:
                gate.touch()
            state = self.q.wait(lambda v: not v["active"])
            self.assertEqual(state["items"][0]["status"], "cancelled" if cancel else "failed" if failed else "succeeded", state)
        self.queue_file.write_bytes(snapshots[0])
        self.marker.write_bytes(snapshots[1])
        return dict(id=item["id"], runId=item["runId"], queueRevision=active["queueRevision"]), item

    def ledger_files(self, run):
        directory = self.base / run
        return {str(p.relative_to(directory)): p.read_bytes() for p in directory.rglob("*") if p.is_file()}

    def assert_refused_unchanged(self, req):
        original = self.queue_file.read_bytes()
        guard = self.marker.read_bytes() if self.marker.exists() else None
        code, reply = self.w.post(dict(action="queueReconcile", **req))
        self.assertGreaterEqual(code, 400, reply)
        self.assertEqual(self.queue_file.read_bytes(), original)
        self.assertEqual(self.marker.read_bytes() if self.marker.exists() else None, guard)

    def test_restart_requires_explicit_exact_reconciliation_not_replay(self):
        req, item = self.fixture()
        run = req["runId"]
        out = Path(item["outputs"][0])
        contents = out.read_bytes(), out.stat().st_mtime_ns
        evidence = self.ledger_files(run)
        with self.w.serving():
            q = self.call("queue")
            self.assertEqual([i["status"] for i in q["items"]], ["unknown", "pending"])
            self.assertFalse(q["active"])
            self.assert_refused_unchanged(dict(req, queueRevision="0"))
            self.assert_refused_unchanged(dict(req, id=q["items"][1]["id"]))
            self.assert_refused_unchanged(dict(req, runId="f" * 32))
            self.assertTrue(self.marker.exists())
            # A check is never permission to start (even the pending sibling).
            with patch("workflow_studio.native_run.subprocess.Popen", side_effect=AssertionError("unexpected replay")):
                matched = self.call("queueReconcile", **req)
                self.assertEqual([i["status"] for i in matched["items"]], ["succeeded", "pending"])
                self.assertFalse(matched["active"])
                self.assertNotEqual(req["queueRevision"], matched["queueRevision"])
                self.assert_refused_unchanged(req)
            self.assertFalse(self.marker.exists())
            self.assertEqual(self.ledger_files(run), evidence)
            self.assertEqual((out.read_bytes(), out.stat().st_mtime_ns), contents)
            self.assertEqual([i["runId"] for i in self.call("history")["items"]], [run])
            self.assertFalse(Path(matched["items"][1]["outputs"][0]).exists())
        with self.w.serving():
            self.assertEqual(self.call("queue")["items"], matched["items"])

    def test_cancelled_reconciles_as_cancelled_not_success_or_retry(self):
        req, item = self.fixture(cancel=True)
        with self.w.serving():
            with patch("workflow_studio.native_run.subprocess.Popen", side_effect=AssertionError("unexpected replay")):
                q = self.call("queueReconcile", **req)
            self.assertEqual([i["status"] for i in q["items"]], ["cancelled", "pending"])
            self.assertFalse(q["active"])
            self.assertFalse(Path(item["outputs"][0]).exists())
            self.assertEqual(len(self.call("history")["items"]), 1)

    def test_failed_reconciliation_after_transient_write_error_and_lost_reply(self):
        req, item = self.fixture(failed=True)
        with self.w.serving() as first:
            with patch("workflow_studio.web_queue._replace", side_effect=OSError("test: disk full")):
                self.assert_refused_unchanged(req)
            with self.w.serving() as second:
                barrier = threading.Barrier(2)
                def commit(session):
                    barrier.wait(timeout=5)
                    return self.w.post(dict(action="queueReconcile", **req), session=session)[0]
                # Two HTTP clients use the same observed revision. Exactly one
                # may commit, and neither may schedule another host process.
                with patch("workflow_studio.native_run.subprocess.Popen", side_effect=AssertionError("unexpected replay")):
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        codes = list(pool.map(commit, (first, second)))
                self.assertEqual(codes.count(200), 1, codes)
                self.assertTrue(all(code == 200 or code >= 400 for code in codes))
            q = self.call("queue")
            self.assertEqual([i["status"] for i in q["items"]], ["failed", "pending"])
            self.assertFalse(self.marker.exists())
            self.assertFalse(Path(item["outputs"][0]).exists())
            self.assertEqual(len(self.call("history")["items"]), 1)

    def test_terminal_written_but_exact_marker_remains(self):
        req, _ = self.fixture()
        old_guard = self.marker.read_bytes()
        with self.w.serving():
            matched = self.call("queueReconcile", **req)
        self.marker.write_bytes(old_guard)
        with self.w.serving():
            # Simulate interruption after terminal queue commit, before marker
            # cleanup. The original run remains terminal, never a pending job.
            before = self.queue_file.read_bytes()
            code, reply = self.w.post(dict(action="queueRemove", id=req["id"], queueRevision=matched["queueRevision"]))
            self.assertGreaterEqual(code, 400, reply)
            self.assertEqual(self.queue_file.read_bytes(), before)
            self.assertEqual(self.marker.read_bytes(), old_guard)
            final = self.call("queueReconcile", **dict(req, queueRevision=matched["queueRevision"]))
            self.assertFalse(self.marker.exists())
            self.assertEqual([i["status"] for i in self.call("queue")["items"]], ["succeeded", "pending"])
            self.assertEqual(len(self.call("history")["items"]), 1)
            rest = self.call("queueRemove", id=req["id"], queueRevision=final["queueRevision"])
            self.assertEqual([i["status"] for i in rest["items"]], ["pending"])
            self.assertFalse(rest["active"])

    def test_old_missing_contradictory_and_changed_evidence_stay_unknown(self):
        req, item = self.fixture()
        directory = self.base / req["runId"]
        receipt = directory / "queue-receipt.json"
        ledger = directory / "ledger.json"
        web = directory / "web.json"
        self.assertTrue(receipt.is_file())
        def alter_json(path, **updates):
            return json.dumps(dict(json.loads(path.read_bytes()), **updates)).encode("utf-8")
        output = Path(item["outputs"][0])
        cases = [(receipt, None), (receipt, b"{}"), (ledger, alter_json(ledger, state="running")),
                 (web, alter_json(web, revision="another-revision")), (self.marker, alter_json(self.marker, runId="f" * 32)),
                 (output, None), (output, b"changed result")]
        with self.w.serving():
            for path, changed in cases:
                with self.subTest(target=path.name, modified=changed is not None):
                    saved = path.read_bytes()
                    stat = path.stat()
                    if changed is None:
                        path.unlink()
                    else:
                        path.write_bytes(changed)
                    try:
                        self.assert_refused_unchanged(req)
                        self.assertEqual(self.call("queue")["items"][0]["status"], "unknown")
                    finally:
                        path.write_bytes(saved)
                        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            self.assertEqual(len(self.call("history")["items"]),1)

    def test_other_server_cannot_reconcile_live_child_or_release_guard(self):
        w = self.w
        gate = w.root / "permit"
        with w.serving(), self.q.gated_child(lambda _: gate):
            self.q.start(self.q.add("Owned"))
            active = self.running()
            item = active["items"][0]
            try:
                with w.serving():
                    req = dict(id=item["id"], runId=item["runId"], queueRevision=active["queueRevision"])
                    self.assertEqual(self.call("queue")["items"][0]["status"], "unknown")
                    self.assert_refused_unchanged(req)
                    self.assertFalse(Path(item["outputs"][0]).exists())
            finally:
                gate.touch()
            final = self.q.wait(lambda v: not v["active"])
            self.assertEqual(final["items"][0]["status"], "succeeded")

    def test_proven_terminal_still_refuses_a_live_coordinator_in_another_process(self):
        # Both real receipts and queue identity are already valid. The lease
        # is the *only* reason this attempt must not release the durable marker.
        req, _ = self.fixture()
        root = Path(__file__).resolve().parents[1]
        child_code = ("import sys\nfrom workflow_studio.web_run_history import RunHistory\n"
                      "with RunHistory(sys.argv[1]).exclusive():\n print('leased',flush=True)\n sys.stdin.readline()")
        with subprocess.Popen([sys.executable, "-B", "-c", child_code, str(self.base)],
                              cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True) as child:
            try:
                self.assertEqual(child.stdout.readline().strip(), "leased")
                with self.w.serving():
                    self.assert_refused_unchanged(req)
            finally:
                child.communicate(input="release\n",timeout=10)
        self.assertEqual(child.returncode, 0)
        with self.w.serving():
            self.assertEqual(self.call("queueReconcile", **req)["items"][0]["status"], "succeeded")

    def test_run_log_is_bounded_by_run_and_read_only(self):
        req, _ = self.fixture()
        run = req["runId"]
        log = self.base / run / "worker.log"
        # Synthetic multilingual log, with trailing text past the tail limit.
        log.write_bytes(b"not the tail\n" + ("输出状态\n" * 4000 + "最后一行\n").encode("utf-8"))
        queue, guard = self.queue_file.read_bytes(), self.marker.read_bytes()
        evidence = self.ledger_files(run)
        with self.w.serving():
            reply = self.call("log", runId=run)
            self.assertEqual(reply["runId"], run)
            self.assertTrue(reply["truncated"])
            self.assertLessEqual(len(reply["text"].encode("utf-8")), 16*1024+4)
            self.assertTrue(reply["text"].endswith("最后一行\n"))
            self.assertNotIn("not the tail", reply["text"])
            code, _ = self.w.post(dict(action="log", runId=run, path="worker.log"))
            self.assertGreaterEqual(code,400)
            self.assertEqual(self.queue_file.read_bytes(), queue)
            self.assertEqual(self.marker.read_bytes(), guard)
            self.assertEqual(self.ledger_files(run), evidence)
            log.unlink()
            empty = self.call("log", runId=run)
            self.assertEqual((empty["text"], empty["truncated"]), ("", False))
            self.assertFalse(log.exists())

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"), "set ZGY_TEST_BLENDER for real export recovery")
    def test_blender_fbx_reconcile_without_regeneration(self):
        w = self.w
        w.executable = Path(os.environ["ZGY_TEST_BLENDER"]).resolve(strict=True)
        env = dict(os.environ, BLENDER_USER_CONFIG=str(w.root/"cfg"), BLENDER_USER_SCRIPTS=str(w.root/"scripts"),
                   BLENDER_USER_DATAFILES=str(w.root/"data"))
        def blender(script, *args):
            r = subprocess.run([str(w.executable), "--background", "--factory-startup", "--disable-autoexec", "--threads", "1",
                                "--python-exit-code","17","--python-expr",script,"--",*map(str,args)], cwd=w.root,env=env,
                               capture_output=True,timeout=90)
            self.assertEqual(r.returncode,0,r.stdout.decode(errors="replace")[-800:]+r.stderr.decode(errors="replace")[-800:])
        name = "RecoveryBody"
        source = w.sources / (name + ".blend")
        blender("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
                "bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name=sys.argv[-2];"
                "bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='Excluded';"
                "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])",name,source)
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        source_before = digest(source)
        with w.serving():
            self.q.start(self.q.add(name))
            # _start_queue returns only once the run ID and marker are persisted.
            # Capture before Blender exits; no fixture fakes its native receipts.
            active = self.running()
            item = active["items"][0]
            snapshots = self.queue_file.read_bytes(), self.marker.read_bytes()
            final = self.q.wait(lambda v: not v["active"], 120)
            self.assertEqual(final["items"][0]["status"], "succeeded")
        self.queue_file.write_bytes(snapshots[0])
        self.marker.write_bytes(snapshots[1])
        out = Path(item["outputs"][0])
        before = digest(out), out.stat().st_mtime_ns
        with w.serving():
            with patch("workflow_studio.native_run.subprocess.Popen", side_effect=AssertionError("second Blender launch")):
                q = self.call("queueReconcile", id=item["id"], runId=item["runId"], queueRevision=active["queueRevision"])
            self.assertEqual(q["items"][0]["status"],"succeeded")
            self.assertEqual(len(self.call("history")["items"]),1)
            self.assertEqual((digest(out),out.stat().st_mtime_ns),before)
        blender("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
                "bpy.ops.import_scene.fbx(filepath=sys.argv[-1]);"
                "assert {o.name for o in bpy.context.scene.objects if o.type=='MESH'}=={sys.argv[-2]}",name,out)
        self.assertEqual(digest(source),source_before)
