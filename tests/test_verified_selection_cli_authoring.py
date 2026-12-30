"""Actual trusted CLI selection and next-launch readiness (temporary publisher)."""
import json
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.request import urlopen

from workflow_studio.runtime import web_candidate, web_release
from workflow_studio.version import __version__

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend")
class VerifiedSelectionCLITests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT / "workflow_studio", self.root / "workflow_studio",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "desktop/web/dist", self.root / "desktop/web/dist")
        for name in ("select_verified_web_resource.py", "launch_verified_web_studio.py", "launch_web_studio.py"):
            shutil.copyfile(ROOT / name, self.root / name)
        key = Ed25519PrivateKey.generate()
        self.key = key
        self.public = key.public_key().public_bytes(serialization.Encoding.Raw,
                                                    serialization.PublicFormat.Raw)
        (self.root / ".studio-publisher").mkdir()
        (self.root / ".studio-publisher/trust.json").write_bytes(
            web_release.canonical(dict(schema=1, publicKey=self.public.hex())))
        self.cache = self.root / "config/workflow_studio/web_resource_cache"
        self.pointer = self.cache / "selection/pending.json"
        self.source = self.root / "source"
        (self.source / "assets").mkdir(parents=True)
        (self.source / "assets/demo.js").write_bytes(b"/* inert */")

    def prepare(self, version, core=__version__, html_version=None):
        html = ('<html><head><meta name="studio-product-version" content="'+core+'">'
                '<meta name="studio-resource-version" content="'+(html_version or version)+'">'
                '<meta name="studio-ui-kit-version" content="1.16.0">'
                '<meta name="studio-ui-kit-commit" content="'+"a"*40+'"><script src="./assets/demo.js"></script></head><body>fixture</body></html>')
        (self.source/"index.html").write_text(html, encoding="utf8")
        manifest, archive = web_release.build(self.source, version, "1.16.0", "b"*40,
                                               core_version=core, kit_commit="a"*40)
        opts = dict(cache_root=self.cache, expected_version=version, trusted_public_key=self.public)
        web_candidate.stage_signed_candidate(manifest, archive, self.key.sign(manifest), **opts)
        prepared = web_candidate.prepare_signed_candidate(**opts)
        return web_release.digest(manifest), prepared

    def select(self, version, digest):
        return subprocess.run([sys.executable,"-I",str(self.root/"select_verified_web_resource.py"),
                               version,digest], cwd=self.root, capture_output=True,text=True,timeout=12)

    def test_actual_cli_and_following_launch(self):
        digest, _ = self.prepare("web-1")
        result = self.select("web-1", digest)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)["state"],"verified_pending")
        before=self.pointer.read_bytes()
        child=subprocess.Popen([sys.executable,"-I",str(self.root/"launch_verified_web_studio.py"),
                                "--no-browser"],cwd=self.root,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            lines=queue.Queue()
            threading.Thread(target=lambda:lines.put(child.stdout.readline()),daemon=True).start()
            ready=lines.get(timeout=12).decode()
            self.assertTrue(ready.startswith("Verified Web Studio verified_snapshot: "),ready)
            with urlopen(ready.strip().split(": ",1)[1],timeout=3) as response:
                self.assertIn(b'<meta name="studio-resource-version" content="web-1">',response.read())
        finally:
            child.terminate()
            try:
                child.wait(5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            child.stdout.close()
            child.stderr.close()
        self.assertEqual(self.pointer.read_bytes(),before)

    def test_missing_bad_and_wrong_core_cannot_replace_old(self):
        first,_=self.prepare("web-1")
        self.assertEqual(self.select("web-1",first).returncode,0)
        before=self.pointer.read_bytes()
        second,prepared=self.prepare("web-2")
        wrong,_=self.prepare("web-3",core="0.1.1-dev")
        with self.assertRaises(ValueError):
            self.prepare("web-4",html_version="web-5")
        (prepared/"index.html").write_bytes(b"broken")
        for version,digest in [("web-9","0"*64),("web-1","0"*64),("web-2",second),
                               ("web-3",wrong),("web-4","0"*64),("../other","0"*64)]:
            self.assertNotEqual(self.select(version,digest).returncode,0)
            self.assertEqual(self.pointer.read_bytes(),before)
        self.pointer.write_bytes(b"invalid")
        result=self.select("web-1",first)
        self.assertNotEqual(result.returncode,0)
        self.assertIn("no automatic replacement or repair",result.stderr)
        self.assertEqual(self.pointer.read_bytes(),b"invalid")
