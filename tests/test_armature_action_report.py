"""Fixed armature Action capability, strict projection and actual Blender 4.3 smoke."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from armature_action_native_smoke import graph, expected
from workflow_studio.compiler import compile_workflow
from workflow_studio.model import Registry
from workflow_studio.live import LiveBinding,compile_live
from workflow_studio.runtime.task_profile import preflight
from workflow_studio.runtime.model import ValidationError
from workflow_studio.runtime.armature_action_report import SCOPE,REASONS,COUNTS,CHANNELS,CHANNEL_COUNTS,MAX_POINTS
from workflow_studio.runtime.adapters.blender.armature_action_report import action_model
from workflow_studio.web_report_preview import _rows


class ArmatureActionTests(unittest.TestCase):
    def test_explicit_bounded_nodes(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();source=root/"file.blend";source.touch()
            ref="builtin.blender.inspect.armature-action@1.0.0"
            reg=Registry();self.assertTrue(reg.enabled(ref));self.assertEqual(reg.get(ref).hosts,("blender",))
            draft=compile_workflow(graph(root,["Target"],source)).tasks[0].draft
            self.assertEqual(draft["formats"],["armature-action-report"])
            self.assertEqual(preflight(draft).outputs,(root/"file_armature_action.json",))
            for patch in (dict(frames=[1,1]),dict(targets=[]),dict(targets=["X","X"]),
                          dict(targets=["X%d"%i for i in range(129)]),dict(targets=["\ud800"]),
                          dict(formats=["armature-action-report","mesh-budget-report"]),dict(options={"arbitrary":True}),dict(host="maya")):
                with self.subTest(patch=patch),self.assertRaises(ValueError):preflight(dict(draft,**patch))
            binding=LiveBinding("blender","untitled","Untitled",True,("Target",),17,("fixture",),(1,24))
            task=compile_live(graph(root),"blender",binding=binding,validate_targets=False).tasks[0]
            self.assertEqual((task.targets,task.frames),(("Target",),None))

    def test_slot_aware_refusal_contract_only(self):
        class Legacy:
            fcurves=()
        class SlotAware:
            slots=()
            @property
            def fcurves(self):
                raise AssertionError("Layered compatibility projection must never be read")
        self.assertEqual(action_model(Legacy(),(4,3,2)),"applicable")
        self.assertEqual(action_model(Legacy(),(4,4,0)),"unsupported_action_model")
        self.assertEqual(action_model(SlotAware(),(4,3,2)),"unsupported_action_model")
        self.assertEqual(action_model(SlotAware(),(5,0,0)),"unsupported_action_model")

    def test_readback_schema_and_coverage(self):
        (a,ac),(b,bc),_=expected(False)
        row=dict(object="A",armature="AData",status="applicable",action="Shared",bones=3,deform_bones=2,
                 nla_tracks=1,drivers=1,object_constraints=0,pose_constraints=1,counts=a,channels=ac)
        other=dict(row,object="B",armature="BData",bones=2,deform_bones=2,nla_tracks=0,drivers=0,pose_constraints=0,
                   counts=b,channels=bc)
        none=dict(row,object="C",status="no_active_action",action=None,counts=None,channels=None,drivers=0,nla_tracks=0)
        unsupported=dict(none,object="D",status="unsupported_action_model",action="Layered")
        totals={k:a[k]+b[k] for k in COUNTS}
        channels={ch:{k:ac[ch][k]+bc[ch][k] for k in CHANNEL_COUNTS} for ch in CHANNELS}
        doc=dict(schema=1,host="blender",source_name="file.blend",scope=SCOPE,advisory_only=True,execution_mode="background",
                 objects=[row,other,none,unsupported],armature_object_count=4,applicable_objects=2,
                 status_counts=dict(zip(REASONS,(2,0,1,1))),applicable_totals=totals,channel_totals=channels,
                 stored_points_counted=totals["action_points"])
        rows=_rows(doc,"blender","armature-action")
        self.assertIn(dict(label="有变换键骨骼数（按对象）",value="3"),rows)
        self.assertIn(dict(label="不支持的 Action 模式对象数",value="1"),rows)
        for patch in (dict(scope="evaluated_pass"),dict(advisory_only=False),dict(armature_object_count=3),
                      dict(applicable_objects=3),dict(stored_points_counted=MAX_POINTS+1),
                      dict(status_counts=dict(doc["status_counts"],applicable=3)),dict(applicable_totals=dict(totals,keyed_bones=99)),
                      dict(objects=[row,other,dict(none,object="B"),unsupported]),
                      dict(objects=[row,other,dict(none,counts=a),unsupported]),
                      dict(objects=[row,other,none,dict(unsupported,action=None)]),
                      dict(objects=[row,other,none,dict(unsupported,channels=ac)]),
                      dict(channel_totals=dict(channels,location=dict(channels["location"],keyframes=99)))):
            with self.subTest(patch=patch),self.assertRaises(ValidationError):_rows(dict(doc,**patch),"blender","armature-action")
        for patch in (dict(curves=1),dict(muted_curves=3),dict(keyed_bones=0),dict(keyed_deform_bones=2),
                      dict(keyframes=1),dict(samples=1),dict(keyed_curves=4,curves=4,keyframes=4)):
            bad=dict(ac,location=dict(ac["location"],**patch))
            with self.subTest(patch=patch),self.assertRaises(ValidationError):
                _rows(dict(doc,objects=[dict(row,channels=bad),other,none,unsupported]),"blender","armature-action")
        for patch in (dict(keyed_bones=0),dict(keyed_deform_bones=0),dict(action_points=1),
                      dict(transform_keyframes=1),dict(action_curves=1)):
            bad=dict(a,**patch)
            with self.subTest(patch=patch),self.assertRaises(ValidationError):
                _rows(dict(doc,objects=[dict(row,counts=bad),other,none,unsupported]),"blender","armature-action")

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"),"configure real Blender 4.3")
    def test_native_current_and_saved(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as td:
            env=dict(os.environ,XDG_CONFIG_HOME=td,BLENDER_USER_CONFIG=td,BLENDER_USER_SCRIPTS=td,BLENDER_USER_DATAFILES=td,PYTHONDONTWRITEBYTECODE="1")
            binary=os.environ["ZGY_TEST_BLENDER"]
            version=subprocess.check_output([binary,"--version"],text=True,timeout=20).splitlines()[0]
            if not version.startswith("Blender 4.3."):self.skipTest("native legacy Action fixture requires Blender 4.3, not "+version)
            result=subprocess.run([binary,"--background","--factory-startup","--disable-autoexec","--threads","1",
                                   "--python-exit-code","23","--python",str(root/"tests/armature_action_native_smoke.py")],
                                  cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120,text=True)
            self.assertEqual(result.returncode,0,result.stdout)
            self.assertIn("PASS: native Blender 4.3 legacy active Action coverage",result.stdout)

if __name__=="__main__":unittest.main()
