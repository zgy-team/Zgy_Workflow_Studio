"""显式对象变换采样的 Web 确认、队列恢复与真实 Blender 输出契约。"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest

import test_queue_authoring as queue_fixture


class TransformAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.q = queue_fixture.QueueAuthoringTests("runTest")
        self.addCleanup(self.q.doCleanups)
        self.q.setUp()
        self.w = self.q.web
        self.w.workspace = "blender-transforms"

    def configure(self, name="take", source=None, directory=None, extra=()):
        w = self.w
        path = "/api/authoring"
        current = w.expect_ok(dict(action="load", workspace=w.workspace), path)
        ops = [dict(kind="params", id="frames", values={"frames":[12,14]}),
               dict(kind="params", id="selection", values={"targets":["Sample"]}),
               dict(kind="params", id="source", values={"source":str(source or w.scene)}),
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
            for ref in ["builtin.blender.inspect.transform@0.9.0","builtin.maya.inspect.transform@1.0.0",
                        "builtin.blender.inspect.transform@1.0.1"]:
                with self.subTest(ref=ref):
                    # Substitute the result in an otherwise connected, valid topology:
                    # rejection must not come merely from an orphan terminal node.
                    ops=[dict(kind="remove",id="result"),
                         dict(kind="add",id="result",ref=ref,params={},x=630,y=80)]
                    for src,port in [("source","scene"),("output","destination"),("frames","timeline"),("selection","selection")]:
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

    def test_explicit_bounded_request(self):
        w = self.w
        with w.serving():
            for targets, frames in [([], [12,14]), (["Sample"], None),
                                    (["A","B"], [1,10001]), (["Sample"], [1000001,1000001]),
                                    (["Sample"], [14,12])]:
                with self.subTest(targets=targets,frames=frames):
                    rev=self.configure()
                    code,data=w.post(dict(action="edit",workspace=w.workspace,revision=rev,operations=[
                        dict(kind="params",id="frames",values={"frames":frames}),
                        dict(kind="params",id="selection",values={"targets":targets})]),"/api/authoring")
                    if code==200:
                        code,_=w.post(w.request_prepare(data["revision"]))
                    self.assertIn(code,(400,409,422))
            self.assertFalse(self.q.call("history")["items"])
            self.assertFalse(list(w.outputs.iterdir()))

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"), "set ZGY_TEST_BLENDER for real reports")
    def test_real_report_single_and_queued_after_restart(self):
        w = self.w
        w.executable = Path(os.environ["ZGY_TEST_BLENDER"]).resolve(strict=True)
        env = dict(os.environ, BLENDER_USER_CONFIG=str(w.root/"cfg"), BLENDER_USER_SCRIPTS=str(w.root/"scripts"),
                   BLENDER_USER_DATAFILES=str(w.root/"data"))
        script = """import bpy,sys
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
p=bpy.data.objects.new('Parent',None);s.collection.objects.link(p)
bpy.ops.mesh.primitive_cube_add();o=bpy.context.object;o.name='Sample';o.parent=p
o.rotation_euler.z=0.5;o.scale=(2,3,4)
for f in (12,13,14):
    p.location.x=f;p.keyframe_insert(data_path='location',frame=f)
    o.location.x=f-10;o.keyframe_insert(data_path='location',frame=f)
bpy.ops.mesh.primitive_cube_add();bpy.context.object.name='NotRequested'
s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""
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
            first,last=frames or [12,14]
            self.assertEqual(report["targets"],["Sample"])
            self.assertEqual([report["first_frame"],report["last_frame"]],[first,last])
            self.assertEqual(len(report["samples"]),last-first+1)
            for f,row in enumerate(report["samples"],first):
                self.assertEqual(len(row),1)
                sample=row[0];trs=sample["channels"]
                self.assertEqual(trs["translate"],[f-10,0,0])
                self.assertEqual(trs["rotate"],[0,0,0.5])
                self.assertEqual(trs["scale"],[2,3,4])
                self.assertEqual(len(sample["world_matrix"]),16)
                self.assertAlmostEqual(sample["world_matrix"][3],2*f-10)
        with w.serving():
            params,first=self.confirm()
            self.assertFalse(first.exists())
            run=self.q.call("start",**params)["runId"]
            check(w.terminal_state(run,90),first)
            params,second=self.confirm(name="queued",extra=[dict(kind="params",id="frames",values={"frames":[13,14]})])
            self.q.call("enqueue",**params)
            self.assertFalse(second.exists())
        with w.serving():
            self.q.start(self.q.call("queue"))
            q=self.q.wait(lambda s:not s["active"] and s["items"][0]["status"] in w.terminal,90)
            check(self.q.call("status",runId=q["items"][0]["runId"]),second,[13,14])
            fingerprint={p:(digest(p),p.stat().st_mtime_ns) for p in (first,second)}
        with w.serving():
            w.post(dict(action="queueStart",queueRevision=self.q.call("queue")["queueRevision"]))
            self.assertEqual(len(self.q.call("history")["items"]),2)
            self.assertEqual(fingerprint,{p:(digest(p),p.stat().st_mtime_ns) for p in (first,second)})
        self.assertEqual(digest(w.scene),source_hash)
