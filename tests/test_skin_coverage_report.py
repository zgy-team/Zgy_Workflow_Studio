"""Fixed skin coverage capability, strict readback schema and real DCC smoke."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from skin_coverage_native_smoke import graph, expected_counts
from workflow_studio.compiler import compile_workflow
from workflow_studio.model import Registry
from workflow_studio.live import LiveBinding,compile_live
from workflow_studio.runtime.task_profile import preflight
from workflow_studio.runtime.model import ValidationError
from workflow_studio.runtime.skin_coverage_report import (SCOPE,REASONS,COUNTS,SUM_TOLERANCE,
                                                        INFLUENCE_ADVISORY,MAX_VERTICES,MAX_WEIGHTS)
from workflow_studio.web_report_preview import _rows


class SkinCoverageTests(unittest.TestCase):
    def test_explicit_bounded_nodes(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();source=root/"file.blend";source.touch()
            ref="builtin.blender.inspect.skin-coverage@1.0.0"
            reg=Registry();self.assertTrue(reg.enabled(ref));self.assertEqual(reg.get(ref).hosts,("blender",))
            draft=compile_workflow(graph(root,["Target"],source)).tasks[0].draft
            self.assertEqual(draft["formats"],["skin-coverage-report"])
            self.assertEqual(preflight(draft).outputs,(root/"file_skin_coverage.json",))
            for patch in (dict(frames=[1,1]),dict(targets=[]),dict(targets=["X","X"]),
                          dict(targets=["X%d"%i for i in range(129)]),dict(targets=["\ud800"]),
                          dict(formats=["skin-coverage-report","mesh-budget-report"]),dict(options={"arbitrary":True}),dict(host="maya")):
                with self.subTest(patch=patch),self.assertRaises(ValueError):preflight(dict(draft,**patch))
            binding=LiveBinding("blender","untitled","Untitled",True,("Target",),17,("fixture",),(1,24))
            task=compile_live(graph(root),"blender",binding=binding,validate_targets=False).tasks[0]
            self.assertEqual((task.targets,task.frames),(("Target",),None))

    def test_readback_schema_and_applicability(self):
        a,b=expected_counts(False)
        obj=dict(object="A",mesh="Shared",vertices=6,modifiers=1,vertex_groups=6,status="applicable",
                 armature="RigA",armature_bones=6,counts=a)
        other=dict(obj,object="B",armature="RigB",armature_bones=2,counts=b)
        none=dict(obj,object="C",status="no_armature_modifier",armature=None,armature_bones=0,counts=None,modifiers=0)
        totals={k:a[k]+b[k] for k in COUNTS}
        doc=dict(schema=1,host="blender",source_name="file.blend",scope=SCOPE,advisory_only=True,execution_mode="background",
                 sum_tolerance=SUM_TOLERANCE,influence_advisory=INFLUENCE_ADVISORY,
                 objects=[obj,other,none],mesh_object_count=3,applicable_objects=2,
                 status_counts=dict(zip(REASONS,(2,1,0,0,0,0,0))),applicable_totals=totals)
        rows=_rows(doc,"blender","skin-coverage")
        self.assertIn(dict(label="零正权重覆盖顶点数",value="7"),rows)
        self.assertIn(dict(label="不适用对象数",value="1"),rows)
        for patch in (dict(scope="evaluated_pass"),dict(advisory_only=False),dict(sum_tolerance=.1),
                      dict(influence_advisory=8),dict(mesh_object_count=2),dict(applicable_objects=3),
                      dict(status_counts=dict(doc["status_counts"],applicable=3)),dict(applicable_totals=dict(totals,vertices=99)),
                      dict(objects=[obj,other,dict(none,object="B")]),dict(objects=[obj,other,dict(none,counts=a)]),
                      dict(objects=[obj,other,dict(none,status="invalid")]),
                      dict(objects=[obj,other,dict(none,armature="RigA")]),
                      dict(objects=[obj,other,dict(none,vertices=MAX_VERTICES)])):
            with self.subTest(patch=patch),self.assertRaises(ValidationError):_rows(dict(doc,**patch),"blender","skin-coverage")
        for patch in (dict(zero_positive_vertices=7),dict(sum_outside_tolerance_vertices=5),
                      dict(over_four_vertices=5),dict(positive_deform_entries=99),
                      dict(weight_entries=MAX_WEIGHTS+1),dict(deform_bones=0),dict(matched_deform_groups=7),
                      dict(over_four_vertices=0,positive_deform_entries=17,weight_entries=17)):
            bad=dict(a,**patch);wrong={k:bad[k]+b[k] for k in COUNTS}
            with self.subTest(patch=patch),self.assertRaises(ValidationError):
                _rows(dict(doc,objects=[dict(obj,counts=bad),other,none],applicable_totals=wrong),"blender","skin-coverage")

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"),"configure real Blender")
    def test_native_current_and_saved(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as td:
            env=dict(os.environ,XDG_CONFIG_HOME=td,BLENDER_USER_CONFIG=td,BLENDER_USER_SCRIPTS=td,BLENDER_USER_DATAFILES=td,PYTHONDONTWRITEBYTECODE="1")
            result=subprocess.run([os.environ["ZGY_TEST_BLENDER"],"--background","--factory-startup","--disable-autoexec","--threads","1",
                                   "--python-exit-code","23","--python",str(root/"tests/skin_coverage_native_smoke.py")],
                                  cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120,text=True)
            self.assertEqual(result.returncode,0,result.stdout)
            self.assertIn("PASS: native Blender base skin coverage",result.stdout)

if __name__=="__main__":unittest.main()
