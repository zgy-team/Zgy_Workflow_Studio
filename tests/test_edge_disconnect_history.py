"""Disconnect/replacement must retain the current undo step within 1 MiB."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from workflow_studio.authoring.service import GraphAuthoring, edit_graph
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import ValidationError
from workflow_studio.runtime.task_profile import MAX_DOCUMENT, _bytes


class EdgeDisconnectHistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="studio_edge_disconnect_history_")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspace = "maya-fbx"
        self.api = GraphAuthoring(self.root / "drafts", module_directory=self.root / "modules")
        self.disk = self.root / "drafts" / self.workspace / "workspace.json"

    def call(self, action, state=None, **fields):
        if state is not None:
            fields["revision"] = state["revision"]
        return self.api.dispatch(dict(api=1, action=action, workspace=self.workspace, **fields))

    def seed(self, schema, large):
        graph = copy.deepcopy(self.call("load")["graph"])
        # Always use the original known graph, even when a previous subtest
        # seeded a large workspace. Only one source has a long valid string.
        graph["nodes"] = [n for n in graph["nodes"] if n["id"] != "second_source"]
        source = next(n for n in graph["nodes"] if n["id"] == "source")
        source["params"]["source"] = "s" * 550000 if large else "example.ma"
        second = copy.deepcopy(source)
        second.update(id="second_source", x=source["x"] + 20, params={"host":"maya", "source":"second.ma"})
        graph["nodes"].append(second)
        layout = dict(groups=[dict(id="keep_group", title="保留组", nodeIds=["source","output"])],
                      notes=[dict(id="keep_note", text="保留注释", x=40, y=50)])
        doc = dict(schema=schema, graph=graph, executables={}, pending=None, generation="0"*32, undo=[], redo=[])
        if schema == 3:
            doc["layout"] = layout
        store = AuthoringStore(self.disk.parent)
        store.load()
        store.save(doc)
        return self.call("load"), doc

    @staticmethod
    def operations(state):
        edge = next(e for e in state["graph"]["edges"] if e["source"]=="source" and e["target"]=="output")
        replacement = dict(edge, kind="connect", source="second_source", replace=True)
        return ([dict(edge, kind="disconnect")], [replacement],
                [dict(edge, kind="disconnect"), dict(replacement, replace=False)])

    def test_real_one_mib_trimming_rejects_all_disconnect_forms(self):
        for schema in (2,3):
            for index in range(3):
                with self.subTest(schema=schema, form=index):
                    state,doc=self.seed(schema, large=True)
                    ops=self.operations(state)[index]
                    before=self.disk.read_bytes()
                    self.assertLess(len(before),MAX_DOCUMENT)
                    # Prove this is real capacity behavior, not a mocked
                    # return or oversized graph validation failure.
                    graph=GraphWorkflow.parse(doc["graph"])
                    updated=edit_graph(graph,ops,"maya").document()
                    self.assertLess(len(_bytes(updated)),MAX_DOCUMENT)
                    candidate=AuthoringStore.transition(doc,"maya",edited=updated)
                    self.assertIsNot(candidate,doc)
                    self.assertEqual(candidate["undo"],[])
                    self.assertNotEqual(candidate["graph"],doc["graph"])
                    with self.assertRaisesRegex(ValidationError,"无法保存可撤销的断线操作"):
                        self.call("edit",state,operations=ops)
                    self.assertEqual(self.disk.read_bytes(),before)
                    self.assertEqual(self.call("load"),state)

    def test_regular_disconnect_and_replacement_remain_one_undo_redo(self):
        for schema in (2,3):
            for index in range(3):
                with self.subTest(schema=schema, form=index):
                    state,doc=self.seed(schema,large=False)
                    ops=self.operations(state)[index]
                    expected=edit_graph(GraphWorkflow.parse(doc["graph"]),ops,"maya").document()
                    result=self.call("edit",state,operations=ops)
                    self.assertEqual(result["graph"],expected)
                    self.assertEqual(result["layout"],state["layout"])
                    self.assertTrue(result["canUndo"]);self.assertFalse(result["canRedo"])
                    saved=json.loads(self.disk.read_bytes())
                    self.assertEqual(len(saved["undo"]),1)
                    undone=self.call("undo",result)
                    self.assertEqual((undone["graph"],undone["layout"]),(state["graph"],state["layout"]))
                    redone=self.call("redo",undone)
                    self.assertEqual((redone["graph"],redone["layout"]),(result["graph"],result["layout"]))
                    # Restore the common template for the next independent seed.
                    self.call("undo",redone)

    def test_existing_noop_and_ordinary_capacity_policy_are_unchanged(self):
        state,doc=self.seed(2,large=True)
        edge=next(e for e in state["graph"]["edges"] if e["source"]=="source" and e["target"]=="output")
        before=self.disk.read_bytes()
        self.assertEqual(self.call("edit",state,operations=[dict(edge,kind="connect",replace=True)]),state)
        self.assertEqual(self.disk.read_bytes(),before)
        # Explicit position-only batches now retain undo under the arrangement
        # contract; unrelated ordinary mutations keep the legacy policy.
        renamed=self.call("edit",state,operations=[dict(kind="rename",name="ordinary capacity policy")])
        self.assertNotEqual(renamed["revision"],state["revision"])
        self.assertFalse(renamed["canUndo"])


if __name__ == "__main__":
    unittest.main()
