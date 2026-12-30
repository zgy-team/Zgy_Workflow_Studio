"""开发用临时发布者验证离线暂存；不加载资源、不依赖真实发布密钥。"""
import errno
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
import warnings
import zipfile
from unittest.mock import patch

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None

from workflow_studio.runtime.web_candidate import stage_signed_candidate
from workflow_studio.runtime.web_release import build, canonical, digest


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend not installed")
class SignedStagingTests(unittest.TestCase):
    version = "0.1.42-dev"
    prior = "0.1.41-dev"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / "cache"
        self.source = self.root / "source"
        (self.source / "assets").mkdir(parents=True)
        (self.source / "index.html").write_bytes(b"<p>test only</p>")
        (self.source / "assets/test.js").write_bytes(b"/* not executed */")
        self.key = Ed25519PrivateKey.generate()
        self.trusted = self.key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.manifest, self.archive = self.bundle(self.version)
        self.signature = self.key.sign(self.manifest)

    def bundle(self, version):
        return build(self.source, version, "1.13.8", "c" * 40)

    def stage(self, manifest=None, archive=None, signature=None, **opts):
        opts.setdefault("cache_root", self.cache)
        opts.setdefault("expected_version", self.version)
        opts.setdefault("trusted_public_key", self.trusted)
        return stage_signed_candidate(
            self.manifest if manifest is None else manifest,
            self.archive if archive is None else archive,
            self.signature if signature is None else signature, **opts)

    def install_prior(self):
        manifest, archive = self.bundle(self.prior)
        return self.stage(manifest, archive, self.key.sign(manifest), expected_version=self.prior)

    @staticmethod
    def snapshot(folder):
        return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None
                for p in folder.rglob("*")}

    def test_valid_signature_stages_exact_bytes_only_and_is_idempotent(self):
        expected = self.cache / "candidates" / self.version
        self.assertEqual(expected, self.stage())
        self.assertEqual(self.snapshot(expected), {
            "bundle.zip": self.archive, "manifest.json": self.manifest, "manifest.sig": self.signature})
        before = self.snapshot(self.cache)
        self.assertEqual(expected, self.stage())
        self.assertEqual(before, self.snapshot(self.cache))
        self.assertEqual(sorted(p.name for p in self.cache.iterdir()), ["candidates"])

    def test_untrusted_missing_or_invalid_signature_and_keys(self):
        unknown = Ed25519PrivateKey.generate()
        for label, fields in [
            ("another publisher", {"signature": unknown.sign(self.manifest)}),
            ("damaged signature", {"signature": self.signature[:-1] + bytes([self.signature[-1] ^ 1])}),
            ("truncated signature", {"signature": self.signature[:-1]}),
            ("missing signature", {"signature": b""}),
            ("no trusted key", {"trusted_public_key": None}),
            ("short trusted key", {"trusted_public_key": b"x"}),
        ]:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    self.stage(**fields)
                self.assertFalse((self.cache / "candidates" / self.version).exists())

    def test_changed_bytes_do_not_validate_even_when_json_semantics_unchanged(self):
        with self.assertRaises(ValueError):
            self.stage(manifest=self.manifest + b" ")
        with self.assertRaises(ValueError):
            self.stage(archive=self.archive[:-1] + bytes([self.archive[-1] ^ 1]))
        self.assertFalse((self.cache / "candidates" / self.version).exists())

    def test_signed_manifest_is_bound_to_version_native_api_and_asset_hash(self):
        for kw in ({"expected_version": self.prior}, {"native_api": 2}):
            with self.subTest(options=kw):
                with self.assertRaises(ValueError):
                    self.stage(**kw)
        m = json.loads(self.manifest)
        m["files"][0]["sha256"] = "0" * 64
        raw = canonical(m)
        with self.assertRaises(ValueError):
            self.stage(manifest=raw, signature=self.key.sign(raw))
        self.assertFalse((self.cache / "candidates" / self.version).exists())

    def test_even_signed_manifest_must_be_canonical_with_unambiguous_keys(self):
        forms = [self.manifest + b" ",
                 b'{"native_api":1,' + self.manifest[1:]]
        for number, raw in enumerate(forms):
            with self.subTest(form=number):
                with self.assertRaises(ValueError):
                    self.stage(manifest=raw, signature=self.key.sign(raw))
                self.assertFalse(self.cache.exists())

    def test_no_crypto_backend_has_no_unsigned_fallback(self):
        with patch.dict(sys.modules, {"cryptography.exceptions": None}):
            with self.assertRaises(RuntimeError):
                self.stage()
        self.assertFalse(self.cache.exists())

    def altered_package(self, name, link=False):
        # All synthetic fixtures live entirely in memory; nothing is extracted.
        m = json.loads(self.manifest)
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(self.archive)) as original, zipfile.ZipFile(out, "w") as z:
            for item in original.infolist():
                z.writestr(item, original.read(item))
            blob = b"fixture"
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = ((stat.S_IFLNK if link else stat.S_IFREG) | 0o644) << 16
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="Duplicate name", category=UserWarning)
                z.writestr(entry, blob)
            m["files"].append({"path": name, "size": len(blob), "sha256": digest(blob)})
        archive = out.getvalue()
        m["archive_size"], m["archive_sha256"] = len(archive), digest(archive)
        manifest = canonical(m)
        return manifest, archive, self.key.sign(manifest)

    def test_correctly_signed_but_invalid_package_is_not_staged(self):
        for name, link in (("assets/test.js", False), ("assets/TEST.js", False),
                           ("../outside.js", False), ("assets/link.js", True)):
            with self.subTest(entry=name):
                with self.assertRaises(ValueError):
                    self.stage(*self.altered_package(name, link))
                self.assertFalse((self.cache / "candidates" / self.version).exists())

    def test_version_collision_keeps_previous_candidate_intact(self):
        installed = self.stage()
        before = self.snapshot(installed)
        (self.source / "index.html").write_bytes(b"<p>replacement build</p>")
        m, a = self.bundle(self.version)
        with self.assertRaises(ValueError):
            self.stage(m, a, self.key.sign(m))
        self.assertEqual(before, self.snapshot(installed))

    def test_corrupt_candidate_is_not_silently_repaired(self):
        target = self.stage()
        (target / "bundle.zip").write_bytes(b"incomplete")
        before = self.snapshot(target)
        with self.assertRaises(ValueError):
            self.stage()
        self.assertEqual(before, self.snapshot(target))

    def test_symlink_cache_directory_does_not_redirect_staging(self):
        self.cache.mkdir()
        outside = self.root / "other"
        outside.mkdir()
        try:
            (self.cache / "candidates").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable for this account")
        with self.assertRaises((ValueError, OSError)):
            self.stage()
        self.assertEqual([], list(outside.iterdir()))

    def test_interrupted_publish_retains_prior_version_and_user_files(self):
        self.install_prior()
        saved = self.root / "user" / "draft.json"
        saved.parent.mkdir()
        saved.write_bytes(b'{"node":"preserve me"}')
        before = self.snapshot(self.root)
        # Limit injected failure to publishing this specific version.
        target = self.cache / "candidates" / self.version
        attempted = []

        def interrupted(original):
            def move(src, dst, *args, **kwargs):
                if Path(dst) == target:
                    attempted.append(target)
                    raise OSError(errno.ENOSPC, "test-only interrupted publish")
                return original(src, dst, *args, **kwargs)
            return move

        # Python 3.8 pathlib caches OS accessors; inject at the actual publish call.
        with patch.object(Path, "rename", interrupted(Path.rename)):
            with self.assertRaises(OSError):
                self.stage()
        self.assertTrue(attempted)
        self.assertEqual(before, self.snapshot(self.root))
        self.assertEqual(target, self.stage())


if __name__ == "__main__":
    unittest.main()
