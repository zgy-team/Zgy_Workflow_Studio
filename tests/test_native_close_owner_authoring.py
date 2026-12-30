"""P4 explicitly negotiated real native entry, never a Web close endpoint."""
from http.client import HTTPConnection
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
from threading import Thread
import unittest
from uuid import uuid4

from workflow_studio.version import __version__
from workflow_studio.runtime import web_release
try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey=None

ROOT = Path(__file__).resolve().parents[1]
NONCE = "a" * 32
WORKSPACE = "maya-fbx"


def hello(protocol=4):
    value = dict(kind="native-hello", protocol=protocol, nonce=NONCE, publisherKey=None)
    if protocol == 4:
        value["closeControl"] = 1
    return value


def command(action, close_id, **fields):
    return dict(kind="native-close-control", protocol=1, nonce=NONCE,
                action=action, closeId=close_id, **fields)


class NativeCloseOwnerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="studio-close-owner-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        shutil.copytree(ROOT/"workflow_studio",self.root/"workflow_studio",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (self.root/"tools").mkdir()
        self.entry=self.root/"tools"/"studio_native_authoring.py"
        shutil.copyfile(ROOT/"tools"/self.entry.name,self.entry)
        shutil.copyfile(ROOT/"launch_web_studio.py",self.root/"launch_web_studio.py")
        folder=self.root/"desktop"/"web"/"dist"
        folder.mkdir(parents=True)
        (folder/"index.html").write_text(
            '<html><head><meta name="studio-product-version" content="'+__version__+
            '"></head><body>fixture</body></html>',encoding="utf8")

    def launch(self, message, entry=None):
        process=subprocess.Popen([sys.executable,"-I","-S","-B",str(entry or self.entry)],cwd=self.root,
                                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.addCleanup(self.stop,process)
        lines=queue.Queue()
        def reader():
            while True:
                raw=process.stdout.readline(185001)
                lines.put(json.loads(raw) if raw else None)
                if not raw:
                    return
        Thread(target=reader,daemon=True).start()
        self.write(process,message)
        return process,lines

    @staticmethod
    def stop(process):
        if not process.stdin.closed:
            process.stdin.close()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stdout.close()
        process.stderr.close()

    @staticmethod
    def write(process,message):
        process.stdin.write(json.dumps(message).encode()+b"\n")
        process.stdin.flush()

    def page(self,ready):
        connection=HTTPConnection("127.0.0.1",ready["port"],timeout=8)
        connection.request("GET","/")
        with connection.getresponse() as response:
            self.assertEqual(response.status,200)
            body=response.read()
        connection.close()
        self.assertNotIn(b"closeControl",body)
        return re.search(rb'name="studio-session" content="([0-9a-f]{64})"',body)[1].decode()

    def post(self,ready,token,action,path="/api/authoring",**fields):
        connection=HTTPConnection("127.0.0.1",ready["port"],timeout=8)
        try:
            connection.request("POST",path,json.dumps(dict(api=1,action=action,workspace=WORKSPACE,**fields)),
                               {"Content-Type":"application/json","X-Studio-Session":token,
                                "Origin":f"http://127.0.0.1:{ready['port']}"})
            with connection.getresponse() as response:
                raw=response.read()
                return response.status,json.loads(raw) if response.status==200 else raw
        finally:
            connection.close()

    def test_actual_sidecar_owner_negotiation_and_exact_gate(self):
        process,lines=self.launch(hello())
        ready=lines.get(timeout=8)
        self.assertEqual(ready["kind"],"native-ready")
        self.assertEqual(ready["protocol"],4)
        self.assertEqual(ready["closeControl"],1)
        token=self.page(ready)
        code,loaded=self.post(ready,token,"load")
        self.assertEqual(code,200)
        code,edited=self.post(ready,token,"edit",revision=loaded["revision"],
                              operations=[dict(kind="rename",name="actual P4")])
        self.assertEqual(code,200)
        disk=self.root/"config"/"workflow_studio"/"web_graph"/WORKSPACE/"workspace.json"
        before=disk.read_bytes()
        close_id=uuid4().hex
        exact=dict(workspace=WORKSPACE,revision=edited["revision"])
        def call(action,status,**fields):
            self.write(process,command(action,close_id,**fields))
            expected=dict(command(action,close_id,**fields),kind="native-close-result",status=status)
            self.assertEqual(lines.get(timeout=8),expected)
        call("arm","armed")
        call("prepare","sealed",**exact)
        self.assertEqual(self.post(ready,token,"load")[0],409)
        self.assertEqual(self.post(ready,token,"prepare",path="/api/native-close")[0],404)
        call("status","sealed",**exact)
        call("prepare","blocked",**exact)
        call("cancel","released",**exact)
        call("status","released",**exact)
        self.assertEqual(self.post(ready,token,"load")[1]["revision"],edited["revision"])
        self.assertEqual(disk.read_bytes(),before)
        self.assertIsNone(process.poll())

    @unittest.skipUnless(Ed25519PrivateKey is not None,"external signer fixture unavailable")
    def test_resource_verification_can_interleave_private_close(self):
        # Keep official network bytes synthetic, with a real signed manifest,
        # actual isolated Python child, real manager and external verification.
        key=Ed25519PrivateKey.generate()
        public=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        source=self.root/"signed"
        (source/"assets").mkdir(parents=True)
        (source/"assets"/"demo.js").write_bytes(b"/* fixture */")
        (source/"index.html").write_text(
            '<html><head><meta name="studio-product-version" content="'+__version__+'">'
            '<meta name="studio-resource-version" content="web-1">'
            '<meta name="studio-ui-kit-version" content="1.16.0">'
            '<meta name="studio-ui-kit-commit" content="'+"a"*40+'">'
            '<script type="module" src="./assets/demo.js"></script></head><body>fixture</body></html>',
            encoding="utf8")
        manifest,archive=web_release.build(source,"web-1","1.16.0","b"*40,
                                           core_version=__version__,kit_commit="a"*40)
        (self.root/"manifest.json").write_bytes(manifest)
        (self.root/"manifest.sig").write_bytes(key.sign(manifest))
        (self.root/"bundle.zip").write_bytes(archive)
        wrapper=self.root/"fixture_transport.py"
        wrapper.write_text("""import json,runpy,sys
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from workflow_studio.runtime import web_download
def fetch(url,limit,**kwargs):
    if kwargs.get("index"):
        return json.dumps([dict(tag_name="web-1",draft=False,prerelease=False)]).encode()
    for name in ("manifest.json","manifest.sig","zip"):
        if url.endswith(name):
            data=(root/("bundle.zip" if name=="zip" else name)).read_bytes()
            assert len(data)<=limit
            return data
    raise AssertionError("Unexpected fixture URL")
web_download._fetch=fetch
entry=str(root/"tools/studio_native_authoring.py")
sys.argv=[entry]
runpy.run_path(entry,run_name="__main__")
""",encoding="utf8")
        process,lines=self.launch(dict(hello(),publisherKey=public.hex()),wrapper)
        ready=lines.get(timeout=8)
        self.assertEqual(ready["kind"],"native-ready")
        self.assertEqual(ready["protocol"],4)
        token=self.page(ready)
        _,loaded=self.post(ready,token,"load")
        exact=dict(workspace=WORKSPACE,revision=loaded["revision"])
        connection=HTTPConnection("127.0.0.1",ready["port"],timeout=8)
        connection.request("POST","/api/web-resources",json.dumps(dict(api=1,action="check")),
                           {"Content-Type":"application/json","X-Studio-Session":token,
                            "Origin":f"http://127.0.0.1:{ready['port']}"})
        with connection.getresponse() as response:
            self.assertEqual(response.status,200)
            self.assertEqual(json.loads(response.read())["state"],"running")
        connection.close()
        verify=lines.get(timeout=8)
        self.assertEqual(verify["kind"],"native-verify")
        self.assertEqual(verify["protocol"],4)
        self.assertEqual(base64.b64decode(verify["manifestBase64"],validate=True),manifest)
        signature=base64.b64decode(verify["signatureBase64"],validate=True)
        key.public_key().verify(signature,manifest)
        close_id=uuid4().hex
        self.write(process,command("arm",close_id))
        self.assertEqual(lines.get(timeout=3)["status"],"armed")
        self.write(process,command("prepare",close_id,**exact))
        self.assertEqual(lines.get(timeout=3)["status"],"blocked")
        self.write(process,command("cancel",close_id,**exact))
        self.assertEqual(lines.get(timeout=3)["status"],"released")
        # The reader remained the exact verification owner while control
        # replies were emitted. The actual accepted resource job completes.
        self.write(process,dict(kind="native-verified",protocol=4,nonce=NONCE,
                               requestId=verify["requestId"],manifestSha256=hashlib.sha256(manifest).hexdigest(),verified=True))
        import time
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            connection=HTTPConnection("127.0.0.1",ready["port"],timeout=8)
            connection.request("POST","/api/web-resources",json.dumps(dict(api=1,action="status")),
                               {"Content-Type":"application/json","X-Studio-Session":token,
                                "Origin":f"http://127.0.0.1:{ready['port']}"})
            with connection.getresponse() as response:
                value=json.loads(response.read())
            connection.close()
            if value["state"]!="running":
                break
            time.sleep(.025)
        self.assertEqual(value["entries"][0]["state"],"verified_compatible_manifest")
        self.assertIsNone(process.poll())

    def test_legacy_p3_does_not_negotiate_p4(self):
        process,lines=self.launch(hello(3))
        ready=lines.get(timeout=8)
        self.assertEqual(ready["protocol"],3)
        self.assertNotIn("closeControl",ready)
        token=self.page(ready)
        self.assertEqual(self.post(ready,token,"load")[0],200)
        self.write(process,command("arm",uuid4().hex))
        self.assertIsNone(lines.get(timeout=8))
        self.assertNotEqual(process.wait(timeout=8),0)

    def test_invalid_or_unnegotiated_hello(self):
        for bad in (dict(hello(),closeControl=True),dict(hello(),closeControl=0),
                    dict(hello(3),closeControl=1),dict(hello(),startupMode="project-only"),
                    dict(hello(),command="ignored")):
            with self.subTest(bad=bad):
                process,lines=self.launch(bad)
                self.assertIsNone(lines.get(timeout=8))
                self.assertNotEqual(process.wait(timeout=8),0)

    def test_wrong_nonce_rejected_without_graph_write(self):
        process,lines=self.launch(hello())
        ready=lines.get(timeout=8)
        token=self.page(ready)
        self.assertEqual(self.post(ready,token,"load")[0],200)
        self.write(process,dict(command("arm",uuid4().hex),nonce="b"*32))
        self.assertIsNone(lines.get(timeout=8))
        self.assertNotEqual(process.wait(timeout=8),0)
        self.assertFalse((self.root/"config"/"workflow_studio"/"web_graph"/WORKSPACE/"workspace.json").exists())


if __name__=="__main__":
    unittest.main()
