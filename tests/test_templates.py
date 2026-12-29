import unittest,tempfile
from pathlib import Path
from unittest.mock import Mock
from workflow_studio.runtime.model import ValidationError
from workflow_studio.compiler import compile_workflow
from workflow_studio.templates import available,build,current_maya_context
from workflow_studio.runtime.task_profile import preflight

class TemplateTests(unittest.TestCase):
    def test_all_are_distinct_typed_dcc_graphs(self):
        self.assertEqual(len(available()),6)
        for host in ("maya","blender"):
            self.assertEqual(len(available(host)),3)
            for t in available(host):
                graph=build(t.id)
                self.assertTrue(graph.edges)
                self.assertEqual(graph.nodes[0].instance.params["host"],host)
                self.assertEqual(graph.nodes[0].instance.params["source"],"")
                with self.assertRaises(ValueError):compile_workflow(graph)
    def test_all_compile_when_inputs_supplied(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)
            for t in available():
                source=dest/("source.ma" if t.host=="maya" else "source.blend");source.touch()
                graph=build(t.id,dict(source=str(source),directory=temp,frames=[1,2],targets=["Mesh"],camera="Camera"))
                plan=compile_workflow(graph)
                self.assertEqual(len(plan.tasks),1)
                self.assertEqual(plan.tasks[0].draft["formats"],[t.format_id])
                self.assertTrue(plan.outputs)
    def test_scene_fbx_refuses_selection_and_mixed_options(self):
        with tempfile.TemporaryDirectory() as temp:
            src=Path(temp)/"test.ma";src.touch()
            plan=compile_workflow(build("maya-fbx",dict(source=str(src),directory=temp)))
            self.assertEqual(len(plan.outputs),1)
            for override in (dict(targets=["body"]),dict(formats=["fbx","hair-fbx"]),dict(options={"hair_target":"head"})):
                draft=dict(plan.tasks[0].draft,**override)
                with self.assertRaises(ValidationError):preflight(draft)
    def test_live_context_does_not_bind_dirty_scene(self):
        cmds=Mock();cmds.about.return_value=False;cmds.file.return_value=True
        ctx,msg=current_maya_context("maya-fbx",cmds);self.assertFalse(ctx);self.assertIn("未保存",msg)
        cmds.file.assert_called_once_with(query=True,modified=True)
    def test_live_context_binds_only_existing_saved_path(self):
        with tempfile.TemporaryDirectory() as temp:
            src=Path(temp)/"saved.ma";src.touch()
            cmds=Mock();cmds.about.return_value=False;cmds.file.side_effect=[False,str(src)]
            ctx,msg=current_maya_context("maya-fbx",cmds)
            self.assertEqual(ctx,dict(source=str(src),directory=temp));self.assertIn("已绑定",msg)
            self.assertEqual(cmds.file.call_count,2)

if __name__=="__main__":unittest.main()
