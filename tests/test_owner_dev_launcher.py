"""Offline tests of the fixed local developer launcher gate and recovery."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

if sys.version_info < (3, 11):
    raise unittest.SkipTest("Developer source launcher requires Python 3.11+")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import owner_dev_launcher as launcher


class DeveloperLauncherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for path in launcher.SOURCE_FILES:
            self.write(path, b"fixed source")
        for folder in launcher.SOURCE_DIRS:
            self.write(folder + "/fixture.py", b"fixed source")
        self.core = "0.1.1-dev"
        self.write("workflow_studio/version.py", b'__version__ = "0.1.1-dev"')
        self.write(launcher.NATIVE + "/Cargo.toml", b'[package]\nversion="0.1.1-dev"\n')
        self.write_json(launcher.NATIVE + "/tauri.conf.json", {"version": self.core})
        self.write_json(launcher.WEB + "/package.json", {"version": self.core})
        self.write_json(launcher.WEB + "/package-lock.json", {"version": self.core, "packages": {"": {"version": self.core}}})
        self.write_json(launcher.WEB + "/src/snapshot.json", {"productVersion": self.core})
        self.write(launcher.WEB + "/kit-lock.json", (ROOT / launcher.WEB / "kit-lock.json").read_bytes())
        self.write(launcher.FIXED, self.pe())
        self.write(launcher.WEB + "/dist/index.html", b"ordinary")
        self.write("config/workflow_studio/private.json", b"user config untouched")
        self.write(launcher.MARKER, launcher.MARK)
        self.write(launcher.EXE, self.pe())
        self.bundle(launcher.DEV_DIST)
        self.save_identity()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, data):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def write_json(self, path, value):
        self.write(path, json.dumps(value).encode())

    def pe(self, machine=0x8664):
        data = bytearray(128)
        data[:2] = b"MZ"
        struct.pack_into("<I", data, 60, 64)
        data[64:68] = b"PE\0\0"
        struct.pack_into("<H", data, 68, machine)
        struct.pack_into("<H", data, 88, 0x20B)
        return bytes(data)

    def bundle(self, path):
        kit = launcher.kit_identity(self.root)
        tags = "".join(f'<meta name="{k}" content="{v}">' for k, v in
                       (("studio-product-version", self.core), ("studio-ui-kit-version", kit["version"]),
                        ("studio-ui-kit-commit", kit["commit"]), ("studio-owner-dev", "enabled")))
        self.write(path + "/index.html", (tags + '<script src="./assets/a.js"></script><link rel="stylesheet" href="./assets/a.css">').encode())
        self.write(path + "/assets/a.js", launcher.HOOK)
        self.write(path + "/assets/a.css", b"body{}")
        self.write(path + "/UI-KIT-LICENSE.txt", b"kit license")
        self.write(path + "/VUE-LICENSE.txt", b"vue license")

    def save_identity(self):
        meta = launcher.record(self.root, False)
        self.write_json(launcher.IDENTITY, meta)
        return meta

    def test_verify_is_local_read_only_and_rejects_stale_source(self):
        before = launcher.ordinary_proof(self.root)
        config = (self.root / "config/workflow_studio/private.json").read_bytes()
        meta = (self.root / launcher.IDENTITY).read_bytes()
        with patch.object(launcher.subprocess, "run", side_effect=AssertionError("not allowed")), \
                patch.object(launcher.subprocess, "check_output", side_effect=AssertionError("not allowed")):
            self.assertEqual(launcher.verify(self.root, False)["core"], self.core)
            self.write("workflow_studio/fixture.py", b"changed source")
            with self.assertRaises(launcher.LaunchError):
                launcher.verify(self.root, False)
        self.assertEqual((self.root / launcher.IDENTITY).read_bytes(), meta)
        self.assertEqual(launcher.ordinary_proof(self.root), before)
        self.assertEqual((self.root / "config/workflow_studio/private.json").read_bytes(), config)

    def test_resource_binary_version_marker_and_ci_profile_checks(self):
        self.assertEqual(launcher.verify(self.root, False)["compiled"]["profile"], "developer")
        with self.assertRaises(launcher.LaunchError):
            launcher.verify(self.root, True)
        self.write(launcher.EXE, self.pe(0x14C))
        with self.assertRaises(launcher.LaunchError):
            launcher.verify(self.root, False)
        self.write(launcher.EXE, self.pe())
        self.write(launcher.DEV_DIST + "/assets/a.js", launcher.HOOK + b"changed")
        with self.assertRaises(launcher.LaunchError):
            launcher.verify(self.root, False)
        self.bundle(launcher.DEV_DIST)
        self.write(launcher.MARKER, b"other")
        with self.assertRaises(launcher.LaunchError):
            launcher.verify(self.root, False)
        self.write(launcher.MARKER, launcher.MARK)
        self.write_json(launcher.WEB + "/package.json", {"version": "0.1.2-dev"})
        with self.assertRaises(launcher.LaunchError):
            launcher.version(self.root)

    def test_publish_rollback_preserves_existing_assets_identity_and_config(self):
        old_dist = launcher.tree_digest(self.root, launcher.DEV_DIST)
        old_exe = launcher.pe_identity(self.root, launcher.EXE)
        old_meta = (self.root / launcher.IDENTITY).read_bytes()
        ordinary = launcher.ordinary_proof(self.root)
        config = (self.root / "config/workflow_studio/private.json").read_bytes()
        self.bundle(launcher.STAGE_DIST)
        self.write(launcher.STAGE_DIST + "/assets/a.js", launcher.HOOK + b"new")
        self.write(launcher.STAGE_EXE, self.pe() + b"new")
        staged = launcher.record(self.root, False, launcher.STAGE_DIST, launcher.STAGE_EXE)
        with patch.object(launcher, "atomic_json", side_effect=OSError("fixture write failure")):
            with self.assertRaises(OSError):
                launcher.publish(self.root, staged)
        self.assertEqual(launcher.tree_digest(self.root, launcher.DEV_DIST), old_dist)
        self.assertEqual(launcher.pe_identity(self.root, launcher.EXE), old_exe)
        self.assertEqual((self.root / launcher.IDENTITY).read_bytes(), old_meta)
        self.assertEqual(launcher.ordinary_proof(self.root), ordinary)
        self.assertEqual((self.root / "config/workflow_studio/private.json").read_bytes(), config)
        self.assertTrue((self.root / launcher.STAGE_DIST).is_dir())
        with self.assertRaises(launcher.LaunchError):
            launcher.verify(self.root, False)  # staged recovery must be resolved explicitly

    def test_successful_publish_and_lock_prevent_concurrent_run_or_build(self):
        self.bundle(launcher.STAGE_DIST)
        self.write(launcher.STAGE_DIST + "/assets/a.js", launcher.HOOK + b"new")
        self.write(launcher.STAGE_EXE, self.pe() + b"new")
        meta = launcher.record(self.root, False, launcher.STAGE_DIST, launcher.STAGE_EXE)
        launcher.publish(self.root, meta)
        self.assertEqual(launcher.verify(self.root, False), meta)
        with launcher.workspace_lock(self.root, "run"):
            with self.assertRaises(launcher.LaunchError):
                with launcher.workspace_lock(self.root, "build"):
                    pass
        self.assertFalse((self.root / launcher.LOCK).exists())

    def test_failed_first_build_restores_opt_in_state(self):
        (self.root / launcher.MARKER).unlink()
        def fail(root, **_kwargs):
            launcher.ensure_marker(root)
            raise OSError("fixture build failure")
        with patch.object(launcher, "_build", side_effect=fail):
            with self.assertRaises(OSError):
                launcher.build(self.root, offline=True, ci=False)
        self.assertFalse((self.root / launcher.MARKER).exists())

    def test_run_passes_only_fixed_verified_exe_and_profile(self):
        with patch.object(launcher, "check_python", return_value="3.12.0"), \
                patch.object(launcher.subprocess, "run") as child:
            child.return_value.returncode = 0
            launcher.run(self.root, False)
            args, kwargs = child.call_args
            self.assertEqual(args[0], [str(self.root / launcher.EXE)])
            self.assertEqual(kwargs["env"]["WEBVIEW2_USER_DATA_FOLDER"], str(self.root / launcher.PROFILE))
            self.assertEqual(kwargs["env"]["STUDIO_DEV_OWNER_RUN_SOURCE_SHA256"], launcher.source_identity(self.root))
            self.assertEqual(child.call_count, 1)

    def test_unexpected_resource_and_symlink_fail_closed(self):
        self.write(launcher.DEV_DIST + "/assets/unexpected.exe", b"bad")
        with self.assertRaises(launcher.LaunchError):
            launcher.verify(self.root, False)
        (self.root / launcher.DEV_DIST / "assets/unexpected.exe").unlink()
        target = self.root / launcher.DEV_DIST / "assets/a.js"
        target.unlink()
        try:
            target.symlink_to(self.root / launcher.FIXED)
        except OSError:
            self.skipTest("Symlinks not supported")
        with self.assertRaises(launcher.LaunchError):
            launcher.verify(self.root, False)


if __name__ == "__main__":
    unittest.main()
