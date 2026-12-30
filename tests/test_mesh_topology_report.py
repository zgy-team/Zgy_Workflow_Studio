"""Topology job contract and report schema validation."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from mesh_topology_native_smoke import graph, expected_counts
from workflow_studio.compiler import compile_workflow
from workflow_studio.model import Registry
from workflow_studio.live import LiveBinding,compile_live
from workflow_studio.runtime.task_profile import preflight
from workflow_studio.runtime.model import ValidationError
from workflow_studio.runtime.mesh_topology_report import SCOPE,MAX_ELEMENTS
from workflow_studio.web_report_preview import _rows


class MeshTopologyTests(unittest.TestCase):
    def test_explicit_bounded_nodes(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();source=root/"file.blend";source.touch()
            ref="builtin.blender.inspect.mesh-topology@1.0.0"
            reg=Registry();self.assertTrue(reg.enabled(ref));self.assertEqual(reg.get(ref).hosts,("blender",))
            draft=compile_workflow(graph(root,["Target"],source)).tasks[0].draft
            self.assertEqual(draft["formats"],["mesh-topology-report"])
            self.assertEqual(preflight(draft).outputs,(root/"file_mesh_topology.json",))
            for patch in (dict(frames=[1,1]),dict(targets=[]),dict(targets=["X","X"]),dict(targets=["X%d"%i for i in range(129)]),
                          dict(targets=["\ud800"]),dict(formats=["mesh-topology-report","mesh-budget-report"]),dict(options={"arbitrary":True}),dict(host="maya")):
                with self.subTest(patch=patch),self.assertRaises(ValueError):preflight(dict(draft,**patch))
            binding=LiveBinding("blender","untitled","Untitled",True,("Target",),17,("fixture",),(1,24))
            task=compile_live(graph(root),"blender",binding=binding,validate_targets=False).tasks[0]
            self.assertEqual((task.targets,task.frames),(("Target",),None))

    def test_readback_schema_and_shared_counts(self):
        counts=expected_counts(False)
        obj=dict(object="A",mesh="Shared",mesh_index=0,counts=counts)
        doc=dict(schema=1,host="blender",source_name="file.blend",scope=SCOPE,advisory_only=True,execution_mode="background",
                 objects=[obj,dict(obj,object="B")],mesh_object_count=2,unique_mesh_count=1,unique_topology_totals=counts)
        rows=_rows(doc,"blender","mesh-topology")
        self.assertIn(dict(label="三次及以上面角引用的边（待检查）",value="1"),rows)
        for patch in (dict(scope="manifold_pass"),dict(advisory_only=False),dict(unique_mesh_count=2),
                      dict(unique_topology_totals=dict(counts,vertices=99)),dict(objects=[obj,dict(obj,object="A")]),
                      dict(objects=[obj,dict(obj,object="B",mesh_index=2)]),dict(objects=[obj,dict(obj,object="B",mesh="Other")])):
            with self.subTest(patch=patch),self.assertRaises(ValidationError):_rows(dict(doc,**patch),"blender","mesh-topology")
        for patch in (dict(isolated_vertices=9),dict(unused_edges=0),dict(face_corners=8),
                      dict(vertices=MAX_ELEMENTS+1),dict(excess_corner_edges=0,two_corner_edges=1),dict(excess_corner_edges=0,two_corner_edges=1,face_corners=7)):
            bad=dict(counts,**patch)
            with self.subTest(patch=patch),self.assertRaises(ValidationError):
                _rows(dict(doc,objects=[dict(obj,counts=bad),dict(obj,object="B",counts=bad)],unique_topology_totals=bad),"blender","mesh-topology")

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"),"configure real Blender")
    def test_native_current_and_saved(self):
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as td:
            env=dict(os.environ,XDG_CONFIG_HOME=td,BLENDER_USER_CONFIG=td,BLENDER_USER_SCRIPTS=td,BLENDER_USER_DATAFILES=td,PYTHONDONTWRITEBYTECODE="1")
            result=subprocess.run([os.environ["ZGY_TEST_BLENDER"],"--background","--factory-startup","--disable-autoexec","--threads","1",
                                   "--python-exit-code","23","--python",str(root/"tests/mesh_topology_native_smoke.py")],
                                  cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120,text=True)
            self.assertEqual(result.returncode,0,result.stdout)
            self.assertIn("PASS: native Blender base topology",result.stdout)

if __name__=="__main__":unittest.main()
