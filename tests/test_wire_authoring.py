"""释放端口到空白的协议合同. 不调用宿主或改写生产工作流."""
import tempfile
import unittest
from pathlib import Path

from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.model import ValidationError


def add(node_id, ref):
    return dict(kind="add", id=node_id, ref=ref, params={}, x=80, y=100)


def connect(source, target, output="scene", port="scene"):
    return dict(kind="connect", source=source, target=target, output=output, input=port, replace=False)


SOURCE = "builtin.maya.scene.source@1.0.0"
OUTPUT = "builtin.context.output@1.0.0"


class WireAuthoringTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name) / "drafts"
        self.service = GraphAuthoring(self.directory)
        self.workspace = "maya-blank"
        self.path = self.directory / self.workspace / "workspace.json"

    def request(self, action, state=None, **fields):
        if state is not None:
            fields["revision"] = state["revision"]
        return self.service.dispatch(dict(api=1, action=action, workspace=self.workspace, **fields))

    def edit(self, state, *ops):
        return self.request("edit", state, operations=list(ops))

    def test_forward_and_reverse_choices_are_read_only_and_host_specific(self):
        for backward in (False, True):
            with self.subTest(backward=backward):
                self.workspace = "maya-fbx"
                initial = self.request("load")
                options = self.request("choices", initial, id="output" if backward else "source",
                                       port="scene", output=not backward)
                self.assertEqual(options["revision"], initial["revision"])
                self.assertTrue(all(row["artifact"] == "Scene" and row["output"] == backward
                                    and "maya" in row["hosts"] and "blender" not in row["hosts"]
                                    for row in options["choices"]))
                self.assertIn((SOURCE if backward else OUTPUT, "scene"),
                              {(row["ref"], row["port"]) for row in options["choices"]})
                self.assertFalse(self.directory.exists(), "打开、取消候选不应产生草稿")

    def test_one_gesture_one_history_survives_restart(self):
        initial = self.edit(self.request("load"), add("source", SOURCE))
        result = self.edit(initial, add("dest", OUTPUT), connect("source", "dest"))
        self.assertEqual(result["graph"]["edges"], [dict(source="source", output="scene", target="dest", input="scene")])
        self.service = GraphAuthoring(self.directory)
        self.assertEqual(self.request("load"), result)
        undone = self.request("undo", result)
        self.assertEqual(undone["graph"], initial["graph"])
        self.assertEqual(self.request("redo", undone)["graph"], result["graph"])

    def test_stale_choice_and_edit_cannot_attach_or_create_orphan(self):
        start = self.edit(self.request("load"), add("src", SOURCE))
        rows = self.request("choices", start, id="src", port="scene", output=True)["choices"]
        self.assertIn(OUTPUT, {row["ref"] for row in rows})
        self.edit(start, dict(kind="move", id="src", x=111, y=222))
        original = self.path.read_bytes()
        with self.assertRaises(RevisionConflict):
            self.request("choices", start, id="src", port="scene", output=True)
        with self.assertRaises(RevisionConflict):
            self.edit(start, add("dest", OUTPUT), connect("src", "dest"))
        self.assertEqual(self.path.read_bytes(), original)

    def test_replacement_is_exact_and_rolls_back_all_failed_batches(self):
        before = self.edit(self.request("load"), add("src", SOURCE), add("dest", OUTPUT), connect("src", "dest"))
        existing = before["graph"]["edges"][0]
        path_bytes = self.path.read_bytes()
        replace = dict(kind="disconnect", **existing)
        for operations in (
                [add("src2", SOURCE), connect("src2", "dest")],
                [add("src2", SOURCE), dict(replace, source="absent"), connect("src2", "dest")],
                [add("src2", "builtin.blender.scene.source@1.0.0"), replace, connect("src2", "dest")],
                [add("dest2", OUTPUT), replace, connect("dest2", "dest", output="destination")]):
            with self.subTest(operations=operations), self.assertRaises(ValidationError):
                self.edit(before, *operations)
            self.assertEqual(self.path.read_bytes(), path_bytes)
        accepted = self.edit(before, add("src2", SOURCE), replace, connect("src2", "dest"))
        self.assertEqual(accepted["graph"]["edges"], [dict(existing, source="src2")])
        self.assertEqual(self.request("undo", accepted)["graph"], before["graph"])


if __name__ == "__main__":
    unittest.main()
