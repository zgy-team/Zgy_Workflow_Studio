"""Independent resource identity; real generated development signatures only."""
import json
from pathlib import Path
import tempfile
import unittest

from workflow_studio.runtime import web_release, web_candidate, web_selection, web_update_status
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig, load_selected_snapshot
from tools.build_web_release import build_resource_archive, verify_build_identity

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend unavailable")
class IndependentResourceRevisionTests(unittest.TestCase):
    core = "0.1.55-dev"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = self.root / "cache"
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(serialization.Encoding.Raw,
                                                         serialization.PublicFormat.Raw)
        self.config = SignedResourceConfig(self.cache, self.public)
        self.draft = self.root / "user-draft.json"
        self.draft.write_bytes(b"workflow draft must stay byte-identical")
        self.addCleanup(lambda: self.assertEqual(self.draft.read_bytes(), b"workflow draft must stay byte-identical"))

    def build(self, version, kit_version="1.18.2", kit_commit="a"*40, core=None):
        core = core or self.core
        dist = self.root / ("dist-" + version)
        dist.mkdir()
        (dist / "assets").mkdir()
        (dist / "assets" / "app.js").write_bytes(("/* " + kit_version + " */").encode())
        # Real build metadata, no executable side effects.
        source = ('<html><head><meta name="studio-product-version" content="' + core +
                  '"><meta name="studio-ui-kit-version" content="' + kit_version +
                  '"><meta name="studio-ui-kit-commit" content="' + kit_commit +
                  '"><meta name="studio-resource-version" content="' + version +
                  '"><script src="./assets/app.js"></script></head><body>Fixture</body></html>')
        index = dist / "index.html"
        index.write_text(source, encoding="utf8")
        manifest, archive = build_resource_archive(dist, resource_version=version,
            core_version=core, kit={"version": kit_version, "commit": kit_commit},
            commit="b"*40)
        self.assertEqual(index.read_text(encoding="utf8"), source)
        return manifest, archive

    def stage(self, version, manifest, archive):
        opts = dict(cache_root=self.cache, expected_version=version, trusted_public_key=self.public)
        web_candidate.stage_signed_candidate(manifest, archive, self.key.sign(manifest), **opts)
        return web_candidate.prepare_signed_candidate(**opts)

    def select(self, version, manifest, **override):
        opts = dict(cache_root=self.cache, expected_version=version, trusted_public_key=self.public,
                    expected_manifest_sha256=web_release.digest(manifest), expected_core_version=self.core)
        opts.update(override)
        return web_selection.select_prepared_version(**opts)

    def test_two_independent_resources_same_core_and_explicit_rollback(self):
        first = self.build("web-1")
        second = self.build("web-2", kit_version="1.18.3", kit_commit="c"*40)
        first_path = self.stage("web-1", *first)
        second_path = self.stage("web-2", *second)
        self.assertNotEqual(first_path, second_path)
        for revision, pair, kit_version, kit_commit in [
            ("web-1", first, "1.18.2", "a"*40),
            ("web-2", second, "1.18.3", "c"*40),
            ("web-1", first, "1.18.2", "a"*40)
        ]:
            chosen = self.select(revision, pair[0])
            self.assertEqual(chosen, dict(version=revision, coreVersion=self.core, kitVersion=kit_version,
                                     kitCommit=kit_commit, nativeApi=1,
                                     manifestSha256=web_release.digest(pair[0])))
            status = web_update_status.inspect_selected_update(
                cache_root=self.cache, core_version=self.core, trusted_public_key=self.public)
            self.assertEqual(status["state"], "verified_pending")
            self.assertEqual(status["selection"], chosen)
            snapshot = load_selected_snapshot(self.config, core_version=self.core)
            self.assertEqual((snapshot.version, snapshot.resource_version, snapshot.kit_version, snapshot.kit_commit),
                             (self.core, revision, kit_version, kit_commit))
            self.assertEqual(snapshot.files["assets/app.js"], ("/* " + kit_version + " */").encode())
            self.assertIn(('content="' + revision + '"').encode(), snapshot.files["index.html"])
        self.assertEqual({p.name for p in (self.cache / "candidates").iterdir()}, {"web-1", "web-2"})
        first_bytes = first_path.joinpath("assets/app.js").read_bytes()
        altered = self.build_altered_manifest(first[0], kit_commit="d"*40)
        with self.assertRaises(ValueError):
            self.stage("web-1", altered, first[1])
        self.assertEqual(first_path.joinpath("assets/app.js").read_bytes(), first_bytes)
        self.assertTrue(second_path.exists())

    @staticmethod
    def build_altered_manifest(manifest, **changes):
        m = json.loads(manifest)
        m.update(changes)
        return web_release.canonical(m)

    def test_same_revision_different_kit_and_wrong_core_rejected(self):
        first = self.build("web-1")
        self.stage("web-1", *first)
        other = self.build("web-2", core="0.1.54-dev")
        self.stage("web-2", *other)
        self.select("web-1", first[0])
        pending = self.cache / "selection/pending.json"
        before = pending.read_bytes()
        for opts in [dict(expected_core_version=None), dict(expected_core_version="0.1.54-dev"),
                     dict(expected_core_version="web-1")]:
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                self.select("web-1", first[0], **opts)
        with self.assertRaises(ValueError):
            self.select("web-2", other[0])
        self.assertEqual(pending.read_bytes(), before)
        self.assertEqual(web_update_status.inspect_selected_update(cache_root=self.cache,
            core_version="0.1.54-dev", trusted_public_key=self.public)["state"], "core_mismatch")
        with self.assertRaises(ValueError):
            load_selected_snapshot(self.config, core_version="0.1.54-dev")
        # A valid independently signed artifact may not reuse a version ID for
        # different authenticated payload, even for the same core.
        self.root.joinpath("dist-web-1").rename(self.root / "first-staging-source")
        conflict = self.build("web-1", kit_version="1.18.4", kit_commit="d"*40)
        with self.assertRaises(ValueError):
            self.stage("web-1", *conflict)
        self.assertEqual(pending.read_bytes(), before)

    def test_signed_false_build_identity_pointer_and_cache_damage_fail_closed(self):
        first = self.build("web-1")
        path = self.stage("web-1", *first)
        self.select("web-1", first[0])
        pending = self.cache / "selection/pending.json"
        old = pending.read_bytes()
        for change in [dict(core_version="0.1.54-dev"), dict(kit_version="1.18.3"),
                       dict(kit_commit="c"*40), dict(version="web-2", archive="studio-web-web-2.zip"),
                       dict(native_api=2)]:
            altered = self.build_altered_manifest(first[0], **change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                web_candidate.stage_signed_candidate(altered, first[1], self.key.sign(altered),
                    expected_version=change.get("version", "web-1"), trusted_public_key=self.public,
                    cache_root=self.cache)
        data = json.loads(old)
        for forged in [dict(data, kitVersion="1.18.9"), dict(data, kitCommit="c"*40),
                       dict(data, coreVersion="0.1.54-dev"), dict(data, version="web-9"),
                       dict(schema=1, version="web-1", nativeApi=1, manifestSha256=data["manifestSha256"])]:
            pending.write_bytes(web_release.canonical(forged))
            with self.assertRaises((ValueError, FileNotFoundError)):
                load_selected_snapshot(self.config, core_version=self.core)
        pending.write_bytes(old)
        snapshot = load_selected_snapshot(self.config, core_version=self.core)
        (path / "assets/app.js").write_bytes(b"incompatible content")
        self.assertEqual(snapshot.files["assets/app.js"], b"/* 1.18.2 */")
        with self.assertRaises(ValueError):
            load_selected_snapshot(self.config, core_version=self.core)
        self.assertEqual(pending.read_bytes(), old)
        status = web_update_status.inspect_selected_update(cache_root=self.cache, core_version=self.core,
                                                           trusted_public_key=self.public)
        self.assertEqual(status["state"], "selection_unverified")


    def test_packager_rejects_unversioned_or_mislabeled_dist(self):
        self.build("web-1")
        dist = self.root / "dist-web-1"
        index = dist / "index.html"
        kit = {"version": "1.18.2", "commit": "a"*40}
        original = index.read_text(encoding="utf8")
        for requested in ("web-2", "web-1\n", "0.1.55-dev"):
            with self.subTest(requested=requested), self.assertRaises(ValueError):
                build_resource_archive(dist, resource_version=requested,
                    core_version=self.core, kit=kit, commit="b"*40)
        with self.assertRaises(ValueError):
            verify_build_identity(index, self.core, kit)
        self.assertEqual(index.read_text(encoding="utf8"), original)
        index.write_text(original.replace('<meta name="studio-resource-version" content="web-1">', ""),
                         encoding="utf8")
        with self.assertRaises(ValueError):
            build_resource_archive(dist, resource_version="web-1",
                core_version=self.core, kit=kit, commit="b"*40)
