"""Bounded selection contract and real Blender integration when configured."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from mesh_budget_native_smoke import graph
from workflow_studio.compiler import compile_workflow
from workflow_studio.live import LiveBinding,compile_live
from workflow_studio.model import Registry
from workflow_studio.runtime.mesh_budget_report import validate_request, write_report, MAX_REPORT_BYTES
from workflow_studio.runtime.model import ValidationError
from workflow_studio.runtime.task_profile import preflight
from workflow_studio.web_report_preview import _rows


class MeshBudgetReportTests(unittest.TestCase):
    def test_fixed_module_and_preflight(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();source=root/"scene.blend";source.touch()
            ref="builtin.blender.inspect.mesh-budget@1.0.0"; reg=Registry()
            self.assertTrue(reg.enabled(ref));self.assertEqual(reg.get(ref).hosts,("blender",))
            document=graph(root,["Mesh"],source)
            plan=compile_workflow(document);draft=plan.tasks[0].draft
            self.assertEqual(draft["formats"],["mesh-budget-report"])
            self.assertEqual(preflight(draft).outputs,(root/"scene_mesh_budget.json",))
            for patch in (dict(frames=[1,1]),dict(targets=[]),dict(targets=["X","X"]),dict(targets=["M%d"%i for i in range(129)]),
                          dict(targets=["\n"]),dict(formats=["mesh-budget-report","abc"]),dict(options={"unknown":True}),dict(host="maya")):
                with self.subTest(patch=patch),self.assertRaises(ValueError):preflight(dict(draft,**patch))
            binding=LiveBinding("blender","untitled","Untitled",True,("Mesh",),17,("fixture",),(1,24))
            task=compile_live(graph(root),"blender",binding=binding,validate_targets=False).tasks[0]
            self.assertEqual((task.frames,task.targets),(None,("Mesh",)))

    def test_report_byte_limit_and_exclusive_write(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"report.json"
            with self.assertRaises(ValueError):write_report(path,{"huge":"x"*MAX_REPORT_BYTES})
            self.assertFalse(path.exists())
            with self.assertRaises(ValidationError):write_report(path,{"invalid":"\ud800"})
            self.assertFalse(path.exists())
            with self.assertRaises(ValidationError):validate_request(["\ud800"],None)
            write_report(path,{"checked":True})
            before=path.read_bytes()
            with self.assertRaises(FileExistsError):write_report(path,{"checked":False})
            self.assertEqual(path.read_bytes(),before)

    def test_report_summary_requires_consistent_counts(self):
        counts=dict(vertices=8,edges=12,polygons=6,face_corners=24)
        doc=dict(schema=1,host="blender",source_name="scene.blend",scope="base_mesh_data_not_evaluated_or_exported",execution_mode="background",
                 objects=[dict(object="A",mesh="M",mesh_index=0,counts=counts,material_slots=1,modifiers=2),
                          dict(object="B",mesh="M",mesh_index=0,counts=counts,material_slots=1,modifiers=0)],
                 mesh_object_count=2,unique_mesh_count=1,object_geometry_totals={k:v*2 for k,v in counts.items()},unique_geometry_totals=counts)
        rows=_rows(doc,"blender","mesh-budget")
        self.assertIn(dict(label="共享数据去重后顶点数",value="8"),rows)
        for k,v in [("unique_mesh_count",2),("object_geometry_totals",counts),("scope","evaluated")]:
            with self.subTest(k=k),self.assertRaises(ValueError):_rows(dict(doc,**{k:v}),"blender","mesh-budget")
        for patch in (dict(object="A"),dict(mesh="wrong"),dict(mesh_index=3),dict(mesh="\ud800")):
            bad=dict(doc,objects=[doc["objects"][0],dict(doc["objects"][1],**patch)])
            with self.subTest(patch=patch),self.assertRaises(ValidationError):_rows(bad,"blender","mesh-budget")

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"),"configure real Blender")
    def test_native_current_and_saved(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as td:
            env=dict(os.environ,XDG_CONFIG_HOME=td,BLENDER_USER_CONFIG=td,BLENDER_USER_SCRIPTS=td,BLENDER_USER_DATAFILES=td,PYTHONDONTWRITEBYTECODE="1")
            result=subprocess.run([os.environ["ZGY_TEST_BLENDER"],"--background","--factory-startup","--disable-autoexec","--threads","1",
                       "--python-exit-code","23","--python",str(root/"tests/mesh_budget_native_smoke.py")],cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120,text=True)
            self.assertEqual(result.returncode,0,result.stdout)
            self.assertIn("PASS: Blender base mesh budget",result.stdout)

if __name__=="__main__":unittest.main()
