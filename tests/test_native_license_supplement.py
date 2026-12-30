"""Synthetic archive binding tests; real pinned materials exercised separately."""
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

try:
    import tomllib
except ImportError:
    tomllib = None


@unittest.skipIf(tomllib is None, "review-only tool requires Python 3.11")
class SupplementTests(unittest.TestCase):
    def setUp(self):
        from tools import native_license_supplement as tool
        self.tool = tool
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cargo = self.root / "cargo"
        self.name = "fixture"
        self.version = "1.2.3"
        self.repo = "example/repo"
        self.ref = "a" * 40
        self.path = "crate"
        self.manifest = (b'[package]\nname="fixture"\nversion="1.2.3"\nlicense="MIT"\n'
                         b'repository="https://github.com/example/repo"\n')
        self.license = b"test license text"
        self.materials = self.root / "materials"
        self.material_dir = self.materials / "fixture-1.2.3"
        self.material_dir.mkdir(parents=True)
        (self.material_dir / "upstream-package-Cargo.toml").write_bytes(self.manifest)
        (self.material_dir / "upstream-LICENSE").write_bytes(self.license)
        self.make_archive(self.ref)
        self.output = self.root / "output"

    def make_archive(self, archive_ref):
        cache = self.cargo / "registry/cache/index"
        cache.mkdir(parents=True, exist_ok=True)
        crate = cache / "fixture-1.2.3.crate"
        with tarfile.open(crate, "w:gz") as archive:
            vcs = json.dumps({"git": {"sha1": archive_ref}, "path_in_vcs": self.path}).encode()
            for name, data in {"Cargo.toml": self.manifest, "Cargo.toml.orig": self.manifest,
                               ".cargo_vcs_info.json": vcs}.items():
                member = tarfile.TarInfo("fixture-1.2.3/" + name)
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
        checksum = self.tool.sha(crate.read_bytes())
        self.spec = dict(fixture=(self.version, checksum, "MIT", self.repo, self.ref, self.path,
                                  self.tool.sha(self.manifest), self.tool.sha(self.license), None))
        self.lock = self.root / "Cargo.lock"
        self.lock.write_text("[[package]]\nname='fixture'\nversion='1.2.3'\nsource='" +
                             self.tool.REGISTRY + "'\nchecksum='" + checksum + "'\n")
        self.inventory = self.root / "inventory.json"
        self.inventory.write_text(json.dumps(dict(reviewOnly=True, releaseApproved=False,
            cargoLockSha256=self.tool.sha(self.lock.read_bytes()), sourceCommit="b"*40,
            packages=[dict(name=self.name, version=self.version, source=self.tool.REGISTRY,
                           archiveVerified=True, crateSha256=checksum, license="MIT",
                           manualReview=["no original license/notice text"])])))

    def generate(self, output):
        with patch.object(self.tool, "SPECS", self.spec):
            self.tool.generate(self.inventory, self.lock, self.cargo, self.materials, output)

    def test_original_gap_preserved_and_repeatable(self):
        before = self.inventory.read_bytes()
        self.generate(self.output)
        result = json.loads((self.output / "supplement.json").read_text())
        self.assertTrue(result["reviewOnly"])
        self.assertFalse(result["releaseApproved"])
        self.assertTrue(result["packages"][0]["originalCrateGapPreserved"])
        self.assertEqual(self.inventory.read_bytes(), before)
        expected = self.root / "second"
        self.generate(expected)
        self.tool.compare(self.output, expected)
        (self.output / "fixture-1.2.3/upstream-LICENSE").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "Supplement evidence mismatch"):
            self.tool.compare(self.output, expected)

    def test_wrong_original_vcs_rejected_even_with_matching_lock(self):
        self.make_archive("c" * 40)
        with self.assertRaisesRegex(ValueError, "VCS identity differs"):
            self.generate(self.output)

    def test_unpinned_license_or_missing_inventory_gap_rejected(self):
        (self.material_dir / "upstream-LICENSE").write_bytes(b"other license")
        with self.assertRaisesRegex(ValueError, "Pinned upstream material mismatch"):
            self.generate(self.output)
        self.output = self.root / "second"
        data = json.loads(self.inventory.read_text())
        data["packages"][0]["manualReview"] = []
        self.inventory.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "Expected unresolved"):
            self.generate(self.output)
