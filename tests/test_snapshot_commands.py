import tempfile,unittest
from types import SimpleNamespace
from pathlib import Path
from workflow_studio.compiler import compile_workflow
from workflow_studio.templates import build
from workflow_studio.runtime.task_profile import preflight
from workflow_studio.runtime.timeline_report import describe
from workflow_studio.mcp.tools import Toolset

class SnapshotContract(unittest.TestCase):
    def test_required_single_frame_and_selection(self):
        for host in ("maya","blender"):
            with self.subTest(host=host),tempfile.TemporaryDirectory() as td:
                root=Path(td).resolve();src=root/("scene.ma" if host=="maya" else "scene.blend");src.touch()
                opts=dict(source=str(src),directory=str(root),targets=["|mesh" if host=="maya" else "mesh"],frames=[7,7])
                template=host+"-obj"
                graph=build(template,opts)
                plan=compile_workflow(graph)
                self.assertEqual(plan.outputs[0].path,root/"scene_obj.obj")
                self.assertEqual(plan.outputs[0].type,"FileSet")
                self.assertEqual(plan.tasks[0].draft["frames"],[7,7])
                for edit in (dict(frames=None),dict(frames=[7,8]),dict(targets=[])):
                    bad=build(template,dict(opts,**edit))
                    with self.assertRaises(ValueError):compile_workflow(bad)
                    self.assertFalse(Toolset().validate_workflow({"workflow":bad.document()})["ready_for_local_preflight"])
                for patch in (dict(formats=["obj-snapshot","zip"]),dict(options={"bad":True})):
                    with self.assertRaises(ValueError):preflight(dict(plan.tasks[0].draft,**patch))
                self.assertTrue(Toolset().validate_workflow({"workflow":graph.document()})["ready_for_local_preflight"])
    def test_blender_action_empty_compatibility(self):
        from workflow_studio.runtime.adapters.blender.timeline_report import _action_has_animation
        for action,expected in (
            (SimpleNamespace(is_empty=True),False),
            (SimpleNamespace(is_empty=False),True),
            (SimpleNamespace(fcurves=[]),False),
            (SimpleNamespace(fcurves=[SimpleNamespace(is_empty=True)]),False),
            (SimpleNamespace(fcurves=[SimpleNamespace(is_empty=True),SimpleNamespace(is_empty=False)]),True),
        ):
            with self.subTest(action=action):
                self.assertEqual(_action_has_animation(action),expected)
    def test_timing_advisory_preserves_unknown(self):
        result=describe((("curve",3,15),("curve2",-2,3)), "direct", [1,10], [2,11], 30)
        self.assertEqual(result["animation_extent"],[-2,15])
        self.assertTrue(result["extent_outside_comparison"])
        self.assertTrue(result["requested_outside_playback"])
        self.assertTrue(result["advisory_only"])
        result=describe([], "direct", None, None, 24)
        self.assertIsNone(result["animation_extent"])
        self.assertIsNone(result["extent_outside_comparison"])
        self.assertIsNone(result["requested_outside_playback"])
        result=describe(((str(i),i,i+1) for i in range(1030)), "direct", [1,2], None, 24)
        self.assertEqual(result["animation_sources"],1030)
        self.assertEqual(len(result["sample"]),1024)
        self.assertEqual(result["animation_extent"],[0,1030])
        self.assertTrue(result["truncated"])

if __name__=="__main__":unittest.main()
