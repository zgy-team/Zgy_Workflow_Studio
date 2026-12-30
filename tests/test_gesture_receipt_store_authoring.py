"""Offline schema-4 history/receipt contract at the real CAS store."""
import copy
from hashlib import sha256
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.gesture_receipts import (
    RECEIPT_LIMIT, find_receipt, request_digest, receipt_status)
from workflow_studio.authoring.service import _revision
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.authoring.layout import empty_layout
from workflow_studio.model import ValidationError
from workflow_studio.graph import GraphWorkflow
from workflow_studio.host_context import require_host
from workflow_studio.runtime.task_profile import _bytes, MAX_DOCUMENT

WORKSPACE = "maya-fbx"


class ReceiptStoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.api = GraphAuthoring(self.root)
        self.host, self.store, self.base, self.graph = self.api._load(WORKSPACE)

    def make_move(self, doc, number, revision=None):
        graph = copy.deepcopy(doc["graph"])
        ident = graph["nodes"][0]["id"]
        graph["nodes"][0]["x"] += 1
        rev = revision or _revision(self.store, doc)
        op = dict(kind="translate", ids=[ident], dx=1, dy=0)
        gesture = dict(id="%032x" % number, baseRevision=rev)
        gesture["requestDigest"] = request_digest(WORKSPACE, gesture["id"], rev, op)
        return AuthoringStore.transition(doc, self.host, edited=graph, gesture=gesture), gesture

    def test_migration_and_real_history_across_restart(self):
        for schema in (1, 2, 3):
            with self.subTest(schema=schema):
                doc = copy.deepcopy(self.base)
                if schema >= 2:
                    old = copy.deepcopy(doc["graph"])
                    old["name"] = "旧历史"
                    doc.update(schema=schema, generation="9" * 32, undo=[old], redo=[])
                    if schema == 3:
                        doc.update(layout=empty_layout(), undo=[dict(graph=old, layout=empty_layout())])
                store = AuthoringStore(self.root / ("legacy-%d" % schema))
                store.load()
                store.save(doc)
                original = store.path.read_bytes()
                new, g = self.make_move(doc, schema, _revision(store, doc))
                self.assertEqual(store.path.read_bytes(), original)
                self.assertEqual(new["schema"], 4)
                store.save(new)
                fresh = AuthoringStore(store.directory)
                loaded = fresh.load()
                r = find_receipt(loaded, g["id"], g["requestDigest"])
                self.assertEqual(receipt_status(loaded, r), "current")
                undone = fresh.transition(loaded, self.host, action="undo")
                self.assertEqual(undone["graph"], doc["graph"])
                self.assertEqual(undone["receipts"], new["receipts"])
                self.assertEqual(receipt_status(undone, r), "historical")
                fresh.save(undone)
                redone = fresh.transition(undone, self.host, action="redo")
                self.assertEqual(redone["graph"], new["graph"])
                self.assertEqual(redone["receipts"], new["receipts"])
                self.assertEqual(receipt_status(redone, r), "historical")
                fresh.save(redone)
                ordinary = fresh.transition(redone, self.host,
                    edited=dict(redone["graph"], name="普通编辑仍保留回执"))
                self.assertEqual(ordinary["receipts"], new["receipts"])
                self.assertEqual(receipt_status(ordinary, r), "historical")
                fresh.save(ordinary)

    def test_duplicate_noop_and_corruption_rejected_without_write(self):
        new, g = self.make_move(self.base, 1)
        self.store.save(new)
        before = self.store.path.read_bytes()
        with self.assertRaises(ValidationError):
            self.make_move(new, 1)
        with self.assertRaises(ValidationError):
            AuthoringStore.transition(new, self.host, edited=new["graph"], gesture=g)
        for key, value in (("id", "A" * 32), ("baseRevision", "new:bad"),
                           ("requestDigest", None), ("resultGeneration", "x")):
            corrupt = copy.deepcopy(new)
            corrupt["receipts"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValidationError):
                self.store.save(corrupt)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_bounded_receipts_and_recent_real_undo_survive(self):
        doc = self.base
        gestures = []
        for i in range(RECEIPT_LIMIT + 1):
            version = "stored:" + "%064x" % i
            doc, g = self.make_move(doc, i + 1, version)
            gestures.append(g)
        self.store.save(doc)
        self.assertEqual(len(doc["receipts"]), RECEIPT_LIMIT)
        oldest, recent = gestures[0], gestures[-1]
        self.assertIsNone(find_receipt(doc, oldest["id"], oldest["requestDigest"]))
        self.assertEqual(receipt_status(doc, find_receipt(doc, recent["id"], recent["requestDigest"])), "current")
        self.assertEqual(doc["graph"]["nodes"][0]["x"] - doc["undo"][-1]["graph"]["nodes"][0]["x"], 1)

    def test_size_failure_cannot_remove_newest_receipt_or_undo(self):
        new, _ = self.make_move(self.base, 1)
        self.store.save(new)
        disk = self.store.path.read_bytes()
        with patch("workflow_studio.authoring.store._bytes", side_effect=ValidationError("over capacity")):
            with self.assertRaises(ValidationError):
                self.make_move(new, 2)
        self.assertEqual(self.store.path.read_bytes(), disk)


    def populated_document(self, count, text_len):
        """Real graph grammar/registry, synthetic parameters only: no scene IO."""
        doc = copy.deepcopy(self.base)
        source = doc["graph"]["nodes"][0]
        for i in range(count):
            node = copy.deepcopy(source)
            node["id"] = "synthetic_%03d" % i
            node["params"]["source"] = "fixture/" + "x" * text_len
            doc["graph"]["nodes"].append(node)
        doc["graph"] = require_host(GraphWorkflow.parse(doc["graph"]), self.host).document()
        return doc

    def test_real_capacity_evicts_older_evidence_and_keeps_new_history(self):
        # Valid ~45 KiB graph, repeatedly create genuine schema-4 transitions.
        # No mock of the 1 MiB encoder, no external DCC/file evaluation.
        doc = self.populated_document(20, 2000)
        for i in range(1, 26):
            doc, _ = self.make_move(doc, i, "stored:" + sha256(_bytes(doc)).hexdigest())
        self.store.save(doc)
        original = self.store.path.read_bytes()
        self.assertGreater(len(original), MAX_DOCUMENT * .95)
        self.assertLessEqual(len(original), MAX_DOCUMENT)
        before_undo = len(doc["undo"])
        before_receipts = len(doc["receipts"])
        candidate, g = self.make_move(doc, 1000)
        # Existing envelope + another history snapshot cannot fit untrimmed.
        self.assertTrue(len(candidate["undo"]) <= before_undo or
                        len(candidate["receipts"]) <= before_receipts)
        self.assertEqual(self.store.path.read_bytes(), original)
        self.store.save(candidate)
        self.assertLessEqual(len(self.store.path.read_bytes()), MAX_DOCUMENT)
        fresh = AuthoringStore(self.store.directory)
        loaded = fresh.load()
        self.assertEqual(receipt_status(loaded, find_receipt(loaded, g["id"], g["requestDigest"])), "current")
        self.assertGreaterEqual(len(loaded["undo"]), 1)
        undone = fresh.transition(loaded, self.host, action="undo")
        self.assertEqual(undone["graph"], doc["graph"])
        self.assertEqual(undone["receipts"][-1], loaded["receipts"][-1])
        fresh.save(undone)

    def test_real_capacity_cannot_fit_new_receipt_and_undo_preserves_disk(self):
        # Current graph alone fits (<1 MiB), but current + prior graph does not.
        doc = self.populated_document(120, 4700)
        self.store.save(doc)
        original = self.store.path.read_bytes()
        self.assertGreater(len(original), MAX_DOCUMENT // 2)
        self.assertLessEqual(len(original), MAX_DOCUMENT)
        with self.assertRaises(ValidationError):
            self.make_move(doc, 1)
        self.assertEqual(self.store.path.read_bytes(), original)
        self.assertEqual(AuthoringStore(self.store.directory).load(), doc)
