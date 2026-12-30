"""Actual fixed entry subprocess and local publisher deployment/rollback."""
import json
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

from workflow_studio.runtime import web_candidate, web_release, web_selection
from workflow_studio.runtime.web_launcher_config import deployment_status
from workflow_studio.version import __version__

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None

ROOT = Path(__file__).resolve().parents[1]


class VerifiedLauncherTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / ".studio-publisher").mkdir()
        for name in ("launch_verified_web_studio.py", "launch_web_studio.py"):
            shutil.copyfile(ROOT / name, self.root / name)
        shutil.copytree(ROOT / "workflow_studio", self.root / "workflow_studio",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "desktop/web/dist", self.root / "desktop/web/dist")
        self.trust = self.root / ".studio-publisher/trust.json"
        self.cache = self.root / "config/workflow_studio/web_resource_cache"

    def configured(self):
        key = Ed25519PrivateKey.generate()
        public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.trust.write_bytes(web_release.canonical({"schema": 1, "publicKey": public.hex()}))
        return key, public

    def launch(self, *args, entry="launch_verified_web_studio.py"):
        child = subprocess.Popen([sys.executable, "-I", str(self.root / entry),
                                  "--no-browser", *args], cwd=self.root,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        def close():
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
            child.stdout.close()
            child.stderr.close()
        self.addCleanup(close)
        lines = queue.Queue()
        threading.Thread(target=lambda: lines.put(child.stdout.readline()), daemon=True).start()
        raw = lines.get(timeout=12).decode().strip()
        if not raw:
            self.fail("Launcher exited before HTTP readiness")
        self.assertTrue(raw.startswith("Verified Web Studio "), raw)
        status, url = raw[len("Verified Web Studio "):].split(": ", 1)
        self.assertTrue(url.startswith("http://127.0.0.1:"))
        with urlopen(url, timeout=3) as res:
            body = res.read()
        self.assertIn(('<meta name="studio-resource-status" content="'+status+'">').encode(), body)
        self.assertNotIn(b'name="studio-host" content="local-project"', body)
        self.assertIn(b'name="studio-session"', body)
        self.assertNotIn(b'name="studio-execution"', body)
        return status, url, body

    def test_unconfigured_and_malformed_fallback(self):
        self.assertEqual(deployment_status(self.root), ("publisher_unconfigured", None))
        self.assertEqual(self.launch()[0], "publisher_unconfigured")
        self.assertFalse(self.cache.exists())
        self.trust.write_bytes(b'{"schema":1,"publicKey":"bad"}')
        self.assertEqual(self.launch()[0], "publisher_invalid")
        self.assertFalse(self.cache.exists())

    @unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519")
    def test_selected_project_override_and_corruption(self):
        key, public = self.configured()
        kit = json.loads((ROOT / "desktop/web/kit-lock.json").read_text())["version"]
        source = self.root / "desktop/web/dist"
        manifest, bundle = web_release.build(source, __version__, kit, "a"*40)
        opts = dict(cache_root=self.cache, trusted_public_key=public, expected_version=__version__)
        web_candidate.stage_signed_candidate(manifest, bundle, key.sign(manifest), **opts)
        prepared = web_candidate.prepare_signed_candidate(**opts)
        web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(manifest), **opts)
        pointer = self.cache / "selection/pending.json"
        before = pointer.read_bytes()
        self.assertEqual(self.launch()[0], "verified_snapshot")
        self.assertEqual(self.launch("--project")[0], "project_requested")
        self.assertEqual(pointer.read_bytes(), before)
        (prepared / "index.html").write_bytes(b"broken")
        self.assertEqual(self.launch()[0], "selection_unavailable")
        self.assertEqual(pointer.read_bytes(), before)

    @unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519")
    def test_selected_http_readiness_failure_rolls_back_without_rewriting_draft(self):
        key, public = self.configured()
        kit = json.loads((ROOT / "desktop/web/kit-lock.json").read_text())
        source = self.root / "selected-dist"
        shutil.copytree(self.root / "desktop/web/dist", source)
        index = source / "index.html"
        index.write_bytes(index.read_bytes().replace(b"</head>",
            b'<meta name="studio-resource-version" content="web-1"></head>'))
        manifest, bundle = web_release.build(source, "web-1", kit["version"], "a"*40,
            core_version=__version__, kit_commit=kit["commit"])
        opts = dict(cache_root=self.cache, trusted_public_key=public, expected_version="web-1")
        web_candidate.stage_signed_candidate(manifest, bundle, key.sign(manifest), **opts)
        web_candidate.prepare_signed_candidate(**opts)
        web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(manifest),
                                              expected_core_version=__version__, **opts)
        pointer = self.cache / "selection/pending.json"
        before = pointer.read_bytes()

        def authoring(url, page, message):
            token = re.search(rb'name="studio-session" content="([0-9a-f]{64})"', page)[1].decode()
            return json.load(urlopen(Request(url+"api/authoring", data=json.dumps(message).encode(),
                headers={"Content-Type":"application/json","X-Studio-Session":token,
                         "Origin":url.rstrip("/")}), timeout=3))
        status, url, page = self.launch("--project")
        self.assertEqual(status,"project_requested")
        request = dict(api=1,action="load",workspace="maya-fbx")
        initial = authoring(url,page,request)
        saved = authoring(url,page,dict(request,action="edit",revision=initial["revision"],
                                      operations=[dict(kind="move",id="source",x=57,y=62)]))

        # Test-only wrapper invokes the real readiness verifier on the actual
        # signed HTTP page, then fails its first check deliberately.
        wrapper = self.root / "inject_readiness_failure.py"
        wrapper.write_text("""
from pathlib import Path
import sys
from urllib.request import urlopen
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import launch_verified_web_studio as launcher
real=launcher._verify_home
seen=[]
def fail_once(port, timeout, expected_version=None):
    real(port,timeout,expected_version)
    with urlopen("http://127.0.0.1:%d/" % port,timeout=3) as response:
        body=response.read()
    seen.append(port)
    if len(seen)==1:
        assert b'<meta name="studio-resource-version" content="web-1">' in body
        assert b'<meta name="studio-resource-status" content="verified_snapshot">' in body
        (root/"failed-port.txt").write_text(str(port),encoding="ascii")
        raise launcher.SidecarError("deterministic test-only readiness failure")
    assert b'<meta name="studio-resource-status" content="readiness_rollback">' in body
launcher._verify_home=fail_once
launcher.main()
""", encoding="utf8")
        status, url, page = self.launch(entry=wrapper.name)
        self.assertEqual(status, "readiness_rollback")
        self.assertNotIn(b'<meta name="studio-resource-version" content="web-1">',page)
        self.assertEqual(authoring(url,page,request),saved)
        self.assertEqual(pointer.read_bytes(),before)
        failed_port = int((self.root/"failed-port.txt").read_text())
        self.assertNotEqual(url, "http://127.0.0.1:%d/" % failed_port)
        with self.assertRaises(OSError):
            urlopen("http://127.0.0.1:%d/" % failed_port, timeout=2)

    def test_deployment_rejects_path_or_extra_members(self):
        self.trust.write_bytes(web_release.canonical({"schema": 1, "publicKey": "0"*64, "path":"untrusted"}))
        self.assertEqual(deployment_status(self.root), ("publisher_invalid", None))
