"""Explicit position-only edits retain one atomic undo, including legacy capacity."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.service import edit_graph
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import ValidationError
from workflow_studio.runtime.task_profile import MAX_DOCUMENT, _bytes


class TopologyMoveHistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="studio_topology_move_")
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

    def seed(self, schema, large):
        graph = copy.deepcopy(self.call("load")["graph"])
        source = next(n for n in graph["nodes"] if n["id"] == "source")
        source["params"]["source"] = "s" * 550000 if large else "example.ma"
        doc = dict(schema=schema, graph=graph, executables={}, pending=None,
                   generation="0"*32, undo=[], redo=[])
        if schema == 3:
            doc["layout"] = dict(groups=[dict(id="group_a", title="保留组", nodeIds=["source","frames"])],
                                 notes=[dict(id="note_a", text="固定注释", x=40, y=50)])
        store = AuthoringStore(self.disk.parent)
        store.load()
        store.save(doc)
        return self.call("load"), doc

    @staticmethod
    def operations(state):
        return [dict(kind="move",id=n["id"],x=n["x"]+102.25,y=n["y"]-20)
                for n in state["graph"]["nodes"] if n["id"] in ("source","frames")]

    def test_real_legacy_capacity_rejects_changed_move_without_undo_and_noop_survives(self):
        for schema in (2,3):
            with self.subTest(schema=schema):
                state,doc=self.seed(schema,large=True)
                ops=self.operations(state)
                before=self.disk.read_bytes()
                self.assertLess(len(before),MAX_DOCUMENT)
                updated=edit_graph(GraphWorkflow.parse(doc["graph"]),ops,"maya").document()
                self.assertLess(len(_bytes(updated)),MAX_DOCUMENT)
                candidate=AuthoringStore.transition(doc,"maya",edited=updated)
                self.assertIsNot(candidate,doc)
                self.assertEqual(candidate["undo"],[])
                for move in (ops, ops[:1]):
                    with self.assertRaisesRegex(ValidationError,"无法保存可撤销的节点排列"):
                        self.call("edit",state,operations=move)
                    self.assertEqual(self.disk.read_bytes(),before)
                    self.assertEqual(self.call("load"),state)
                unchanged=[dict(kind="move",id=n["id"],x=n["x"],y=n["y"]) for n in state["graph"]["nodes"]]
                self.assertEqual(self.call("edit",state,operations=unchanged),state)
                self.assertEqual(self.disk.read_bytes(),before)

    def test_normal_one_move_batch_restores_graph_layout_and_rejects_stale_revision(self):
        for schema in (2,3):
            with self.subTest(schema=schema):
                state,doc=self.seed(schema,large=False)
                ops=self.operations(state)
                expected=edit_graph(GraphWorkflow.parse(doc["graph"]),ops,"maya").document()
                result=self.call("edit",state,operations=ops)
                self.assertEqual(result["graph"],expected)
                self.assertEqual(result["layout"],state["layout"])
                self.assertTrue(result["canUndo"]);self.assertFalse(result["canRedo"])
                saved=self.disk.read_bytes()
                self.assertEqual(len(json.loads(saved)["undo"]),1)
                self.restart()
                self.assertEqual(self.call("load"),result)
                with self.assertRaises(RevisionConflict):self.call("edit",state,operations=ops)
                self.assertEqual(self.disk.read_bytes(),saved)
                restored=self.call("undo",result)
                self.assertEqual((restored["graph"],restored["layout"]),(state["graph"],state["layout"]))
                redone=self.call("redo",restored)
                self.assertEqual((redone["graph"],redone["layout"]),(result["graph"],result["layout"]))

    def test_sixty_four_move_limit_one_history_step(self):
        self.workspace="maya-blank"
        state=self.call("load")
        state=self.call("edit",state,operations=[dict(kind="add",id="n"+str(i),
              ref="builtin.maya.scene.source@1.0.0",params={},x=i*10,y=0) for i in range(64)])
        ops=[dict(kind="move",id="n"+str(i),x=i*30,y=20) for i in range(64)]
        prior=self.disk.read_bytes()
        with self.assertRaises(ValidationError):self.call("edit",state,operations=ops+[ops[0]])
        self.assertEqual(self.disk.read_bytes(),prior)
        result=self.call("edit",state,operations=ops)
        self.assertEqual(len(json.loads(self.disk.read_bytes())["undo"]),len(json.loads(prior)["undo"])+1)
        self.assertEqual(self.call("undo",result)["graph"],state["graph"])


if __name__=="__main__":
    unittest.main()
