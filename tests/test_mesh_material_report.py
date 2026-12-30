"""Material assignment job contract and report schema validation."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from mesh_material_native_smoke import graph, expected_counts
from workflow_studio.compiler import compile_workflow
from workflow_studio.model import Registry
from workflow_studio.live import LiveBinding,compile_live
from workflow_studio.runtime.task_profile import preflight
from workflow_studio.runtime.model import ValidationError
from workflow_studio.runtime.mesh_material_report import SCOPE,MAX_POLYGONS,MAX_SLOTS
from workflow_studio.web_report_preview import _rows


class MeshMaterialTests(unittest.TestCase):
    def test_explicit_bounded_nodes(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();source=root/"file.blend";source.touch()
            ref="builtin.blender.inspect.mesh-material@1.0.0"
            reg=Registry();self.assertTrue(reg.enabled(ref));self.assertEqual(reg.get(ref).hosts,("blender",))
            draft=compile_workflow(graph(root,["Target"],source)).tasks[0].draft
            self.assertEqual(draft["formats"],["mesh-material-report"])
            self.assertEqual(preflight(draft).outputs,(root/"file_mesh_material.json",))
            for patch in (dict(frames=[1,1]),dict(targets=[]),dict(targets=["X","X"]),dict(targets=["X%d"%i for i in range(129)]),
                          dict(targets=["\ud800"]),dict(formats=["mesh-material-report","mesh-budget-report"]),dict(options={"arbitrary":True}),dict(host="maya")):
                with self.subTest(patch=patch),self.assertRaises(ValueError):preflight(dict(draft,**patch))
            binding=LiveBinding("blender","untitled","Untitled",True,("Target",),17,("fixture",),(1,24))
            task=compile_live(graph(root),"blender",binding=binding,validate_targets=False).tasks[0]
            self.assertEqual((task.targets,task.frames),(("Target",),None))

    def test_readback_schema_and_object_slots(self):
        a,b,c=expected_counts(False)
        obj=dict(object="A",mesh="Shared",slots=[dict(link="DATA",material="Base",faces=3),
                  dict(link="DATA",material=None,faces=2),dict(link="DATA",material="Unused",faces=0)],counts=a)
        other=dict(object="B",mesh="Shared",slots=[dict(link="OBJECT",material=None,faces=3),
                    dict(link="OBJECT",material="Override",faces=2),dict(link="DATA",material="Unused",faces=0)],counts=b)
        none=dict(object="C",mesh="NoSlots",slots=[],counts=c)
        totals={k:a[k]+b[k]+c[k] for k in a}
        doc=dict(schema=1,host="blender",source_name="file.blend",scope=SCOPE,advisory_only=True,execution_mode="background",
                 objects=[obj,other,none],mesh_object_count=3,object_material_totals=totals)
        rows=_rows(doc,"blender","mesh-material")
        self.assertIn(dict(label="无槽默认索引的面数（可合法）",value="5"),rows)
        self.assertIn(dict(label="越界索引面数（待检查）",value="3"),rows)
        self.assertIn(dict(label="有效非空材质面数",value="5"),rows)
        for patch in (dict(scope="export_pass"),dict(advisory_only=False),dict(mesh_object_count=2),
                      dict(object_material_totals=dict(totals,polygons=99)),dict(objects=[obj,other,dict(none,object="B")]),
                      dict(objects=[obj,dict(other,slots=[]),none]),
                      dict(objects=[obj,dict(other,slots=[dict(other["slots"][0],link="OTHER")]+other["slots"][1:]),none]),
                      dict(objects=[obj,dict(other,slots=[dict(other["slots"][0],material="\ud800")]+other["slots"][1:]),none])):
            with self.subTest(patch=patch),self.assertRaises(ValidationError):_rows(dict(doc,**patch),"blender","mesh-material")
        for patch in (dict(no_slot_faces=1),dict(empty_slot_faces=0),dict(unused_slots=0),dict(assigned_faces=4),
                      dict(object_link_slots=1),dict(polygons=MAX_POLYGONS+1,out_of_range_faces=MAX_POLYGONS-4)):
            wrong=dict(a,**patch);records=[dict(obj,counts=wrong),other,none]
            wrong_totals={k:wrong[k]+b[k]+c[k] for k in a}
            with self.subTest(patch=patch),self.assertRaises(ValidationError):
                _rows(dict(doc,objects=records,object_material_totals=wrong_totals),"blender","mesh-material")
        too_many_slots=[dict(link="DATA",material=None,faces=0)]*(MAX_SLOTS+1)
        bad=dict(c,slots=MAX_SLOTS+1,empty_slots=MAX_SLOTS+1,unused_slots=MAX_SLOTS+1,no_slot_faces=0,out_of_range_faces=6)
        with self.assertRaises(ValidationError):
            _rows(dict(doc,objects=[dict(none,slots=too_many_slots,counts=bad)],mesh_object_count=1,
                       object_material_totals=bad),"blender","mesh-material")

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"),"configure real Blender")
    def test_native_current_and_saved(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as td:
            env=dict(os.environ,XDG_CONFIG_HOME=td,BLENDER_USER_CONFIG=td,BLENDER_USER_SCRIPTS=td,BLENDER_USER_DATAFILES=td,PYTHONDONTWRITEBYTECODE="1")
            result=subprocess.run([os.environ["ZGY_TEST_BLENDER"],"--background","--factory-startup","--disable-autoexec","--threads","1",
                                   "--python-exit-code","23","--python",str(root/"tests/mesh_material_native_smoke.py")],
                                  cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120,text=True)
            self.assertEqual(result.returncode,0,result.stdout)
            self.assertIn("PASS: native Blender base material assignment",result.stdout)

if __name__=="__main__":unittest.main()
