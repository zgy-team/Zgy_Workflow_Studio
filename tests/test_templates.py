import unittest,tempfile
from pathlib import Path
from unittest.mock import Mock
from workflow_studio.runtime.model import ValidationError
from workflow_studio.compiler import compile_workflow
from workflow_studio.templates import available,build,current_maya_context
from workflow_studio.runtime.task_profile import preflight

class TemplateTests(unittest.TestCase):
    def test_builtin_catalog_assets_reject_tampering_and_are_independent(self):
        import shutil
        from workflow_studio.templates import load_catalog,BUILTIN_WORKFLOWS
        first=build("maya-fbx");first.nodes[0].instance.params["source"]="not-persisted"
        self.assertEqual(build("maya-fbx").nodes[0].instance.params["source"],"")
        with tempfile.TemporaryDirectory() as td:
            target=Path(td)/"workflows";shutil.copytree(BUILTIN_WORKFLOWS,target)
            self.assertEqual(len(load_catalog(target)),13)
            p=target/"maya"/"maya-fbx"/"1.0.0"/"workflow.json"
            p.write_text(p.read_text(encoding="utf-8").replace("场景导出 FBX","改动"),encoding="utf-8")
            with self.assertRaises(ValueError):load_catalog(target)
    def test_append_keeps_old_graph_and_remaps_all_edges(self):
        from workflow_studio.workflow_library import append_workflow
        graph=build("maya-fbx");before=graph.document()
        merged=append_workflow(graph,graph,"maya")
        self.assertEqual(len(merged.nodes),8);self.assertEqual(len(merged.edges),10)
        self.assertEqual(merged.document()["nodes"][:4],before["nodes"])
        self.assertEqual(graph.document(),before)
        old={n.id for n in graph.nodes};new={n.id for n in merged.nodes}-old
        self.assertTrue(all(e.source in new and e.target in new for e in merged.edges[5:]))
        with self.assertRaises(ValueError):append_workflow(graph,build("blender-fbx"),"maya")
    def test_all_are_distinct_typed_dcc_graphs(self):
        self.assertEqual(len(available()),13)
        for host in ("maya","blender"):
            self.assertEqual(len(available(host)),7 if host=="maya" else 6)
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
                graph=build(t.id,dict(source=str(source),directory=temp,frames=[1,1] if t.format_id=="obj-snapshot" else [1,2],targets=["|Mesh"] if t.host=="maya" else ["Mesh"],camera="Camera"))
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
