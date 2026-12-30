"""Project-mode update status must never treat component releases as installed."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow_studio.runtime import web_candidate, web_release, web_selection, web_update_status


class UpdateStatusTests(unittest.TestCase):
    version = "0.1.52-dev"

    def inspect(self, cache, key=None, **overrides):
        options = dict(cache_root=cache, core_version=self.version, trusted_public_key=key)
        options.update(overrides)
        return web_update_status.inspect_selected_update(**options)

    def test_no_trust_and_empty_cache_do_not_touch_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "absent"
            with patch.object(web_update_status, "read_selected_version", side_effect=AssertionError):
                self.assertEqual(self.inspect(cache), {"coreVersion": self.version,
                                 "state": "publisher_unconfigured", "selection": None})
            self.assertEqual(self.inspect(cache, b"x" * 32)["state"], "no_selection")
            self.assertFalse(cache.exists())
            with self.assertRaises(ValueError):
                self.inspect(cache, b"")
            with self.assertRaises(ValueError):
                self.inspect(cache, None, core_version="latest")
            with self.assertRaises(ValueError):
                self.inspect(cache, None, native_api=True)

    def test_io_failure_unknown_not_absent_and_no_path_disclosure(self):
        with patch.object(web_update_status, "read_selected_version",
                          side_effect=PermissionError("private mount")):
            result = self.inspect(None, b"x" * 32)
        self.assertEqual(result["state"], "verification_unavailable")
        self.assertIsNone(result["selection"])
        self.assertNotIn("private mount", str(result))

    def test_real_signed_round_trip_mismatch_and_tampering(self):
        try:
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        except ImportError:
            self.skipTest("optional Ed25519 backend unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, cache = root / "assets-src", root / "cache"
            src.mkdir()
            (src / "assets").mkdir()
            (src / "assets" / "fixture.js").write_bytes(b"/* inert */")
            (src / "index.html").write_bytes(b"<main>fixture</main>")
            manifest, archive = web_release.build(src, self.version, "1.16.0", "c" * 40)
            key = Ed25519PrivateKey.generate()
            public = key.public_key().public_bytes(serialization.Encoding.Raw,
                                                   serialization.PublicFormat.Raw)
            args = dict(cache_root=cache, expected_version=self.version,
                        trusted_public_key=public)
            web_candidate.stage_signed_candidate(manifest, archive, key.sign(manifest), **args)
            prepared = web_candidate.prepare_signed_candidate(**args)
            chosen = web_selection.select_prepared_version(
                expected_manifest_sha256=hashlib.sha256(manifest).hexdigest(), **args)
            pointer = cache / "selection" / "pending.json"
            original = pointer.read_bytes()
            with patch("os.replace", side_effect=AssertionError), \
                    patch("socket.socket.connect", side_effect=AssertionError), \
                    patch("subprocess.Popen", side_effect=AssertionError):
                self.assertEqual(self.inspect(cache, public),
                                 {"state": "verified_pending", "selection": chosen,
                                  "coreVersion": self.version})
                self.assertEqual(self.inspect(cache, public, core_version="0.1.51-dev")["state"],
                                 "core_mismatch")
                (prepared / "index.html").write_bytes(b"not signed")
                self.assertEqual(self.inspect(cache, public)["state"], "selection_unverified")
                (prepared / "index.html").unlink()
                self.assertIsNone(self.inspect(cache, public)["selection"])
                self.assertEqual(pointer.read_bytes(), original)
