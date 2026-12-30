"""画布分组和注释是排版信息，不是可执行的节点或模块。"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.model import ValidationError

EMPTY = {"groups": [], "notes": []}


def group(**values):
    return dict(dict(kind="add-group", id="delivery", title="交付准备", nodeIds=["source", "frames"]), **values)


def note(**values):
    return dict(dict(kind="add-note", id="remark", text="检查镜头\n<em>只作为文字</em>", x=21, y=-17), **values)


class AnnotationAuthoringTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="zgy_annotations_")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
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
        return self.api.dispatch(dict(api=1, action=action, workspace=self.workspace, **fields))

    def layout(self, state, operation):
        return self.call("layout", state, operation=operation)

    def test_visual_edits_do_not_change_compiled_plan(self):
        scene = self.root / "shot.ma"
        scene.write_text("//Maya ASCII synthetic scene", encoding="utf-8")
        out = self.root / "out"
        out.mkdir()
        base = self.call("edit", self.call("load"), operations=[
            dict(kind="params", id="source", values={"source": str(scene)}),
            dict(kind="params", id="output", values={"directory": str(out)}),
            dict(kind="params", id="frames", values={"frames": [101, 110]})])
        plan = self.call("preflight", base)
        self.assertTrue(plan["ready"], plan)
        grouped = self.layout(base, group())
        self.assertEqual(grouped["graph"], base["graph"])
        self.assertEqual(self.call("preflight", grouped), dict(plan, revision=grouped["revision"]))
        with self.api.execution_snapshot(self.workspace, grouped["revision"]) as (host, graph):
            self.assertEqual((host, graph.document()), ("maya", base["graph"]))
        saved = self.layout(grouped, note())
        self.assertEqual(saved["embedded"], base["embedded"])
        with self.api.execution_snapshot(self.workspace, saved["revision"]) as (host, graph):
            self.assertEqual((host, graph.document()), ("maya", base["graph"]))
        self.assertEqual(self.call("preflight", saved), dict(plan, revision=saved["revision"]))
        self.assertEqual(saved["graph"], base["graph"])
        self.assertEqual(saved["layout"]["notes"][0]["text"], note()["text"])
        self.assertEqual(list(out.iterdir()), [])
        self.assertFalse((self.root / "library").exists())

    def test_read_only_schema2_migration_retains_old_undo_and_redo(self):
        base = self.call("load")
        orig = base["graph"]
        before = dict(orig, name="更早的工作流")
        later = dict(orig, name="旧格式前进历史")
        legacy = dict(schema=2, graph=orig, pending=None, executables={"maya": "host-path"},
                      generation="7" * 32, undo=[before], redo=[later])
        self.disk.parent.mkdir(parents=True)
        self.disk.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
        raw = self.disk.read_bytes()
        unrelated = self.call("load")
        self.assertTrue(unrelated["canUndo"] and unrelated["canRedo"])
        self.assertEqual(unrelated["layout"], EMPTY)
        self.assertEqual(self.disk.read_bytes(), raw)
        redone = self.call("redo", unrelated)
        self.assertEqual(redone["graph"], later)
        undone = self.call("undo", redone)
        annotated = self.layout(undone, group())
        self.assertFalse(annotated["canRedo"])
        doc = json.loads(self.disk.read_bytes())
        self.assertEqual(doc["executables"], legacy["executables"])
        self.assertEqual(doc["schema"], 3)
        self.restart()
        self.assertEqual(self.call("load"), annotated)
        no_group = self.call("undo", annotated)
        self.assertEqual((no_group["graph"], no_group["layout"]), (orig, EMPTY))
        old = self.call("undo", no_group)
        self.assertEqual((old["graph"], old["layout"]), (before, EMPTY))
        restored = self.call("redo", self.call("redo", old))
        self.assertEqual((restored["graph"], restored["layout"]), (orig, annotated["layout"]))

    def test_schema1_pending_parameters_not_lost_by_layout_edit(self):
        base = self.call("load")
        legacy = dict(schema=1, graph=base["graph"], executables={}, pending={"id":"frames","text":"未完成的参数文本"})
        self.disk.parent.mkdir(parents=True)
        self.disk.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
        old = self.disk.read_bytes()
        state = self.call("load")
        self.assertEqual(self.disk.read_bytes(), old)
        annotated = self.layout(state, note())
        self.assertEqual(json.loads(self.disk.read_bytes())["pending"], legacy["pending"])
        self.call("undo", annotated)
        self.assertEqual(json.loads(self.disk.read_bytes())["pending"], legacy["pending"])

    def test_stale_tabs_rejected_and_plain_text_undo_redo(self):
        start = self.call("load")
        saved = self.layout(start, note())
        moved = self.layout(saved, {"kind":"move-note", "id":"remark", "x":173.25, "y":55})
        snap = self.disk.read_bytes()
        with self.assertRaises(RevisionConflict):
            self.layout(saved, {"kind":"edit-note", "id":"remark", "text":"过期窗口"})
        self.assertEqual(self.disk.read_bytes(), snap)
        edited = self.layout(moved, {"kind":"edit-note", "id":"remark", "text":"中文\n<b>还是文字</b>"})
        self.restart()
        self.assertEqual(self.call("load"), edited)
        untext = self.call("undo", edited)
        self.assertEqual(untext["layout"], moved["layout"])
        unmove = self.call("undo", untext)
        self.assertEqual(unmove["layout"], saved["layout"])
        again = self.call("redo", self.call("redo", unmove))
        self.assertEqual(again["layout"], edited["layout"])
        erased = self.layout(again, {"kind":"remove-note","id":"remark"})
        self.assertEqual(erased["layout"], EMPTY)
        copied_back = self.call("undo", erased)
        self.assertEqual(copied_back["layout"], edited["layout"])

    def test_invalid_updates_do_not_write_and_workspace_isolation(self):
        saved = self.layout(self.call("load"), group())
        raw = self.disk.read_bytes()
        for op in (group(id="second", nodeIds=["missing"]), group(id="second", nodeIds=["source", "source"]),
                   group(id="second", nodeIds=[]), group(id="second", title="x"*81),
                   group(id="../bad"), group(), note(text="x"*1001), note(x=True),
                   note(y=float("inf")), note(extra=True), note(id=""), note(id="1invalid"),
                   {"kind":"move-note","id":"missing","x":42,"y":0}):
            with self.subTest(op=op):
                with self.assertRaises(ValidationError):
                    self.layout(saved, op)
                self.assertEqual(self.disk.read_bytes(), raw)
        self.workspace = "blender-fbx"
        self.assertEqual(self.call("load")["layout"], EMPTY)
        self.assertFalse(self.disk.exists())

    def test_node_deletion_reconciles_group_in_same_undo_step(self):
        grouped = self.layout(self.call("load"), group())
        one = self.call("edit", grouped, operations=[dict(kind="remove", id="frames")])
        self.assertEqual(one["layout"]["groups"][0]["nodeIds"], ["source"])
        empty = self.call("edit", one, operations=[dict(kind="remove", id="source")])
        self.assertEqual(empty["layout"], EMPTY)
        back = self.call("undo", empty)
        self.assertEqual((back["graph"], back["layout"]), (one["graph"], one["layout"]))
        original = self.call("undo", back)
        self.assertEqual((original["graph"], original["layout"]), (grouped["graph"], grouped["layout"]))

    def test_limits_apply_at_boundary_without_eviction_or_graph_changes(self):
        state = self.layout(self.call("load"), note(text="字" * 1000))
        doc = json.loads(self.disk.read_bytes())
        template = doc["layout"]["notes"][0]
        doc["layout"]["notes"] = [dict(template, id="note" + str(i)) for i in range(64)]
        self.disk.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        full = self.call("load")
        raw = self.disk.read_bytes()
        with self.assertRaises(ValidationError):
            self.layout(full, note())
        self.assertEqual(self.disk.read_bytes(), raw)
        freed = self.layout(full, {"kind": "remove-note", "id": "note63"})
        again = self.layout(freed, note(x=-100000, y=100000))
        self.assertEqual(again["graph"], state["graph"])
        self.assertEqual(len(again["layout"]["notes"]), 64)

    def test_corrupt_layout_does_not_silently_reset_the_workspace(self):
        saved = self.layout(self.call("load"), group())
        envelope = json.loads(self.disk.read_bytes())
        for change in (lambda d: d["layout"]["groups"][0].update(nodeIds=["missing"]),
                       lambda d: d["layout"].update(notes="invalid"),
                       lambda d: d["layout"]["groups"].append(d["layout"]["groups"][0]),
                       lambda d: d["undo"][0].update(layout={"groups":"bad","notes":[]})):
            damaged = copy.deepcopy(envelope)
            change(damaged)
            self.disk.write_text(json.dumps(damaged, ensure_ascii=False), encoding="utf-8")
            raw = self.disk.read_bytes()
            with self.assertRaises(ValidationError):
                self.call("load")
            with self.assertRaises(ValidationError):
                self.layout(saved, note())
            self.assertEqual(self.disk.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
