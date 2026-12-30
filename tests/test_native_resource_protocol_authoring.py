"""True -I -S native child, external fixture publisher verification and HTTP."""
import base64
import hashlib
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.request import urlopen

from workflow_studio.runtime import web_candidate, web_release, web_selection
from workflow_studio.version import __version__

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional external parent fixture backend")
class NativeResourceProtocolTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("workflow_studio", "desktop/web/dist"):
            shutil.copytree(ROOT/name,self.root/name,ignore=shutil.ignore_patterns("__pycache__"))
        (self.root/"tools").mkdir()
        shutil.copyfile(ROOT/"tools/studio_native_authoring.py",self.root/"tools/studio_native_authoring.py")
        shutil.copyfile(ROOT/"launch_web_studio.py",self.root/"launch_web_studio.py")
        self.folders=self.root/"config/workflow_studio"
        self.cache=self.folders/"web_resource_cache"
        self.key=Ed25519PrivateKey.generate()
        self.public=self.key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        self.nonce="ad"*16

    def prepare(self, *, late_head=False):
        source=self.root/"signed"
        (source/"assets").mkdir(parents=True)
        (source/"assets"/"demo.js").write_bytes(b"/* verified fixture */")
        prefix="<!--"+("x"*33000)+"-->" if late_head else ""
        html=('<html><head>'+prefix+'<meta name="studio-product-version" content="'+__version__+'">'
              '<meta name="studio-resource-version" content="web-1">'
              '<meta name="studio-ui-kit-version" content="1.16.0">'
              '<meta name="studio-ui-kit-commit" content="'+"a"*40+'"><script type="module" src="./assets/demo.js"></script></head><body>selected</body></html>')
        (source/"index.html").write_text(html,encoding="utf8")
        self.manifest,archive=web_release.build(source,"web-1","1.16.0","b"*40,
                                                core_version=__version__,kit_commit="a"*40)
        opts=dict(cache_root=self.cache,expected_version="web-1",trusted_public_key=self.public)
        web_candidate.stage_signed_candidate(self.manifest,archive,self.key.sign(self.manifest),**opts)
        web_candidate.prepare_signed_candidate(**opts)
        web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(self.manifest),
                                              expected_core_version=__version__,**opts)
        self.pointer=self.cache/"selection/pending.json"
        self.before=self.pointer.read_bytes()

    def launch(self, *, key=True, fault=None, verbatim=False):
        entry=str(self.root/"tools/studio_native_authoring.py")
        if verbatim:
            self.assertEqual(os.name,"nt")
            entry="\\\\?\\"+entry
        child=subprocess.Popen([sys.executable,"-I","-S","-B",entry],
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                               cwd=self.root)
        self.addCleanup(lambda: self.close(child))
        replies=queue.Queue()
        def read():
            while True:
                line=child.stdout.readline(185001)
                replies.put(line)
                if not line:
                    return
        threading.Thread(target=read,daemon=True).start()
        def write(frame):
            child.stdin.write(json.dumps(frame).encode("ascii")+b"\n")
            child.stdin.flush()
        write(dict(kind="native-hello",protocol=2,nonce=self.nonce,
                   publisherKey=self.public.hex() if key else None))
        requests=[]
        for _ in range(9):
            raw=replies.get(timeout=8)
            self.assertTrue(raw and len(raw)<=185000,"Child exited before native readiness")
            value=json.loads(raw)
            if value["kind"]=="native-ready":
                return child,value,requests
            self.assertEqual(value["kind"],"native-verify")
            self.assertEqual(value["nonce"],self.nonce)
            self.assertEqual(value["protocol"],2)
            self.assertRegex(value["requestId"],r"^[0-9a-f]{32}$")
            manifest=base64.b64decode(value["manifestBase64"],validate=True)
            signature=base64.b64decode(value["signatureBase64"],validate=True)
            self.assertEqual(manifest,self.manifest)
            self.assertEqual(value["manifestSha256"],hashlib.sha256(manifest).hexdigest())
            self.key.public_key().verify(signature,manifest)
            self.assertNotIn(value["requestId"],requests)
            requests.append(value["requestId"])
            response=dict(kind="native-verified",protocol=2,nonce=self.nonce,requestId=value["requestId"],
                          manifestSha256=value["manifestSha256"],verified=True)
            if fault:
                response.update(fault)
            write(response)
        self.fail("Excess verifier requests")

    @staticmethod
    def close(child):
        if child.stdin is not None and not child.stdin.closed:
            child.stdin.close()
        try:
            child.wait(timeout=4)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        child.stdout.close()
        child.stderr.close()

    def page(self,ready):
        with urlopen("http://127.0.0.1:%d/"%ready["port"],timeout=3) as response:
            return response.read()

    def test_null_key_and_unconfigured_cache_do_not_request_verification(self):
        child,ready,requests=self.launch(key=False)
        self.assertEqual(ready["resourceStatus"],"publisher_unconfigured")
        self.assertIsNone(ready["resource"])
        self.assertFalse(requests)
        self.assertFalse(self.cache.exists())
        self.assertIn(b"local-project",self.page(ready))
        self.close(child)
        child,ready,requests=self.launch()
        self.assertEqual(ready["resourceStatus"],"no_selection")
        self.assertFalse(requests)
        self.assertFalse(self.cache.exists())

    def test_true_verified_resource_and_http(self):
        self.prepare()
        child,ready,requests=self.launch()
        self.assertGreaterEqual(len(requests),2)
        self.assertEqual(ready["resourceStatus"],"verified_snapshot")
        self.assertEqual(ready["resource"],dict(resourceVersion="web-1",kitVersion="1.16.0",
            kitCommit="a"*40,manifestSha256=web_release.digest(self.manifest),nativeApi=1,coreVersion=__version__))
        page=self.page(ready)
        self.assertIn(b'content="web-1"',page)
        self.assertIn(ready["resource"]["manifestSha256"].encode(),page)
        self.assertNotIn(b'studio-resource-manager',page)
        self.assertEqual(self.pointer.read_bytes(),self.before)
        self.close(child)
        self.assertEqual(child.returncode,0)

    @unittest.skipUnless(os.name=="nt","real Windows verbatim path regression")
    def test_native_verbatim_drive_root_and_private_pipe(self):
        from workflow_studio.desktop_sidecar import _native_cache_root
        root=Path("\\\\?\\"+str(self.root))
        self.assertTrue(root.anchor.startswith("\\\\?\\"))
        self.assertEqual(_native_cache_root(root), self.cache)
        self.assertEqual(_native_cache_root(self.root),self.cache)
        # Unsupported namespace inputs stay unchanged; this helper must not
        # probe or reinterpret a UNC/device path as a local drive.
        from unittest.mock import patch
        for raw in (r"\\server\share\root", r"\\?\UNC\server\share\root",
                    r"\\.\C:\root", r"\\?\Volume{00000000-0000-0000-0000-000000000000}\root"):
            path=Path(raw)
            with patch.object(type(path),"samefile",side_effect=AssertionError("non-drive namespace probed")):
                self.assertEqual(_native_cache_root(path),path/"config/workflow_studio/web_resource_cache")
        with patch.object(type(root),"samefile",return_value=False):
            self.assertEqual(_native_cache_root(root),root/"config/workflow_studio/web_resource_cache")
        with patch.object(type(root),"samefile",side_effect=OSError("fixture mismatch")):
            self.assertEqual(_native_cache_root(root),root/"config/workflow_studio/web_resource_cache")
        with self.assertRaises(ValueError):
            web_candidate._prepare_store(root/"config",create=False)
        self.prepare()
        child,ready,requests=self.launch(verbatim=True)
        self.assertEqual(ready["resourceStatus"],"verified_snapshot")
        self.assertGreaterEqual(len(requests),2)
        self.assertEqual(self.pointer.read_bytes(),self.before)
        self.close(child)
        self.assertEqual(child.returncode,0)

    def test_malformed_or_rejected_verification_uses_only_project(self):
        self.prepare()
        for fault in [dict(verified=False),dict(verified=1),dict(nonce="b"*32),
                      dict(requestId="c"*32),dict(manifestSha256="d"*64),dict(extra="invalid")]:
            with self.subTest(fault=fault):
                child,ready,requests=self.launch(fault=fault)
                self.assertEqual(ready["resourceStatus"],"selection_unavailable")
                self.assertIsNone(ready["resource"])
                self.assertEqual(len(requests),1)
                self.assertNotIn(b'content="web-1"',self.page(ready))
                self.assertEqual(self.pointer.read_bytes(),self.before)
                self.close(child)

    def test_http_readiness_failure_rolls_back(self):
        self.prepare(late_head=True)
        child,ready,requests=self.launch()
        self.assertGreaterEqual(len(requests),2)
        self.assertEqual(ready["resourceStatus"],"readiness_rollback")
        self.assertIsNone(ready["resource"])
        self.assertNotIn(b'content="web-1"',self.page(ready))
        self.assertEqual(self.pointer.read_bytes(),self.before)
