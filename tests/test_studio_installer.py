import tempfile,unittest
from pathlib import Path
from install_workflow_studio import install_shelf,shelf_command,ROOT,TAG

class Commands:
    def __init__(self):self.buttons={"legacy":{"docTag":"abc/old","command":"old"}}
    def about(self,**kwargs):return False
    def tabLayout(self,*args,**kwargs):return "Animation"
    def shelfLayout(self,*args,**kwargs):return list(self.buttons)
    def shelfButton(self,*args,**kwargs):
        if kwargs.get("query"):return self.buttons[args[0]]["docTag"]
        if kwargs.pop("edit",False):self.buttons[args[0]].update(kwargs);return args[0]
        self.buttons["new"]=kwargs;return "new"
class Mel:
    def eval(self,command):return "ShelfLayout"

class InstallTests(unittest.TestCase):
    def test_drag_install_idempotent_and_no_legacy_touch(self):
        cmds=Commands();mel=Mel()
        self.assertEqual(install_shelf(ROOT,cmds,mel),"new")
        self.assertEqual(install_shelf(ROOT,cmds,mel),"new")
        self.assertEqual(len(cmds.buttons),2)
        self.assertEqual(cmds.buttons["legacy"],{"docTag":"abc/old","command":"old"})
        self.assertEqual(cmds.buttons["new"]["docTag"],TAG)
        self.assertIn("maya_workflow_studio.show()",cmds.buttons["new"]["command"])
        compile(cmds.buttons["new"]["command"],"<shelf>","exec")
    def test_incomplete_folder_refused(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(RuntimeError):shelf_command(Path(td))
if __name__=="__main__":unittest.main()
