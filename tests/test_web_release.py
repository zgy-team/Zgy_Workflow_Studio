"""Whole-frontend release contract: deterministic bundle and strict fail-closed validation."""
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from workflow_studio.runtime.web_release import build, canonical, digest, verify
from tools.build_web_release import verify_build_identity


class WebReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "assets").mkdir()
        (self.root / "index.html").write_bytes(b"<script src='assets/index-demo.js'></script>")
        (self.root / "assets/index-demo.js").write_bytes(b"console.log('test')")
        self.manifest, self.archive = build(self.root, "0.1.29-dev", "1.13.5", "a"*40)

    def tearDown(self):
        self.temp.cleanup()

    def check(self, manifest=None, archive=None, api=1):
        manifest = self.manifest if manifest is None else manifest
        archive = self.archive if archive is None else archive
        return verify(manifest, archive, expected_manifest_sha256=digest(manifest), native_api=api)

    def test_deterministic_and_versioned(self):
        self.assertEqual((self.manifest, self.archive), build(self.root, "0.1.29-dev", "1.13.5", "a"*40))
        self.assertEqual(self.check()["native_api"], 1)

    def test_release_rejects_stale_build_identity(self):
        index = self.root / "index.html"
        version = "0.1.52-dev"
        kit = {"version": "1.16.0", "commit": "f"*40}
        valid = ('<meta name="studio-product-version" content="%s">'
                 '<meta name="studio-ui-kit-version" content="%s">'
                 '<meta name="studio-ui-kit-commit" content="%s">') % (version, kit["version"], kit["commit"])
        index.write_text(valid, encoding="utf8")
        verify_build_identity(index, version, kit)
        for bad in (valid.replace(version, "0.1.51-dev"),
                    valid.replace(kit["version"], "1.13.5"),
                    valid.replace(kit["commit"], "a"*40),
                    valid + '<meta name="studio-product-version" content="0.1.52-dev">',
                    valid.replace('name="studio-product-version"', 'name="studio-product-version" name="other"'),
                    "<html></html>"):
            with self.subTest(html=bad):
                index.write_text(bad, encoding="utf8")
                with self.assertRaises(ValueError):
                    verify_build_identity(index, version, kit)

    def test_untrusted_manifest_and_incompatible_api(self):
        with self.assertRaises(ValueError):
            verify(self.manifest, self.archive, expected_manifest_sha256="b"*64)
        with self.assertRaises(ValueError):
            self.check(api=2)

    def test_modified_archive_and_file_hash(self):
        with self.assertRaises(ValueError):
            self.check(archive=self.archive+b"x")
        m = json.loads(self.manifest)
        m["files"][0]["sha256"] = "0"*64
        with self.assertRaises(ValueError):
            self.check(manifest=canonical(m))

    def test_reject_extraneous_and_traversal(self):
        for bad in ("../config.json", "assets/../../escape.js", "assets/extra.exe", "assets/INDEX-demo.js"):
            with self.subTest(path=bad):
                m = json.loads(self.manifest)
                stream = io.BytesIO()
                with zipfile.ZipFile(io.BytesIO(self.archive)) as original, zipfile.ZipFile(stream, "w") as changed:
                    for item in original.infolist():
                        changed.writestr(item, original.read(item))
                    changed.writestr(bad, b"x")
                archive = stream.getvalue()
                m["archive_size"] = len(archive)
                m["archive_sha256"] = digest(archive)
                with self.assertRaises(ValueError):
                    self.check(manifest=canonical(m), archive=archive)

    def test_unknown_build_file_and_bad_version(self):
        (self.root / "secret.txt").write_text("not for release")
        with self.assertRaises(ValueError):
            build(self.root, "0.1.29-dev", "1.13.5", "a"*40)


if __name__ == "__main__":
    unittest.main()
