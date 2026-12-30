"""离线选择已准备的 Web 资源；只测试本机纯数据，不启动浏览器或 DCC。"""
import hashlib
import json
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import tempfile
import unittest
from unittest.mock import patch

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None

from workflow_studio.runtime import web_candidate, web_release


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend not installed")
class WebSelectionTests(unittest.TestCase):
    first = "0.1.48-dev"
    second = "0.1.49-dev"
    third = "0.1.50-dev"

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.cache = self.root / "cache"
        self.source = self.root / "assets-src"
        self.source.mkdir()
        (self.source / "assets").mkdir()
        (self.source / "assets" / "fixture.js").write_bytes(b"/* inert data only */")
        (self.source / "index.html").write_bytes(b"<main>offline fixture only</main>")
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.user = self.root / "draft.json"
        self.user.write_bytes(b"existing workflow draft")
        self.addCleanup(lambda: self.assertEqual(self.user.read_bytes(), b"existing workflow draft"))

    def install(self, version, prepare=True):
        manifest, bundle = web_release.build(self.source, version, "1.13.5", "a" * 40)
        opts = dict(trusted_public_key=self.public, cache_root=self.cache,
                    expected_version=version)
        web_candidate.stage_signed_candidate(manifest, bundle, self.key.sign(manifest), **opts)
        if prepare:
            web_candidate.prepare_signed_candidate(**opts)
        return hashlib.sha256(manifest).hexdigest()

    def read(self, **override):
        from workflow_studio.runtime.web_selection import read_selected_version
        opts = dict(cache_root=self.cache, trusted_public_key=self.public)
        opts.update(override)
        return read_selected_version(**opts)

    def select(self, version, digest, **override):
        from workflow_studio.runtime.web_selection import select_prepared_version
        opts = dict(cache_root=self.cache, trusted_public_key=self.public,
                    expected_version=version, expected_manifest_sha256=digest)
        opts.update(override)
        return select_prepared_version(**opts)

    @staticmethod
    def selection(version, digest):
        return {"version": version, "manifestSha256": digest, "nativeApi": 1}

    @property
    def pointer(self):
        return self.cache / "selection" / "pending.json"

    def test_offline_round_trip_preference_only_and_idempotence(self):
        self.assertIsNone(self.read())
        self.assertFalse(self.cache.exists())
        first, second = self.install(self.first), self.install(self.second)
        with patch("socket.socket.connect", side_effect=AssertionError("Unexpected network")), \
                patch("subprocess.Popen", side_effect=AssertionError("Unexpected child process")):
            for version, digest in [(self.first, first), (self.second, second), (self.first, first)]:
                chosen = self.selection(version, digest)
                self.assertEqual(self.select(version, digest), chosen)
                self.assertEqual(self.read(), chosen)
                self.assertEqual(json.loads(self.pointer.read_bytes()), dict(chosen, schema=1))
            with patch("os.replace", side_effect=AssertionError("Unnecessary preference rewrite")):
                self.assertEqual(self.select(self.first, first), self.read())
        self.assertEqual({p.name for p in self.cache.iterdir()}, {"prepared", "candidates", "selection"})
        self.assertEqual([p.name for p in self.pointer.parent.iterdir()], ["pending.json"])

    def test_ineligible_version_does_not_change_current_choice(self):
        first = self.install(self.first)
        self.select(self.first, first)
        before = self.pointer.read_bytes()
        staged_only = self.install(self.second, prepare=False)
        other = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        for version, digest, overrides in [
            (self.second, staged_only, {}), (self.third, first, {}),
            (self.first, staged_only, {}), (self.first, first.upper(), {}),
            ("../" + self.first, first, {}), (self.first, first, {"native_api": 2}),
            (self.first, first, {"trusted_public_key": other})]:
            with self.subTest(version=version, overrides=tuple(overrides)):
                with self.assertRaises((ValueError, OSError)):
                    self.select(version, digest, **overrides)
                self.assertEqual(self.pointer.read_bytes(), before)
                self.assertEqual(self.read(), self.selection(self.first, first))
        self.assertFalse((self.cache / "prepared" / self.second).exists())

    def test_changed_files_or_missing_candidate_never_silently_repaired(self):
        first, second = self.install(self.first), self.install(self.second)
        self.select(self.first, first)
        before = self.pointer.read_bytes()
        filenames = [self.cache / "candidates" / self.first / "bundle.zip",
                     self.cache / "candidates" / self.first / "manifest.sig",
                     self.cache / "prepared" / self.first / first / "index.html"]
        for target in filenames:
            with self.subTest(target=target.name):
                old = target.read_bytes()
                target.write_bytes(old[:-1] + bytes([old[-1] ^ 1]))
                try:
                    with self.assertRaises((OSError, ValueError)):
                        self.read()
                    with self.assertRaises((OSError, ValueError)):
                        self.select(self.second, second)
                    self.assertEqual(self.pointer.read_bytes(), before)
                    self.assertNotEqual(target.read_bytes(), old)
                finally:
                    target.write_bytes(old)
        filenames[0].unlink()
        with self.assertRaises((OSError, ValueError)):
            self.read()
        self.assertFalse(filenames[0].exists())
        self.assertEqual(self.pointer.read_bytes(), before)

    def test_invalid_saved_records_are_not_equivalent_to_no_selection(self):
        first, second = self.install(self.first), self.install(self.second)
        self.select(self.first, first)
        valid = dict(self.selection(self.first, first), schema=1)
        for content in [b"{", b"", b"x" * 1025,
                        web_release.canonical(dict(valid, nativeApi=True)),
                        web_release.canonical(dict(valid, version=self.second)),
                        web_release.canonical(dict(valid, unsupported=True))]:
            with self.subTest(payload=content[:24]):
                self.pointer.write_bytes(content)
                with self.assertRaises((OSError, ValueError)):
                    self.read()
                with self.assertRaises((OSError, ValueError)):
                    self.select(self.second, second)
                self.assertEqual(self.pointer.read_bytes(), content)

    def test_unreadable_pending_record_is_not_absent_or_overwritten(self):
        first, second = self.install(self.first), self.install(self.second)
        self.select(self.first, first)
        before = self.pointer.read_bytes()
        real_lstat = os.lstat
        real_path_lstat = Path.lstat

        def unreadable(path, *args, **kwargs):
            if Path(path) == self.pointer:
                raise PermissionError("simulated inaccessible local record")
            return real_lstat(path, *args, **kwargs)

        def unreadable_path(path, *args, **kwargs):
            if path == self.pointer:
                raise PermissionError("simulated inaccessible local record")
            return real_path_lstat(path, *args, **kwargs)

        with patch("os.lstat", side_effect=unreadable), \
                patch.object(Path, "lstat", unreadable_path):
            with self.assertRaises(PermissionError):
                self.read()
            with self.assertRaises(PermissionError):
                self.select(self.second, second)
        self.assertEqual(self.pointer.read_bytes(), before)
        self.assertEqual(self.read(), self.selection(self.first, first))
        self.assertEqual({p.name for p in self.pointer.parent.iterdir()}, {"pending.json"})

    def test_failed_atomic_publication_preserves_original_and_cleans_scratch(self):
        first, second = self.install(self.first), self.install(self.second)
        self.select(self.first, first)
        before = self.pointer.read_bytes()
        for operation in ["os.fsync", "os.replace"]:
            with self.subTest(operation=operation):
                with patch(operation, side_effect=OSError("simulated storage error")), self.assertRaises(OSError):
                    self.select(self.second, second)
                self.assertEqual(self.pointer.read_bytes(), before)
                self.assertEqual(self.read(), self.selection(self.first, first))
                self.assertEqual({p.name for p in self.pointer.parent.iterdir()}, {"pending.json"})

    def test_racing_publications_are_complete_and_fixed_to_each_manifest(self):
        versions = [self.first, self.second, self.third]
        digests = {v: self.install(v) for v in versions}
        self.select(self.first, digests[self.first])
        writes = [self.second, self.third] * 3
        gate = Barrier(len(writes))
        def publish(version):
            gate.wait(timeout=15)
            try:
                return self.select(version, digests[version])
            except PermissionError as error:
                # On Windows an open file handle may prevent atomic replacement.
                # Only a genuine OS sharing/lock violation is an allowed failed
                # publication; every other exception remains a failing test.
                if os.name == "nt" and getattr(error, "winerror", None) in (32, 33):
                    return None
                raise
        with ThreadPoolExecutor(max_workers=len(writes)) as pool:
            results = list(pool.map(publish, writes))
        if os.name != "nt":
            self.assertEqual(results, [self.selection(v, digests[v]) for v in writes])
        completed = []
        for version, result in zip(writes, results):
            if result is not None:
                self.assertEqual(result, self.selection(version, digests[version]))
                completed.append(result)
        self.assertTrue(completed, "At least one concurrent selection must complete")
        last = self.read()
        self.assertIn(last, completed)
        self.assertEqual(json.loads(self.pointer.read_bytes()), dict(last, schema=1))
        self.assertEqual({p.name for p in self.pointer.parent.iterdir()}, {"pending.json"})
