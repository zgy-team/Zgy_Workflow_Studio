"""分组编辑通过公开 dispatch 接口验证，所有草稿、模块均隔离。"""
import json
from pathlib import Path
import tempfile
import unittest

from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.model import MAX_STEPS, ValidationError


def translate(ids, dx=12, dy=-23):
    return dict(kind="translate", ids=ids, dx=dx, dy=dy)


def duplicate(ids, new_ids, dx=48, dy=48):
    return dict(kind="duplicate", ids=ids, newIds=new_ids, dx=dx, dy=dy)


def nodes(graph):
    return {n["id"]: n for n in graph["nodes"]}


class GroupAuthoringTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        self.workspace = "maya-fbx"
        self.restart()

    def restart(self):
        self.api = GraphAuthoring(self.root / "drafts", module_directory=self.root / "library")

    @property
    def disk(self):
        return self.root / "drafts" / self.workspace / "workspace.json"

    def call(self, action, state=None, **fields):
        if state is not None:
            fields["revision"] = state["revision"]
        return self.api.dispatch(dict(api=1, workspace=self.workspace, action=action, **fields))

    def edit(self, state, *ops):
        return self.call("edit", state, operations=list(ops))

    def test_translate_one_history_step_restart_undo_redo(self):
        start = self.call("load")
        moved = self.edit(start, translate(["source", "frames"]))
        for ident, n in nodes(start["graph"]).items():
            expected = dict(n, x=n["x"] + 12, y=n["y"] - 23) if ident in ("source", "frames") else n
            self.assertEqual(nodes(moved["graph"])[ident], expected)
        self.assertEqual(moved["graph"]["edges"], start["graph"]["edges"])
        self.assertEqual(len(json.loads(self.disk.read_bytes())["undo"]), 1)
        self.restart()
        self.assertEqual(self.call("load"), moved)
        undone = self.call("undo", moved)
        self.assertFalse(undone["canUndo"])
        self.assertEqual(undone["graph"], start["graph"])
        self.assertEqual(self.call("redo", undone)["graph"], moved["graph"])

    def test_duplicate_only_internal_edges_and_parameters(self):
        state = self.edit(self.call("load"), dict(kind="params", id="frames", values={"frames":[101, 237]}))
        # Source -> frames is internal; source -> output/result and frames -> result are not.
        copied = self.edit(state, duplicate(["frames", "source"], ["dupFrames", "dupSource"]))
        original, result = state["graph"], copied["graph"]
        self.assertEqual(len(result["nodes"]), len(original["nodes"]) + 2)
        for old, new in (("source","dupSource"),("frames","dupFrames")):
            n = nodes(original)[old]
            self.assertEqual(nodes(result)[new], dict(n, id=new, x=n["x"]+48, y=n["y"]+48))
        self.assertEqual({k:nodes(result)[k] for k in nodes(original)}, nodes(original))
        self.assertCountEqual(result["edges"], original["edges"] + [
            dict(source="dupSource", output="scene", target="dupFrames", input="scene")])
        changed = self.edit(copied, dict(kind="params", id="dupFrames", values={"frames":[0, 20]}))
        self.assertEqual(nodes(changed["graph"])["frames"]["params"]["frames"], [101, 237])
        reverted = self.call("undo", changed)
        self.assertEqual(self.call("undo", reverted)["graph"], original)

    def test_pinned_composite_preserves_inspect_identity_and_manifest(self):
        state = self.edit(self.call("load"), dict(kind="params", id="frames", values={"frames":[11,42]}))
        composed = self.call("compose", state, ids=["frames","output"], name="交付参数")
        decl = composed["embedded"][0]
        ident = next(n["id"] for n in composed["graph"]["nodes"] if n["ref"] == decl["ref"])
        original = self.call("inspect", composed, path=[ident])
        copied = self.edit(composed, duplicate([ident], ["dupDelivery"]))
        self.restart()
        self.assertEqual(self.call("load"), copied)
        other = self.call("inspect", copied, path=["dupDelivery"])
        for key in ("ref", "sha256", "graph"):
            self.assertEqual(other[key], original[key])
        self.assertEqual(copied["graph"]["composites"], composed["graph"]["composites"])
        self.assertEqual(nodes(copied["graph"])["dupDelivery"]["params"], nodes(composed["graph"])[ident]["params"])
        self.assertEqual(self.call("undo", copied)["graph"], composed["graph"])

    def test_invalid_batch_rolls_back_and_preserves_actual_disk_bytes(self):
        state = self.edit(self.call("load"), dict(kind="move", id="source", x=20, y=10))
        saved = self.disk.read_bytes()
        bad = (translate([]), translate(["source","source"]), translate(["source", "missing"]),
               translate(["frames"], dx=100000), translate(["source"], dx=float("nan")),
               translate(["source"], dy=True), duplicate(["source","frames"], ["one"]),
               duplicate(["source","frames"], ["same","same"]), duplicate(["source"], ["frames"]),
               duplicate(["missing"], ["free"]), duplicate(["frames"], ["invalid/id"]))
        for op in bad:
            with self.subTest(op=op):
                with self.assertRaises(ValidationError):
                    self.edit(state, dict(kind="move", id="source", x=3, y=5), op)
                self.assertEqual(self.disk.read_bytes(), saved)
        self.assertEqual(self.call("load"), state)

    def test_stale_translate_and_duplicate_do_not_overwrite(self):
        stale = self.call("load")
        winner = self.edit(stale, dict(kind="rename", name="另一窗口"))
        saved = self.disk.read_bytes()
        for op in (translate(["source","frames"]), duplicate(["source"],["dupSource"])):
            with self.assertRaises(RevisionConflict):
                self.edit(stale, op)
            self.assertEqual(self.disk.read_bytes(), saved)
        self.assertEqual(self.call("load"), winner)

    def test_duplicate_rejects_graph_capacity_before_any_save(self):
        self.workspace = "maya-blank"
        state = self.call("load")
        ref = "builtin.maya.scene.source@1.0.0"
        for offset in range(0, MAX_STEPS-1, 32):
            state = self.edit(state, *(dict(kind="add",id="n"+str(i),ref=ref,params={},x=i,y=0)
                                       for i in range(offset,min(offset+32,MAX_STEPS-1))))
        saved = self.disk.read_bytes()
        with self.assertRaises(ValidationError):
            self.edit(state, duplicate(["n0","n1"], ["extra1","extra2"]))
        self.assertEqual(self.disk.read_bytes(),saved)
        self.assertEqual(self.call("load"),state)


if __name__ == "__main__":
    unittest.main()
