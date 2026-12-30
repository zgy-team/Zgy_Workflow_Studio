"""Synthetic build-event contract tests; actual Windows evidence is a separate CI job."""
import argparse
import io
import json
from pathlib import Path

import tarfile
import tempfile
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if sys.version_info < (3, 11):
    raise unittest.SkipTest("review-only evidence requires Python 3.11+ (CI 3.12)")
from tools import native_webview_loader_evidence as evidence


class WebViewLoaderEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.cargo = root / "cargo"
        self.source = self.cargo / "registry/src/index" / evidence.CRATE
        crate = self.cargo / "registry/cache/index" / (evidence.CRATE + ".crate")
        crate.parent.mkdir(parents=True)
        files = {
            "build.rs": b'\"x86_64\" => \"x64\"',
            "src/lib.rs": b'target_env = "msvc", link(name = "WebView2LoaderStatic", kind = "static")',
            ".cargo_vcs_info.json": json.dumps({"git": {"sha1": evidence.UPSTREAM_COMMIT},
                                                "path_in_vcs": "crates/bindings"}).encode(),
            evidence.LOADER: b"synthetic archive input",
        }
        with tarfile.open(crate, "w:gz") as archive:
            for name,data in files.items():
                path = self.source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                info = tarfile.TarInfo(evidence.CRATE + "/" + name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        target = root / "target"
        release = target / evidence.TARGET / "release"
        out = release / "build/binding/out"
        self.linked = out / evidence.LOADER
        self.linked.parent.mkdir(parents=True)
        self.linked.write_bytes(files[evidence.LOADER])
        exe = release / "zgy-workflow-studio.exe"
        exe.write_bytes(b"synthetic executable")
        package_id = "fixture#webview2-com-sys@" + evidence.VERSION
        metadata = root / "metadata.json"
        metadata.write_text(json.dumps({"packages": [{"name": "webview2-com-sys",
            "version": evidence.VERSION, "source": evidence.REGISTRY, "id": package_id,
            "manifest_path": str(self.source / "Cargo.toml"), "license": "MIT"}],
            "resolve": {"nodes": [{"id": package_id}]}, "target_directory": str(target)}))
        lock = root / "Cargo.lock"
        lock.write_text("[[package]]\nname='webview2-com-sys'\nversion='" + evidence.VERSION +
                        "'\nsource='" + evidence.REGISTRY + "'\nchecksum='" + evidence.sha(crate.read_bytes()) + "'\n")
        self.events = root / "build.jsonl"
        self.records = [
            {"reason": "compiler-artifact", "package_id": package_id,
             "target": {"kind": ["lib"]}, "filenames": [str(release / "libbinding.rlib")], "fresh": False},
            {"reason": "build-script-executed", "package_id": package_id,
             "out_dir": str(out), "linked_paths": ["native=" + str(out / "x64")]},
            {"reason": "compiler-artifact", "target": {"name": "zgy-workflow-studio"},
             "executable": str(exe), "features": ["custom-protocol"]},
            {"reason": "build-finished", "success": True},
        ]
        self.write_events()
        upstream = root / "update.rs"
        upstream.write_bytes(b'WEBVIEW2_VERSION: &str = "1.0.3800.47"')
        license_path = root / "LICENSE"
        license_path.write_bytes(b"synthetic bindings license")
        nuget = root / "sdk.nupkg"
        with ZipFile(nuget, "w") as sdk:
            sdk.writestr(evidence.SDK_LOADER, files[evidence.LOADER])
            sdk.writestr("LICENSE.txt", b"synthetic SDK license")
            sdk.writestr("NOTICE.txt", b"synthetic SDK notice")
            sdk.writestr("Microsoft.Web.WebView2.nuspec", b'<version>1.0.3800.47</version><license type="file">LICENSE.txt</license>')
        self.output = root / "review"
        self.output.mkdir()
        self.args = argparse.Namespace(metadata=metadata, build_events=self.events, lock=lock,
            cargo_home=self.cargo, nuget_package=nuget, upstream_update_source=upstream,
            upstream_license=license_path, output=self.output, source_commit="a" * 40)
        overrides = patch.multiple(evidence, SDK_SHA=evidence.sha(nuget.read_bytes()),
            SDK_SOURCE_SHA=evidence.sha(upstream.read_bytes()), RUST_LICENSE_SHA=evidence.sha(license_path.read_bytes()))
        overrides.start()
        self.addCleanup(overrides.stop)

    def write_events(self):
        self.events.write_text("\n".join(json.dumps(e) for e in self.records), encoding="utf-8")

    def test_original_notices_are_distinct_and_binary_not_copied(self):
        evidence.collect(self.args)
        review = self.output / "webview2-sdk"
        data = json.loads((review / "evidence.json").read_text())
        self.assertTrue(data["reviewOnly"])
        self.assertTrue(data["sdk"]["loaderExactMatch"])
        self.assertEqual((review / "LICENSE.txt").read_bytes(), b"synthetic SDK license")
        self.assertEqual((review / "upstream-RUST-LICENSE").read_bytes(), b"synthetic bindings license")
        self.assertFalse(list(review.glob("*.lib")))
        self.assertFalse(list(review.glob("*.exe")))

    def test_tampered_actual_linked_loader_rejected(self):
        self.linked.write_bytes(b"tampered loader")
        with self.assertRaisesRegex(ValueError, "Actual linked loader differs"):
            evidence.collect(self.args)
        self.assertFalse((self.output / "webview2-sdk").exists())

    def test_missing_build_script_or_wrong_target_rejected(self):
        original = self.records[:]
        self.records.pop(1)
        self.write_events()
        with self.assertRaisesRegex(ValueError, "Missing actual SDK build-script"):
            evidence.collect(self.args)
        self.records = original
        self.records[1]["out_dir"] = str(self.output)
        self.write_events()
        with self.assertRaisesRegex(ValueError, "did not target"):
            evidence.collect(self.args)


if __name__ == "__main__":
    unittest.main()
