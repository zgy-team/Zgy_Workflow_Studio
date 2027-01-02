"""Actual authenticated loopback requests under an unexposed native close gate.

The harness owns the exact internal factory. No production protocol/HTTP
close action is introduced; old native and ordinary browser startup remain
unchanged. Temporary signing and transport bytes are test-only.
"""
import json
from contextlib import contextmanager
from queue import Queue
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import re
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from launch_web_studio import server_for
from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.native_close import NativeCloseGate, CloseGateConflict
from workflow_studio.runtime import web_download, web_release
from workflow_studio.runtime.web_candidate import NativeManifestVerifier
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig
from workflow_studio.version import __version__

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.exceptions import InvalidSignature
except ImportError:
    Ed25519PrivateKey = None


class NativeCloseHTTPAdmissionTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.project=self.root/"project";self.project.mkdir()
        (self.project/"index.html").write_text("<html><head></head><body>fixture</body></html>")
        self.drafts=self.root/"drafts"
        self.workspace="maya-fbx"

    def start(self, **options):
        server=server_for(self.project,self.drafts,**options)
        thread=threading.Thread(target=server.serve_forever,args=(.025,),daemon=True)
        thread.start()
        def close():
            server.shutdown()
            thread.join(5)
            server.server_close()
        self.addCleanup(close)
        return server

    def call(self,server,action,path="/api/authoring",token=None,origin=None,**fields):
        url="http://127.0.0.1:%d"%server.server_port
        if token is None:
            with urlopen(url+"/",timeout=4) as response:
                token=re.search(rb'name="studio-session" content="([0-9a-f]{64})"',response.read())[1].decode()
        body=json.dumps(dict(api=1,action=action,**fields)).encode()
        try:
            with urlopen(Request(url+path,data=body,headers={"Content-Type":"application/json",
                         "Origin":origin or url,"X-Studio-Session":token}),timeout=5) as response:
                return response.status,json.load(response)
        except HTTPError as err:
            try:
                return err.code,(json.load(err) if err.headers.get_content_type()=="application/json" else None)
            finally:
                err.close()

    def identity(self,server):
        status,value=self.call(server,"load",workspace=self.workspace)
        self.assertEqual(status,200)
        return "a"*32,self.workspace,value["revision"]

    @contextmanager
    def admitted_completion(self, gate, after_response=None):
        """Observe the real gate's exit, not the earlier HTTP response.

        Test-only wrapper: the real gate increments/decrements admission
        unchanged. A queue item is emitted only after an admitted handler
        has actually returned through the original context manager.
        """
        original=gate.activity
        completed=Queue()
        @contextmanager
        def witnessed():
            with original():
                yield
                if after_response is not None:
                    after_response()
            completed.put(True)
        with patch.object(gate,"activity",witnessed):
            yield completed

    def test_actual_http_inflight_result_prevents_seal_and_fresh_checkpoint_required(self):
        server=self.start(native_project=True,native_close_gate=NativeCloseGate)
        gate=server.native_close_gate
        entered=threading.Event();release=threading.Event()
        hold_tail=threading.Event();response_sent=threading.Event();finish_tail=threading.Event()
        original=GraphAuthoring.dispatch
        def held(service,request):
            result=original(service,request)
            if request.get("action")=="edit":
                # Actual graph CAS already finished but response not yet
                # computed/delivered. Keep admission active.
                entered.set()
                if not release.wait(5):
                    raise TimeoutError("Fixture request gate")
            return result
        def after_response():
            if hold_tail.is_set():
                # dispatch_post has returned after writing the complete
                # Content-Length response, but original activity() has not
                # yet left its finally. Model scheduling in this real tail.
                response_sent.set()
                if not finish_tail.wait(5):
                    raise TimeoutError("Fixture response tail gate")
        with self.admitted_completion(gate,after_response) as completed:
            identity=self.identity(server)
            self.assertTrue(completed.get(timeout=3))
            hold_tail.set()
            with patch.object(GraphAuthoring,"dispatch",held),ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(self.call,server,"edit",workspace=self.workspace,revision=identity[2],
                                   operations=[dict(kind="move",id="source",x=45,y=67)])
                try:
                    self.assertTrue(entered.wait(3))
                    with self.assertRaises(CloseGateConflict):
                        gate.prepare(*identity)
                    release.set()
                    self.assertTrue(response_sent.wait(3))
                    status,saved=future.result(timeout=5)
                    self.assertEqual(status,200)
                    fresh=("b"*32,self.workspace,saved["revision"])
                    # Real client has consumed HTTP 200. Even its exact
                    # fresh revision is unsafe to seal while the handler
                    # still owns admission. Neither attempt may be sealed.
                    with self.assertRaises(CloseGateConflict):
                        gate.prepare(*identity)
                    with self.assertRaises(CloseGateConflict):
                        gate.prepare(*fresh)
                    self.assertEqual(gate.status(*fresh)["status"],"not-sealed")
                    self.assertTrue(completed.empty())
                finally:
                    release.set()
                    finish_tail.set()
                self.assertTrue(completed.get(timeout=3))
        with self.assertRaises(RevisionConflict):
            gate.prepare(*identity)
        self.assertEqual(gate.prepare(*fresh)["status"],"sealed")
        disk=list(self.drafts.rglob("*.json"))
        before={p:p.read_bytes() for p in disk}
        self.assertEqual(self.call(server,"load",workspace=self.workspace)[0],409)
        self.assertEqual(self.call(server,"edit",workspace=self.workspace,revision=saved["revision"],
                                  operations=[dict(kind="move",id="source",x=77,y=88)])[0],409)
        self.assertEqual(self.call(server,"load",workspace=self.workspace,token="wrong")[0],403)
        self.assertEqual(self.call(server,"load",workspace=self.workspace,origin="https://elsewhere.invalid")[0],403)
        self.assertEqual(self.call(server,"native-close-cancel",path="/api/native-close")[0],404)
        self.assertEqual({p:p.read_bytes() for p in disk},before)
        self.assertEqual(gate.cancel(*fresh)["status"],"released")
        self.assertEqual(self.call(server,"load",workspace=self.workspace),(200,saved))

    def test_default_and_unauthorized_gate_factory(self):
        with self.assertRaises(ValueError):
            server_for(self.project,self.drafts,native_close_gate=NativeCloseGate)
        with self.assertRaises(ValueError):
            server_for(self.project,self.drafts,native_project=True,native_close_gate=lambda _:None)
        self.assertIsNone(self.start().native_close_gate)
        old=self.start(native_project=True)
        self.assertIsNone(old.native_close_gate)
        self.assertEqual(self.call(old,"load",workspace=self.workspace)[0],200)
        self.assertEqual(self.call(old,"close-prepare",path="/api/native-close")[0],404)

    @unittest.skipUnless(Ed25519PrivateKey is not None,"optional signer")
    def test_actual_http_resource_background_after_ack_blocks_gate(self):
        key=Ed25519PrivateKey.generate()
        public=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        source=self.root/"source";(source/"assets").mkdir(parents=True)
        (source/"assets/demo.js").write_bytes(b"/* inert */")
        (source/"index.html").write_text('<html><head>'
            '<meta name="studio-product-version" content="'+__version__+'">'
            '<meta name="studio-resource-version" content="web-1">'
            '<meta name="studio-ui-kit-version" content="1.16.0">'
            '<meta name="studio-ui-kit-commit" content="'+"a"*40+'">'
            '<script type="module" src="./assets/demo.js"></script></head></html>')
        manifest,bundle=web_release.build(source,"web-1","1.16.0","b"*40,
                                         core_version=__version__,kit_commit="a"*40)
        def verify(data,signature):
            try:
                key.public_key().verify(signature,data)
                valid=True
            except InvalidSignature:
                valid=False
            return dict(manifestSha256=web_release.digest(data),verified=valid)
        cfg=SignedResourceConfig(self.root/"cache",public,verifier=NativeManifestVerifier(public,verify))
        server=self.start(native_project=True,native_close_gate=NativeCloseGate,signed_resources=cfg,
                          resource_manager=True,native_resource_manager=True)
        gate=server.native_close_gate
        identity=self.identity(server)
        started=threading.Event();release=threading.Event()
        def fetch(url,limit,**kwargs):
            if kwargs.get("index"):
                started.set()
                if not release.wait(5):
                    raise TimeoutError("Fixture index wait")
                return json.dumps([dict(tag_name="web-1",draft=False,prerelease=False)]).encode()
            if url.endswith("manifest.json"):return manifest
            if url.endswith("manifest.sig"):return key.sign(manifest)
            if url.endswith(".zip"):return bundle
            raise AssertionError("Unexpected fixture request")
        with patch.object(web_download,"_fetch",side_effect=fetch):
            try:
                status,value=self.call(server,"check",path="/api/web-resources")
                self.assertEqual((status,value["state"]),(200,"running"))
                self.assertTrue(started.wait(3))
                with self.assertRaises(CloseGateConflict):
                    gate.prepare(*identity)
            finally:
                release.set()
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                status,value=self.call(server,"status",path="/api/web-resources")
                if value["state"]!="running":
                    break
                time.sleep(.025)
            self.assertEqual(value["state"],"complete")
        deadline=time.monotonic()+2
        while True:
            try:
                self.assertEqual(gate.prepare(*identity)["status"],"sealed")
                break
            except CloseGateConflict:
                if time.monotonic()>deadline:raise
                time.sleep(.01)
        self.assertEqual(self.call(server,"status",path="/api/web-resources")[0],409)
        self.assertFalse((self.root/"cache/selection").exists())
        self.assertEqual(gate.cancel(*identity)["status"],"released")
        self.assertEqual(self.call(server,"status",path="/api/web-resources")[1]["state"],"complete")

    def test_clipboard_real_loopback_session_and_native_gate(self):
        a=self.start(native_project=True,native_close_gate=NativeCloseGate)
        b=self.start()
        ws=self.workspace
        with self.admitted_completion(a.native_close_gate) as completed:
            status,initial=self.call(a,'load',workspace=ws);self.assertEqual(status,200);self.assertTrue(completed.get(timeout=3))
            source=dict(workspace=ws,revision=initial['revision'],ids=['source','frames'])
            self.assertEqual(self.call(a,'clipboard-copy',origin='https://elsewhere.invalid',**source)[0],403)
            self.assertEqual(self.call(a,'clipboard-copy',token='wrong',**source)[0],403)
            status,cap=self.call(a,'clipboard-copy',**source);self.assertEqual(status,200);self.assertTrue(completed.get(timeout=3))
            self.assertFalse(self.drafts.exists())
            self.assertEqual(cap['count'],2)
            request=dict(workspace=ws,revision=initial['revision'],clipboardToken=cap['clipboardToken'],newIds=['copy_source','copy_frames'],x=1000,y=1200)
            self.assertEqual(self.call(b,'clipboard-paste',**request)[0],400)
            self.assertEqual(self.call(a,'clipboard-paste',token='wrong',**request)[0],403)
            self.assertFalse(self.drafts.exists())
            status,pasted=self.call(a,'clipboard-paste',**request);self.assertEqual(status,200);self.assertTrue(completed.get(timeout=3))
            self.assertEqual(pasted['pastedIds'],request['newIds'])
            self.assertEqual((pasted['workspace'],pasted['clipboardToken']),(ws,cap['clipboardToken']))
            self.assertEqual(len(pasted['graph']['nodes']),len(initial['graph']['nodes'])+2)
            self.assertEqual(len(pasted['graph']['edges']),len(initial['graph']['edges'])+1)
            path=self.drafts/ws/'workspace.json';original=path.read_bytes()
            self.assertEqual(self.call(a,'clipboard-paste',**request)[0],409);self.assertTrue(completed.get(timeout=3))
            identity=('f'*32,ws,pasted['revision'])
        self.assertEqual(a.native_close_gate.prepare(*identity)['status'],'sealed')
        self.assertEqual(self.call(a,'clipboard-copy',**dict(source,revision=pasted['revision']))[0],409)
        self.assertEqual(self.call(a,'clipboard-paste',**dict(request,revision=pasted['revision'],newIds=['again1','again2']))[0],409)
        self.assertEqual(path.read_bytes(),original)
        self.assertEqual(a.native_close_gate.cancel(*identity)['status'],'released')
        status,undone=self.call(a,'undo',workspace=ws,revision=pasted['revision']);self.assertEqual(status,200)
        self.assertEqual(undone['graph'],initial['graph'])
