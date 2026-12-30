"""时间范围报告的 Web 确认、队列恢复与真实 Blender 输出契约。"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest

import test_queue_authoring as queue_fixture


class TimingAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.q = queue_fixture.QueueAuthoringTests("runTest")
        self.addCleanup(self.q.doCleanups)
        self.q.setUp()
        self.w = self.q.web
        self.w.workspace = "blender-timing"

    def configure(self, name="take", source=None, directory=None, extra=()):
        w = self.w
        path = "/api/authoring"
        current = w.expect_ok(dict(action="load", workspace=w.workspace), path)
        ops = [dict(kind="params", id="source", values={"source":str(source or w.scene)}),
               dict(kind="params", id="output", values={"directory":str(directory or w.outputs), "name":name})]
        return w.expect_ok(dict(action="edit", workspace=w.workspace, revision=current["revision"],
                                operations=ops+list(extra)), path)["revision"]

    def confirm(self, **kwargs):
        rev = self.configure(**kwargs)
        preview = self.w.expect_ok(self.w.request_prepare(rev))
        return dict(workspace=self.w.workspace, revision=rev, ticket=preview["ticket"]), Path(preview["outputs"][0])

    def test_source_destination_and_existing_artifact(self):
        w = self.w
        with w.serving():
            other = w.root/"other.blend"
            other.write_bytes(b"synthetic")
            for changes in [dict(source=other), dict(directory=w.sources)]:
                with self.subTest(changes=changes):
                    self.assertGreaterEqual(w.post(w.request_prepare(self.configure(**changes)))[0],400)
            params, out = self.confirm()
            out.write_bytes(b"unchanged")
            self.assertGreaterEqual(w.post(dict(action="start", **params))[0],400)
            self.assertEqual(out.read_bytes(),b"unchanged")
            params, _ = self.confirm(name="second")
            w.scene.write_bytes(b"changed after approval")
            self.assertEqual(w.post(dict(action="start", **params))[0],409)
            self.assertFalse(self.q.call("history")["items"])

    def test_ref_format_options_and_host_boundaries(self):
        w = self.w
        with w.serving():
            rev = self.configure(extra=[dict(kind="params",id="result",values={"options":{"zip":True}})])
            self.assertGreaterEqual(w.post(w.request_prepare(rev))[0],400)
            rev = self.configure(extra=[dict(kind="params",id="result",values={"options":{}})])
            for ref in ["builtin.blender.inspect.timing@0.9.0","builtin.maya.inspect.timing@1.0.0",
                        "builtin.blender.inspect.timing@1.0.1"]:
                with self.subTest(ref=ref):
                    # Substitute the result in an otherwise connected, valid topology:
                    # rejection must not come merely from an orphan terminal node.
                    ops=[dict(kind="remove",id="result"),
                         dict(kind="add",id="result",ref=ref,params={},x=630,y=80)]
                    for src,port in [("source","scene"),("output","destination"),("frames","timeline")]:
                        ops.append(dict(kind="connect",source=src,target="result",output=port,input=port,replace=False))
                    code,data=w.post(dict(action="edit",workspace=w.workspace,revision=rev,
                                          operations=ops),"/api/authoring")
                    if code==200:
                        rev=data["revision"]
                        self.assertGreaterEqual(w.post(w.request_prepare(rev))[0],400)
                    else:
                        self.assertGreaterEqual(code,400)
            self.assertGreaterEqual(w.post(dict(**w.request_prepare(rev),formats=["arbitrary"]))[0],400)
            self.assertFalse(self.q.call("history")["items"])
            self.assertFalse(list(w.outputs.iterdir()))

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"), "set ZGY_TEST_BLENDER for real reports")
    def test_real_report_single_and_queued_after_restart(self):
        w = self.w
        w.executable = Path(os.environ["ZGY_TEST_BLENDER"]).resolve(strict=True)
        env = dict(os.environ, BLENDER_USER_CONFIG=str(w.root/"cfg"), BLENDER_USER_SCRIPTS=str(w.root/"scripts"),
                   BLENDER_USER_DATAFILES=str(w.root/"data"))
        script = ("import bpy,sys; bpy.ops.wm.read_factory_settings(use_empty=True);"
                  "bpy.ops.mesh.primitive_cube_add(); ob=bpy.context.object;"
                  "ob.keyframe_insert(data_path='location',frame=2); ob.location.x=3;"
                  "ob.keyframe_insert(data_path='location',frame=8); ad=ob.animation_data;"
                  "act=ad.action;act.name='OffsetTake';ad.action=None;"
                  "empty=bpy.data.actions.new('IgnoreEmpty');empty.use_fake_user=True;"
                  "unused=bpy.data.actions.new('IgnoreEmptyCurve');unused.use_fake_user=True;"
                  "unused.fcurves.new(data_path='location',index=0) if hasattr(unused,'fcurves') else None;"
                  "track=ad.nla_tracks.new();strip=track.strips.new('OffsetTake',102,act);strip.scale=2;"
                  "s=bpy.context.scene;s.frame_start=101;s.frame_end=104;s.render.fps=30;s.render.fps_base=1.001;"
                  "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])")
        subprocess.run([str(w.executable),"--background","--factory-startup","--disable-autoexec","--threads","1",
                        "--python-exit-code","17","--python-expr",script,"--",str(w.scene)],check=True,
                       cwd=w.root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90)
        digest = lambda path: hashlib.sha256(path.read_bytes()).digest()
        source_hash = digest(w.scene)
        def check(state, path, frames=None):
            self.assertEqual(state["status"],"succeeded",state)
            self.assertTrue(state["receipt"]["verified"])
            self.assertEqual([Path(p) for p in state["outputs"]],[path])
            self.assertTrue(path.parent.samefile(w.outputs))
            report=json.loads(path.read_text(encoding="utf-8"))
            self.assertAlmostEqual(report["fps"],30/1.001,places=4)
            self.assertEqual(report["playback_range"],[101,104])
            self.assertEqual(report["requested_range"],frames)
            self.assertEqual(report["comparison_range"],frames or [101,104])
            self.assertEqual(report["animation_extent"],[2,8])
            self.assertEqual(report["animation_sources"],1)
            self.assertEqual(report["sample"],[dict(name="OffsetTake",first=2,last=8)])
            self.assertIsNone(report["extent_outside_comparison"])
            self.assertIn("not_nla_scene_time",report["extent_scope"])
            self.assertTrue(report["advisory_only"])
        with w.serving():
            params,first=self.confirm()
            self.assertFalse(first.exists())
            run=self.q.call("start",**params)["runId"]
            check(w.terminal_state(run,90),first)
            params,second=self.confirm(name="queued",extra=[dict(kind="params",id="frames",values={"frames":[100,102]})])
            self.q.call("enqueue",**params)
            self.assertFalse(second.exists())
        with w.serving():
            self.q.start(self.q.call("queue"))
            q=self.q.wait(lambda s:not s["active"] and s["items"][0]["status"] in w.terminal,90)
            check(self.q.call("status",runId=q["items"][0]["runId"]),second,[100,102])
            fingerprint={p:(digest(p),p.stat().st_mtime_ns) for p in (first,second)}
        with w.serving():
            w.post(dict(action="queueStart",queueRevision=self.q.call("queue")["queueRevision"]))
            self.assertEqual(len(self.q.call("history")["items"]),2)
            self.assertEqual(fingerprint,{p:(digest(p),p.stat().st_mtime_ns) for p in (first,second)})
        self.assertEqual(digest(w.scene),source_hash)
