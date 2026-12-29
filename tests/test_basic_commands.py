import tempfile,unittest
from pathlib import Path
from workflow_studio.model import Registry
from workflow_studio.runtime.task_profile import preflight
from workflow_studio.compiler import compile_workflow
from workflow_studio.graph import GraphWorkflow

class BasicCommands(unittest.TestCase):
    def test_report_and_selected_fbx_capabilities(self):
        registry=Registry()
        for host in ("maya","blender"):
            self.assertTrue(registry.enabled("builtin."+host+".inspect.scene@1.1.0"))
            self.assertFalse(registry.visible("builtin."+host+".inspect.scene@1.0.0"))
        self.assertTrue(registry.enabled("builtin.maya.export.selection-fbx@1.0.0"))
        with tempfile.TemporaryDirectory() as td:
            d=Path(td).resolve();src=d/"scene.ma";src.touch()
            job=dict(schema=1,host="maya",source=str(src),output_dir=td,name="shot",formats=["selection-fbx"],targets=["|body"],frames=None,options={})
            self.assertEqual(preflight(job).outputs,(d/"shot.fbx",))
            for edit in (dict(targets=[]),dict(formats=["selection-fbx","fbx"]),dict(options={"hair_target":"body"})):
                with self.assertRaises(ValueError):preflight(dict(job,**edit))
            self.assertEqual(preflight(dict(job,formats=["scene-report"],targets=[])).outputs,(d/"shot.json",))
            with self.assertRaises(ValueError):preflight(dict(job,formats=["scene-report"],targets=[],frames=[1,2]))

    def test_typed_graph_report(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td).resolve();src=d/"scene.ma";src.touch()
            raw={"schema":2,"name":"Scene report","nodes":[
                dict(id="scene",ref="builtin.maya.scene.source@1.0.0",params={"host":"maya","source":str(src)},x=0,y=0),
                dict(id="out",ref="builtin.context.output@1.0.0",params={"directory":td,"name":"shot"},x=310,y=0),
                dict(id="report",ref="builtin.maya.inspect.scene@1.1.0",params={},x=620,y=0)],"edges":[
                dict(source="scene",output="scene",target="out",input="scene"),
                dict(source="scene",output="scene",target="report",input="scene"),
                dict(source="out",output="destination",target="report",input="destination")],"composites":[]}
            plan=compile_workflow(GraphWorkflow.parse(raw))
            self.assertEqual(plan.outputs[0].type,"Report")
            self.assertEqual(plan.tasks[0].draft["formats"],["scene-report"])

if __name__=="__main__":unittest.main()
