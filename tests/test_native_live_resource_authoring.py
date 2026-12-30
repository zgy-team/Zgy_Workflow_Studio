"""Protocol3 real isolated child and ongoing external verification via HTTP.

Temporary transport bytes replace only official network I/O, not authentication,
package verification, HTTP/session checks, resource staging or selection.
"""
import base64
import hashlib
import json
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from workflow_studio.runtime import web_release
from workflow_studio.version import __version__

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.exceptions import InvalidSignature
except ImportError:
    Ed25519PrivateKey = None

ROOT=Path(__file__).resolve().parents[1]


@unittest.skipUnless(Ed25519PrivateKey is not None,"external fixture signer unavailable")
class NativeLiveResourceTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        for name in ("workflow_studio","desktop/web/dist"):
            shutil.copytree(ROOT/name,self.root/name,ignore=shutil.ignore_patterns("__pycache__"))
        (self.root/"tools").mkdir()
        shutil.copyfile(ROOT/"tools/studio_native_authoring.py",self.root/"tools/studio_native_authoring.py")
        shutil.copyfile(ROOT/"launch_web_studio.py",self.root/"launch_web_studio.py")
        source=self.root/"fixture"
        (source/"assets").mkdir(parents=True)
        (source/"assets/demo.js").write_bytes(b"/* native fixture */")
        (source/"index.html").write_text('<html><head>'
            '<meta name="studio-product-version" content="'+__version__+'">'
            '<meta name="studio-resource-version" content="web-1">'
            '<meta name="studio-ui-kit-version" content="1.16.0">'
            '<meta name="studio-ui-kit-commit" content="'+"a"*40+'">'
            '<script type="module" src="./assets/demo.js"></script></head><body>selected</body></html>')
        self.manifest,archive=web_release.build(source,"web-1","1.16.0","b"*40,
                                               core_version=__version__,kit_commit="a"*40)
        self.key=Ed25519PrivateKey.generate()
        self.public=self.key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        (self.root/"manifest.json").write_bytes(self.manifest)
        (self.root/"manifest.sig").write_bytes(self.key.sign(self.manifest))
        (self.root/"bundle.zip").write_bytes(archive)
        self.wrapper=self.root/"test_transport.py"
        self.wrapper.write_text("""
import json,runpy,sys
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from workflow_studio.runtime import web_download
def fetch(url,limit,**kwargs):
    if kwargs.get("index"):
        return json.dumps([dict(tag_name="web-1",draft=False,prerelease=False)]).encode()
    if url.endswith("manifest.json"):
        data=(root/"manifest.json").read_bytes()
    elif url.endswith("manifest.sig"):
        data=(root/"manifest.sig").read_bytes()
    elif url.endswith(".zip"):
        data=(root/"bundle.zip").read_bytes()
    else:
        raise AssertionError("Unexpected fixture URL")
    assert len(data)<=limit
    return data
web_download._fetch=fetch
entry=str(root/"tools/studio_native_authoring.py")
sys.argv=[entry]
runpy.run_path(entry,run_name="__main__")
""",encoding="utf8")
        self.nonce="ad"*16
        self.cache=self.root/"config/workflow_studio/web_resource_cache"

    def launch(self, *, key=True, project_only=False):
        child=subprocess.Popen([sys.executable,"-I","-S","-B",str(self.wrapper)],
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=self.root)
        self.addCleanup(lambda:self.close(child))
        lines=queue.Queue()
        self.ids=set()
        self.fault=None
        self.signed_replies=0
        def write(frame):
            child.stdin.write(json.dumps(frame).encode("ascii")+b"\n")
            child.stdin.flush()
        hello=dict(kind="native-hello",protocol=3,nonce=self.nonce,publisherKey=self.public.hex() if key else None)
        if project_only:
            hello["startupMode"]="project-only"
        write(hello)
        def parent():
            try:
                while True:
                    raw=child.stdout.readline(185001)
                    if not raw:
                        return
                    msg=json.loads(raw)
                    if msg["kind"]=="native-ready":
                        lines.put(msg)
                        continue
                    assert msg["kind"]=="native-verify" and msg["protocol"]==3 and msg["nonce"]==self.nonce
                    manifest=base64.b64decode(msg["manifestBase64"],validate=True)
                    signature=base64.b64decode(msg["signatureBase64"],validate=True)
                    assert manifest==self.manifest and len(signature)==64
                    assert msg["manifestSha256"]==hashlib.sha256(manifest).hexdigest()
                    assert msg["requestId"] not in self.ids
                    self.ids.add(msg["requestId"])
                    try:
                        self.key.public_key().verify(signature,manifest)
                        valid=True
                    except InvalidSignature:
                        valid=False
                    self.signed_replies+=1
                    reply=dict(kind="native-verified",protocol=3,nonce=self.nonce,requestId=msg["requestId"],
                               manifestSha256=msg["manifestSha256"],verified=valid)
                    if self.fault:
                        reply.update(self.fault)
                    write(reply)
            except Exception as exc:
                lines.put(exc)
        thread=threading.Thread(target=parent,daemon=True)
        thread.start()
        ready=lines.get(timeout=12)
        if isinstance(ready,Exception):
            raise ready
        return child,ready

    @staticmethod
    def close(child):
        if not child.stdin.closed:
            child.stdin.close()
        try:
            child.wait(5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        child.stdout.close()
        child.stderr.close()

    def request(self,ready,action,**fields):
        origin="http://127.0.0.1:%d"%ready["port"]
        with urlopen(origin+"/",timeout=3) as response:
            page=response.read()
        token=re.search(rb'name="studio-session" content="([0-9a-f]{64})"',page)[1].decode()
        message=dict(api=1,action=action,**fields)
        with urlopen(Request(origin+"/api/web-resources",data=json.dumps(message).encode(),
                     headers={"Content-Type":"application/json","X-Studio-Session":token,"Origin":origin}),timeout=3) as res:
            return json.load(res)

    def wait(self,ready):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            value=self.request(ready,"status")
            if value["state"]!="running":
                return value
            time.sleep(.025)
        self.fail("Native manager operation timeout")

    def test_runtime_rejection_then_valid_check_prepare_select(self):
        child,ready=self.launch()
        self.assertEqual(ready["protocol"],3)
        self.assertEqual(ready["resourceStatus"],"no_selection")
        self.assertIsNone(ready["resource"])
        self.assertEqual(self.signed_replies,0)
        self.assertEqual(self.request(ready,"status")["state"],"idle")
        self.assertEqual(self.signed_replies,0)
        good=(self.root/"manifest.sig").read_bytes()
        (self.root/"manifest.sig").write_bytes(b"x"*64)
        self.request(ready,"check")
        self.assertEqual(self.wait(ready)["entries"][0]["state"],"unverified")
        self.assertEqual(child.poll(),None)
        (self.root/"manifest.sig").write_bytes(good)
        self.request(ready,"check")
        checked=self.wait(ready)
        self.assertEqual(checked["entries"][0]["state"],"verified_compatible_manifest")
        choice=dict(version="web-1",manifestSha256=web_release.digest(self.manifest))
        self.request(ready,"prepare",**choice)
        self.assertTrue(self.wait(ready)["entries"][0]["prepared"])
        self.request(ready,"select",**choice)
        result=self.wait(ready)
        self.assertEqual(result["selectionState"],"verified_pending")
        self.assertIsNone(result["loaded"])
        self.assertGreater(self.signed_replies,5)
        before=(self.cache/"selection/pending.json").read_bytes()
        self.close(child)
        self.assertEqual(child.returncode,0)
        reopened,new_ready=self.launch()
        self.assertEqual(new_ready["resourceStatus"],"verified_snapshot")
        self.assertEqual(new_ready["resource"]["resourceVersion"],"web-1")
        self.assertEqual((self.cache/"selection/pending.json").read_bytes(),before)
        self.assertEqual(self.request(new_ready,"status")["loaded"]["resourceVersion"],"web-1")
        self.close(reopened)

    def test_wrong_runtime_reply_is_terminal(self):
        child,ready=self.launch()
        self.fault=dict(nonce="b"*32)
        self.request(ready,"check")
        child.wait(12)
        self.assertNotEqual(child.returncode,0)
        self.assertFalse(self.cache.exists())

    def test_project_only_new_child_preserves_exact_pending_and_graph(self):
        from workflow_studio.runtime import web_candidate, web_selection
        # Create authentic pending state independently of the HTTP manager.
        manifest=self.manifest
        opts=dict(cache_root=self.cache,expected_version="web-1",trusted_public_key=self.public)
        web_candidate.stage_signed_candidate(manifest,(self.root/"bundle.zip").read_bytes(),
                                             self.key.sign(manifest),**opts)
        web_candidate.prepare_signed_candidate(**opts)
        web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(manifest),
                                              expected_core_version=__version__,**opts)
        pending=self.cache/"selection/pending.json"
        before=pending.read_bytes()
        child,ready=self.launch()
        self.assertEqual(ready["resourceStatus"],"verified_snapshot")
        self.assertGreater(self.signed_replies,0)
        def page(ready):
            origin="http://127.0.0.1:%d"%ready["port"]
            with urlopen(origin+"/",timeout=3) as res:
                return res.read()
        def authoring(ready, msg, token=None):
            origin="http://127.0.0.1:%d"%ready["port"]
            token=token or re.search(rb'name="studio-session" content="([0-9a-f]{64})"',page(ready))[1].decode()
            with urlopen(Request(origin+"/api/authoring",data=json.dumps(msg).encode(),
                headers={"Content-Type":"application/json","Origin":origin,"X-Studio-Session":token}),timeout=3) as res:
                return json.load(res)
        original=page(ready)
        old_token=re.search(rb'name="studio-session" content="([0-9a-f]{64})"',original)[1].decode()
        req=dict(api=1,action="load",workspace="maya-fbx")
        loaded=authoring(ready,req)
        saved=authoring(ready,dict(req,action="edit",revision=loaded["revision"],
                                  operations=[dict(kind="move",id="source",x=52,y=63)]))
        self.close(child)
        self.assertEqual(child.returncode,0)
        with self.assertRaises(OSError):
            page(ready)
        # Rust owns the decision to retry after actual DOM failure. This
        # fixture verifies the child contract, not a WebView DOM failure.
        self.nonce="be"*16
        retry,retry_ready=self.launch(key=False,project_only=True)
        self.assertEqual(retry_ready["nonce"],self.nonce)
        self.assertEqual(retry_ready["resourceStatus"],"project_requested")
        self.assertIsNone(retry_ready["resource"])
        self.assertEqual(self.signed_replies,0)
        self.assertNotEqual(retry_ready["port"],ready["port"])
        html=page(retry_ready)
        self.assertIn(b'<meta name="studio-resource-status" content="project_requested">',html)
        for marker in (b'studio-resource-manager',b'studio-native-resource-manager',b'studio-resource-manifest',
                       b'studio-resource-native-api',b'studio-resource-version'):
            self.assertNotIn(marker,html)
        with self.assertRaises(HTTPError) as denied:
            self.request(retry_ready,"status")
        self.assertEqual(denied.exception.code,404)
        with self.assertRaises(HTTPError) as stale:
            authoring(retry_ready,req,old_token)
        self.assertEqual(stale.exception.code,403)
        self.assertEqual(authoring(retry_ready,req),saved)
        self.assertEqual(pending.read_bytes(),before)
        self.close(retry)
        self.assertEqual(retry.returncode,0)
        self.nonce="cf"*16
        third,third_ready=self.launch()
        self.assertEqual(third_ready["resourceStatus"],"verified_snapshot")
        self.assertEqual(authoring(third_ready,req),saved)
        self.assertEqual(pending.read_bytes(),before)
        self.close(third)

    def test_invalid_project_only_modes_never_announce_port(self):
        entry=self.root/"tools/studio_native_authoring.py"
        base=dict(kind="native-hello",protocol=3,nonce=self.nonce,publisherKey=None,startupMode="project-only")
        for invalid in (dict(base,publisherKey=self.public.hex()),dict(base,startupMode="anything"),
                        dict(base,startupMode=False),dict(base,protocol=2),
                        dict(base,protocol=1),dict(base,url="https://example.invalid")):
            with self.subTest(invalid=invalid):
                result=subprocess.run([sys.executable,"-I","-S","-B",str(entry)],
                    input=json.dumps(invalid).encode()+b"\n",capture_output=True,timeout=8,cwd=self.root)
                self.assertNotEqual(result.returncode,0)
                self.assertEqual(result.stdout,b"")

    def test_null_key_no_manager(self):
        child,ready=self.launch(key=False)
        self.assertEqual(ready["resourceStatus"],"publisher_unconfigured")
        self.assertEqual(self.signed_replies,0)
        with self.assertRaises(HTTPError) as result:
            self.request(ready,"status")
        self.assertEqual(result.exception.code,404)
        self.close(child)
