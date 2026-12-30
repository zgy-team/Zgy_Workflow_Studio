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

    @unittest.skipUnless(os.name == "nt", "Windows private path aliases")
    def test_owned_receipt_and_history_aliases_use_same_native_identity(self):
        from workflow_studio.runtime.windows_artifact_identity import record_path
        attempt_alias = self.attempt.with_name(self.attempt.name.upper())
        history_alias = self.history.directory.with_name(self.history.directory.name.upper())
        for original, alias in ((self.attempt, attempt_alias), (self.history.directory, history_alias)):
            self.assertNotEqual(str(original), str(alias))
            self.assertEqual(str(alias.resolve(strict=True)), str(original.resolve(strict=True)))
            self.assertEqual(record_path(original)[0][:2], record_path(alias)[0][:2])
        self.req.directory = attempt_alias
        self.req.receipt = attempt_alias / "receipt.json"
        self.history.directory = history_alias
        self.make_proof()
        self.assertEqual(self.check()["sha256"], hashlib.sha256(self.file.read_bytes()).hexdigest())

    @unittest.skipUnless(os.name == "nt", "Windows strict artifact path aliases")
    def test_output_alias_is_not_normalized(self):
        alias = self.output.with_name(self.output.name.upper()) / self.file.name
        self.assertNotEqual(str(alias), str(alias.resolve(strict=True)))
        self.req.outputs = (alias,)
        self.req.receipt.unlink()
        write_receipt(self.req.token, self.req.receipt, self.req.outputs)
        node = PlannedNode(("producer",), self.ref, "FBX", "export.cli", draft=self.node.draft,
                           artifacts=(ArtifactRef("FBX", alias),))
        witness = self.witness()
        witness.capture(0, node, self.req)
        self.assertEqual(witness.entries["0"]["stage"], "output-path")

    @unittest.skipUnless(os.name == "nt", "Windows private directory replacement")
    def test_private_directory_replacement_refused(self):
        from workflow_studio.runtime.artifact_binding import PrivateEvidenceDirectory
        private = PrivateEvidenceDirectory(self.attempt)
        self.attempt.rename(self.attempt.with_name("old-attempt"))
        self.attempt.mkdir()
        (self.attempt / "receipt.json").write_bytes(b"different directory")
        with self.assertRaises(ValidationError):
            private.file("receipt.json")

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
