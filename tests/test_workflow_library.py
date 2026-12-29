import tempfile,unittest
from pathlib import Path
from workflow_studio.workflow_library import WorkflowLibrary
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import Registry

def graph(name="资产导出",host="maya"):
    inst=Registry().instance("builtin."+host+".scene.source@1.0.0")
    return GraphWorkflow.parse(dict(schema=2,name=name,nodes=[dict(inst.document(),x=0,y=0)],edges=[],composites=[]))

class WorkflowLibraryTests(unittest.TestCase):
    def test_named_snapshot_cas_local_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            lib=WorkflowLibrary(d,"maya")
            a=lib.save(graph())
            self.assertEqual(lib.load(a.ident).graph.document(),a.graph.document())
            self.assertEqual(len(lib.list()[0]),1)
            self.assertEqual(WorkflowLibrary(d,"blender").list()[0],[])
            with self.assertRaises(FileExistsError):lib.save(graph())
            with self.assertRaises(FileExistsError):lib.save(graph(),expected="0"*64)
            b=lib.save(a.graph,expected=a.digest)
            self.assertEqual(a.digest,b.digest)
            changed=a.graph.document();changed["nodes"][0]["x"]=50
            c=lib.save(GraphWorkflow.parse(changed),expected=b.digest)
            self.assertNotEqual(a.digest,c.digest)
            with self.assertRaises(FileExistsError):lib.save(a.graph,expected=a.digest)
            self.assertEqual(lib.load(c.ident).digest,c.digest)
            with self.assertRaises(ValueError):lib.save(graph("wrong","blender"))
            with self.assertRaises(ValueError):lib.load("../escape")
            self.assertEqual(list((Path(d)/"workflows"/"maya").glob("*.json")),[Path(d)/"workflows"/"maya"/(a.ident+".json")])
    def test_corrupt_snapshot_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            lib=WorkflowLibrary(d)
            a=lib.save(graph())
            p=lib.directory/(a.ident+".json");p.write_bytes(b"not json")
            rows,issues=lib.list();self.assertFalse(rows);self.assertEqual(len(issues),1)
            with self.assertRaises(ValueError):lib.save(graph(),expected=a.digest)
            self.assertEqual(p.read_bytes(),b"not json")
if __name__=="__main__":unittest.main()
