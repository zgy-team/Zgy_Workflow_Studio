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

    def history(self, state, action, workspace="maya-fbx"):
        return self.service.dispatch(dict(api=1, action=action, workspace=workspace, revision=state["revision"]))

    def test_history_survives_restart_and_rejects_aba(self):
        start=self.load()
        saved=self.edit(start,[dict(kind="move",id="source",x=20,y=40)])
        undone=self.history(saved,"undo")
        self.assertEqual(undone["graph"],start["graph"])
        self.assertNotEqual(undone["revision"],start["revision"])
        self.assertTrue(undone["canRedo"])
        self.service=GraphAuthoring(self.root/"drafts")
        self.assertEqual(self.load(),undone)
        with self.assertRaises(RevisionConflict):
            self.history(saved,"redo")
        redone=self.history(undone,"redo")
        self.assertEqual(redone["graph"],saved["graph"])
        self.assertNotEqual(redone["revision"],saved["revision"])
        self.assertTrue(redone["canUndo"])

    def test_history_atomic_and_noop_preserves_redo(self):
        start=self.load()
        saved=self.edit(start,[dict(kind="remove",id="source")])
        undone=self.history(saved,"undo")
        self.assertEqual(undone["graph"],start["graph"])
        no_op=self.edit(undone,[dict(kind="rename",name=start["graph"]["name"])])
        self.assertEqual(no_op,undone)
        with self.assertRaises(ValidationError):
            self.edit(undone,[dict(kind="move",id="source",x=5,y=7),dict(kind="remove",id="missing")])
        self.assertEqual(self.load(),undone)
        branch=self.edit(undone,[dict(kind="move",id="source",x=40,y=80)])
        self.assertFalse(branch["canRedo"])
        with self.assertRaises(ValidationError):
            self.history(branch,"redo")
        self.assertEqual(self.load(),branch)

    def test_legacy_workspace_and_bounded_history(self):
        import json
        from workflow_studio.graph_storage import GraphStore
        start=self.load()
        store=GraphStore(self.root/"drafts/maya-fbx")
        store.load()
        store.save(dict(schema=1,graph=start["graph"],executables={},pending=None))
        state=self.load()
        self.assertFalse(state["canUndo"])
        for i in range(45):
            state=self.edit(state,[dict(kind="move",id="source",x=i+200,y=80)])
        raw=json.loads(store.path.read_text(encoding="utf8"))
        self.assertLessEqual(len(raw["undo"]),40)
        self.assertLessEqual(store.path.stat().st_size,1024*1024)
        self.assertEqual(self.load(),state)
        for i in range(len(raw["undo"])):
            state=self.history(state,"undo")
        self.assertFalse(state["canUndo"])
        self.assertTrue(state["canRedo"])

    def test_history_byte_budget_and_failed_save(self):
        from unittest.mock import patch
        import json
        state=self.load("maya-blank")
        ops=[dict(kind="add",id="n"+str(i),ref="builtin.maya.scene.source@1.0.0",
                  params={"source":"C:/"+("a"*1000)+str(i)+".ma"},x=i*10,y=20) for i in range(48)]
        state=self.edit(state,ops,"maya-blank")
        for i in range(24):
            state=self.edit(state,[dict(kind="move",id="n0",x=10+i,y=100)],"maya-blank")
        path=self.root/"drafts/maya-blank/workspace.json"
        raw=path.read_bytes()
        doc=json.loads(raw)
        self.assertLess(len(doc["undo"]),25)
        self.assertGreater(len(doc["undo"]),0)
        self.assertLessEqual(len(raw),1024*1024)
        with patch("workflow_studio.graph_storage._replace",side_effect=OSError("write failed")):
            with self.assertRaises(OSError):
                self.history(state,"undo","maya-blank")
        self.assertEqual(path.read_bytes(),raw)
        self.assertEqual(self.load("maya-blank"),state)
        undone=self.history(state,"undo","maya-blank")
        self.assertEqual(undone["graph"]["nodes"][0]["x"],32)
        self.assertTrue(undone["canRedo"])


    def test_inspect_composite_is_read_only_and_projects_instance_values(self):
        state=self.load("maya-blank")
        ref="zgy.sample.maya.animation-delivery@1.0.0"
        state=self.edit(state,[dict(kind="add",id="delivery",ref=ref,params={"basename":"custom_delivery","frames":[12,27]},x=15,y=20)],"maya-blank")
        from workflow_studio.graph_composite import project_composite, compose_graph
        from workflow_studio.model import Registry
        graph=GraphWorkflow.parse(state["graph"])
        original=graph.nodes[0].instance
        spec,children=project_composite(Registry(graph.composites),original)
        # Rewrap the sample, so one navigation traverses two real graph manifests.
        manifest,nested=compose_graph(graph,{"delivery"},"Nested")
        from workflow_studio.authoring.store import AuthoringStore
        store=AuthoringStore(self.root/"drafts/maya-blank"); doc=store.load()
        store.save(store.transition(doc,"maya",edited=nested.document()))
        state=self.load("maya-blank")
        path=self.root/"drafts/maya-blank/workspace.json"
        before=path.read_bytes()
        ident=nested.nodes[0].id
        def inspect(ids,revision=state["revision"]):
            return self.service.dispatch(dict(api=1,action="inspect",workspace="maya-blank",revision=revision,path=ids))
        outer=inspect([ident])
        self.assertEqual(len(outer["graph"]["nodes"]),1)
        inner_id=outer["graph"]["nodes"][0]["id"]
        inner=inspect([ident,inner_id])
        by_id={n["id"]:n for n in inner["graph"]["nodes"]}
        self.assertEqual({c.id:c.params for c in children},{k:v["params"] for k,v in by_id.items()})
        self.assertEqual(by_id["n2"]["params"]["name"],"custom_delivery")
        self.assertEqual(by_id["n1"]["params"]["frames"],[12,27])
        self.assertEqual(inner["graph"]["edges"],spec.raw["edges"])
        self.assertEqual(inner["inputs"],spec.raw["inputs"])
        self.assertEqual(inner["outputs"],spec.raw["outputs"])
        self.assertEqual(inner["path"],[ident,inner_id])
        self.assertTrue(all(any(m["ref"]==row["ref"] for m in inner["modules"]) for row in by_id.values()))
        for invalid in ([],[ident,"bad"],[ident,inner_id,next(iter(by_id))],["../outside"],[1]):
            with self.assertRaises(ValidationError):inspect(invalid)
        with self.assertRaises(RevisionConflict):inspect([ident],revision="stale")
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.load("maya-blank"),state)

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
