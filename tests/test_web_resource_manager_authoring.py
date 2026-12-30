"""Real loopback HTTP resource operations using temporary signed asset transport."""
import json
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from launch_web_studio import server_for
from workflow_studio.runtime import web_candidate, web_download, web_release, web_selection
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig
from workflow_studio.version import __version__

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


@unittest.skipUnless(Ed25519PrivateKey is not None, "optional Ed25519 backend")
class ResourceManagerHTTPTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.cache=self.root/"cache"
        self.project=self.root/"project"
        self.project.mkdir()
        (self.project/"index.html").write_text("<html><head></head><body>original</body></html>")
        self.key=Ed25519PrivateKey.generate()
        self.config=SignedResourceConfig(self.cache,self.key.public_key().public_bytes(
            serialization.Encoding.Raw,serialization.PublicFormat.Raw))
        source=self.root/"source"
        (source/"assets").mkdir(parents=True)
        (source/"assets"/"demo.js").write_bytes(b"/* fixture */")
        (source/"index.html").write_text('<html><head>'
            '<meta name="studio-product-version" content="'+__version__+'">'
            '<meta name="studio-resource-version" content="web-1">'
            '<meta name="studio-ui-kit-version" content="1.16.0">'
            '<meta name="studio-ui-kit-commit" content="'+"a"*40+'"><script src="./assets/demo.js"></script></head><body>fixture</body></html>')
        self.manifest,self.archive=web_release.build(source,"web-1","1.16.0","b"*40,
                                                    core_version=__version__,kit_commit="a"*40)
        self.signature=self.key.sign(self.manifest)
        self.calls=[]
        self.block=None
        self.broken_archive=False
        self.broken_signature=False
        self.addCleanup(lambda: self.block.set() if self.block else None)
        patcher=patch.object(web_download,"_fetch",side_effect=self.fetch)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fetch(self,url,limit,**kwargs):
        self.calls.append(url)
        if kwargs.get("index"):
            if self.block:
                self.block.wait(3)
            return json.dumps([dict(tag_name="web-1",draft=False,prerelease=False)]).encode()
        if url.endswith("manifest.json"):
            return self.manifest
        if url.endswith("manifest.sig"):
            return b"x"*64 if self.broken_signature else self.signature
        if url.endswith(".zip"):
            if self.broken_archive:
                raise OSError("fixture failure")
            return self.archive
        raise AssertionError("Unexpected fixture URL")

    def start(self,**kwargs):
        server=server_for(self.project,self.root/"drafts",**kwargs)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        def close():
            server.shutdown()
            thread.join()
            server.server_close()
        self.addCleanup(close)
        return server

    def request(self,server,action,*,token=None,origin=None,choice=None):
        url="http://127.0.0.1:%d/"%server.server_port
        if token is None:
            with urlopen(url,timeout=3) as response:
                token=re.search(rb'name="studio-session" content="([0-9a-f]{64})"',response.read())[1].decode()
        body=dict(api=1,action=action)
        body.update(choice or {})
        try:
            with urlopen(Request(url+"api/web-resources",data=json.dumps(body).encode(),
                headers={"Content-Type":"application/json","Origin":origin or url.rstrip("/"),
                         "X-Studio-Session":token}),timeout=3) as response:
                return response.status,json.load(response)
        except HTTPError as exc:
            return exc.code,None if exc.headers.get_content_type()!="application/json" else json.load(exc)

    def wait(self,server):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            code,value=self.request(server,"status")
            self.assertEqual(code,200)
            if value["state"]!="running":
                return value
            time.sleep(.025)
        self.fail("Operation did not settle")

    def test_real_http_signed_flow_and_preserved_pending(self):
        server=self.start(signed_resources=self.config,resource_manager=True)
        self.assertEqual(self.request(server,"status")[1]["state"],"idle")
        self.assertEqual(self.request(server,"status")[1]["validForSeconds"],0)
        self.assertEqual(self.calls,[])
        self.assertEqual(self.request(server,"check",token="")[0],403)
        self.assertEqual(self.request(server,"check",token="wrong")[0],403)
        self.assertEqual(self.request(server,"check",origin="https://example.invalid")[0],403)
        self.assertEqual(self.calls,[])
        self.block=threading.Event()
        self.assertEqual(self.request(server,"check")[0],200)
        self.assertEqual(self.request(server,"check")[1]["state"],"running")
        self.assertEqual(self.request(server,"prepare",choice={"version":"web-1","manifestSha256":"0"*64})[0],409)
        self.block.set()
        checked=self.wait(server)
        self.assertEqual(checked["state"],"complete")
        self.assertGreater(checked["validForSeconds"],0)
        self.assertLessEqual(checked["validForSeconds"],60)
        self.assertEqual(checked["entries"][0]["state"],"verified_compatible_manifest")
        choice={"version":"web-1","manifestSha256":web_release.digest(self.manifest)}
        self.assertEqual(self.request(server,"prepare",choice={**choice,"manifestSha256":"0"*64})[0],400)
        self.assertEqual(self.request(server,"select",choice=choice)[0],400)
        self.broken_archive=True
        self.assertEqual(self.request(server,"prepare",choice=choice)[0],200)
        self.assertEqual(self.wait(server)["state"],"failed")
        self.assertFalse(self.cache.exists())
        self.broken_archive=False
        self.assertEqual(self.request(server,"prepare",choice=choice)[0],200)
        prepared=self.wait(server)
        self.assertTrue(prepared["entries"][0]["prepared"])
        self.assertFalse((self.cache/"selection").exists())
        self.assertEqual(self.request(server,"select",choice=choice)[0],200)
        selected=self.wait(server)
        self.assertEqual(selected["selectionState"],"verified_pending")
        self.assertIsNone(selected["loaded"])
        pointer=self.cache/"selection/pending.json"
        before=pointer.read_bytes()
        with urlopen("http://127.0.0.1:%d/"%server.server_port) as response:
            self.assertIn(b"original",response.read())
        self.broken_signature=True
        self.assertEqual(self.request(server,"check")[0],200)
        self.assertEqual(self.wait(server)["entries"][0]["state"],"unverified")
        self.assertEqual(self.request(server,"select",choice=choice)[0],400)
        self.assertEqual(pointer.read_bytes(),before)
        self.broken_signature=False
        self.assertEqual(self.request(server,"check")[0],200)
        self.assertTrue(self.wait(server)["entries"][0]["prepared"])
        pointer.write_bytes(b"damaged pending")
        self.assertEqual(self.request(server,"select",choice=choice)[0],200)
        failure=self.wait(server)
        self.assertEqual(failure["state"],"failed")
        self.assertEqual(failure["selectionState"],"unverified")
        self.assertEqual(pointer.read_bytes(),b"damaged pending")

    def test_incompatible_pending_can_only_be_replaced_by_explicit_compatible_selection(self):
        source=self.root/"source"
        html=(source/"index.html").read_text().replace(__version__,"0.1.1-dev").replace("web-1","web-2")
        (source/"index.html").write_text(html)
        manifest,archive=web_release.build(source,"web-2","1.16.0","b"*40,core_version="0.1.1-dev",kit_commit="a"*40)
        opts=dict(cache_root=self.cache,expected_version="web-2",trusted_public_key=self.config.public_key)
        web_candidate.stage_signed_candidate(manifest,archive,self.key.sign(manifest),**opts)
        web_candidate.prepare_signed_candidate(**opts)
        web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(manifest),
                                              expected_core_version="0.1.1-dev",**opts)
        pointer=self.cache/"selection/pending.json"
        before=pointer.read_bytes()
        server=self.start(signed_resources=self.config,resource_manager=True)
        state=self.request(server,"status")[1]
        self.assertEqual(state["selectionState"],"incompatible_pending")
        self.assertEqual(state["selection"]["coreVersion"],"0.1.1-dev")
        self.assertIsNone(state["loaded"])
        choice={"version":"web-1","manifestSha256":web_release.digest(self.manifest)}
        self.assertEqual(self.request(server,"check")[0],200)
        self.wait(server)
        self.assertEqual(self.request(server,"prepare",choice=choice)[0],200)
        self.assertEqual(self.wait(server)["selectionState"],"incompatible_pending")
        self.assertEqual(pointer.read_bytes(),before)
        self.assertEqual(self.request(server,"select",choice=choice)[0],200)
        self.assertEqual(self.wait(server)["selectionState"],"verified_pending")
        self.assertNotEqual(pointer.read_bytes(),before)

    def test_offline_listing_selection_and_signed_conflict_memory(self):
        first = dict(version="web-1", manifestSha256=web_release.digest(self.manifest))
        opts = dict(cache_root=self.cache, expected_version="web-1", trusted_public_key=self.config.public_key)
        web_candidate.stage_signed_candidate(self.manifest,self.archive,self.signature,**opts)
        web_candidate.prepare_signed_candidate(**opts)
        server=self.start(signed_resources=self.config,resource_manager=True)
        self.assertEqual(self.request(server,"select-local",choice=first)[0],400)
        self.assertEqual(self.request(server,"check-local")[0],200)
        status=self.wait(server)
        self.assertEqual(self.calls,[])
        self.assertEqual(status["localEntries"][0]["state"],"verified_compatible_local")
        self.assertEqual(self.request(server,"select-local",choice=first)[0],200)
        status=self.wait(server)
        self.assertEqual(status["selectionState"],"verified_pending")
        self.assertIsNone(status["loaded"])
        self.assertEqual(self.calls,[])
        pointer=self.cache/"selection/pending.json"
        before=pointer.read_bytes()
        # A second valid publisher signature for the *same* ID is a conflict.
        old=(self.manifest,self.archive,self.signature)
        source=self.root/"source"
        (source/"assets/demo.js").write_bytes(b"/* different authentic build */")
        self.manifest,self.archive=web_release.build(source,"web-1","1.16.0","c"*40,
            core_version=__version__,kit_commit="a"*40)
        self.signature=self.key.sign(self.manifest)
        second=dict(version="web-1",manifestSha256=web_release.digest(self.manifest))
        self.assertNotEqual(first,second)
        self.assertEqual(self.request(server,"check")[0],200)
        status=self.wait(server)
        self.assertEqual(status["entries"][0]["state"],"identity_conflict")
        self.assertEqual(status["localEntries"][0]["state"],"identity_conflict")
        self.assertEqual(self.request(server,"prepare",choice=second)[0],400)
        self.assertEqual(self.request(server,"select-local",choice=first)[0],400)
        # Returning the original declaration after a broken index cannot clear
        # the previously authenticated conflicting version during this session.
        self.manifest,self.archive,self.signature=old
        self.broken_signature=True
        self.assertEqual(self.request(server,"check")[0],200)
        self.assertEqual(self.wait(server)["localEntries"][0]["state"],"identity_conflict")
        self.broken_signature=False
        self.assertEqual(self.request(server,"check")[0],200)
        self.assertEqual(self.wait(server)["entries"][0]["state"],"identity_conflict")
        self.assertEqual(self.request(server,"select",choice=first)[0],400)
        self.assertEqual(pointer.read_bytes(),before)
        self.assertEqual(self.request(server,"check-local")[0],200)
        self.assertEqual(self.wait(server)["localEntries"][0]["state"],"identity_conflict")
        self.assertEqual(pointer.read_bytes(),before)

    def test_conflict_memory_is_bounded_and_unverified_hint_does_not_conflict(self):
        from workflow_studio.runtime.web_resource_manager import WebResourceManager
        manager=WebResourceManager(self.config,core_version=__version__,loaded=None)
        manager._observe([dict(version="web-1")])
        self.assertEqual(manager._seen_digest,{})
        manager._observe([dict(version="web-%d"%n,manifestSha256="a"*64) for n in range(1,129)])
        self.assertEqual(len(manager._seen_digest),128)
        manager._observe([dict(version="web-129",manifestSha256="b"*64)])
        self.assertTrue(manager._conflict_overflow)
        self.assertEqual(len(manager._seen_digest),128)
        self.assertTrue(manager._conflicted("web-1"))
        with self.assertRaises(ValueError):
            manager.dispatch(dict(api=1,action="select-local",version="web-1",manifestSha256="a"*64))

    def test_unconfigured_and_native_gate(self):
        ordinary=self.start()
        self.assertEqual(self.request(ordinary,"status")[0],404)
        with self.assertRaises(ValueError):
            self.start(signed_resources=self.config,resource_manager=True,native_project=True)
        with self.assertRaises(ValueError):
            self.start(resource_manager=True)
