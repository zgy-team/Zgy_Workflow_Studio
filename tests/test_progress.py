import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from workflow_studio.runtime.adapters.maya.engine import progress

class ProgressTests(unittest.TestCase):
    def test_incremental_worker_log_negative_start_and_chunk_boundary(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "export.log"
            reader = progress.LogProgress()
            marker = progress.PREFIX + json.dumps(dict(stage="ABC",start=-2,end=2,done=None,total=None,detail="")).encode()
            path.write_bytes(marker + b"\n-2\n-")
            self.assertEqual(reader.read(path)["done"],1)
            with path.open("ab") as f:
                f.write(b"1\n0\n-2\n99\nordinary info\n")
            self.assertEqual(reader.read(path)["done"],3)
            with path.open("ab") as f:
                f.write(progress.PREFIX + json.dumps(dict(stage="ABC",start=-2,end=2,done=1,total=5)).encode()+b"\n")
            self.assertEqual(reader.read(path)["done"],3)
            with path.open("ab") as f:
                f.write(b"1\n2\n")
            self.assertEqual(reader.read(path)["done"],5)
            self.assertEqual(reader.read(path)["done"],5)
            with path.open("ab") as f:
                f.write(progress.PREFIX + json.dumps(dict(stage="FBX",done=None,total=None)).encode()+b"\n1\n2\n")
            self.assertEqual(reader.read(path)["stage"],"FBX")
            self.assertIsNone(reader.latest["done"])

    def test_real_counts_throttled_and_final_not_lost(self):
        events = []
        with progress.listen(events.append), patch.object(progress.time,"monotonic",return_value=1):
            progress.report("CSV",0,5,"读取")
            for i in range(1,6):
                progress.report("CSV",i,5,"读取")
            progress.report("FBX",detail="正在写入")
        self.assertEqual([(e["stage"],e["done"]) for e in events],[("CSV",0),("CSV",5),("FBX",None)])

    def test_observer_failure_does_not_stop_export(self):
        with progress.listen(lambda e: (_ for _ in ()).throw(RuntimeError("fixture"))):
            progress.report("ABC",0,3)
        progress.report("ABC",3,3)
