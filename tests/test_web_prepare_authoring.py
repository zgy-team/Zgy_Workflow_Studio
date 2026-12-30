"""本地资源准备的独立契约；只用临时发布者和合成数据。"""
import errno
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None

from workflow_studio.runtime import web_candidate as candidate, web_release


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend not installed")
class PreparedResourceTests(unittest.TestCase):
    version = "0.1.43-dev"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "dist"
        self.cache = self.root / "cache"
        self.saved = self.root / "draft.json"
        self.saved.write_bytes(b"existing user data")
        self.files = {"index.html": b"<main>fixture</main>", "assets/test.js": b"/* inert */",
                      "assets/style.css": b"main { color: black; }"}
        for name, content in self.files.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.manifest, self.archive = self.build()
        self.staged = candidate.stage_signed_candidate(
            self.manifest, self.archive, self.key.sign(self.manifest),
            trusted_public_key=self.public, expected_version=self.version, cache_root=self.cache)
        self.expected = self.cache / "prepared" / self.version / hashlib.sha256(self.manifest).hexdigest()

    def build(self):
        return web_release.build(self.source, self.version, "1.13.5", "d" * 40)

    def prepare(self, **opts):
        args = dict(trusted_public_key=self.public, expected_version=self.version, cache_root=self.cache)
        args.update(opts)
        return candidate.prepare_signed_candidate(**args)

    def unchanged(self):
        self.assertEqual(b"existing user data", self.saved.read_bytes())

    def test_prepare_exact_assets_offline_and_repeat(self):
        with patch.object(socket.socket, "connect", side_effect=AssertionError("unexpected network")):
            for _ in range(2):
                self.assertEqual(self.expected, self.prepare())
        self.assertEqual(self.files, {p.relative_to(self.expected).as_posix(): p.read_bytes()
                                    for p in self.expected.rglob("*") if p.is_file()})
        self.assertEqual({"candidates", "prepared"}, {p.name for p in self.cache.iterdir()})
        self.unchanged()

    def test_reverifies_candidate_even_when_prepared_exists(self):
        self.prepare()
        for name in ("manifest.json", "manifest.sig", "bundle.zip"):
            with self.subTest(name=name):
                part = self.staged / name
                original = part.read_bytes()
                part.write_bytes(original[:-1])
                try:
                    with self.assertRaises((ValueError, OSError)):
                        self.prepare()
                finally:
                    part.write_bytes(original)
        self.assertEqual(self.files["index.html"], (self.expected / "index.html").read_bytes())
        self.unchanged()

    def test_pin_native_api_and_version_checked_on_every_call(self):
        self.prepare()
        other = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        for opt in ({"trusted_public_key": other}, {"native_api": 2},
                    {"expected_version": "0.1.99-dev"}, {"expected_version": "../0.1.43-dev"}):
            with self.subTest(options=list(opt)), self.assertRaises((ValueError, OSError)):
                self.prepare(**opt)
        self.unchanged()

    def test_new_signed_same_version_refuses_overwrite(self):
        self.prepare()
        (self.source / "index.html").write_bytes(b"new same-version build")
        manifest, archive = self.build()
        for name, data in (("manifest.json", manifest), ("bundle.zip", archive),
                           ("manifest.sig", self.key.sign(manifest))):
            (self.staged / name).write_bytes(data)
        with self.assertRaises((ValueError, OSError)):
            self.prepare()
        self.assertEqual([self.expected], list(self.expected.parent.iterdir()))
        self.assertEqual(self.files["index.html"], (self.expected / "index.html").read_bytes())

    def test_unknown_prepared_entry_not_deleted_or_repaired(self):
        self.prepare()
        extra = self.expected / "assets" / "extra.js"
        extra.write_bytes(b"unexpected")
        with self.assertRaises((ValueError, OSError)):
            self.prepare()
        self.assertEqual(b"unexpected", extra.read_bytes())
        extra.unlink()
        asset = self.expected / "index.html"
        altered = b"X" * len(self.files["index.html"])
        asset.write_bytes(altered)
        with self.assertRaises((ValueError, OSError)):
            self.prepare()
        self.assertEqual(altered, asset.read_bytes())

    def test_resigned_manifest_with_invalid_asset_name_rejected(self):
        manifest = json.loads(self.manifest)
        manifest["files"][0]["path"] = "../unlisted"
        raw = web_release.canonical(manifest)
        (self.staged / "manifest.json").write_bytes(raw)
        (self.staged / "manifest.sig").write_bytes(self.key.sign(raw))
        with self.assertRaises((ValueError, OSError)):
            self.prepare()
        self.assertFalse(self.expected.parent.exists())
        self.unchanged()

    def test_linked_asset_fails_even_with_correct_bytes(self):
        self.prepare()
        asset = self.expected / "index.html"
        same_bytes = self.source / "index.html"
        asset.unlink()
        try:
            asset.symlink_to(same_bytes)
        except (NotImplementedError, OSError):
            self.skipTest("file symlinks unavailable")
        with self.assertRaises((ValueError, OSError)):
            self.prepare()
        self.assertTrue(asset.is_symlink())
        self.assertEqual(self.files["index.html"], same_bytes.read_bytes())

    def test_unexpected_candidate_entry_not_consumed(self):
        extra = self.staged / "notes"
        extra.write_bytes(b"unlisted candidate metadata")
        with self.assertRaises((ValueError, OSError)):
            self.prepare()
        self.assertFalse(self.expected.exists())
        self.assertTrue(extra.is_file())

    def test_interrupted_resource_write_leaves_retry_possible(self):
        root = self.cache / "prepared"
        real = os.fsync
        def refuse(fd):
            raise OSError(errno.ENOSPC, "simulated volume full")
        with patch.object(os, "fsync", refuse):
            with self.assertRaises(OSError):
                self.prepare()
        self.assertFalse(self.expected.parent.exists())
        if root.exists():
            self.assertEqual([], list(root.iterdir()))
        self.assertEqual(self.archive, (self.staged / "bundle.zip").read_bytes())
        self.unchanged()
        self.assertIs(os.fsync, real)
        self.assertEqual(self.expected, self.prepare())

    def test_concurrent_preparation_returns_one_complete_result(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            paths = list(pool.map(lambda _: self.prepare(), range(8)))
        self.assertEqual([self.expected] * 8, paths)
        self.assertEqual([self.expected.parent], list((self.cache / "prepared").iterdir()))
        self.assertEqual(self.files["assets/test.js"], (self.expected / "assets/test.js").read_bytes())
        self.unchanged()


if __name__ == "__main__":
    unittest.main()
