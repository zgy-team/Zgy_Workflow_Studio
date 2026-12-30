"""Synthetic Git trees and npm archives; actual source candidate is verified separately."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import shutil
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tools import build_web_source_companion as companion
from workflow_studio.runtime import web_release


class WebSourceCompanionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.root = root
        self.version = "0.1.63-dev"
        self.resource = "web-765"
        self.kit_version = "1.19.1"
        self.kit = root / "kit"
        self.kit_files = {"LICENSE": b"kit original license", "NOTICE": b"kit original notice",
                          "web/pnpm-lock.yaml": b"locked",
                          "web/packages/vue/src/index.ts": b"source",
                          "web/packages/tokens/src/index.ts": b"source"}
        for name in ("tokens", "vue"):
            self.kit_files[f"web/packages/{name}/package.json"] = json.dumps(
                dict(name="@zgy-ui/"+name, version=self.kit_version)).encode()
        kit_commit = self.repo(self.kit, self.kit_files, "v" + self.kit_version)
        runtimes = {}
        for name in ("tokens", "vue"):
            p = self.kit / f"web/packages/{name}/dist/index.js"
            p.parent.mkdir(); p.write_bytes(b"test\r\n")
            runtimes[f"{name}/dist/index.js"] = companion.sha(b"test\n")
        self.vue_source = root / "vue-source"
        self.vue_npm = root / "vue-npm"
        self.vue_npm.mkdir()
        vue_files = {"LICENSE": b"upstream Vue license distinct from npm"}
        packages = {}
        for name in companion.VUE_RUNTIME:
            short = name.split("/")[-1]
            declaration = json.dumps(dict(name=name, version=companion.VUE_VERSION, license="MIT")).encode()
            vue_files[f"packages/{short}/package.json"] = declaration
            vue_files[f"packages/{short}/src/index.ts"] = b"source"
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode="w:gz") as archive:
                for path, data in (("package/package.json", declaration), ("package/LICENSE", b"npm license")):
                    row = tarfile.TarInfo(path); row.size = len(data)
                    archive.addfile(row, io.BytesIO(data))
            data = stream.getvalue()
            (self.vue_npm / f"{short}-{companion.VUE_VERSION}.tgz").write_bytes(data)
            integrity = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")
            packages["node_modules/" + name] = dict(version=companion.VUE_VERSION, license="MIT", integrity=integrity,
                resolved=f"https://registry.npmmirror.com/{name}/-/{short}-{companion.VUE_VERSION}.tgz")
        vue_commit = self.repo(self.vue_source, vue_files, "v" + companion.VUE_VERSION)
        p = patch.object(companion, "VUE_COMMIT", vue_commit); p.start(); self.addCleanup(p.stop)
        self.studio = root / "studio"
        lock = dict(version=self.kit_version, commit=kit_commit, repository=companion.KIT_REPO, runtimeSha256=runtimes)
        studio_commit = self.repo(self.studio, {
            "LICENSE": b"studio AGPL original",
            ".gitattributes": b"*.cmd text eol=crlf\n",
            "launchers/windows/StartNativeStudio.cmd": b"@echo off\n",
            "workflow_studio/version.py": f'__version__ = "{self.version}"\n'.encode(),
            "workflow_studio/modules/index.json": b"module source needed by snapshot build",
            "tools/export_web_snapshot.py": b"snapshot source build tool",
            "desktop/web/src/snapshot.json": b"tracked snapshot",
            "desktop/web/package.json": json.dumps(dict(version=self.version, dependencies={"vue":companion.VUE_VERSION})).encode(),
            "desktop/web/kit-lock.json": json.dumps(lock).encode(),
            "desktop/web/package-lock.json": json.dumps(dict(packages=packages)).encode(),
            "desktop/web/dist/index.html": b"generated old build",
            "launchers/windows/native/ZgyWorkflowStudio.exe": b"historical binary not distributed",
            "launchers/windows/ZgyWorkflowStudio.exe": b"historical launcher not distributed",
            "desktop/native/embedded/index.html": b"historical embedded resource",
        })
        self.manifest_path = root / "studio-web-manifest.json"
        self.zip_path = root / f"studio-web-{self.resource}.zip"
        self.dist = root / "resource"
        self.dist.mkdir()
        (self.dist / "assets").mkdir()
        (self.dist / "assets/main.js").write_bytes(b"console.log('fixture')")
        html = '<html><head>' + ''.join(f'<meta name="{key}" content="{value}">' for key,value in {
            "studio-product-version": self.version, "studio-resource-version": self.resource,
            "studio-ui-kit-version": self.kit_version, "studio-ui-kit-commit": kit_commit}.items())
        (self.dist / "index.html").write_text(html + '<script type="module" src="./assets/main.js"></script></head><body></body></html>')
        (self.dist / "UI-KIT-LICENSE.txt").write_bytes(self.kit_files["LICENSE"])
        (self.dist / "UI-KIT-NOTICE.txt").write_bytes(self.kit_files["NOTICE"])
        (self.dist / "VUE-LICENSE.txt").write_bytes(b"npm license")
        self.kit_commit, self.studio_commit = kit_commit, studio_commit
        self.repackage()
        tool_file = root / "observed-tools.json"
        tool_file.write_text(json.dumps(dict(python="Python 3.12.0", node="v24.0.0", npm="11.0.0", pnpm="11.7.0", git="git version 2.50.0")))
        self.args = argparse.Namespace(studio=self.studio, kit=self.kit, vue_source=self.vue_source,
            vue_npm=self.vue_npm, resource_manifest=self.manifest_path, resource_zip=self.zip_path,
            manifest_sha256=web_release.digest(self.manifest), build_tools=tool_file)

    def repo(self, root, files, tag=None):
        root.mkdir()
        for name,data in files.items():
            path = root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
        def git(*args):
            return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL).decode().strip()
        git("init"); git("add", ".")
        git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.com", "commit", "-m", "fixture")
        if tag:
            git("tag", tag)
        return git("rev-parse", "HEAD")

    def repackage(self):
        self.manifest, bundle = web_release.build(self.dist, self.resource, self.kit_version, self.studio_commit,
                                                   core_version=self.version, kit_commit=self.kit_commit)
        self.manifest_path.write_bytes(self.manifest); self.zip_path.write_bytes(bundle)
        target = self.studio / "desktop/web/dist"
        shutil.rmtree(target)
        shutil.copytree(self.dist, target)

    def test_deterministic_and_distinct_original_sources(self):
        name, archive, raw = companion.generate(self.args)
        self.assertEqual((name, archive, raw), companion.generate(self.args))
        m = json.loads(raw)
        self.assertTrue(m["reviewOnly"])
        self.assertFalse(m["releaseApproved"])
        self.assertEqual(len(m["vue"]["npm"]), 5)
        self.assertEqual(m["kit"]["runtime"][0]["normalizedSha256"], companion.sha(b"test\n"))
        self.assertNotEqual(m["kit"]["runtime"][0]["normalizedSha256"], m["kit"]["runtime"][0]["rawSha256"])
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            self.assertEqual(z.read("studio/LICENSE"), b"studio AGPL original")
            self.assertEqual(z.read("kit/NOTICE"), b"kit original notice")
            self.assertEqual(z.read("vue-source/LICENSE"), b"upstream Vue license distinct from npm")
            self.assertEqual(z.read("vue-npm/vue/LICENSE"), b"npm license")
            self.assertIn("studio/workflow_studio/modules/index.json", z.namelist())
            self.assertEqual(z.read("studio/launchers/windows/StartNativeStudio.cmd"), b"@echo off\n")
            self.assertNotIn("studio/launchers/windows/native/ZgyWorkflowStudio.exe", z.namelist())
            self.assertNotIn("studio/launchers/windows/ZgyWorkflowStudio.exe", z.namelist())
            self.assertNotIn("studio/desktop/web/dist/index.html", z.namelist())

    def test_dirty_source_rejected_but_generated_dist_allowed(self):
        companion.generate(self.args)  # generated actual dist differs from tracked legacy dist
        actual = self.studio / "desktop/web/dist/index.html"
        original = actual.read_bytes()
        actual.write_bytes(b"mislabelled generated build")
        with self.assertRaisesRegex(ValueError, "Actual generated dist bytes differ"):
            companion.generate(self.args)
        actual.write_bytes(original)
        (self.studio / "workflow_studio/modules/index.json").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Tracked source is dirty"):
            companion.generate(self.args)

    def test_wrong_kit_runtime_or_npm_integrity_rejected(self):
        runtime = self.kit / "web/packages/vue/dist/index.js"
        runtime.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "Kit runtime differs"):
            companion.generate(self.args)
        runtime.write_bytes(b"test\r\n")
        path = self.vue_npm / f"shared-{companion.VUE_VERSION}.tgz"
        path.write_bytes(path.read_bytes() + b"tampered")
        with self.assertRaisesRegex(ValueError, "Original Vue npm integrity mismatch"):
            companion.generate(self.args)

    def test_resource_license_and_digest_rejected(self):
        self.args.manifest_sha256 = "a"*64
        with self.assertRaisesRegex(ValueError, "Manifest digest mismatch"):
            companion.generate(self.args)
        (self.dist / "UI-KIT-NOTICE.txt").write_bytes(b"other notice")
        self.repackage()
        self.args.manifest_sha256 = web_release.digest(self.manifest)
        with self.assertRaisesRegex(ValueError, "Resource original license/notice differs"):
            companion.generate(self.args)
