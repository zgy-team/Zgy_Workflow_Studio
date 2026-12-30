"""Independent provenance validation against exact private receipt/files."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from workflow_studio.compiler import ArtifactRef, PlannedNode
from workflow_studio.runtime.artifact_binding import ArtifactWitness, MAX_FILE
from workflow_studio.runtime.model import ValidationError
from workflow_studio.runtime.receipt import write_receipt
from workflow_studio.runtime.task_profile import _bytes
from workflow_studio.web_artifact_integrity import seal, verify


class ArtifactBindingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="artifact-binding-")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.output = root/"output"; self.output.mkdir()
        self.attempt = root/"attempt"; self.attempt.mkdir()
        self.history = SimpleNamespace(directory=root/"history")
        self.folder = self.history.directory/("1"*32); self.folder.mkdir(parents=True)
        self.file = self.output/"fixture.fbx"
        self.file.write_bytes(b"synthetic bytes for hash only")
        self.ref = "builtin.blender.export.fbx@1.0.0"
        self.node = PlannedNode(("producer",), self.ref, "FBX", "export.cli",
                    draft={"host":"blender","formats":["fbx"],"options":{}},
                    artifacts=(ArtifactRef("FBX",self.file),))
        self.req = SimpleNamespace(outputs=(self.file,), token="2"*32,
                                   directory=self.attempt, receipt=self.attempt/"receipt.json")
        write_receipt(self.req.token, self.req.receipt, self.req.outputs)
        self.journal = {"runId":self.folder.name,"workspace":"blender-fbx","revision":"stored:"+("3"*64)}
        self.ledger = {"schema":1,"workflow":"fixture","state":"succeeded","nodes":[
            {"path":["producer"],"ref":self.ref,"state":"succeeded","outputs":[str(self.file)],"message":"Verified receipt"}]}
        (self.folder/"web.json").write_bytes(_bytes(self.journal))
        (self.folder/"ledger.json").write_bytes(_bytes(self.ledger))

    def witness(self):
        return ArtifactWitness(self.folder.name, self.journal["workspace"], self.journal["revision"], self.output)

    def make_proof(self):
        witness = self.witness()
        witness.capture(0,self.node,self.req)
        self.assertNotIn("error",witness.entries["0"])
        # The actual child receipt may retire after capture, just as the
        # native runner cleans its private attempt directory.
        self.req.receipt.unlink()
        seal(self.history,witness,self.ledger)
        return self.folder/"artifact-integrity.json"

    def check(self):
        return verify(self.history,self.folder.name,0,self.output)

    def test_exact_port_and_scope_bound_to_ledger_even_if_envelope_checksum_recomputed(self):
        path = self.make_proof()
        value = self.check()
        self.assertEqual(value["sha256"],hashlib.sha256(self.file.read_bytes()).hexdigest())
        original = path.read_bytes()
        for key,bad in (("port","attached"),("artifactType","FileSet"),("producerPath",["another"]),
                        ("workspace","another"),("taskToken","4"*32),("nodeIndex",1)):
            with self.subTest(key=key):
                proof=json.loads(original)
                proof["payload"]["artifacts"]["0"][key]=bad
                proof["sha256"]=hashlib.sha256(_bytes(proof["payload"])).hexdigest()
                path.write_bytes(_bytes(proof))
                with self.assertRaises(ValidationError):
                    self.check()
        self.assertEqual(self.file.read_bytes(),b"synthetic bytes for hash only")

    def test_hardlinked_metadata_refused_even_when_contents_are_unchanged(self):
        self.make_proof()
        path = self.folder/"ledger.json"
        twin = self.attempt/"ledger-twin.json"
        try:
            os.link(path,twin)
        except OSError:
            self.skipTest("filesystem has no hard links")
        with self.assertRaises(ValidationError):
            self.check()
        self.assertEqual(path.read_bytes(),twin.read_bytes())

    def test_root_replacement_before_successful_receipt_capture_refused(self):
        witness = self.witness()
        self.output.rename(self.output.with_name("original-output"))
        self.output.mkdir()
        self.file.write_bytes(b"replacement output")
        witness.capture(0,self.node,self.req)
        self.assertIn("error",witness.entries["0"])
        self.assertEqual(self.file.read_bytes(),b"replacement output")

    def test_missing_receipt_and_oversize_optional_witness_are_not_integrity_success(self):
        witness = self.witness()
        self.req.receipt.unlink()
        witness.capture(0,self.node,self.req)
        self.assertIn("error",witness.entries["0"])
        witness = self.witness()
        write_receipt(self.req.token,self.req.receipt,self.req.outputs)
        with self.file.open("wb") as stream:
            stream.truncate(MAX_FILE+1)
        witness.capture(0,self.node,self.req)
        self.assertIn("error",witness.entries["0"])
        self.assertEqual(self.file.stat().st_size,MAX_FILE+1)


if __name__ == "__main__":
    unittest.main()
