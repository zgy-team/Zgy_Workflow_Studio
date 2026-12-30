"""Journal invariants and real process death around the graph CAS."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from workflow_studio.authoring.service import GraphAuthoring, RevisionConflict
from workflow_studio.model import ValidationError


class GestureJournalTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.api = GraphAuthoring(self.root)
        self.workspace = "maya-fbx"
        self.state = self.request("load")
        self.session = "1" * 32
        self.node = self.state["graph"]["nodes"][0]
        self.before = dict(id=self.node["id"], x=self.node["x"], y=self.node["y"])
        self.operation = dict(kind="translate", ids=[self.node["id"]], dx=10, dy=-3)

    def request(self, action, **fields):
        return self.api.dispatch(dict(api=1, action=action, workspace=self.workspace, **fields))

    def journal(self, action, **fields):
        return self.request("journal-" + action, sessionId=self.session, **fields)

    def append(self, token=None, seq=1, before=None, **override):
        before = self.before if before is None else before
        after = dict(before, x=before["x"] + self.operation["dx"], y=before["y"] + self.operation["dy"])
        data = dict(journalRevision=token, sequence=seq, gestureId=f"{seq:032x}",
                    operation=self.operation, before=[before], after=[after])
        data.update(override)
        return self.journal("append", **data)

    def bind(self, token, sequence=1, revision=None):
        return self.journal("dispatch", journalRevision=token, sequence=sequence,
                            revision=revision or self.state["revision"])

    def test_conservative_crash_points(self):
        for phase in ("before", "after"):
            with self.subTest(phase=phase):
                self.session = ("2" if phase == "before" else "3") * 32
                self.state = self.request("load")
                self.before = {k: self.state["graph"]["nodes"][0][k] for k in ("id", "x", "y")}
                # Unique identity per crash phase.
                intent_id = ("4" if phase == "before" else "5") * 32
                item = self.append(gestureId=intent_id)
                bound = self.bind(item["journalRevision"])
                program = """
import json, os, sys
from workflow_studio.authoring.service import GraphAuthoring
a = GraphAuthoring(sys.argv[1])
original = a._gesture
def interrupted(*args):
    if sys.argv[2] == "after":
        original(*args)
    os._exit(37)
