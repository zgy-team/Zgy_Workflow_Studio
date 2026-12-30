import tempfile
import unittest
from pathlib import Path

from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import ValidationError


class CompositeAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.service = GraphAuthoring(self.root / "drafts", module_directory=self.root / "library")
        self.workspace = "maya-fbx"

    def request(self, action, state=None, **extra):
        payload = dict(api=1, action=action, workspace=self.workspace, **extra)
        if state is not None:
            payload["revision"] = state["revision"]
        return self.service.dispatch(payload)

    def test_compose_preserves_edges_private_values_and_history(self):
        scene = self.root / "fixture.ma"
        scene.write_text("// test scene", encoding="utf8")
        output = self.root / "output"
        output.mkdir()
        state = self.request("load")
        state = self.request("edit", state, operations=[
            dict(kind="params", id="source", values={"source":str(scene)}),
            dict(kind="params", id="frames", values={"frames":[3,17]}),
            dict(kind="params", id="output", values={"directory":str(output)})])
        before = self.request("preflight", state)
        self.assertTrue(before["ready"], before)
        composed = self.request("compose", state, ids=["frames","output"], name="交付准备")
        graph = composed["graph"]
        self.assertEqual(len(graph["nodes"]), 3)
        ref = composed["embedded"][0]["ref"]
        node = next(n for n in graph["nodes"] if n["ref"] == ref)
        manifest = graph["composites"][0]
        self.assertEqual(manifest["visibility"], "private")
        self.assertNotIn(str(output), str(manifest))
        self.assertIn(str(output), node["params"].values())
        self.assertIn([3,17], node["params"].values())
        self.assertTrue(any(e["source"]=="source" and e["target"]==node["id"] for e in graph["edges"]))
        self.assertTrue(any(e["source"]==node["id"] for e in graph["edges"]))
        after = self.request("preflight", composed)
        self.assertTrue(after["ready"], after)
        self.assertEqual(before["outputs"], after["outputs"])
        inner = self.request("inspect", composed, path=[node["id"]])
        self.assertEqual(len(inner["graph"]["nodes"]), 2)
        self.assertTrue(any(n["params"].get("directory")==str(output) for n in inner["graph"]["nodes"]))
        self.assertFalse((self.root / "library").exists())
        self.service = GraphAuthoring(self.root / "drafts", module_directory=self.root / "library")
        self.assertEqual(self.request("load"), composed)
        undone = self.request("undo", composed)
        self.assertEqual(undone["graph"], state["graph"])
        self.assertEqual(undone["embedded"], [])
        redone = self.request("redo", undone)
        self.assertEqual(redone["graph"], graph)
        reused = self.request("edit", redone, operations=[
            dict(kind="add", id="reuse", ref=ref, params={}, x=500,y=500)])
        self.assertEqual(reused["graph"]["composites"], graph["composites"])
        self.assertEqual(reused["embedded"], redone["embedded"])
        new = next(n for n in reused["graph"]["nodes"] if n["id"]=="reuse")
        self.assertNotIn(str(output), new["params"].values())
        GraphWorkflow.parse(reused["graph"])

    def test_reject_bad_selection_and_stale_revision_atomically(self):
        state = self.request("load")
        for ids,name in (([],"A"), (["frames","frames"],"A"), (["missing"],"A"),
                         ([{}],"A"), ("frames","A"), (["frames"],""), (["frames"],"   "),
                         (["frames"],"a"*101)):
            with self.assertRaises(ValidationError):
                self.request("compose", state, ids=ids, name=name)
        self.assertFalse((self.root / "drafts").exists())
        saved = self.request("compose", state, ids=["frames","output"], name="组合")
        with self.assertRaises(RevisionConflict):
            self.request("compose", state, ids=["frames"],name="旧请求")
        self.assertEqual(self.request("load"), saved)

    def test_nested_and_host_isolation(self):
        self.workspace = "blender-fbx"
        state = self.request("load")
        made = self.request("compose",state,ids=["frames","output"],name="Blender 交付")
        ref = made["embedded"][0]["ref"]
        node = next(n for n in made["graph"]["nodes"] if n["ref"]==ref)
        nested = self.request("compose",made,ids=[node["id"]],name="嵌套")
        self.assertEqual(len(nested["embedded"]),2)
        outer=next(n for n in nested["graph"]["nodes"] if n["ref"]!=ref and n["ref"].startswith("local.graph."))
        inner=self.request("inspect",nested,path=[outer["id"]])
        self.assertEqual(inner["graph"]["nodes"][0]["ref"],ref)
        deep=self.request("inspect",nested,path=[outer["id"],inner["graph"]["nodes"][0]["id"]])
        self.assertEqual(len(deep["graph"]["nodes"]),2)
        self.workspace="maya-fbx"
        maya=self.request("load")
        self.assertEqual(maya["embedded"],[])
        with self.assertRaises(ValidationError):
            self.request("edit",maya,operations=[dict(kind="add",id="bad",ref=ref,params={},x=0,y=0)])

    def test_nonconvex_selection_rejected_without_writing_history(self):
        original=self.request("load")
        saved=self.request("edit",original,operations=[dict(kind="move",id="source",x=42,y=50)])
        path=self.root/"drafts"/self.workspace/"workspace.json"
        before=path.read_bytes()
        # A path leaving and re-entering the selection would make a cycle
        # after contraction; never remove or change its outside nodes.
        with self.assertRaises(ValidationError):
            self.request("compose",saved,ids=["source","result"],name="Invalid contraction")
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.request("load"),saved)

    def test_composition_and_reuse_ignore_corrupt_installed_catalog(self):
        index=self.root/"library"/"module_library"/"index.json"
        index.parent.mkdir(parents=True)
        index.write_bytes(b"{}")
        state=self.request("load")
        self.assertFalse(self.request("catalog",state)["available"])
        saved=self.request("compose",state,ids=["frames","output"],name="Local")
        ref=saved["embedded"][0]["ref"]
        reused=self.request("edit",saved,operations=[dict(kind="add",id="reuse",ref=ref,params={},x=600,y=500)])
        self.assertEqual(reused["graph"]["composites"],saved["graph"]["composites"])
        self.assertEqual(index.read_bytes(),b"{}")
