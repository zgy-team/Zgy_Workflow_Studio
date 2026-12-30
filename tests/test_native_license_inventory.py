"""Synthetic locked archives and unpacked files; no network or compliance claims."""
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

if sys.version_info < (3, 11):
    raise unittest.SkipTest("review-only inventory requires Python 3.11+ (CI 3.12)")
from tools import native_license_inventory as inventory


class NativeLicenseInventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.checkout = self.root / "repository"
        self.checkout.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.checkout, check=True)
        subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "--allow-empty", "-qm", "fixture"], cwd=self.checkout, check=True)
        self.commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.checkout, text=True).strip()
        self.home = self.root / "cargo"
        self.cache = self.home / "registry/cache/fixture-registry"
        self.source = self.home / "registry/src/fixture-registry"
        self.cache.mkdir(parents=True)
        self.source.mkdir(parents=True)
        self.metadata = self.root / "metadata.json"
        self.tree = self.root / "tree.txt"
        self.tree.write_text("zgy-workflow-studio\n", encoding="utf8")
        self.lock = self.checkout / "Cargo.lock"
        self.output = self.root / "review"
        self.root_id = "root"
        self.packages = [dict(id=self.root_id, name="zgy-workflow-studio", version="0.1.61-dev", source=None)]
        self.nodes = [dict(id=self.root_id, deps=[])]
        self.locks = []

    def fixture(self, name, kind=None, *, proc=False, license_expr="MIT", link=False, bad_sha=False, dirty=False):
        version = "1.0.0"
        prefix = name + "-" + version
        unpacked = self.source / prefix
        unpacked.mkdir()
        text = '[package]\nname = "'+name+'"\nversion = "'+version+'"\n'
        if license_expr is not None:
            text += 'license = "'+license_expr+'"\n'
        sources = {"Cargo.toml": text.encode(), "LICENSE-MIT": b"Original fixture text\r\n", "NOTICE": b"Original notice\n"}
        archive = self.cache / (prefix + ".crate")
        with tarfile.open(archive, "w:gz") as out:
            for rel, data in sources.items():
                (unpacked / rel).write_bytes(b"different bytes" if dirty and rel == "LICENSE-MIT" else data)
                member = tarfile.TarInfo(prefix + "/" + rel)
                if link and rel == "LICENSE-MIT":
                    member.type = tarfile.SYMTYPE; member.linkname = "../outside"
                    out.addfile(member)
                else:
                    member.size = len(data);out.addfile(member,io.BytesIO(data))
        checksum = "0"*64 if bad_sha else inventory.file_sha(archive)
        self.locks.append((name,version,checksum))
        self.packages.append(dict(id=name,name=name,version=version,source=inventory.REGISTRY,
                                  manifest_path=str(unpacked/"Cargo.toml"),license=license_expr,license_file=None,
                                  targets=[dict(kind=["proc-macro" if proc else "lib"])]))
        self.nodes.append(dict(id=name,deps=[]))
        self.nodes[0]["deps"].append(dict(pkg=name,dep_kinds=[dict(kind=kind)]))

    def write_inputs(self):
        self.metadata.write_text(json.dumps(dict(packages=self.packages,resolve=dict(root=self.root_id,nodes=self.nodes))),encoding="utf8")
        self.lock.write_text("version = 3\n" + "\n".join(
            '[[package]]\nname = "'+name+'"\nversion = "'+version+'"\nsource = "'+inventory.REGISTRY+'"\nchecksum = "'+checksum+'"\n'
            for name,version,checksum in self.locks),encoding="utf8")

    def args(self):
        return self.metadata,self.tree,self.lock,self.home,self.output,self.commit

    def test_real_archive_bytes_roles_and_verify(self):
        self.fixture("runtime")
        self.fixture("compiler", "build")
        self.fixture("macro", proc=True)
        self.fixture("devonly", "dev")
        self.nodes[0]["deps"].append(dict(pkg="runtime",dep_kinds=[dict(kind="build")]))
        self.write_inputs()
        summary=inventory.generate(*self.args())
        rows={row["name"]:row for row in summary["packages"]}
        self.assertEqual(set(rows),{"runtime","compiler","macro","zgy-workflow-studio"})
        self.assertEqual(rows["runtime"]["roles"],["build","normal"])
        self.assertEqual(rows["compiler"]["roles"],["build"])
        self.assertEqual(rows["macro"]["roles"],["build"])
        self.assertFalse(summary["releaseApproved"])
        self.assertTrue(summary["reviewOnly"])
        self.assertEqual((self.output/"licenses/runtime-1.0.0/LICENSE-MIT").read_bytes(),b"Original fixture text\r\n")
        inventory.verify(*self.args())
        with self.assertRaises(FileExistsError):inventory.generate(*self.args())
        (self.output/"licenses/runtime-1.0.0/LICENSE-MIT").write_bytes(b"tamper")
        with self.assertRaises(ValueError):inventory.verify(*self.args())

    def test_gaps_stay_visible_and_bad_evidence_not_copied(self):
        self.fixture("bad-sha",bad_sha=True)
        self.fixture("dirty",dirty=True)
        self.fixture("link",link=True)
        self.fixture("missing-spdx",license_expr=None)
        self.write_inputs()
        rows={r["name"]:r for r in inventory.generate(*self.args())["packages"]}
        self.assertFalse(rows["bad-sha"]["archiveVerified"])
        self.assertEqual(rows["bad-sha"]["files"],[])
        self.assertTrue(rows["dirty"]["manualReview"])
        self.assertFalse((self.output/"licenses/dirty-1.0.0/LICENSE-MIT").exists())
        self.assertTrue(rows["link"]["manualReview"])
        self.assertEqual(rows["link"]["files"],[])
        self.assertTrue(rows["missing-spdx"]["manualReview"])
        inventory.verify(*self.args())
        (self.output/"extra.txt").write_text("not inventory",encoding="utf8")
        with self.assertRaises(ValueError):inventory.verify(*self.args())


if __name__ == "__main__":
    unittest.main()
