"""Strict native-signature adapter; independent isolated Python verifier fixture.

No production key, Rust process, or real Windows WebView is claimed here.
"""
from pathlib import Path
import base64
import json
import queue
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from workflow_studio.runtime import web_candidate, web_release, web_selection
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig, load_selected_snapshot
from workflow_studio.version import __version__

try:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional fixture publisher verifier")
class NativeManifestProviderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.cache = root / "cache"
        source = root / "dist"
        (source / "assets").mkdir(parents=True)
        (source / "assets/app.js").write_bytes(b"/* inert fixture */")
        html = ('<html><head><meta name="studio-product-version" content="' + __version__ + '">'
                '<meta name="studio-resource-version" content="web-1">'
                '<meta name="studio-ui-kit-version" content="1.18.2">'
                '<meta name="studio-ui-kit-commit" content="' + "a"*40 + '">'
                '<script type="module" src="./assets/app.js"></script></head></html>')
        (source / "index.html").write_text(html,encoding="utf8")
        self.manifest,self.archive = web_release.build(source, "web-1", "1.18.2","b"*40,
            core_version=__version__,kit_commit="a"*40)
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        self.signature = self.key.sign(self.manifest)
        opts = dict(cache_root=self.cache,trusted_public_key=self.public,expected_version="web-1")
        web_candidate.stage_signed_candidate(self.manifest,self.archive,self.signature,**opts)
        self.prepared = web_candidate.prepare_signed_candidate(**opts)
        web_selection.select_prepared_version(expected_core_version=__version__,
            expected_manifest_sha256=web_release.digest(self.manifest),**opts)
        self.pointer = self.cache/"selection/pending.json"
        self.before = self.pointer.read_bytes()

    def reply(self, manifest, signature):
        self.assertEqual(manifest,self.manifest)
        self.assertEqual(signature,self.signature)
        self.key.public_key().verify(signature, manifest)
        return {"manifestSha256":web_release.digest(manifest),"verified":True}

    def snapshot(self, exchange, public=None):
        provider = web_candidate.NativeManifestVerifier(public or self.public, exchange)
        return load_selected_snapshot(SignedResourceConfig(self.cache,self.public,verifier=provider),
                                      core_version=__version__)

    def test_strict_response_key_and_no_fallback(self):
        correct = self.reply(self.manifest,self.signature)
        for malformed in [
            True, {"manifestSha256":correct["manifestSha256"],"verified":1},
            dict(correct,verified=False),dict(correct,manifestSha256="a"*64),
            dict(correct,extra=1), {"verified":True},dict(correct,manifestSha256=None)
        ]:
            with self.subTest(malformed=malformed), patch("builtins.__import__",side_effect=AssertionError("no alternate verifier")), self.assertRaises(ValueError):
                self.snapshot(lambda *_:malformed)
        with self.assertRaises(RuntimeError):
            self.snapshot(lambda *_:(_ for _ in ()).throw(EOFError("private transport detail")))
        with self.assertRaises(ValueError):
            self.snapshot(lambda *_:self.fail("wrong key must not reach transport"),public=b"z"*32)
        self.assertEqual(self.pointer.read_bytes(),self.before)

    def test_fresh_explicit_exchange_then_cache_corruption_fails(self):
        calls=[]
        def exchange(manifest,signature):
            calls.append((manifest,signature))
            return self.reply(manifest,signature)
        snap=self.snapshot(exchange)
        self.assertEqual(len(calls),2)
        self.assertEqual((snap.resource_version,snap.kit_version),("web-1","1.18.2"))
        (self.prepared/"assets/app.js").write_bytes(b"tampered")
        self.assertEqual(snap.files["assets/app.js"],b"/* inert fixture */")
        with self.assertRaises(ValueError):
            self.snapshot(exchange)
        self.assertEqual(self.pointer.read_bytes(),self.before)

    def test_explicit_adapter_stage_prepare_and_selection_use_same_publisher(self):
        fresh = self.cache.parent / "separate-cache"
        calls=[]
        def exchange(manifest,signature):
            calls.append((manifest,signature))
            return self.reply(manifest,signature)
        provider=web_candidate.NativeManifestVerifier(self.public,exchange)
        opts=dict(cache_root=fresh,expected_version="web-1",trusted_public_key=self.public,
                  verifier=provider)
        # Bad provider never creates staging directories.
        bad=web_candidate.NativeManifestVerifier(self.public,lambda *_:{"manifestSha256":"0"*64,"verified":True})
        with self.assertRaises(ValueError):
            web_candidate.stage_signed_candidate(self.manifest,self.archive,self.signature,
                                                **dict(opts,verifier=bad))
        self.assertFalse(fresh.exists())
        web_candidate.stage_signed_candidate(self.manifest,self.archive,self.signature,**opts)
        web_candidate.prepare_signed_candidate(**opts)
        selected=web_selection.select_prepared_version(expected_core_version=__version__,
            expected_manifest_sha256=web_release.digest(self.manifest),**opts)
        self.assertEqual(len(calls),3)
        self.assertEqual(selected["manifestSha256"],web_release.digest(self.manifest))

    def run_isolated(self, mode):
        code = r'''
import sys,base64,json,importlib.util
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from workflow_studio.runtime import web_candidate
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig,load_selected_snapshot
from workflow_studio.version import __version__
assert sys.flags.isolated and sys.flags.no_site
assert importlib.util.find_spec("cryptography") is None
cache=Path(sys.argv[2]); public=bytes.fromhex(sys.argv[3])
def exchange(manifest,sig):
 print(json.dumps({"manifest":base64.b64encode(manifest).decode("ascii"),"signature":base64.b64encode(sig).decode("ascii")}),flush=True)
 return json.loads(sys.stdin.readline())
try:
 verifier=web_candidate.NativeManifestVerifier(public,exchange) if sys.argv[4]!="ordinary" else None
 snap=load_selected_snapshot(SignedResourceConfig(cache,public,verifier=verifier),core_version=__version__)
 print(json.dumps({"result":snap.resource_version,"kit":snap.kit_version}),flush=True)
except (RuntimeError,ValueError):
 print(json.dumps({"result":"rejected"}),flush=True)
'''
        child=subprocess.Popen([sys.executable,"-I","-S","-B","-c",code,str(ROOT),str(self.cache),
                                self.public.hex(),mode],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE,text=True)
        lines=queue.Queue()
        def reader():
            for line in child.stdout:
                lines.put(line)
            lines.put(None)
        thread=threading.Thread(target=reader,daemon=True)
        thread.start()
        requests=0
        try:
            while True:
                line=lines.get(timeout=10)
                if line is None:
                    self.fail("Native fixture exited before response")
                frame=json.loads(line)
                if "result" in frame:
                    result=frame
                    break
                self.assertEqual(set(frame),{"manifest","signature"})
                manifest=base64.b64decode(frame["manifest"],validate=True)
                signature=base64.b64decode(frame["signature"],validate=True)
                self.assertEqual(manifest,self.manifest)
                self.assertEqual(signature,self.signature)
                # Independent real Ed25519 verification outside the -S child.
                requests+=1
                try:
                    self.key.public_key().verify(signature,manifest)
                    verified=True
                except InvalidSignature:
                    verified=False
                reply={"manifestSha256":web_release.digest(manifest),"verified":verified}
                if mode=="bad_digest":
                    reply["manifestSha256"]="0"*64
                elif mode=="reject":
                    reply["verified"]=False
                child.stdin.write(json.dumps(reply)+"\n")
                child.stdin.flush()
            self.assertEqual(child.wait(timeout=10),0,child.stderr.read())
            return result, requests
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=10)
            child.stdin.close()
            child.stdout.close()
            child.stderr.close()
            thread.join(timeout=10)

    def test_real_isolated_child_uses_independent_parent_and_fails_closed(self):
        self.assertEqual(self.run_isolated("good"),({"result":"web-1","kit":"1.18.2"},2))
        for mode,count in [("bad_digest",1),("reject",1),("ordinary",0)]:
            with self.subTest(mode=mode):
                self.assertEqual(self.run_isolated(mode),({"result":"rejected"},count))
        self.assertEqual(self.pointer.read_bytes(),self.before)
