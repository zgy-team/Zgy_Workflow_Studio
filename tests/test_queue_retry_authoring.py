"""通过本机 HTTP 和隔离的真实子进程测试队列重新预检；不使用生产场景。"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
import subprocess
from pathlib import Path
import secrets
import threading
import unittest

import test_queue_authoring as fixtures
from workflow_studio.web_queue import MAX_ITEMS, WebQueue


class QueueRetryContract(unittest.TestCase):
    def setUp(self):
        self.q = fixtures.QueueAuthoringTests("runTest")
        self.q.setUp()
        self.addCleanup(self.q.doCleanups)
        self.w = self.q.web
        self.base = self.w.root / "drafts" / ".execution"
        self.queue_file = self.base / "queue" / "queue.json"

    def stopped(self, status="failed"):
        child = {"failed": "raise SystemExit(9)", "unknown": "pass",
                 "cancelled": "import time; time.sleep(30)"}[status]
        with self.w.controlled_child(child), self.w.serving():
            params, _ = self.q.preparation("Original")
            initial = self.q.call("enqueue", **params)
            self.q.start(initial)
            if status == "cancelled":
                active = self.q.wait(lambda d: bool(d["active"] and d["items"][0]["runId"]))
                self.q.call("queuePause", batchId=active["batchId"])
            final = self.q.wait(lambda d: not d["active"] and d["items"][0]["status"] == status)
        return final, final["items"][0], params

    def request(self, q, item, ticket=None):
        r = dict(action="queueReprepare" if ticket is None else "queueReenqueue",
                 id=item["id"], queueRevision=q["queueRevision"])
        if ticket is not None:
            r["ticket"] = ticket
        return r

    def rejected(self, req):
        before = self.queue_file.read_bytes()
        code, reply = self.w.post(req)
        self.assertGreaterEqual(code, 400, reply)
        self.assertEqual(before, self.queue_file.read_bytes())

    def test_retry_uses_frozen_graph_preserves_history_and_enqueues_once(self):
        q, item, original = self.stopped()
        ledger = self.base / item["runId"]
        evidence = {p: p.read_bytes() for p in ledger.rglob("*") if p.is_file()}
        with self.w.serving():
            # Current editor draft can be unrelated to the historical row.
            self.q.preparation("Different")
            before = self.queue_file.read_bytes()
            approved = self.w.expect_ok(self.request(q, item))
            self.assertEqual(item["outputs"], approved["outputs"])
            self.assertEqual(item["revision"], approved["revision"])
            self.assertNotEqual(original["ticket"], approved["ticket"])
            self.assertEqual(before, self.queue_file.read_bytes())
            self.rejected(self.request(q, item, original["ticket"]))
            # A fresh approval is never an ordinary direct-start ticket.
            self.rejected(dict(action="start", workspace=item["workspace"], revision=item["revision"],
                               ticket=approved["ticket"]))
            approved = self.w.expect_ok(self.request(q, item))
            req = self.request(q, item, approved["ticket"])
            barrier = threading.Barrier(2)
            def send(_):
                barrier.wait(timeout=5)
                return self.w.post(req)
            with ThreadPoolExecutor(max_workers=2) as ex:
                replies = list(ex.map(send, [0,1]))
            okay = [d for code,d in replies if code == 200]
            self.assertEqual(1, len(okay), replies)
            new = okay[0]
            self.assertFalse(new["active"])
            self.rejected(self.request(new, item))
            self.assertEqual([r["status"] for r in new["items"]], ["failed", "pending"])
            self.assertEqual(new["items"][0], item)
            retried = new["items"][1]
            self.assertNotEqual(item["id"], retried["id"])
            self.assertFalse(retried["runId"])
            self.assertEqual(item["outputs"], retried["outputs"])
            self.assertEqual([r["runId"] for r in self.q.call("history")["items"]], [item["runId"]])
            self.assertFalse(any(Path(p).exists() for p in item["outputs"]))
            self.assertEqual({p:p.read_bytes() for p in ledger.rglob("*") if p.is_file()}, evidence)
        with self.w.serving():
            self.assertEqual(new["items"], self.q.call("queue")["items"])

    def test_cancelled_retry_ticket_expires_on_restart(self):
        q, row, _ = self.stopped("cancelled")
        with self.w.serving():
            prepared = self.w.expect_ok(self.request(q,row))
        with self.w.serving():
            self.rejected(self.request(q,row,prepared["ticket"]))
            fresh = self.w.expect_ok(self.request(q,row))
            self.assertNotEqual(prepared["ticket"],fresh["ticket"])
            state = self.w.expect_ok(self.request(q,row,fresh["ticket"]))
            self.assertEqual(["cancelled","pending"], [r["status"] for r in state["items"]])
            self.assertFalse(state["active"])

    def test_changed_source_refused_after_preparation_and_no_reuse(self):
        q,row,_ = self.stopped()
        with self.w.serving():
            approved = self.w.expect_ok(self.request(q,row))
            (self.w.sources/"Original.blend").write_bytes(b"changed source after new preflight")
            self.rejected(self.request(q,row,approved["ticket"]))
            self.rejected(self.request(q,row))

    def test_occupied_output_never_overwritten(self):
        q,row,_ = self.stopped()
        with self.w.serving():
            a = self.w.expect_ok(self.request(q,row))
            out = Path(row["outputs"][0])
            out.write_bytes(b"user-owned replacement")
            self.rejected(self.request(q,row,a["ticket"]))
            self.rejected(self.request(q,row))
            self.assertEqual(out.read_bytes(),b"user-owned replacement")

    def test_unknown_pending_active_and_stale_confirmations_refused(self):
        q,row,_ = self.stopped("unknown")
        with self.w.serving():
            self.rejected(self.request(q,row))
        # Separate fresh queue for in-flight/unsent rows; don't clear the unknown marker.
        with self.w.serving():
            state = self.q.add("Later")
            self.rejected(self.request(state,state["items"][-1]))

    def test_active_or_stale_queue_revision_does_not_reenqueue(self):
        q,row,_ = self.stopped()
        with self.w.serving(), self.w.controlled_child("import time; time.sleep(30)"):
            p = self.w.expect_ok(self.request(q,row))
            changed = self.q.add("Sibling")
            self.rejected(self.request(q,row,p["ticket"]))
            self.q.start(changed)
            active = self.q.wait(lambda d: d["active"] and d["items"][-1]["runId"])
            self.rejected(self.request(active,row))
            self.rejected(self.request(active,active["items"][-1]))
            self.q.call("queuePause",batchId=active["batchId"])
            self.q.wait(lambda d: not d["active"])

    def test_full_queue_rejects_new_preflight_without_mutating_existing_rows(self):
        q, row, _ = self.stopped()
        with self.w.serving():
            approval = self.w.expect_ok(self.request(q, row))
            # Fill only the isolated queue through its real persistence API:
            # these inert historical rows need no DCC processes or outputs.
            queue = WebQueue(self.base)
            with queue.edit(q["queueRevision"]) as doc:
                template = doc["items"][0]
                doc["items"].extend(dict(template, id=secrets.token_hex(16), runId=None)
                                    for _ in range(MAX_ITEMS-1))
            state = self.q.call("queue")
            before = self.queue_file.read_bytes()
            self.assertEqual(len(state["items"]), MAX_ITEMS)
            code, reply = self.w.post(self.request(state, row))
            self.assertGreaterEqual(code, 400, reply)
            self.assertIn("队列已满", str(reply))
            self.assertEqual(before, self.queue_file.read_bytes())
            self.rejected(self.request(q, row, approval["ticket"]))
            self.assertEqual(state["items"], self.q.call("queue")["items"])

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"), "set ZGY_TEST_BLENDER for real retry FBX round-trip")
    def test_real_blender_retry_exports_only_original_selection(self):
        w = self.w
        w.executable = Path(os.environ["ZGY_TEST_BLENDER"]).resolve(strict=True)
        env = dict(os.environ, BLENDER_USER_CONFIG=str(w.root/"cfg"),
                   BLENDER_USER_SCRIPTS=str(w.root/"scripts"),
                   BLENDER_USER_DATAFILES=str(w.root/"data"))

        def blender(script, *args):
            proc = subprocess.run([str(w.executable), "--background", "--factory-startup",
                                   "--disable-autoexec", "--threads", "1", "--python-exit-code", "17",
                                   "--python-expr", script, "--", *map(str, args)], env=env,
                                  cwd=w.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
            self.assertEqual(proc.returncode, 0, proc.stdout.decode(errors="replace")[-2000:])

        source = w.sources/"Original.blend"
        blender("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
                "bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='Original';"
                "bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='Exclude';"
                "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])", source)
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        source_sha = digest(source)
        q, row, _ = self.stopped()
        self.assertEqual(digest(source), source_sha)
        old_dir = self.base/row["runId"]
        evidence = {p:digest(p) for p in old_dir.rglob("*") if p.is_file()}
        out, = map(Path, row["outputs"])
        self.assertFalse(out.exists())
        with w.serving():
            # The real host is restored; retry approval describes frozen work,
            # not the current editable graph.
            self.q.preparation("Different")
            plan = w.expect_ok(self.request(q,row))
            queued = w.expect_ok(self.request(q,row,plan["ticket"]))
            self.assertEqual(["failed","pending"],[i["status"] for i in queued["items"]])
            self.assertFalse(queued["active"])
            self.assertFalse(out.exists())
            self.q.start(queued)
            final = self.q.wait(lambda d: not d["active"] and d["items"][-1]["status"] not in {"pending","running"},120)
            self.assertEqual(final["items"][0],row)
            fresh = final["items"][1]
            self.assertEqual(fresh["status"],"succeeded",final)
            self.assertNotEqual(fresh["runId"],row["runId"])
            receipt = self.q.call("status",runId=fresh["runId"])
            self.assertTrue(receipt["receipt"]["verified"],receipt)
            self.assertEqual(receipt["outputs"],row["outputs"])
            blender("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
                    "bpy.ops.import_scene.fbx(filepath=sys.argv[-1]);"
                    "assert {o.name for o in bpy.context.scene.objects if o.type=='MESH'}=={'Original'}",
                    out)
            output_stamp = (digest(out),out.stat().st_mtime_ns)
        with w.serving():
            self.assertEqual(final["items"],self.q.call("queue")["items"])
            w.post(dict(action="queueStart",queueRevision=final["queueRevision"]))
            self.assertEqual({i["runId"] for i in self.q.call("history")["items"]},
                             {row["runId"],fresh["runId"]})
            self.assertEqual(output_stamp,(digest(out),out.stat().st_mtime_ns))
            self.assertEqual({p:digest(p) for p in old_dir.rglob("*") if p.is_file()},evidence)
            self.assertEqual(digest(source),source_sha)

    def test_restarted_with_other_host_or_authorized_roots_fails_closed(self):
        q,row,_ = self.stopped()
        for attr, filename in (("sources","other-input"),("outputs","other-output")):
            old = getattr(self.w,attr)
            folder = self.w.root/filename
            folder.mkdir()
            try:
                setattr(self.w,attr,folder)
                with self.w.serving():
                    self.rejected(self.request(q,row))
            finally:
                setattr(self.w,attr,old)
        other = self.w.root / "other-host" / self.w.executable.name
        other.parent.mkdir()
        other.touch()
        other.chmod(0o700)
        self.w.executable = other
        with self.w.serving():
            self.rejected(self.request(q,row))


if __name__ == "__main__":
    unittest.main()