a._gesture = interrupted
a.dispatch(json.loads(sys.argv[3]))
raise AssertionError("not killed")
"""
                payload = dict(api=1, action="journal-commit", workspace=self.workspace,
                               sessionId=self.session, journalRevision=bound["journalRevision"], sequence=1)
                child = subprocess.run([sys.executable, "-c", program, str(self.root), phase, json.dumps(payload)], timeout=30)
                self.assertEqual(child.returncode, 37)
                self.api = GraphAuthoring(self.root)
                snapshot = self.journal("load")
                self.assertTrue(snapshot["entries"][0]["attempted"])
                self.assertNotEqual(snapshot["journalRevision"], bound["journalRevision"])
                with self.assertRaises(RevisionConflict):
                    self.journal("commit", journalRevision=snapshot["journalRevision"], sequence=1)
                proof = self.request("gesture-receipt", revision=snapshot["entries"][0]["revision"],
                                     gestureId=intent_id, operation=self.operation)
                if phase == "before":
                    self.assertEqual(proof["status"], "unknown")
                    with self.assertRaises(RevisionConflict):
                        self.journal("confirm", journalRevision=snapshot["journalRevision"], sequence=1)
                    self.assertEqual(self.journal("load"), snapshot)
                else:
                    self.assertEqual(proof["status"], "current")
                    final = self.journal("confirm", journalRevision=snapshot["journalRevision"], sequence=1)
                    self.assertEqual(final["entries"], [])
                    self.assertEqual(self.request("load")["graph"]["nodes"][0]["x"], self.before["x"] + 10)

    def test_token_identity_and_invalid_before_image(self):
        row = self.append()
        with self.assertRaises(RevisionConflict):
            self.append()
        with self.assertRaises(RevisionConflict):
            self.journal("close", journalRevision=None)
        with self.assertRaises(ValidationError):
            self.journal("close", journalRevision=row["journalRevision"])
        self.session = "6" * 32
        shifted = dict(self.before, x=self.before["x"] + 1)
        bad = self.append(before=shifted)
        with self.assertRaises(ValidationError):
            self.bind(bad["journalRevision"])
        self.assertEqual(self.journal("load"), bad)

    def test_historical_receipt_halts_tail(self):
        row = self.append()
        row = self.append(row["journalRevision"], 2, before=row["entries"][0]["after"][0])
        row = self.bind(row["journalRevision"])
        committed = self.journal("commit", journalRevision=row["journalRevision"], sequence=1)
        latest = self.request("undo", revision=committed["revision"])
        self.assertNotEqual(latest["revision"], committed["revision"])
        confirmed = self.journal("confirm", journalRevision=committed["journalRevision"], sequence=1)
        self.assertEqual(confirmed["confirmation"]["status"], "historical")
        self.assertTrue(confirmed["halted"])
        self.assertEqual([e["sequence"] for e in confirmed["entries"]], [2])
        with self.assertRaises(RevisionConflict):
            self.bind(confirmed["journalRevision"], 2, latest["revision"])

    def test_conflict_continuation_does_not_rebase(self):
        row = self.append()
        row = self.append(row["journalRevision"], 2, before=row["entries"][0]["after"][0])
        row = self.bind(row["journalRevision"])
        committed = self.journal("commit", journalRevision=row["journalRevision"], sequence=1)
        confirmed = self.journal("confirm", journalRevision=committed["journalRevision"], sequence=1)
        latest = self.request("edit", revision=committed["revision"], operations=[dict(kind="rename", name="external")])
        with self.assertRaises(RevisionConflict):
            self.bind(confirmed["journalRevision"], 2, latest["revision"])
        self.assertEqual(self.journal("load")["entries"], confirmed["entries"])

    def test_empty_journal_listed_until_explicit_cas_close(self):
        row = self.append()
        row = self.bind(row["journalRevision"])
        row = self.journal("commit", journalRevision=row["journalRevision"], sequence=1)
        done = self.journal("confirm", journalRevision=row["journalRevision"], sequence=1)
        self.assertIn(dict(sessionId=self.session, status="empty", count=0), self.request("journal-list")["sessions"])
        with self.assertRaises(RevisionConflict):
            self.journal("close", journalRevision=row["journalRevision"])
        self.assertEqual(self.journal("close", journalRevision=done["journalRevision"])["status"], "closed")
        self.assertNotIn(self.session, [item["sessionId"] for item in self.request("journal-list")["sessions"]])

    def test_valid_json_with_wrong_checksum_is_preserved(self):
        row = self.append()
        path = self.root / self.workspace / "gesture-journals" / (self.session + ".json")
        envelope = json.loads(path.read_bytes())
        # The remaining journal document still satisfies all coordinate/sequence
        # contracts but the persisted data integrity proof must not match.
        envelope["document"]["entries"][0]["gestureId"] = "7" * 32
        broken = (json.dumps(envelope, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
        path.write_bytes(broken)
        self.assertIn(dict(sessionId=self.session, status="invalid"), self.request("journal-list")["sessions"])
        with self.assertRaises(ValidationError):
            self.journal("load")
        self.assertEqual(path.read_bytes(), broken)

    def test_corrupt_file_is_preserved(self):
        row = self.append()
        path = self.root / self.workspace / "gesture-journals" / (self.session + ".json")
        broken = b'{"schema":1,"schema":2}'
        path.write_bytes(broken)
        self.assertIn(dict(sessionId=self.session, status="invalid"), self.request("journal-list")["sessions"])
        with self.assertRaises(ValidationError):
            self.append(row["journalRevision"], 2)
        self.assertEqual(path.read_bytes(), broken)


if __name__ == "__main__":
    unittest.main()
