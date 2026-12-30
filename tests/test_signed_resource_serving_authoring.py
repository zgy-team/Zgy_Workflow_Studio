"""Signed inert fixture through actual localhost serving; no production trust."""
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError

from launch_web_studio import server_for
from workflow_studio.runtime import web_candidate, web_release, web_selection
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig
from workflow_studio.version import __version__

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend")
class SignedResourceServingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / "cache"
        self.project = self.root / "project"
        self.source = self.root / "source"
        for folder in (self.project, self.source):
            (folder / "assets").mkdir(parents=True)
        (self.project / "index.html").write_bytes(b"<html><head></head><body>original</body></html>")
        (self.project / "assets" / "original.js").write_bytes(b"/* original */")
        (self.source / "assets" / "fixture.js").write_bytes(b"/* selected inert fixture */")
        self.key = Ed25519PrivateKey.generate()
        self.config = SignedResourceConfig(self.cache, self.key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw))
        self.html = ('<!doctype html><html><head>'
                     '<meta name="studio-product-version" content="' + __version__ + '">'
                     '<meta name="studio-ui-kit-version" content="1.16.0">'
                     '<meta name="studio-ui-kit-commit" content="' + "a"*40 + '">'
                     '</head><body>selected</body></html>').encode()

    def select(self, html=None, version=__version__):
        (self.source / "index.html").write_bytes(self.html if html is None else html)
        manifest, archive = web_release.build(self.source, version, "1.16.0", "b"*40)
        opts = dict(cache_root=self.cache, trusted_public_key=self.config.public_key,
                    expected_version=version)
        web_candidate.stage_signed_candidate(manifest, archive, self.key.sign(manifest), **opts)
        self.prepared = web_candidate.prepare_signed_candidate(**opts)
        web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(manifest), **opts)
        self.pointer = self.cache / "selection" / "pending.json"
        self.raw_pointer = self.pointer.read_bytes()

    def start(self):
        server = server_for(self.project, self.root / "drafts", native_project=True,
                            signed_resources=self.config)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        def close():
            server.shutdown()
            thread.join()
            server.server_close()
        self.addCleanup(close)
        return server

    def read(self, server, path="/"):
        with urlopen("http://127.0.0.1:" + str(server.server_port) + path, timeout=3) as response:
            return response.read()

    def test_verified_bytes_and_no_mixed_routes(self):
        self.select()
        server = self.start()
        self.assertEqual(server.resource_status, "verified_snapshot")
        self.assertIn(b"selected", self.read(server))
        self.assertIn(b'studio-core-version', self.read(server))
        self.assertIn(b'studio-session', self.read(server))
        # Subsequent prepared cache corruption cannot change the frozen bytes.
        (self.prepared / "assets" / "fixture.js").write_bytes(b"modified after load")
        self.assertEqual(self.read(server, "/assets/fixture.js"), b"/* selected inert fixture */")
        with self.assertRaises(HTTPError) as failure:
            self.read(server, "/assets/original.js")
        self.assertEqual(failure.exception.code, 404)
        self.assertEqual(self.pointer.read_bytes(), self.raw_pointer)

    def test_selected_page_uses_original_session_contract(self):
        import json
        import re
        self.select()
        server = self.start()
        origin = "http://127.0.0.1:" + str(server.server_port)
        token = re.search(rb'name="studio-session" content="([0-9a-f]{64})"', self.read(server))[1].decode()
        body = json.dumps(dict(api=1, action="load", workspace="maya-fbx")).encode()
        def post(path, headers):
            return urlopen(Request(origin+path, data=body,
                headers=dict({"Content-Type": "application/json"}, **headers)), timeout=3)
        with post("/api/authoring", {"Origin": origin, "X-Studio-Session": token}) as response:
            self.assertEqual(json.load(response)["api"], 1)
        for path, headers, status in [
            ("/api/authoring", {"Origin": origin}, 403),
            ("/api/authoring", {"Origin": origin, "X-Studio-Session": "wrong"}, 403),
            ("/api/authoring", {"Origin": "https://example.invalid", "X-Studio-Session": token}, 403),
            ("/api/execution", {"Origin": origin, "X-Studio-Session": token}, 404),
        ]:
            with self.subTest(path=path, status=status), self.assertRaises(HTTPError) as failure:
                post(path, headers)
            self.assertEqual(failure.exception.code, status)
        for path in ["/assets/original.js", "/assets/unlisted.js",
                     "/assets/%66ixture.js", "/assets/fixture.js?x=1"]:
            with self.assertRaises(HTTPError) as failure:
                self.read(server, path)
            self.assertEqual(failure.exception.code, 404)

    def test_corruption_falls_back_before_start(self):
        self.select()
        (self.prepared / "assets" / "fixture.js").write_bytes(b"corrupt")
        server = self.start()
        self.assertEqual(server.resource_status, "selection_unavailable")
        self.assertIn(b"original", self.read(server))
        self.assertEqual(self.read(server, "/assets/original.js"), b"/* original */")
        self.assertEqual(self.pointer.read_bytes(), self.raw_pointer)

    def test_signed_mismatched_kit_identity_falls_back(self):
        self.select(self.html.replace(b'1.16.0', b'1.17.0'))
        self.assertEqual(self.start().resource_status, "selection_unavailable")

    def test_signed_unexpected_session_identity_falls_back(self):
        self.select(self.html.replace(b'</head>', b'<meta name="studio-session" content="invalid"></head>'))
        self.assertEqual(self.start().resource_status, "selection_unavailable")

    def test_signed_duplicate_product_identity_falls_back(self):
        self.select(self.html.replace(b'</head>',
            ('<meta name="studio-product-version" content="' + __version__ + '"></head>').encode()))
        self.assertEqual(self.start().resource_status, "selection_unavailable")

    def test_incompatible_native_api_falls_back(self):
        self.select()
        self.config = SignedResourceConfig(self.cache, self.config.public_key, 2)
        self.assertEqual(self.start().resource_status, "selection_unavailable")

    def test_signed_wrong_core_falls_back(self):
        self.select(version="0.1.1-dev")
        self.assertEqual(self.start().resource_status, "selection_unavailable")

    def test_real_project_dist_signed_snapshot(self):
        import json
        from launch_web_studio import DIST
        kit = json.loads((DIST.parent / "kit-lock.json").read_text(encoding="utf8"))
        manifest, archive = web_release.build(DIST, __version__, kit["version"], "b"*40)
        opts = dict(cache_root=self.cache, trusted_public_key=self.config.public_key,
                    expected_version=__version__)
        web_candidate.stage_signed_candidate(manifest, archive, self.key.sign(manifest), **opts)
        web_candidate.prepare_signed_candidate(**opts)
        web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(manifest), **opts)
        server = self.start()
        self.assertEqual(server.resource_status, "verified_snapshot")
        self.assertIn(('<meta name="studio-ui-kit-version" content="'+kit["version"]+'">').encode(), self.read(server))
        for row in json.loads(manifest)["files"]:
            if row["path"] == "index.html":
                continue  # session metadata is injected after signature verification
            self.assertEqual(web_release.digest(self.read(server, "/" + row["path"])), row["sha256"])

    def test_no_selection_and_no_cache_creation(self):
        server = self.start()
        self.assertEqual(server.resource_status, "no_selection")
        self.assertIn(b"original", self.read(server))
        self.assertFalse(self.cache.exists())

    def test_no_trust_from_browser_or_normal_preview(self):
        with self.assertRaises(ValueError):
            server_for(self.project, signed_resources=self.config)
