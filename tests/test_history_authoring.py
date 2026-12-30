"""Read-only execution history and selected-frame OBJ, exercised via the real HTTP API."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import unittest

import test_run_authoring as fixtures


class HistoryAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.web = fixtures.WebRunContract("runTest")
        self.addCleanup(self.web.doCleanups)
        self.web.setUp()
        self.journal = self.web.root / "drafts" / ".execution"

    def history(self, **fields):
        return self.web.expect_ok(dict(action="history", **fields))

    def prepare_obj(self, frames=(4, 4), targets=("Body",)):
        w = self.web
        w.workspace = "blender-obj"
        revision = w.configure()
        reply = w.expect_ok(dict(action="edit", workspace=w.workspace, revision=revision, operations=[
            dict(kind="params", id="frames", values={"frames": list(frames)}),
            dict(kind="params", id="selection", values={"targets": list(targets)})]), "/api/authoring")
        return w.request_prepare(reply["revision"])

    def test_history_request_shape_and_authorization(self):
        w = self.web
        with w.serving(enabled=False):
            self.assertEqual(w.post(dict(action="history"))[0], 404)
        with w.serving():
            self.assertEqual(self.history()["items"], [])
            self.assertIsNone(self.history()["nextCursor"])
            self.assertEqual(w.post(dict(action="history"), headers={"X-Studio-Session":""})[0], 403)
            for fields in ({"limit":0}, {"limit":21}, {"limit":True}, {"limit":"2"}, {"cursor":"not-a-run"},
                           {"path":"elsewhere"}, {"runId":"0"*32}, {"executable":"blender"}):
                with self.subTest(fields=fields):
                    self.assertEqual(w.post(dict(action="history", **fields))[0], 400)
        self.assertFalse(self.journal.exists() and any(self.journal.iterdir()))

    def test_paging_archives_are_read_only_and_not_current_run_controls(self):
        w = self.web
        marker = w.programs / "launches"
        source = ("from pathlib import Path\nimport time\np=Path(__file__).with_name('launches')\n"
                  "with p.open('ab') as f: f.write(b'x')\n"
                  "if p.stat().st_size==3: time.sleep(45)\nraise SystemExit(9)")
        def start():
            return w.expect_ok(w.prepared_start())["runId"]
        with w.serving(), w.controlled_child(source):
            older = []
            for _ in range(2):
                ident = start()
                self.assertEqual(w.terminal_state(ident)["status"], "failed")
                older.append(ident)
            running = start()
            until = time.monotonic()+8
            while (not marker.exists() or len(marker.read_bytes()) != 3) and time.monotonic()<until:
                time.sleep(.04)
            self.assertEqual(marker.read_bytes(), b'xxx')
            first = self.history(limit=1)
            self.assertEqual([r["runId"] for r in first["items"]], [running])
            self.assertTrue(first["nextCursor"])
            second = self.history(cursor=first["nextCursor"], limit=2)
            self.assertEqual([r["runId"] for r in second["items"]], older[::-1])
            self.assertIsNone(second["nextCursor"])
            with ThreadPoolExecutor(max_workers=3) as pool:
                reads = list(pool.map(lambda _: self.history(limit=3), range(6)))
            self.assertTrue(all([r["runId"] for r in page["items"]]==[running, *older[::-1]] for page in reads))
            for ident in older:
                old = w.expect_ok(dict(action="status", runId=ident))
                self.assertEqual((old["runId"],old["status"]), (ident, "failed"))
                self.assertGreaterEqual(w.post(dict(action="cancel", runId=ident))[0], 400)
            self.assertEqual(w.expect_ok(dict(action="status"))["runId"], running)
            self.assertEqual(w.expect_ok(dict(action="status",runId=running))["status"], "running")
            w.expect_ok(dict(action="cancel",runId=running))
            self.assertEqual(w.terminal_state(running)["status"], "cancelled")
        # One corrupted record must not prevent finding the other durable receipts.
        corrupt = self.journal / older[-1] / "ledger.json"
        corrupt.write_text("{truncated", encoding="utf8")
        before = {p.relative_to(self.journal):p.read_bytes() for p in self.journal.rglob("*") if p.is_file()}
        with w.serving():
            result = self.history()
            ids = {item["runId"] for item in result["items"]}
            self.assertIn(running, ids)
            self.assertIn(older[0], ids)
            for item in result["items"]:
                if item["runId"] == older[-1]:
                    self.assertEqual(item["status"], "unknown")
            for ident, expected in ((older[0],"failed"), (running,"cancelled")):
                self.assertEqual(w.expect_ok(dict(action="status", runId=ident))["status"], expected)
        self.assertEqual(marker.read_bytes(), b'xxx')
        self.assertEqual(before, {p.relative_to(self.journal):p.read_bytes()
                                  for p in self.journal.rglob("*") if p.is_file()})

    def test_contradictory_saved_success_never_produces_a_verified_receipt(self):
        w = self.web
        self.journal.mkdir(parents=True)
        # A valid JSON document is not enough to verify a completed export.
        for index, nodes in enumerate(([], [dict(path=["result"], ref="builtin.blender.export.fbx@1.0.0",
                                                 state="failed", message="stopped", outputs=[])])):
            ident = str(index+1).zfill(32)
            folder = self.journal / ident
            folder.mkdir()
            info = dict(runId=ident, workspace=w.workspace, revision="r")
            (folder / "web.json").write_text(json.dumps(info), encoding="utf8")
            (folder / "ledger.json").write_text(json.dumps(dict(schema=1,workflow="test",
                                                       state="succeeded",nodes=nodes)), encoding="utf8")
            (self.journal / "latest.json").write_text(json.dumps(info),encoding="utf8")
            with self.subTest(nodes=nodes), w.serving():
                code, reply = w.post(dict(action="status", runId=ident))
                if code == 200:
                    self.assertEqual(reply["status"], "unknown", reply)
                    self.assertFalse(reply["receipt"]["verified"], reply)
                else:
                    self.assertEqual(code, 400, reply)
                rows = self.history()["items"]
                self.assertFalse(any(row["status"]=="succeeded" for row in rows), rows)

    def test_new_format_limits_keep_abc_closed_and_no_execution_overrides(self):
        w = self.web
        with w.serving():
            req = self.prepare_obj()
            prepared = w.expect_ok(req)
            self.assertEqual([Path(p).suffix for p in prepared["outputs"]], [".obj"])
            start = dict(req, action="start",ticket=prepared["ticket"])
            for fields in ({"program":str(w.executable)}, {"output":str(w.outputs/"override.obj")},
                           {"zip": True}, {"options": {"export_materials": True}}):
                with self.subTest(fields=fields):
                    self.assertEqual(w.post(dict(start, **fields))[0], 400)
            self.assertGreaterEqual(w.post(dict(start, ticket="not-an-approved-ticket"))[0],400)
            for frames, targets in (((2, 3), ("Body",)), ((4, 4), ())):
                bad = self.prepare_obj(frames, targets)
                self.assertGreaterEqual(w.post(bad)[0], 400)
            valid = self.prepare_obj()
            path = "/api/authoring"
            graph_options = dict(action="edit", workspace=w.workspace, revision=valid["revision"],
                                 operations=[dict(kind="params", id="result",
                                                  values={"options":{"export_materials":True}})])
            code, graph = w.post(graph_options, path)
            if code == 200:
                self.assertGreaterEqual(w.post(w.request_prepare(graph["revision"]))[0], 400)
            else:
                self.assertEqual(code, 400, graph)
            valid = self.prepare_obj()
            outside = w.root / "unapproved-output"
            outside.mkdir()
            edited = w.expect_ok(dict(action="edit",workspace=w.workspace, revision=valid["revision"],
                                 operations=[dict(kind="params", id="output",
                                                  values={"directory":str(outside),"name":"outside"})]), path)
            self.assertGreaterEqual(w.post(w.request_prepare(edited["revision"]))[0], 400)
            self.assertEqual(list(outside.iterdir()), [])
            w.workspace = "blender-abc"
            self.assertGreaterEqual(w.post(w.request_prepare(w.configure()))[0], 400)
            self.assertEqual(list(w.outputs.iterdir()), [])

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"), "set ZGY_TEST_BLENDER for Blender OBJ round-trip")
    def test_blender_obj_requested_frame_and_mesh_match_after_reimport(self):
        w = self.web
        w.executable = Path(os.environ["ZGY_TEST_BLENDER"]).resolve(strict=True)
        def blender(script, path):
            p = subprocess.run([str(w.executable), "--background", "--factory-startup", "--disable-autoexec",
                                "--threads","1", "--python-exit-code","17","--python-expr",script,"--",str(path)],
                               cwd=w.root, timeout=90, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.assertEqual(p.returncode, 0, p.stdout.decode(errors="replace")[-2800:])
        blender("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
                "bpy.ops.mesh.primitive_cube_add(); obj=bpy.context.object; obj.name='Body';"
                "obj.keyframe_insert(data_path='location',frame=1); obj.location.x=9;"
                "obj.keyframe_insert(data_path='location',frame=4);"
                "bpy.ops.mesh.primitive_cube_add(); bpy.context.object.name='Excluded';"
                "bpy.context.scene.frame_set(1); bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])", w.scene)
        original = hashlib.sha256(w.scene.read_bytes()).hexdigest()
        with w.serving():
            req = self.prepare_obj()
            confirmed = w.expect_ok(req)
            run = w.expect_ok(dict(req,action="start",ticket=confirmed["ticket"]))["runId"]
            state = w.terminal_state(run, timeout=120)
            self.assertEqual(state["status"], "succeeded", state)
            self.assertTrue(state["receipt"]["verified"])
            self.assertEqual(state["outputs"], confirmed["outputs"])
            self.assertEqual(state["progress"], {"done":1, "total":1})
            path, = map(Path,state["outputs"])
            published, = w.outputs.iterdir()
            self.assertTrue(published.samefile(path), "仅允许回执中的 OBJ；不应产生额外材质或其他产物")
            self.assertEqual(path.suffix.lower(), ".obj")
            blender("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
                    "bpy.ops.wm.obj_import(filepath=sys.argv[-1]);"
                    "meshes=[o for o in bpy.context.scene.objects if o.type=='MESH'];"
                    "assert [o.name for o in meshes]==['Body'], [o.name for o in meshes];"
                    "obj=meshes[0]; xs=[(obj.matrix_world @ v.co).x for v in obj.data.vertices];"
                    "assert len(xs)==8 and abs(min(xs)-8)<1e-4 and abs(max(xs)-10)<1e-4,xs", path)
        with w.serving():
            self.assertEqual(self.history()["items"][0]["runId"], run)
            self.assertEqual(w.expect_ok(dict(action="status",runId=run))["outputs"], [str(path)])
        self.assertEqual(hashlib.sha256(w.scene.read_bytes()).hexdigest(), original)
