"""One explicit selected-node deletion is one undoable draft transaction."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.model import MAX_STEPS, ValidationError


class RemoveManyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="studio_remove_many_")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspace = "maya-fbx"
        self.restart()

    def restart(self):
        self.api = GraphAuthoring(self.root / "drafts", module_directory=self.root / "modules")

    @property
    def disk(self):
        return self.root / "drafts" / self.workspace / "workspace.json"

    def call(self, action, state=None, **fields):
        if state is not None:
            fields["revision"] = state["revision"]
        return self.api.dispatch(dict(api=1, action=action, workspace=self.workspace, **fields))

    def delete(self, state, ids):
        return self.call("edit", state, operations=[dict(kind="remove-many", ids=ids)])

    def test_group_pruning_edges_notes_and_restart_one_undo_redo(self):
        state = self.call("load")
        state = self.call("layout", state, operation=dict(kind="add-group", id="keep", title="保留",
                                                          nodeIds=["source","result"]))
        state = self.call("layout", state, operation=dict(kind="add-group", id="gone", title="删除",
                                                          nodeIds=["frames","source"]))
        state = self.call("layout", state, operation=dict(kind="add-note", id="note", text="不要删除注释", x=-20, y=50))
        old = json.loads(self.disk.read_bytes())
        ids = {"source","frames"}
        deleted = self.delete(state, ["source","frames"])
        self.assertEqual(deleted["graph"]["nodes"], [n for n in state["graph"]["nodes"] if n["id"] not in ids])
        self.assertEqual(deleted["graph"]["edges"], [e for e in state["graph"]["edges"] if not ids.intersection((e["source"],e["target"]))])
        self.assertEqual(deleted["graph"]["composites"], state["graph"]["composites"])
        self.assertEqual(deleted["layout"]["groups"], [dict(state["layout"]["groups"][0],nodeIds=["result"])])
        self.assertEqual(deleted["layout"]["notes"], state["layout"]["notes"])
        doc = json.loads(self.disk.read_bytes())
        self.assertEqual(len(doc["undo"]),len(old["undo"])+1)
        self.assertEqual(doc["undo"][-1], {"graph":state["graph"], "layout":state["layout"]})
        self.restart()
        self.assertEqual(self.call("load"), deleted)
        undone = self.call("undo", deleted)
        self.assertEqual((undone["graph"], undone["layout"]), (state["graph"],state["layout"]))
        self.restart()
        redone = self.call("redo", self.call("load"))
        self.assertEqual((redone["graph"],redone["layout"]),(deleted["graph"],deleted["layout"]))

    def test_maximum_selection_one_transaction_without_edit_limit_bypass(self):
        self.workspace="maya-blank"
        state=self.call("load")
        ops=[dict(kind="add", id="n{}".format(i),ref="builtin.maya.scene.source@1.0.0",
                  params={},x=i*10,y=0) for i in range(MAX_STEPS)]
        for start in range(0,MAX_STEPS,64):
            state=self.call("edit", state, operations=ops[start:start+64])
        before=json.loads(self.disk.read_bytes())
        with self.assertRaises(ValidationError):
            self.call("edit",state,operations=[dict(kind="remove",id=n["id"]) for n in state["graph"]["nodes"]])
        self.assertEqual(json.loads(self.disk.read_bytes()),before)
        erased=self.delete(state,[n["id"] for n in state["graph"]["nodes"]])
        self.assertEqual(erased["graph"]["nodes"],[])
        self.assertEqual(erased["graph"]["edges"],[])
        self.assertEqual(len(json.loads(self.disk.read_bytes())["undo"]),len(before["undo"])+1)
        restored=self.call("undo",erased)
        self.assertEqual(restored["graph"],state["graph"])
        self.assertEqual(self.call("redo",restored)["graph"],erased["graph"])

    def test_bad_identity_batch_and_stale_revision_leave_bytes_untouched(self):
        state=self.call("edit",self.call("load"),operations=[dict(kind="move",id="source",x=11,y=22)])
        before=self.disk.read_bytes()
        bad=[[],["source","source"],["source","missing"],["source",False],["source",{}],
             ["invalid/id"],["x"]*(MAX_STEPS+1),"source"]
        for ids in bad:
            with self.subTest(ids=ids),self.assertRaises(ValidationError):
                self.call("edit",state,operations=[dict(kind="move",id="source",x=99,y=99),dict(kind="remove-many",ids=ids)])
            self.assertEqual(self.disk.read_bytes(),before)
        with self.assertRaises(ValidationError):
            self.call("edit",state,operations=[dict(kind="remove-many",ids=["source"],other=True)])
        self.assertEqual(self.disk.read_bytes(),before)
        next_state=self.delete(state,["source"])
        after=self.disk.read_bytes()
        with self.assertRaises(RevisionConflict):
            self.delete(state,["frames"])
        self.assertEqual(self.disk.read_bytes(),after)
        self.assertEqual(self.call("load"),next_state)

    def test_history_capacity_cannot_silently_drop_this_undo(self):
        state=self.call("edit",self.call("load"),operations=[dict(kind="move",id="source",x=11,y=22)])
        before=self.disk.read_bytes()
        transition=AuthoringStore.transition
        def no_undo(*args,**kwargs):
            candidate=transition(*args,**kwargs)
            return dict(candidate,undo=[])
        with patch.object(AuthoringStore,"transition",side_effect=no_undo):
            with self.assertRaisesRegex(ValidationError,"无法保存可撤销"):
                self.delete(state,["source"])
        self.assertEqual(self.disk.read_bytes(),before)

if __name__=="__main__":
    unittest.main()
