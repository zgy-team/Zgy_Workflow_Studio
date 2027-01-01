"""Receipt-bound read-only artifact verification via actual authenticated HTTP.

Portable cases use an explicit synthetic producer in a disposable test root;
the opt-in Blender case uses the real approved workflow and queue entry points.
"""
from contextlib import contextmanager
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import test_run_authoring as fixtures
from workflow_studio.module_paths import safe_path, read_bytes, decode_json


class ArtifactIntegrityEntryTests(unittest.TestCase):
    def setUp(self):
        self.w = fixtures.WebRunContract("runTest")
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)
        self.journal = self.w.root / "drafts" / ".execution"

    @contextmanager
    def trusted_fixture_producer(self, *, write_proof=True, oversize=False, exit_code=0, wrong_token=False):
        """Replace only the actual child, not the planner/poller/receipt checker."""
        from workflow_studio.native_run import prepare_run
        child = self.w.programs / "fixture_producer.py"
        marker = self.w.programs / "fixture-launches"
        child.write_text(
            "from pathlib import Path\n"
            "import json,os,sys\n"
            "token,receipt,proof,large,exitcode,wrong,*outputs = sys.argv[1:]\n"
            "with Path(__file__).with_name('fixture-launches').open('ab') as f:f.write(b'x')\n"
            "for output in outputs:\n"
            "    with open(output,'xb') as f:\n"
            "        f.write(b'synthetic artifact proof fixture')\n"
            "        if large=='1':f.truncate(32*1024*1024+1)\n"
            "        f.flush();os.fsync(f.fileno())\n"
            "if proof=='1':\n"
            "    with open(receipt,'xb') as f:\n"
            "        f.write(json.dumps(dict(schema=1,run_id=('0'*32 if wrong=='1' else token),outputs=[str(Path(p).absolute()) for p in outputs])).encode('utf8'))\n"
            "        f.flush();os.fsync(f.fileno())\n"
            "raise SystemExit(int(exitcode))\n", encoding="utf8")
        def prepare(*args, **kwargs):
            req = prepare_run(*args, **kwargs)
            req.program = sys.executable
            req.args = [str(child), req.token, str(req.receipt), str(int(write_proof)),
                        str(int(oversize)), str(exit_code), str(int(wrong_token)), *map(str, req.outputs)]
            return req
        with patch("workflow_studio.native_run.prepare_run", side_effect=prepare):
            yield marker

    def selector(self, run, index, **fields):
        return dict(action="artifactVerify", runId=run, nodeIndex=index, **fields)

    def reject(self, run, index, **fields):
        code, data = self.w.post(self.selector(run, index, **fields))
        self.assertGreaterEqual(code, 400, data)

    def witness_summary(self,run,index):
        """Failure evidence for the test-owned record, never raw private fields."""
        if not re.fullmatch(r"[a-f0-9]{32}",run):
            return "invalid-run"
        folder=self.journal/run
        def read_fixed(filename):
            path=safe_path(folder/filename)
            if not path.is_file():return None
            result=decode_json(read_bytes(path,1024*1024))
            return result if isinstance(result,dict) else {}
        try:
            ledger=read_fixed("ledger.json")
            seal=read_fixed("artifact-integrity.json")
            state=ledger.get("state") if ledger else None
            state=state if state in ("succeeded","failed","cancelled","unknown") else "unavailable"
            if seal is None:return "ledger="+state+" seal=missing"
            payload=seal.get("payload")
            entries=payload.get("artifacts") if isinstance(payload,dict) else None
            entry=entries.get(str(index)) if isinstance(entries,dict) else None
            if not isinstance(entry,dict):return "ledger="+state+" seal=present entry=missing"
            if "error" not in entry:return "ledger="+state+" seal=present entry=ready"
            stage=entry.get("stage")
            allowed=("producer","output-root","output-path","receipt","receipt-binding","output-digest","receipt-readback")
            return "ledger="+state+" seal=present entry=error stage="+(stage if stage in allowed else "unclassified")
        except (OSError,ValueError,TypeError,KeyError):
            return "witness-unavailable"

    def checked(self, run, index, output, kind, typ):
        code,response = self.w.post(self.selector(run,index))
        if code != 200:
            self.fail("artifactVerify HTTP %d (%s)" % (code,self.witness_summary(run,index)))
        self.assertEqual(response, dict(api=1, ok=True, runId=run, nodeIndex=index, kind=kind,
            bytes=output.stat().st_size, sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
            port="file", artifactType=typ, verified=True))
        return response

    def result_node(self, state):
        nodes = state["receipt"]["nodes"]
        return next(i for i, node in enumerate(nodes) if node["path"] == ["result"])

    def fingerprint(self, extra=()):
        paths = [self.w.scene, *self.w.outputs.rglob("*"), *self.journal.rglob("*"), *extra]
        return {p: (hashlib.sha256(p.read_bytes()).digest(), p.stat().st_mtime_ns)
                for p in paths if p.is_file()}

    def test_synthetic_producer_read_only_restart_and_tampered_seal(self):
        w = self.w
        with self.trusted_fixture_producer() as marker, w.serving():
            run = w.expect_ok(w.prepared_start())["runId"]
            s = w.terminal_state(run)
            self.assertEqual(s["status"], "succeeded")
            index = self.result_node(s)
            out = Path(s["outputs"][0])
            initial = self.checked(run, index, out, "FBX", "FBX")
            self.assertEqual(marker.read_bytes(), b"x")
        # Every attempt to inspect old output uses actual HTTP and this new
        # session; stale sessions and arbitrary selectors remain unavailable.
        with w.serving(), patch("workflow_studio.native_run.prepare_run",
                                side_effect=AssertionError("verification attempted to launch")):
            before = self.fingerprint((marker,))
            self.assertEqual(w.post(self.selector(run, index), headers={"X-Studio-Session":""})[0],403)
            for invalid in (True, -1, "0", 10000, 0):
                with self.subTest(index=invalid):self.reject(run, invalid)
            self.reject("0"*32, index)
            self.reject(run, index, path=str(w.scene))
            self.reject(run, index, port="file")
            self.reject(run, index, artifactIndex=0)
            for _ in range(3):self.assertEqual(self.checked(run,index,out,"FBX","FBX"),initial)
            self.assertEqual(self.fingerprint((marker,)),before)
            # A missing witness is not inferred from a still-existing output.
            seal = self.journal / run / "artifact-integrity.json"
            original = seal.read_bytes()
            seal.unlink()
            self.reject(run,index)
            seal.write_bytes(b"{bad")
            self.reject(run,index)
            seal.write_bytes(original)
            self.assertEqual(self.checked(run,index,out,"FBX","FBX"),initial)
            # No arbitrary new root, even though the history still exists.
            original_root = w.outputs
            try:
                w.outputs = w.root / "other-output"
                w.outputs.mkdir()
                with w.serving():self.reject(run,index)
            finally:
                w.outputs = original_root
            baseline = out.read_bytes()
            old_stat = out.stat()
            out.write_bytes(bytes([baseline[0]^1])+baseline[1:])
            os.utime(out, ns=(old_stat.st_atime_ns,old_stat.st_mtime_ns))
            self.reject(run,index)
            out.unlink()
            self.reject(run,index)
            self.assertEqual(marker.read_bytes(),b"x")
            self.assertEqual(w.expect_ok(dict(action="status",runId=run))["status"],"succeeded")
            self.assertEqual(len(w.expect_ok(dict(action="history"))["items"]),1)

    def test_changed_then_restored_ledger_cannot_rebind_original_witness(self):
        w = self.w
        with self.trusted_fixture_producer() as marker,w.serving():
            run = w.expect_ok(w.prepared_start())["runId"]
            state = w.terminal_state(run)
            index = self.result_node(state)
            out = Path(state["outputs"][0])
            self.checked(run,index,out,"FBX","FBX")
            original_output = out.read_bytes()
            journal = self.journal / run / "ledger.json"
            ledger = journal.read_bytes()
            changed = json.loads(ledger)
            changed["workflow"] += " changed"
            journal.write_text(json.dumps(changed),encoding="utf8")
            self.reject(run,index)
            journal.write_bytes(ledger)
            # Even exact old JSON now has a different witnessed metadata identity.
            self.reject(run,index)
            self.assertEqual(out.read_bytes(),original_output)
            self.assertEqual(marker.read_bytes(),b"x")

    def test_missing_child_receipt_never_becomes_verified(self):
        w = self.w
        with self.trusted_fixture_producer(write_proof=False) as marker,w.serving():
            run = w.expect_ok(w.prepared_start())["runId"]
            state = w.terminal_state(run)
            self.assertEqual(state["status"],"unknown")
            self.reject(run,self.result_node(state))
            self.assertEqual(marker.read_bytes(),b"x")

    def test_wrong_child_receipt_token_never_becomes_verified(self):
        w = self.w
        with self.trusted_fixture_producer(wrong_token=True) as marker,w.serving():
            run = w.expect_ok(w.prepared_start())["runId"]
            state = w.terminal_state(run)
            self.assertEqual(state["status"],"unknown")
            self.reject(run,self.result_node(state))
            self.assertEqual(marker.read_bytes(),b"x")

    def test_hardlinked_artifact_is_not_independent_receipt_output(self):
        w = self.w
        with self.trusted_fixture_producer() as marker,w.serving():
            run = w.expect_ok(w.prepared_start())["runId"]
            state = w.terminal_state(run)
            self.assertEqual(state["status"],"succeeded")
            index = self.result_node(state)
            out = Path(state["outputs"][0])
            original = out.read_bytes()
            self.checked(run,index,out,"FBX","FBX")
            alias = w.root/"external-alias.fbx"
            try:os.link(out,alias)
            except OSError:self.skipTest("Temporary filesystem cannot create hardlinks")
            self.reject(run,index)
            self.assertEqual(out.read_bytes(),original)
            self.assertEqual(alias.read_bytes(),original)
            self.assertEqual(marker.read_bytes(),b"x")

    def test_oversized_artifact_does_not_change_original_execution_verdict(self):
        w = self.w
        with self.trusted_fixture_producer(oversize=True) as marker,w.serving():
            run = w.expect_ok(w.prepared_start())["runId"]
            state = w.terminal_state(run)
            self.assertEqual(state["status"],"succeeded")
            self.reject(run,self.result_node(state))
            self.assertEqual(marker.read_bytes(),b"x")
            self.assertEqual(Path(state["outputs"][0]).stat().st_size,32*1024*1024+1)

    @unittest.skipUnless(os.name=="nt","Actual Windows case-alias filesystem")
    def test_windows_private_temp_and_history_aliases_survive_real_queue_and_restart(self):
        w=self.w
        # Actual files/directories, not patched resolve(), identity APIs or
        # receipt verification. Use aliases only for the trusted private
        # history/temporary roots; the authorized output remains canonical.
        canonical_base=w.root.resolve(strict=True)
        private=canonical_base/"PrivateHistoryAlias"
        private.mkdir()
        history_alias=private.with_name("PRIVATEHISTORYALIAS")
        temp_root=canonical_base/"PrivateReceiptAlias"
        temp_root.mkdir()
        receipt_alias=temp_root.with_name("PRIVATERECEIPTALIAS")
        for alias,actual in ((history_alias,private),(receipt_alias,temp_root)):
            self.assertTrue(alias.is_dir() and alias.samefile(actual),
                            "Windows test needs an actual case-insensitive local temporary directory")
            self.assertTrue(str(alias)!=str(alias.resolve(strict=True)),
                                "Controlled fixture did not produce a real Windows path alias")
        w.root=history_alias
        self.journal=w.root/"drafts"/".execution"
        for name in ("sources","outputs","programs","scene","executable"):
            setattr(w,name,getattr(w,name).resolve(strict=True))
        # The real prepare_run uses tempfile.TemporaryDirectory. Configure its
        # normal stdlib temp root for this isolated fixture without rewriting
        # RunRequest values, bypassing any verifier, or modifying process env.
        with patch.object(tempfile,"tempdir",str(receipt_alias)):
            with tempfile.TemporaryDirectory(prefix="alias-probe-") as raw:
                probe=Path(raw)
                self.assertTrue(probe.samefile(probe.resolve(strict=True)))
                self.assertTrue(str(probe)!=str(probe.resolve(strict=True)),
                                    "TemporaryDirectory did not preserve a real case alias")
            with self.trusted_fixture_producer() as marker:
                with w.serving():
                    fbx_run=w.expect_ok(w.prepared_start())["runId"]
                    state=w.terminal_state(fbx_run)
                    self.assertEqual(state["status"],"succeeded")
                    fbx_i=self.result_node(state)
                    fbx_out=Path(state["outputs"][0])
                    self.assertTrue(str(fbx_out)==str(fbx_out.resolve(strict=True)),"FBX output was not canonical")
                    fbx_result=self.checked(fbx_run,fbx_i,fbx_out,"FBX","FBX")
                    w.workspace="blender-obj"
                    rev=w.configure()
                    rev=w.expect_ok(dict(action="edit",workspace=w.workspace,revision=rev,
                        operations=[dict(kind="params",id="frames",values={"frames":[2,2]})]),
                        "/api/authoring")["revision"]
                    prepared=w.expect_ok(w.request_prepare(rev))
                    w.expect_ok(dict(action="enqueue",workspace=w.workspace,revision=rev,ticket=prepared["ticket"]))
                with w.serving():
                    q=w.expect_ok(dict(action="queue"))
                    w.expect_ok(dict(action="queueStart",queueRevision=q["queueRevision"]))
                    deadline=time.monotonic()+25
                    while time.monotonic()<deadline:
                        q=w.expect_ok(dict(action="queue"))
                        if not q["active"]:break
                        time.sleep(.08)
                    self.assertFalse(q["active"])
                    item=q["items"][0]
                    self.assertEqual(item["status"],"succeeded")
                    obj_run=item["runId"]
                    state=w.expect_ok(dict(action="status",runId=obj_run))
                    obj_i=self.result_node(state)
                    obj_out=Path(state["outputs"][0])
                    self.assertTrue(str(obj_out)==str(obj_out.resolve(strict=True)),"OBJ output was not canonical")
                    obj_result=self.checked(obj_run,obj_i,obj_out,"OBJ","FileSet")
            with w.serving(),patch("workflow_studio.native_run.prepare_run",
                                  side_effect=AssertionError("alias verification attempted replay")):
                before=self.fingerprint((marker,))
                # Exact user-facing HTTP verification contains no private
                # paths, token, ledger or raw receipt; ordinary output path
                # identity and the historical result remain unchanged.
                self.assertEqual(self.checked(fbx_run,fbx_i,fbx_out,"FBX","FBX"),fbx_result)
                self.assertEqual(self.checked(obj_run,obj_i,obj_out,"OBJ","FileSet"),obj_result)
                self.reject(fbx_run,fbx_i,path="not-an-authorized-selector")
                self.reject(obj_run,obj_i,receipt="not-an-authorized-selector")
                self.assertEqual(len(w.expect_ok(dict(action="history"))["items"]),2)
                self.assertEqual(w.expect_ok(dict(action="queue"))["items"][0]["status"],"succeeded")
                self.assertEqual(self.fingerprint((marker,)),before)
                self.assertEqual(marker.read_bytes(),b"xx")

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"),"set ZGY_TEST_BLENDER for real producer receipts")
    def test_real_blender_fbx_and_queued_obj_are_verified_without_replay(self):
        w = self.w
        w.executable = Path(os.environ["ZGY_TEST_BLENDER"]).resolve(strict=True)
        env = dict(os.environ, BLENDER_USER_CONFIG=str(w.root/"blender-config"),
                   BLENDER_USER_SCRIPTS=str(w.root/"blender-scripts"),
                   BLENDER_USER_DATAFILES=str(w.root/"blender-data"))
        fixture = ("import bpy,sys;bpy.ops.wm.read_factory_settings(use_empty=True);"
                   "bpy.ops.mesh.primitive_cube_add();bpy.context.object.name='Body';"
                   "bpy.ops.mesh.primitive_cube_add();bpy.context.object.name='Exclude';"
                   "bpy.context.scene.frame_start=1;bpy.context.scene.frame_end=3;"
                   "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])")
        subprocess.run([str(w.executable),"--background","--factory-startup","--disable-autoexec",
                       "--threads","1","--python-exit-code","17","--python-expr",fixture,"--",str(w.scene)],
                       cwd=w.root,env=env,check=True,timeout=90,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        source_before = hashlib.sha256(w.scene.read_bytes()).digest()
        from workflow_studio.runtime.task_profile import prepare_run
        reservations=[]
        def observed_prepare(*args,**kwargs):
            req=prepare_run(*args,**kwargs)
            self.assertIsNotNone(req.managed_stage)
            self.assertTrue(req.managed_stage.marker.is_file())
            self.assertIn("--managed-stage",req.args)
            reservations.append(req.managed_stage.path)
            return req
        with w.serving(),patch("workflow_studio.native_run.prepare_run",side_effect=observed_prepare):
            fbx_run = w.expect_ok(w.prepared_start())["runId"]
            fbx = w.terminal_state(fbx_run,90)
            self.assertEqual(fbx["status"],"succeeded")
            fbx_i = self.result_node(fbx)
            fbx_out = Path(fbx["outputs"][0])
            self.assertTrue(fbx_out.read_bytes().startswith(b"Kaydara FBX Binary"))
            fbx_result = self.checked(fbx_run,fbx_i,fbx_out,"FBX","FBX")
            self.assertEqual(len(reservations),1)
            self.assertFalse(reservations[0].exists())
            self.assertEqual(fbx_out.stat().st_nlink,1)
            # OBJ may only sample one explicit frame. Use the existing queue
            # entry and ticket; the queue starts after a service restart.
            w.workspace = "blender-obj"
            rev = w.configure()
            rev = w.expect_ok(dict(action="edit",workspace=w.workspace,revision=rev,operations=[
                dict(kind="params",id="frames",values={"frames":[2,2]})]),"/api/authoring")["revision"]
            prepared = w.expect_ok(w.request_prepare(rev))
            w.expect_ok(dict(action="enqueue",workspace=w.workspace,revision=rev,ticket=prepared["ticket"]))
        with w.serving(),patch("workflow_studio.native_run.prepare_run",side_effect=observed_prepare):
            queue = w.expect_ok(dict(action="queue"))
            w.expect_ok(dict(action="queueStart",queueRevision=queue["queueRevision"]))
            deadline = time.monotonic()+90
            while time.monotonic()<deadline:
                q = w.expect_ok(dict(action="queue"))
                if not q["active"]:break
                time.sleep(.08)
            self.assertFalse(q["active"])
            item = q["items"][0]
            self.assertEqual(item["status"],"succeeded")
            obj_run = item["runId"]
            obj = w.expect_ok(dict(action="status",runId=obj_run))
            obj_i = self.result_node(obj)
            obj_out = Path(obj["outputs"][0])
            self.assertIn(b"\nv ",obj_out.read_bytes())
            obj_result = self.checked(obj_run,obj_i,obj_out,"OBJ","FileSet")
            self.assertEqual(len(reservations),2)
            self.assertNotEqual(reservations[0],reservations[1])
            self.assertTrue(all(not stage.exists() for stage in reservations))
            self.assertEqual(obj_out.stat().st_nlink,1)
        self.assertEqual(hashlib.sha256(w.scene.read_bytes()).digest(),source_before)
        with w.serving(),patch("workflow_studio.native_run.prepare_run",
                              side_effect=AssertionError("verification attempted replay")):
            before = self.fingerprint()
            self.assertEqual(self.checked(fbx_run,fbx_i,fbx_out,"FBX","FBX"),fbx_result)
            self.assertEqual(self.checked(obj_run,obj_i,obj_out,"OBJ","FileSet"),obj_result)
            self.assertEqual(self.fingerprint(),before)
            self.assertEqual(len(w.expect_ok(dict(action="history"))["items"]),2)
            self.assertEqual({p.suffix for p in w.outputs.iterdir()},{".fbx",".obj"})
            # Foreign-run sealed witness and removed real artifact must fail;
            # restoring the original witness cannot regenerate a missing file.
            fbx_seal = self.journal / fbx_run / "artifact-integrity.json"
            obj_seal = self.journal / obj_run / "artifact-integrity.json"
            original = obj_seal.read_bytes()
            obj_seal.write_bytes(fbx_seal.read_bytes())
            self.reject(obj_run,obj_i)
            obj_seal.write_bytes(original)
            self.assertEqual(self.checked(obj_run,obj_i,obj_out,"OBJ","FileSet"),obj_result)
            obj_out.unlink()
            self.reject(obj_run,obj_i)
            self.assertFalse(obj_out.exists())
            self.assertEqual(self.checked(fbx_run,fbx_i,fbx_out,"FBX","FBX"),fbx_result)
        self.assertEqual(hashlib.sha256(w.scene.read_bytes()).digest(),source_before)
