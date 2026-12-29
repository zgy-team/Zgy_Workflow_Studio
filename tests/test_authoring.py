import tempfile
from pathlib import Path
import unittest

from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import ValidationError


class AuthoringTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.service = GraphAuthoring(self.root / "drafts")

    def tearDown(self):
        self.tmp.cleanup()

    def load(self, workspace="maya-fbx"):
        return self.service.dispatch(dict(api=1, action="load", workspace=workspace))

    def edit(self, state, ops, workspace="maya-fbx"):
        return self.service.dispatch(dict(api=1, action="edit", workspace=workspace, revision=state["revision"], operations=ops))

    def preflight(self, state, workspace="maya-fbx"):
        return self.service.dispatch(dict(api=1, action="preflight", workspace=workspace, revision=state["revision"]))

    def test_load_is_read_only_and_drafts_are_isolated(self):
        a = self.load()
        self.assertFalse((self.root / "drafts").exists())
        saved = self.edit(a, [dict(kind="move", id="source", x=24, y=44)])
        self.assertEqual(self.load(), saved)
        self.assertNotEqual(a["revision"], saved["revision"])
        blender = self.load("blender-fbx")
        self.assertEqual(blender["host"], "blender")
        self.assertFalse((self.root / "drafts/blender-fbx").exists())

    def test_stale_revision_preserves_first_writer(self):
        a, b = self.load(), self.load()
        saved = self.edit(a, [dict(kind="move", id="source", x=10, y=20)])
        with self.assertRaises(RevisionConflict):
            self.edit(b, [dict(kind="move", id="source", x=30, y=40)])
        self.assertEqual(self.load(), saved)

    def test_invalid_batch_rolls_back_all_operations(self):
        a = self.load()
        saved = self.edit(a, [dict(kind="move", id="source", x=20, y=20)])
        path = self.root / "drafts/maya-fbx/workspace.json"
        old = path.read_bytes()
        with self.assertRaises(ValidationError):
            self.edit(saved, [dict(kind="move", id="source", x=60, y=70),
                              dict(kind="params", id="source", values={"host":"blender"})])
        self.assertEqual(path.read_bytes(), old)
        self.assertEqual(self.load(), saved)

    def test_add_composite_and_remove_cascades(self):
        a = self.load("maya-blank")
        a = self.edit(a, [dict(kind="add", id="source", ref="builtin.maya.scene.source@1.0.0", params={}, x=0,y=0),
                          dict(kind="add", id="delivery", ref="zgy.sample.maya.animation-delivery@1.0.0", params={}, x=300,y=0),
                          dict(kind="connect",source="source",output="scene",target="delivery",input="scene",replace=False)], "maya-blank")
        self.assertEqual(len(a["graph"]["composites"]), 1)
        self.assertEqual(len(a["graph"]["edges"]), 1)
        a = self.edit(a, [dict(kind="remove", id="source")], "maya-blank")
        self.assertEqual(a["graph"]["edges"], [])
        GraphWorkflow.parse(a["graph"])

    def test_reject_cross_dcc_and_false_connection(self):
        a = self.load()
        with self.assertRaises(ValidationError):
            self.edit(a, [dict(kind="add",id="bad",ref="builtin.blender.scene.source@1.0.0",params={},x=0,y=0)])
        with self.assertRaises(ValidationError):
            self.edit(a, [dict(kind="connect", source="output", output="destination", target="frames", input="scene", replace=True)])
        self.assertEqual(self.load(), a)

    def test_explicit_replace_or_disconnect(self):
        a = self.load()
        a = self.edit(a, [dict(kind="add", id="source2", ref="builtin.maya.scene.source@1.0.0",params={},x=0,y=300)])
        replace = dict(kind="connect",source="source2",output="scene",target="frames",input="scene",replace=False)
        with self.assertRaises(ValidationError):
            self.edit(a,[replace])
        replace["replace"]=True
        a=self.edit(a,[replace])
        self.assertIn(dict(source="source2",output="scene",target="frames",input="scene"),a["graph"]["edges"])
        a=self.edit(a,[dict(kind="disconnect",source="source2",output="scene",target="frames",input="scene")])
        self.assertFalse(any(e["target"]=="frames" and e["input"]=="scene" for e in a["graph"]["edges"]))

    def test_preflight_real_compiler_does_not_run_or_write_output(self):
        a = self.load()
        self.assertFalse(self.preflight(a)["ready"])
        scene=self.root/"test.ma";scene.write_text("//Maya ASCII fixture\n",encoding="utf8")
        output=self.root/"outputs";output.mkdir()
        a=self.edit(a,[dict(kind="params",id="source",values={"source":str(scene)}),
                       dict(kind="params",id="output",values={"directory":str(output)}),
                       dict(kind="params",id="frames",values={"frames":[1,10]})])
        result=self.preflight(a)
        self.assertTrue(result["ready"],result)
        self.assertEqual(len(result["tasks"]),1)
        self.assertEqual(len(list(output.iterdir())),0)
        self.assertIn(".fbx",result["outputs"][0]["path"].lower())

    def test_unsupported_calls_and_workspace_traversal(self):
        for req in (dict(api=1,action="execute",workspace="maya-fbx"),
                    dict(api=1,action="load",workspace="../other"),
                    dict(api=1,action="load",workspace="maya-fbx",path="C:/"),
                    dict(api=True,action="load",workspace="maya-fbx")):
            with self.assertRaises(ValidationError):
                self.service.dispatch(req)
        self.assertFalse((self.root/"drafts").exists())


if __name__ == "__main__":
    unittest.main()
