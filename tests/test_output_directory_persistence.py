"""Independent public authoring contract for fixed output-directory bulk edits.

The legacy store may evict history. Bulk actions advertised as undoable must
refuse such a transition instead of silently accepting an irreversible edit.
All paths are synthetic parameter text, not execution permissions.
"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.service import edit_graph
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.model import ValidationError


class OutputDirectoryPersistenceTests(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.root = Path(base.name)
        self.i = 0

    def seed(self, host="maya", schema=3, large=False, pending=False):
        self.i += 1
        base = self.root / str(self.i)
        self.workspace = host + "-fbx"
        self.api = GraphAuthoring(base)
        self.file = base / self.workspace / "workspace.json"
        graph = copy.deepcopy(self.call("load")["graph"])
        by_id = {n["id"]: n for n in graph["nodes"]}
        if large:
            by_id["source"]["params"]["source"] = "x" * 550000
        first = by_id["output"]
        first["params"].update(directory="old", name="alpha")
        second = dict(copy.deepcopy(first), id="second", x=800, y=100)
        second["params"].update(directory="different", name="beta")
        graph["nodes"].append(second)
        doc = dict(schema=schema, graph=graph, executables={},
                   pending={"id": "output", "text": "{"} if pending else None,
                   generation="0" * 32, undo=[], redo=[])
        if schema == 3:
            doc["layout"] = {"groups": [{"id": "g_keep", "title": "保留", "nodeIds": ["output", "second"]}],
                             "notes": [{"id": "note_keep", "text": "便签", "x": 70, "y": 49}]}
        store = AuthoringStore(self.file.parent)
        store.load()
        store.save(doc)
        return self.call("load"), doc

    def call(self, action, state=None, **extra):
        if state is not None:
            extra["revision"] = state["revision"]
        return self.api.dispatch(dict(api=1, action=action, workspace=self.workspace, **extra))

    @staticmethod
    def ops(value):
        return [dict(kind="params", id=n, values=dict(directory=value)) for n in ("output", "second")]

    def test_pending_or_missing_undo_capacity_keeps_original_file(self):
        for schema in (2, 3):
            for host in ("maya", "blender"):
                for pending in (False, True):
                    with self.subTest(schema=schema, host=host, pending=pending):
                        state, doc = self.seed(host, schema=schema, large=not pending, pending=pending)
                        ops = self.ops("relative/target")
                        if not pending:
                            preview = edit_graph(doc["graph"], ops, host)
                            candidate = AuthoringStore.transition(doc, host, edited=preview.document())
                            self.assertFalse(candidate["undo"], "fixture must genuinely lack room for the inverse")
                        before = self.file.read_bytes()
                        with self.assertRaises(ValidationError):
                            self.call("edit", state, operations=ops)
                        self.assertEqual(self.file.read_bytes(), before)
                        self.assertEqual(self.call("load"), state)

    def test_boundary_metadata_survives_redo_and_fresh_authoring_service(self):
        for host in ("maya", "blender"):
            with self.subTest(host=host):
                state, _ = self.seed(host)
                target = "  " + str(self.root / "不存在的目录" / "shot 01") + "  "
                expected = copy.deepcopy(state["graph"])
                for n in expected["nodes"]:
                    if n["id"] in ("output", "second"):
                        n["params"]["directory"] = target
                saved = self.call("edit", state, operations=self.ops(target))
                self.assertEqual(saved["graph"], expected)
                self.assertEqual(saved["layout"], state["layout"])
                after = self.file.read_bytes()
                self.assertEqual(len(json.loads(after)["undo"]), 1)
                self.assertEqual(self.call("edit", saved, operations=self.ops(target)), saved)
                self.assertEqual(self.file.read_bytes(), after)
                with self.assertRaises(RevisionConflict):
                    self.call("edit", state, operations=self.ops(""))
                self.assertEqual(self.file.read_bytes(), after)
                self.api = GraphAuthoring(self.file.parent.parent)
                restored = self.call("undo", self.call("load"))
                self.assertEqual(restored["graph"], state["graph"])
                self.assertEqual(restored["layout"], state["layout"])
                redo = self.call("redo", restored)
                self.assertEqual(redo["graph"], expected)
                self.assertEqual(redo["layout"], state["layout"])
                self.assertFalse((self.root / "不存在的目录").exists())

    def test_noop_does_not_need_extra_history_and_single_edit_stays_ordinary(self):
        state, doc = self.seed(large=True)
        for n in doc["graph"]["nodes"]:
            if n["id"] in ("output", "second"):
                n["params"]["directory"] = ""
        store = AuthoringStore(self.file.parent)
        store.load()
        store.save(doc)
        state = self.call("load")
        before = self.file.read_bytes()
        self.assertEqual(self.call("edit", state, operations=self.ops("")), state)
        self.assertEqual(self.file.read_bytes(), before)
        state, _ = self.seed(pending=True)
        expected = copy.deepcopy(state["graph"])
        next(n for n in expected["nodes"] if n["id"] == "second")["params"]["directory"] = "single"
        result = self.call("edit", state, operations=self.ops("single")[1:])
        self.assertEqual(result["graph"], expected)
        self.assertEqual(result["layout"], state["layout"])
        self.assertIsNone(json.loads(self.file.read_bytes())["pending"])
