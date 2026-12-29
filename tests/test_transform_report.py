import unittest,tempfile
from pathlib import Path
from dataclasses import replace
from workflow_studio.templates import build
from workflow_studio.compiler import compile_workflow
from workflow_studio.live import LiveBinding,compile_live
from workflow_studio.runtime.task_profile import preflight
from workflow_studio.mcp.tools import Toolset

class TransformReportTest(unittest.TestCase):
    def test_contract_and_limits(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            for host,ext,target in (("maya",".ma","|Object"),("blender",".blend","Object")):
                source=root/("scene"+ext);source.touch()
                graph=build(host+"-transforms",dict(source=str(source),directory=str(root),targets=[target],frames=[1,3]))
                plan=compile_workflow(graph);draft=plan.tasks[0].draft
                self.assertEqual(draft["formats"],["transform-report"])
                self.assertEqual(preflight(draft).outputs,(root/"scene_transforms.json",))
                for patch in (dict(frames=None),dict(frames=[1,20001]),dict(targets=[]),dict(formats=["transform-report","abc"]),dict(options={"unknown":True})):
                    with self.assertRaises(ValueError):preflight(dict(draft,**patch))
                b=LiveBinding(host,"untitled","Untitled",True,(target,),17,("fixture",),(1,24))
                live=build(host+"-transforms",dict(directory=str(root)))
                task=compile_live(live,host,binding=b,validate_targets=False).tasks[0]
                self.assertEqual((task.frames,task.targets),((17,17),(target,)))
                with self.assertRaises(ValueError):compile_live(live,host,binding=replace(b,frame=17.5),validate_targets=False)
                tool=Toolset()
                self.assertTrue(tool.validate_workflow(dict(workflow=live.document(),host=host,execution_mode="current_scene"))["ready_for_local_preflight"])
                self.assertFalse(tool.validate_workflow(dict(workflow=live.document(),host=host))["ready_for_local_preflight"])
if __name__=="__main__":unittest.main()
