import unittest,tempfile
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
from workflow_studio.live import LiveBinding,compile_live,run_live
from workflow_studio.templates import build
from workflow_studio.graph import GraphWorkflow
from workflow_studio.compiler import compile_workflow

class LiveTests(unittest.TestCase):
    def binding(self,host="maya"):
        return LiveBinding(host,"untitled","Untitled",True,("|Mesh" if host=="maya" else "Mesh",),15.0,("test",),(10,20))
    def test_current_mode_uses_live_binding_not_saved_path(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            for host in ("maya","blender"):
                b=self.binding(host)
                graph=build(host+"-obj",dict(source=str(root/"missing.file"),directory=str(root)))
                plan=compile_live(graph,host,binding=b,validate_targets=False)
                self.assertEqual(plan.tasks[0].targets,b.selection)
                self.assertEqual(plan.tasks[0].frames,(15,15))
                self.assertEqual(plan.outputs,(root/"untitled_obj.obj",))
                fbx=compile_live(build(host+"-fbx",dict(directory=str(root))),host,binding=b,validate_targets=False)
                self.assertEqual(fbx.tasks[0].frames,(10,20))
                with self.assertRaises(ValueError):compile_workflow(graph)
                with self.assertRaises(ValueError):compile_live(graph,host,binding=replace(b,selection=()),validate_targets=False)
                with self.assertRaises(ValueError):compile_live(graph,host,binding=replace(b,frame=15.5),validate_targets=False)
                abc=compile_live(build(host+"-abc",dict(directory=str(root))),host,binding=b,validate_targets=False)
                self.assertEqual(abc.tasks[0].targets,b.selection)
                self.assertEqual(abc.tasks[0].frames,(10,20))
                self.assertEqual(abc.outputs,(root/"untitled_abc.abc",))
                raw=build(host+"-abc",dict(directory=str(root))).document()
                raw["nodes"][-1]["params"]["zip"]=True
                with self.assertRaises(ValueError):compile_live(raw,host,binding=b,validate_targets=False)
                with self.assertRaises(ValueError):compile_live(graph,"blender" if host=="maya" else "maya",binding=b,validate_targets=False)
    def test_mcp_design_check_no_live_host_access(self):
        from workflow_studio.mcp.tools import Toolset
        t=Toolset();g=build("maya-obj",dict(directory="output")).document()
        self.assertFalse(t.validate_workflow({"workflow":g})["ready_for_local_preflight"])
        result=t.validate_workflow({"workflow":g,"host":"maya","execution_mode":"current_scene"})
        self.assertTrue(result["ready_for_local_preflight"]);self.assertTrue(result["requires_current_scene_preflight"])
        bad=build("maya-abc",dict(directory="output")).document()
        bad["nodes"][-1]["params"]["zip"]=True
        self.assertFalse(t.validate_workflow({"workflow":bad,"host":"maya","execution_mode":"current_scene"})["ready_for_local_preflight"])
        self.assertIn("current_scene",t.development_contract({})["execution_modes"])
    def combined(self,root):
        raw=build("maya-obj",dict(directory=str(root))).document()
        report=build("maya-report").document()["nodes"][-1];report["id"]="report";raw["nodes"].append(report)
        raw["edges"].extend([dict(source="source",output="scene",target="report",input="scene"),dict(source="output",output="destination",target="report",input="destination")])
        return GraphWorkflow.parse(raw)
    def test_stages_whole_plan_and_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();b=self.binding();graph=self.combined(root)
            plan=compile_live(graph,"maya",binding=b,validate_targets=False)
            self.assertEqual(len(plan.tasks),2)
            def failed(task,path,binding):
                path.write_bytes(b"staged")
                if task.node_id=="report":raise RuntimeError("Host failure")
            with patch("workflow_studio.live.current_binding",return_value=b),patch("workflow_studio.live._resolve"),patch("workflow_studio.live._execute",side_effect=failed):
                with self.assertRaises(RuntimeError):run_live(graph,"maya")
            self.assertEqual(list(root.iterdir()),[])
            def race(task,path,binding):
                path.write_bytes(b"staged")
                if task.node_id=="report":task.path.write_bytes(b"external")
            with patch("workflow_studio.live.current_binding",return_value=b),patch("workflow_studio.live._resolve"),patch("workflow_studio.live._execute",side_effect=race):
                with self.assertRaises(FileExistsError):run_live(graph,"maya")
            self.assertEqual(list(root.iterdir()),[root/"untitled_scene_report.json"])
            self.assertEqual((root/"untitled_scene_report.json").read_bytes(),b"external")
    def test_stale_binding_refuses_execution(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();b=self.binding();graph=build("maya-obj",dict(directory=str(root)))
            plan=compile_live(graph,"maya",binding=b,validate_targets=False)
            with patch("workflow_studio.live.current_binding",return_value=replace(b,frame=16)),patch("workflow_studio.live._resolve"),patch("workflow_studio.live._execute") as run:
                with self.assertRaises(ValueError):run_live(graph,"maya",expected=plan)
                run.assert_not_called()
            self.assertEqual(list(root.iterdir()),[])

if __name__=="__main__":unittest.main()
