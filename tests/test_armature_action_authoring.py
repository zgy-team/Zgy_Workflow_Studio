"""Actual HTTP graph authorization, bounded legacy armature Action coverage report and verified preview."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest
import test_queue_authoring as fixtures
from armature_action_native_smoke import expected, TARGETS


class ArmatureActionAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.q=fixtures.QueueAuthoringTests("runTest")
        self.addCleanup(self.q.doCleanups); self.q.setUp()
        self.w=self.q.web; self.w.workspace="blender-transforms"

    def configure(self, targets=None, source=None, directory=None, options=None):
        w=self.w; path="/api/authoring"
        current=w.expect_ok(dict(action="load",workspace=w.workspace),path)
        ops=[dict(kind="params",id="source",values={"source":str(source or w.scene)}),
             dict(kind="params",id="output",values={"directory":str(directory or w.outputs),"name":"action"}),
             dict(kind="params",id="selection",values={"targets":TARGETS if targets is None else targets})]
        result=next(x for x in current["graph"]["nodes"] if x["id"]=="result")
        if result["ref"]!="builtin.blender.inspect.armature-action@1.0.0":
            ops += [dict(kind="remove",id="result"),dict(kind="remove",id="frames"),
                    dict(kind="add",id="result",ref="builtin.blender.inspect.armature-action@1.0.0",params={},x=630,y=80)]
            for src,port in [("source","scene"),("output","destination"),("selection","selection")]:
                ops.append(dict(kind="connect",source=src,target="result",output=port,input=port,replace=False))
        if options is not None:ops.append(dict(kind="params",id="result",values={"options":options}))
        return w.post(dict(action="edit",workspace=w.workspace,revision=current["revision"],operations=ops),path)

    def test_web_bounds_and_existing_output(self):
        w=self.w
        with w.serving():
            other=w.root/"outside.blend";other.write_bytes(b"synthetic")
            for case in (dict(source=other),dict(directory=w.sources),dict(targets=[]),dict(targets=["X","X"]),
                         dict(targets=["X%d"%i for i in range(129)]),dict(options={"arbitrary":True})):
                with self.subTest(case=case):
                    code,state=self.configure(**case)
                    if code==200:code,_=w.post(w.request_prepare(state["revision"]))
                    self.assertGreaterEqual(code,400)
            code,state=self.configure(options={});self.assertEqual(code,200,state)
            prepared=w.expect_ok(w.request_prepare(state["revision"]))
            out=Path(prepared["outputs"][0]);out.write_bytes(b"protected")
            self.assertGreaterEqual(w.post(dict(action="start",workspace=w.workspace,revision=state["revision"],ticket=prepared["ticket"]))[0],400)
            self.assertEqual(out.read_bytes(),b"protected")
            self.assertFalse(self.q.call("history")["items"])

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"),"configure real Blender")
    def test_real_web_run_and_readback(self):
        w=self.w;w.executable=Path(os.environ["ZGY_TEST_BLENDER"]).resolve(strict=True)
        version=subprocess.check_output([str(w.executable),"--version"],text=True,timeout=20).splitlines()[0]
        if not version.startswith("Blender 4.3."):self.skipTest("native legacy Action fixture requires Blender 4.3, not "+version)
        env=dict(os.environ,XDG_CONFIG_HOME=str(w.root/"cfg"),BLENDER_USER_CONFIG=str(w.root/"cfg"),BLENDER_USER_SCRIPTS=str(w.root/"scripts"),BLENDER_USER_DATAFILES=str(w.root/"data"))
        script = "import bpy,sys;sys.path.insert(0,%r);from armature_action_native_smoke import make_fixture;make_fixture();bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])" % str(Path(__file__).resolve().parent)
        subprocess.run([str(w.executable),"--background","--factory-startup","--disable-autoexec","--threads","1",
                        "--python-exit-code","23","--python-expr",script,"--",str(w.scene)],check=True,cwd=w.root,env=env,
                       stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90)
        sha=hashlib.sha256(w.scene.read_bytes()).hexdigest()
        with w.serving():
            code,state=self.configure();self.assertEqual(code,200,state)
            prepared=w.expect_ok(w.request_prepare(state["revision"]));out=Path(prepared["outputs"][0])
            self.assertFalse(out.exists())
            run=self.q.call("start",workspace=w.workspace,revision=state["revision"],ticket=prepared["ticket"])["runId"]
            receipt=w.terminal_state(run,90)
            self.assertEqual(receipt["status"],"succeeded",receipt)
            self.assertTrue(receipt["receipt"]["verified"])
            self.assertEqual([Path(p) for p in receipt["outputs"]],[out])
            report=json.loads(out.read_text())
            self.assertEqual(report["armature_object_count"],5)
            records=expected(False)
            self.assertEqual(tuple((row["counts"],row["channels"]) for row in report["objects"] if row["counts"] is not None),records)
            self.assertEqual(report["applicable_totals"],{k:sum(c[0][k] for c in records) for k in records[0][0]})
            node_index=next(i for i,n in enumerate(receipt["receipt"]["nodes"]) if n["ref"]=="builtin.blender.inspect.armature-action@1.0.0")
            req=dict(action="reportPreview",runId=run,nodeIndex=node_index)
            preview=w.expect_ok(req)
            self.assertEqual(preview["kind"],"armature-action")
            self.assertIn(dict(label="有变换键骨骼数（按对象）",value="3"),preview["rows"])
            self.assertEqual(hashlib.sha256(w.scene.read_bytes()).hexdigest(),sha)
            old=out.read_bytes()
            for invalid in (old+b" ",b"",b" "*(256*1024+1)):
                out.write_bytes(invalid)
                self.assertGreaterEqual(w.post(req)[0],400)
                self.assertEqual(out.read_bytes(),invalid)


if __name__=="__main__":unittest.main()
