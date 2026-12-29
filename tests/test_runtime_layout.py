import ast,json,os,subprocess,sys,unittest
from pathlib import Path
import workflow_studio
from workflow_studio.paths import PROJECT_ROOT,CONFIG_ROOT
from workflow_studio.runtime import __version__ as runtime_version
from workflow_studio.runtime.task_profile import ROOT,arguments
from workflow_studio.runtime.adapters.maya import MayaAdapter
from workflow_studio.runtime.adapters.blender import BlenderAdapter

class RuntimeLayoutTests(unittest.TestCase):
    def test_single_package_and_per_dcc_runtime(self):
        self.assertEqual(workflow_studio.__version__,runtime_version)
        self.assertEqual(ROOT,PROJECT_ROOT)
        self.assertEqual(CONFIG_ROOT,PROJECT_ROOT/"config"/"workflow_studio")
        self.assertFalse((ROOT/"export_workbench").exists())
        self.assertFalse((ROOT/"run_export_job.py").exists())
        self.assertFalse((ROOT/"launch_workflow_graph.py").exists())
        self.assertTrue((ROOT/"reload_workflow_studio.py").is_file())
        self.assertTrue((ROOT/"workflow_studio"/"modules"/"index.json").is_file())
        self.assertTrue((ROOT/"workflow_studio"/"runtime"/"adapters"/"maya"/"engine"/"core.py").is_file())
        self.assertTrue((ROOT/"workflow_studio"/"runtime"/"adapters"/"blender"/"export.py").is_file())
        self.assertEqual(MayaAdapter.__module__,"workflow_studio.runtime.adapters.maya.export")
        self.assertEqual(BlenderAdapter.__module__,"workflow_studio.runtime.adapters.blender.export")
        self.assertTrue((ROOT/"tools"/"build_blender_addon.py").is_file())
        self.assertFalse((ROOT/"build_blender_addon.py").exists())
    def test_development_revision_is_consistent(self):
        version=workflow_studio.__version__
        self.assertRegex(version,r"^0\.1\.\d+-dev$")
        addon=ast.parse((ROOT/"workflow_studio_blender"/"__init__.py").read_text(encoding="utf-8"))
        info=next(ast.literal_eval(n.value) for n in addon.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="bl_info" for t in n.targets))
        self.assertEqual(info["version"],tuple(map(int,version.split("-")[0].split("."))))
        self.assertIn(version,(ROOT/"README.md").read_text(encoding="utf-8"))
        self.assertIn(version,(ROOT/"CHANGELOG.md").read_text(encoding="utf-8"))
    def test_canonical_script_and_module_cli_equivalent(self):
        def call(args):
            env=dict(os.environ,PYTHONIOENCODING="cp1252",PYTHONUTF8="0")
            result=subprocess.run([sys.executable,"-B"]+args,cwd=str(ROOT),capture_output=True,timeout=30,env=env)
            self.assertEqual(result.returncode,0,result.stderr.decode("cp1252",errors="replace"))
            return json.loads(result.stdout)
        canonical=call([str(ROOT/"run_workflow_task.py"),"capabilities","--host","maya"])
        self.assertEqual(canonical,call(["-m","workflow_studio.runtime","capabilities","--host","maya"]))
        self.assertEqual(Path(arguments("maya","fixture.json")[0]),ROOT/"run_workflow_task.py")
        self.assertIn(str(ROOT/"run_workflow_task.py"),arguments("blender","fixture.json"))
    def test_bridge_structure_and_addon_archive(self):
        import tempfile,zipfile
        paths=("protocol.py","transport.py","service.py","client.py","connections.py")
        for name in paths:self.assertTrue((ROOT/"workflow_studio"/"runtime"/"bridge"/name).is_file())
        for host in ("maya","blender"):
            self.assertTrue((ROOT/"workflow_studio"/"runtime"/"adapters"/host/"bridge.py").is_file())
        self.assertTrue((ROOT/"maya_studio_bridge.py").is_file())
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"addon.zip"
            subprocess.run([sys.executable,str(ROOT/"tools"/"build_blender_addon.py"),str(path)],check=True,timeout=30)
            with zipfile.ZipFile(path) as z:self.assertEqual(set(z.namelist()),{"workflow_studio_blender/__init__.py","workflow_studio_blender/bridge_panel.py","workflow_studio_blender/LICENSE.txt","workflow_studio_blender/NOTICE.txt"})

    def test_runtime_package_stays_host_and_qt_neutral(self):
        # DCC imports are lazy; Qt process management lives outside runtime.
        for path in (ROOT/"workflow_studio"/"runtime").rglob("*.py"):
            tree=ast.parse(path.read_text(encoding="utf-8-sig"),filename=str(path))
            for statement in ast.walk(tree):
                if isinstance(statement,ast.Import):names=[n.name for n in statement.names]
                elif isinstance(statement,ast.ImportFrom):names=[statement.module or ""]
                else:continue
                self.assertFalse(any(n.startswith(("PySide","PyQt","zgy_ui")) for n in names),str(path))
                self.assertFalse(any(n=="export_workbench" or n.startswith("export_workbench.") for n in names),str(path))
        code="import sys; before=set(sys.modules); import workflow_studio.runtime; loaded=set(sys.modules)-before; assert not any(n.startswith(('PySide','PyQt','maya.cmds','bpy','zgy_ui.qt')) for n in loaded),loaded"
        subprocess.run([sys.executable,"-B","-c",code],cwd=str(ROOT),check=True,timeout=30)
if __name__=="__main__":unittest.main()
