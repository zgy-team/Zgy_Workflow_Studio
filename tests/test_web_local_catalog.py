"""Offline resource listing/selection on real signed temporary bundles."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow_studio.runtime import web_candidate, web_release, web_local_catalog
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend")
class LocalResourceCatalogTests(unittest.TestCase):
    core = "0.1.60-dev"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / "cache"
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.config = SignedResourceConfig(self.cache, self.public)

    def bundle(self, version, *, core=None, prepare=True):
        root = self.root / ("dist-" + version)
        (root / "assets").mkdir(parents=True)
        (root / "assets/app.js").write_bytes(b"/* fixture */")
        core = core or self.core
        (root / "index.html").write_text('<html><head>'
            '<meta name="studio-product-version" content="'+core+'">'
            '<meta name="studio-resource-version" content="'+version+'">'
            '<meta name="studio-ui-kit-version" content="1.18.2">'
            '<meta name="studio-ui-kit-commit" content="'+"a"*40+'">'
            '<script src="./assets/app.js"></script></head><body>Fixture</body></html>', encoding="utf8")
        raw, archive = web_release.build(root, version, "1.18.2", "b"*40,
                                         core_version=core, kit_commit="a"*40)
        opts = dict(cache_root=self.cache, expected_version=version, trusted_public_key=self.public)
        web_candidate.stage_signed_candidate(raw, archive, self.key.sign(raw), **opts)
        if prepare:
            web_candidate.prepare_signed_candidate(**opts)
        return web_release.digest(raw)

    def listing(self):
        with patch("socket.socket.connect", side_effect=AssertionError("no network")), \
                patch("os.replace", side_effect=AssertionError("no writes")):
            return web_local_catalog.list_prepared_resources(self.config, core_version=self.core)

    def choose(self, version, digest):
        return web_local_catalog.select_local_resource(self.config, resource_version=version,
                manifest_sha256=digest, core_version=self.core)

    def test_empty_and_numeric_order_no_implicit_selection(self):
        self.assertEqual(self.listing(), dict(state="checked", entries=[], truncated=False))
        self.assertFalse(self.cache.exists())
        first = self.bundle("web-1")
        self.bundle("web-10")
        self.bundle("web-2", core="0.1.58-dev")
        self.bundle("web-99", prepare=False)
        value = self.listing()
        self.assertEqual([row["version"] for row in value["entries"]], ["web-10", "web-2", "web-1"])
        self.assertEqual([row["state"] for row in value["entries"]],
                         ["verified_compatible_local", "verified_incompatible_core", "verified_compatible_local"])
        self.assertFalse((self.cache / "selection").exists())
        self.assertEqual(self.choose("web-1", first)["manifestSha256"], first)
        pending = self.cache / "selection/pending.json"
        before = pending.read_bytes()
        with self.assertRaises(ValueError):
            self.choose("web-2", value["entries"][1]["manifestSha256"])
        self.assertEqual(pending.read_bytes(), before)

    def test_corruption_and_bad_pending_are_not_overwritten(self):
        first = self.bundle("web-1")
        second = self.bundle("web-2")
        self.choose("web-1", first)
        (self.cache / "prepared/web-2" / second / "assets/app.js").write_bytes(b"changed")
        (self.cache / "prepared/web-3").mkdir()
        result = self.listing()
        for row in result["entries"][:2]:
            self.assertEqual(row, dict(version=row["version"], state="local_unverified", prepared=False))
        pending = self.cache / "selection/pending.json"
        before = pending.read_bytes()
        with self.assertRaises(ValueError):
            self.choose("web-2", second)
        self.assertEqual(pending.read_bytes(), before)
        pending.write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            self.choose("web-1", first)
        self.assertEqual(pending.read_bytes(), b"damaged")

    def test_listing_caps_and_explicit_verifier(self):
        self.bundle("web-1")
        root = self.cache / "prepared"
        for number in range(2, 10):
            (root / ("web-%d" % number)).mkdir()
        self.assertTrue(self.listing()["truncated"])
        self.assertEqual(len(self.listing()["entries"]), 8)
        for number in range(120):
            (root / (".prepare-%d" % number)).mkdir()
        self.assertEqual(self.listing(), dict(state="catalog_over_limit", entries=[], truncated=True))
        for item in root.glob(".prepare-*"):
            item.rmdir()
        for number in range(2, 10):
            (root / ("web-%d" % number)).rmdir()
        calls = []
        def exchange(raw, sig):
            calls.append(hashlib.sha256(raw).hexdigest())
            return dict(manifestSha256=calls[-1], verified=False)
        self.config = SignedResourceConfig(self.cache, self.public,
            verifier=web_candidate.NativeManifestVerifier(self.public, exchange))
        self.assertEqual(self.listing()["entries"], [dict(version="web-1", state="local_unverified", prepared=False)])
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
