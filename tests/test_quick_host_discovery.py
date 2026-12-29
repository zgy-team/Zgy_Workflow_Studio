import unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
from workflow_studio.runtime.task_profile import default_host_executable,resolve_program

class HostDiscovery(unittest.TestCase):
    def test_maya_sibling(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);mayapy=d/("mayapy.exe" if os.name=="nt" else "mayapy");mayapy.touch()
            maya=d/("maya.exe" if os.name=="nt" else "maya")
            with patch("workflow_studio.runtime.task_profile.sys.executable",str(maya)),patch("workflow_studio.runtime.task_profile.shutil.which",return_value=None):
                self.assertEqual(default_host_executable("maya"),str(mayapy.resolve()))
                self.assertEqual(resolve_program("maya",""),str(mayapy.resolve()))
                with self.assertRaises(ValueError):resolve_program("maya",str(d/"wrong.exe"))

if __name__=="__main__":unittest.main()
