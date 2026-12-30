"""Durable export queue acceptance tests, through the authenticated HTTP service."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

import test_run_authoring as fixtures


class QueueAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.web = fixtures.WebRunContract("runTest")
        self.addCleanup(self.web.doCleanups)
        self.web.setUp()

    def call(self, action, **params):
        return self.web.expect_ok(dict(action=action, **params))

    def preparation(self, name):
        w = self.web
        source = w.sources / (name + ".blend")
        if not source.exists():
            source.write_bytes(("synthetic " + name).encode())
        out = w.outputs / name
        out.mkdir(exist_ok=True)
        revision = w.configure(source=source, output=out, targets=[name])
        approved = self.call("prepare", workspace=w.workspace, revision=revision)
        return dict(workspace=w.workspace, revision=revision, ticket=approved["ticket"]), approved

    def add(self, name):
        params, approved = self.preparation(name)
        result = self.call("enqueue", **params)
        item = result["items"][-1]
        self.assertEqual(item["status"], "pending", result)
        self.assertEqual(item["outputs"], approved["outputs"])
        self.assertEqual((item["workspace"], item["revision"]), (params["workspace"], params["revision"]))
        return result

    def start(self, queue):
        return self.call("queueStart", queueRevision=queue["queueRevision"])

    def wait(self, predicate, timeout=15):
        deadline = time.monotonic() + timeout
        while True:
            state = self.call("queue")
            if predicate(state):
                return state
            self.assertLess(time.monotonic(), deadline, state)
            time.sleep(.04)

    def test_pending_restart_ticket_binding_removal_and_stale_confirmation(self):
        w = self.web
        with w.serving():
            self.assertEqual(self.call("queue")["items"], [])
            params, _ = self.preparation("Old")
            latest, reviewed = self.preparation("Current")
            for req in (params, dict(latest, ticket=params["ticket"]), dict(latest, revision=params["revision"]),
                        dict(latest, outputs=["not-the-reviewed-output"])):
                code, out = w.post(dict(action="enqueue", **req))
                self.assertGreaterEqual(code, 400, out)
            # Reprepare after refused approvals: a client must not assume the ticket remains usable.
            latest, reviewed = self.preparation("Current")
            first = self.call("enqueue", **latest)
            self.assertEqual(first["items"][0]["outputs"], reviewed["outputs"])
            code, _ = w.post(dict(action="enqueue", **latest))
            self.assertGreaterEqual(code, 400)
            queue = self.add("Next")
            self.assertEqual(len(queue["items"]), 2)
            self.assertEqual(w.post(dict(action="queueStart",queueRevision=first["queueRevision"]))[0], 409)
        with w.serving():
            restored = self.call("queue")
            self.assertFalse(restored["active"])
            self.assertEqual(restored["items"], queue["items"])
            self.assertFalse(self.call("history")["items"])
            for item in tuple(restored["items"]):
                restored = self.call("queueRemove", id=item["id"], queueRevision=restored["queueRevision"])
            self.assertFalse(restored["items"])
            self.assertFalse(self.call("history")["items"])
            self.assertFalse(list(w.outputs.rglob("*.fbx")))
        with w.serving():
            self.assertEqual(self.call("queue")["items"], [])

    def test_changed_source_or_occupied_output_never_starts_child(self):
        w = self.web
        with w.serving(), w.controlled_child("from pathlib import Path\nPath(__file__).with_name('started').touch()"):
            for name in ("Changed", "Occupied"):
                q = self.add(name)
                item = q["items"][-1]
                path = Path(item["outputs"][0])
                if name == "Changed":
                    (w.sources / (name+".blend")).write_bytes(b"new source content after enqueue")
                else:
                    path.write_bytes(b"someone else's output")
                # Pre-launch errors can be returned immediately or journaled asynchronously.
                code, data = w.post(dict(action="queueStart", queueRevision=q["queueRevision"]))
                if code == 200:
                    self.wait(lambda v: not v["active"] and v["items"][-1]["status"] != "pending")
                else:
                    self.assertIn(code, (400,409), data)
                self.assertFalse((w.programs/"started").exists())
                if name == "Occupied":
                    self.assertEqual(path.read_bytes(), b"someone else's output")
                else:
                    self.assertFalse(path.exists())
                q = self.call("queue")
                self.call("queueRemove", id=item["id"], queueRevision=q["queueRevision"])

    def check_stop(self, exit_code, expected):
        w = self.web
        child = ("from pathlib import Path\nwith Path(__file__).with_name('launches').open('ab') as f: "
                 "f.write(b'x')\nraise SystemExit(%d)" % exit_code)
        marker = w.programs / "launches"
        with w.serving(), w.controlled_child(child):
            self.add("A")
            self.start(self.add("B"))
            stopped = self.wait(lambda q: not q["active"] and q["items"][0]["status"] == expected)
            self.assert_batch(stopped, 2, False, **{expected:1, "pending":1})
            self.assertEqual(stopped["items"][1]["status"], "pending")
            self.assertEqual(marker.read_bytes(), b"x")
            ident = stopped["items"][0]["runId"]
            self.assertEqual(self.call("status", runId=ident)["status"], expected)
        with w.serving():
            state = self.call("queue")
            self.assertFalse(state["active"])
            self.assertEqual([i["status"] for i in state["items"]], [expected, "pending"])
            self.assertEqual(marker.read_bytes(), b"x")

    def test_child_failure_pauses_later_item(self):
        self.check_stop(8, "failed")

    def test_missing_success_receipt_pauses_later_item(self):
        self.check_stop(0, "unknown")

    def test_shared_queue_concurrent_start_launches_one_child_and_cancel_pauses(self):
        w = self.web
        marker = w.programs / "started"
        child = ("from pathlib import Path\nimport time\nwith Path(__file__).with_name('started').open('ab') as f:"
                 " f.write(b'x')\ntime.sleep(30)")
        for preferred in (None, 0, 1):
            with self.subTest(preferred=preferred), w.controlled_child(child), w.serving() as a:
                self.add("Slow%s"%preferred)
                q = self.add("Later%s"%preferred)
                with w.serving() as b:
                    req = dict(action="queueStart", queueRevision=q["queueRevision"])
                    barrier = threading.Barrier(2)
                    accepted = threading.Event()
                    def start(index):
                        barrier.wait(timeout=5)
                        if preferred is not None and index != preferred:
                            self.assertTrue(accepted.wait(timeout=5))
                        result = w.post(req, session=(a,b)[index])
                        if index == preferred:
                            accepted.set()
                        return result
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        replies = list(pool.map(start, (0,1)))
                    winners = [i for i,(code,_) in enumerate(replies) if code==200]
                    self.assertEqual(len(winners),1,replies)
                    if preferred is not None:
                        self.assertEqual(winners,[preferred],replies)
                    winner, loser = (a,b)[winners[0]], (a,b)[1-winners[0]]
                    until = time.monotonic() + 10
                    while (not marker.exists() or not marker.stat().st_size) and time.monotonic() < until:
                        time.sleep(.04)
                    self.assertEqual(marker.read_bytes(), b"x")
                    running = w.post(dict(action="queue"),session=winner)[1]
                    self.assert_batch(running, 2, True, running=1, pending=1)
                    ident = running["items"][0]["runId"]
                    self.assertTrue(ident)
                    other = w.post(dict(action="queue"),session=loser)[1]
                    self.assertIsNone(other["batchProgress"])
                    self.assertFalse(other["active"])
                    self.assertEqual([(i["id"],i["runId"]) for i in other["items"]],
                                     [(i["id"],i["runId"]) for i in running["items"]])
                    code, data = w.post(dict(action="cancel",runId=ident),session=winner)
                    self.assertEqual(code,200,data)
                    until = time.monotonic() + 10
                    while True:
                        final = w.post(dict(action="queue"),session=winner)[1]
                        if not final["active"] and final["items"][0]["status"]=="cancelled":
                            break
                        self.assertLess(time.monotonic(),until,final)
                        time.sleep(.04)
                    self.assert_batch(final, 2, False, cancelled=1, pending=1)
                    self.assertEqual(final["items"][1]["status"], "pending")
                    self.assertEqual(marker.read_bytes(), b"x")
                    other = w.post(dict(action="queue"),session=loser)[1]
                    self.assertIsNone(other["batchProgress"])
                    self.assertEqual(other["items"],final["items"])
                    self.assertEqual(other["queueRevision"],final["queueRevision"])
                    for item in final["items"]:
                        final = w.post(dict(action="queueRemove",id=item["id"],
                                           queueRevision=final["queueRevision"]),session=winner)[1]
                    marker.unlink()

    def test_malformed_queue_rejects_reads_and_mutations_without_overwriting(self):
        w = self.web
        with w.serving():
            self.add("A")
            q = self.add("B")
            path = w.root/"drafts"/".execution"/"queue"/"queue.json"
            original = path.read_bytes()
            def altered(*updates):
                doc = json.loads(original)
                for row,fields in enumerate(updates):
                    doc["items"][row].update(fields)
                # Preserve the checksum to exercise validators past the disk integrity gate.
                payload = {k: doc[k] for k in ("schema", "revision", "items")}
                doc["checksum"] = hashlib.sha256(json.dumps(payload, ensure_ascii=False,
                    sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf8")).hexdigest()
                return json.dumps(doc).encode()
            rid = "a"*32
            for raw in (b"{truncated", altered({"status":"pending","runId":rid}),
                        altered({"status":"succeeded","runId":None}),
                        altered({"status":"running"},{"status":"running"}),
                        altered({"status":"succeeded","runId":rid},{"status":"failed","runId":rid})):
                with self.subTest(raw=raw[:24]):
                    path.write_bytes(raw)
                    for req in (dict(action="queue"),dict(action="queueStart",queueRevision=q["queueRevision"]),
                                dict(action="queueRemove",id=q["items"][0]["id"],queueRevision=q["queueRevision"])):
                        code, result = w.post(req)
                        self.assertGreaterEqual(code,400,result)
                        self.assertEqual(path.read_bytes(),raw)
                    self.assertFalse(self.call("history")["items"])
                    self.assertFalse(list(w.outputs.rglob("*.fbx")))
            # A syntactically valid envelope with a broken graph may be listed,
            # but it must not permit any queue mutation or child launch.
            broken = altered({"graph": {"schema": 2}})
            path.write_bytes(broken)
            for req in (dict(action="queueStart",queueRevision=q["queueRevision"]),
                        dict(action="queueRemove",id=q["items"][0]["id"],queueRevision=q["queueRevision"])):
                self.assertGreaterEqual(w.post(req)[0],400)
                self.assertEqual(path.read_bytes(),broken)
            self.assertFalse(self.call("history")["items"])
            self.assertFalse(list(w.outputs.rglob("*.fbx")))

    @contextmanager
    def gated_child(self, gate_for, timeout=15):
        from workflow_studio.runtime.task_profile import prepare_run
        w = self.web
        child = w.programs/"gate.py"
        child.write_text(
            "import json,sys,time\nfrom pathlib import Path\ngate,token,receipt,*outs=sys.argv[1:]\n"
            f"print('worker opened',flush=True)\ndeadline=time.monotonic()+{int(timeout)}\nwhile not Path(gate).exists():\n"
            " if time.monotonic()>deadline: raise SystemExit(19)\n time.sleep(.02)\n"
            "print('worker finished',flush=True)\nfor p in outs: Path(p).write_bytes(b'synthetic export')\n"
            "Path(receipt).write_text(json.dumps(dict(schema=1,run_id=token,outputs=outs)))",encoding="utf8")
        def gated(*args,**kwargs):
            req = prepare_run(*args,**kwargs)
            req.program,req.args = sys.executable,[str(child),str(gate_for(req)),req.token,str(req.receipt),*map(str,req.outputs)]
            return req
        with patch("workflow_studio.native_run.prepare_run",side_effect=gated):
            yield

    def assert_batch(self, queue, total, active, **counts):
        batch = queue["batchProgress"]
        self.assertEqual(batch["active"], active)
        self.assertEqual(batch["total"], total)
        self.assertEqual(sum(batch["counts"].values()), total)
        self.assertEqual({k:v for k,v in batch["counts"].items() if v}, counts)

    def test_poll_thread_startup_failure_stops_clock_without_launching_child(self):
        w = self.web
        with w.serving(), w.controlled_child("raise AssertionError('unexpected child')"), patch(
                "workflow_studio.web_execution.WebExecution._start_poll",
                side_effect=RuntimeError("synthetic thread start failure")):
            self.start(self.add("NeverStarted"))
            queue = self.wait(lambda q: not q["active"])
            self.assert_batch(queue, 1, False, failed=1)
            ident = queue["items"][0]["runId"]
            first = self.call("status", runId=ident)
            self.assertIsInstance(first["elapsedSeconds"], int)
            time.sleep(1.05)
            self.assertEqual(self.call("status",runId=ident)["elapsedSeconds"],first["elapsedSeconds"])
            self.assertFalse(list(w.outputs.rglob("*.fbx")))

    def test_batch_progress_counts_only_confirmed_ids_and_elapsed_is_observed(self):
        w = self.web
        with w.serving(), self.gated_child(lambda _: w.root/"done"):
            self.assertIsNone(self.call("queue")["batchProgress"])
            self.add("First")
            second = self.add("Remove")["items"][-1]
            self.start(self.add("Last"))
            active = self.wait(lambda q: q["items"][0]["runId"])
            ident = active["items"][0]["runId"]
            self.assert_batch(active, 3, True, running=1, pending=2)
            late = self.add("Outside")
            removed = self.call("queueRemove", id=second["id"], queueRevision=late["queueRevision"])
            self.assert_batch(removed, 3, True, running=1, pending=1, removed=1)
            before = self.call("status", runId=ident)
            self.assertEqual(before["progress"], {"done":0, "total":1})
            time.sleep(1.05)
            during = self.call("status", runId=ident)
            self.assertGreater(during["elapsedSeconds"], before["elapsedSeconds"])
            self.assertEqual(during["progress"], before["progress"])
            (w.root/"done").touch()
            final = self.wait(lambda q: not q["active"])
            self.assert_batch(final, 3, False, succeeded=2, removed=1)
            last = final["items"][1]["runId"]
            complete = self.call("status", runId=last)
            self.assertEqual(complete["progress"], {"done":1, "total":1})
            time.sleep(1.05)
            self.assertEqual(self.call("status",runId=last)["elapsedSeconds"], complete["elapsedSeconds"])
            cleaned = self.call("queueRemove",id=final["items"][0]["id"],queueRevision=final["queueRevision"])
            self.assert_batch(cleaned, 3, False, succeeded=2, removed=1)
            self.assertFalse((w.outputs/"Outside"/"Outside.fbx").exists())
        with w.serving():
            self.assertIsNone(self.call("queue")["batchProgress"])
            self.assertIsNone(self.call("status",runId=last)["elapsedSeconds"])
            self.assertEqual(len(self.call("history")["items"]),2)

    def test_later_item_revalidated_and_new_entries_not_in_confirmed_batch(self):
        # A controlled child writes a valid synthetic receipt only after the test releases
        # it. The queue, HTTP service, snapshot validation, and process lifecycle are real.
        w = self.web
        gate = w.root/"proceed"
        with w.serving(), self.gated_child(lambda _: gate):
            for suffix, mode in (("X","success"),("Y","changed"),("Z","occupied")):
                with self.subTest(mode=mode):
                    self.add("First"+suffix)
                    q = self.add("Second"+suffix)
                    first,second = q["items"][-2:]
                    path = Path(second["outputs"][0])
                    self.start(q)
                    self.wait(lambda v:any(i["id"]==first["id"] and i["runId"] for i in v["items"]))
                    late = self.add("Late"+suffix)["items"][-1]
                    if mode == "occupied":
                        path.write_bytes(b"existing file untouched")
                    if mode == "changed":
                        (w.sources/("Second"+suffix+".blend")).write_bytes(b"updated after batch confirmed")
                    gate.touch()
                    stopped = self.wait(lambda v:not v["active"])
                    rows = {i["id"]:i for i in stopped["items"]}
                    self.assertEqual(rows[first["id"]]["status"],"succeeded")
                    self.assertEqual(rows[second["id"]]["status"],"succeeded" if mode=="success" else "failed")
                    self.assertEqual(rows[late["id"]]["status"],"pending")
                    self.assertFalse(Path(late["outputs"][0]).exists())
                    if mode == "occupied":
                        self.assertEqual(path.read_bytes(),b"existing file untouched")
                    if mode == "changed":
                        self.assertFalse(path.exists())
                    self.call("queueRemove",id=late["id"],queueRevision=stopped["queueRevision"])
                    gate.unlink()

    def test_pause_after_handoff_and_old_batch_cannot_cancel_next(self):
        w = self.web
        gate_for = lambda req: w.root/(Path(req.outputs[0]).parent.name+".go")
        with w.serving(), self.gated_child(gate_for):
            self.add("One")
            self.add("Two")
            q = self.add("Three")
            first_batch = self.start(q)["batchId"]
            (w.root/"One.go").touch()
            self.wait(lambda v:v["items"][0]["status"]=="succeeded" and v["items"][1]["runId"])
            self.call("queuePause",batchId=first_batch)
            stopped = self.wait(lambda v:not v["active"])
            self.assertEqual([i["status"] for i in stopped["items"]],["succeeded","cancelled","pending"])
            second_batch = self.start(stopped)["batchId"]
            self.assertNotEqual(first_batch,second_batch)
            code, result = w.post(dict(action="queuePause",batchId=first_batch))
            self.assertEqual(code,409,result)
            active = self.call("queue")
            self.assertEqual((active["active"],active["batchId"]),(True,second_batch))
            (w.root/"Three.go").touch()
            final = self.wait(lambda v:not v["active"])
            self.assertEqual([i["status"] for i in final["items"]],["succeeded","cancelled","succeeded"])
            self.assertEqual(len(self.call("history")["items"]),3)

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"), "set ZGY_TEST_BLENDER to verify two real scene exports")
    def test_two_real_scenes_export_selected_meshes_and_no_replay(self):
        w = self.web
        w.executable = Path(os.environ["ZGY_TEST_BLENDER"]).resolve(strict=True)
        env = dict(os.environ, BLENDER_USER_CONFIG=str(w.root/"cfg"), BLENDER_USER_SCRIPTS=str(w.root/"scripts"),
                   BLENDER_USER_DATAFILES=str(w.root/"data"))
        def blender(script, *args):
            r = subprocess.run([str(w.executable),"--background","--factory-startup","--disable-autoexec","--threads","1",
                                "--python-exit-code","17","--python-expr",script,"--",*map(str,args)],cwd=w.root,
                               env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90)
            self.assertEqual(r.returncode,0,r.stdout.decode(errors="replace")[-2000:])
        src = {n:w.sources/(n+".blend") for n in ("ShotA","ShotB")}
        digest = lambda path: hashlib.sha256(path.read_bytes()).digest()
        for name,path in src.items():
            blender("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
                    "bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name=sys.argv[-2];"
                    "bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='DoNotExport';"
                    "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])",name,path)
        originals = {n:digest(p) for n,p in src.items()}
        with w.serving():
            self.add("ShotA")
            queued = self.add("ShotB")
            self.assertFalse(list(w.outputs.rglob("*.fbx")))
        with w.serving():
            self.assertFalse(self.call("history")["items"])
            self.start(self.call("queue"))
            final = self.wait(lambda v:not v["active"] and all(i["status"]=="succeeded" for i in v["items"]),120)
            self.assertEqual([i["id"] for i in final["items"]],[i["id"] for i in queued["items"]])
            self.assert_batch(final, 2, False, succeeded=2)
            verified_outputs = []
            for name,row in zip(src,final["items"]):
                state = self.call("status",runId=row["runId"])
                self.assertTrue(state["receipt"]["verified"],state)
                self.assertEqual(row["outputs"],state["outputs"])
                output, = map(Path,row["outputs"])
                self.assertTrue(output.is_file())
                self.assertTrue(output.parent.samefile(w.outputs/name))
                blender("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
                        "bpy.ops.import_scene.fbx(filepath=sys.argv[-1]);"
                        "names={o.name for o in bpy.context.scene.objects if o.type=='MESH'};"
                        "assert names=={sys.argv[-2]}, names",name,output)
                verified_outputs.append(output)
            self.assertEqual(len(list(w.outputs.rglob("*.fbx"))),2)
            files = {p:(p.stat().st_mtime_ns,digest(p)) for p in verified_outputs}
        with w.serving():
            recovered = self.call("queue")
            self.assertFalse(recovered["active"])
            self.assertEqual([i["status"] for i in recovered["items"]],["succeeded","succeeded"])
            # Even a repeat explicit click cannot replay completed exports.
            w.post(dict(action="queueStart",queueRevision=recovered["queueRevision"]))
            self.assertEqual(len(self.call("history")["items"]),2)
            self.assertEqual(files,{p:(p.stat().st_mtime_ns,digest(p)) for p in verified_outputs})
        self.assertEqual(originals,{n:digest(p) for n,p in src.items()})
