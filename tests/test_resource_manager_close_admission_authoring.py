"""Private close-admission lease covers an async trusted resource actor.

Uses real fixture-signed package verification, graph revision checks and
pending selection I/O; only official network transport is replaced. No
public HTTP/native close route is enabled by this private harness.
"""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.native_close import NativeCloseGate, CloseGateConflict
from workflow_studio.runtime import web_download, web_release, web_selection
from workflow_studio.runtime.web_resource_manager import WebResourceManager
from workflow_studio.runtime.web_resource_snapshot import SignedResourceConfig
from workflow_studio.version import __version__

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


@unittest.skipUnless(Ed25519PrivateKey is not None,"optional fixture Ed25519")
class ResourceManagerCloseAdmissionTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.cache=self.root/"cache"
        source=self.root/"fixture"
        (source/"assets").mkdir(parents=True)
        (source/"assets/demo.js").write_bytes(b"/* inert fixture */")
        (source/"index.html").write_text('<html><head>'
            '<meta name="studio-product-version" content="'+__version__+'">'
            '<meta name="studio-resource-version" content="web-1">'
            '<meta name="studio-ui-kit-version" content="1.16.0">'
            '<meta name="studio-ui-kit-commit" content="'+"a"*40+'">'
            '<script type="module" src="./assets/demo.js"></script></head></html>')
        self.manifest,self.archive=web_release.build(source,"web-1","1.16.0","b"*40,
                                                    core_version=__version__,kit_commit="a"*40)
        key=Ed25519PrivateKey.generate()
        self.signature=key.sign(self.manifest)
        config=SignedResourceConfig(self.cache,key.public_key().public_bytes(
            serialization.Encoding.Raw,serialization.PublicFormat.Raw))
        self.authoring=GraphAuthoring(self.root/"drafts")
        self.workspace="maya-fbx"
        revision=self.authoring.dispatch(dict(api=1,action="load",workspace=self.workspace))["revision"]
        self.identity=("d"*32,self.workspace,revision)
        self.gate=NativeCloseGate(self.authoring.verify_close_checkpoint)
        self.manager=WebResourceManager(config,core_version=__version__,loaded=None,activity=self.gate.activity)
        self.addCleanup(self.manager.close)
        self.calls=[]
        self.block=None
        self.started=threading.Event()
        self.release=threading.Event()
        self.addCleanup(self.release.set)
        patcher=patch.object(web_download,"_fetch",side_effect=self.fetch)
        patcher.start()
        self.addCleanup(patcher.stop)

    def fetch(self,url,limit,**kwargs):
        self.calls.append(url)
        if kwargs.get("index"):
            kind="index"
            value=json.dumps([dict(tag_name="web-1",draft=False,prerelease=False)]).encode()
        elif url.endswith("manifest.json"):
            kind,value="manifest",self.manifest
        elif url.endswith("manifest.sig"):
            kind,value="signature",self.signature
        elif url.endswith(".zip"):
            kind,value="archive",self.archive
        else:
            raise AssertionError("Unexpected fixture URL")
        if self.block==kind:
            self.started.set()
            if not self.release.wait(5):
                raise TimeoutError("Fixture gate timed out")
        self.assertLessEqual(len(value),limit)
        return value

    def dispatch(self,action,**fields):
        # Simulate the outer trusted HTTP admission. The worker's own lease
        # must outlive this return, independent of the request lifetime.
        with self.gate.activity():
            return self.manager.dispatch(dict(api=1,action=action,**fields))

    def status(self):
        return self.manager.dispatch(dict(api=1,action="status"))

    def wait(self):
        deadline=time.monotonic()+6
        while time.monotonic()<deadline:
            result=self.status()
            if result["state"]!="running":
                return result
            time.sleep(.025)
        self.fail("Resource operation did not settle")

    def verify_gate_released(self):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            try:
                self.assertEqual(self.gate.prepare(*self.identity)["status"],"sealed")
                return
            except CloseGateConflict:
                time.sleep(.01)
        self.fail("Resource admission lease was not released")

    def test_background_transfer_and_pending_selection_hold_gate(self):
        choice=dict(version="web-1",manifestSha256=web_release.digest(self.manifest))
        self.block="index"
        self.assertEqual(self.dispatch("check")["state"],"running")
        self.assertTrue(self.started.wait(3))
        with self.assertRaises(CloseGateConflict):
            self.gate.prepare(*self.identity)
        self.assertEqual(self.dispatch("check")["state"],"running")
        self.release.set()
        self.assertEqual(self.wait()["state"],"complete")
        self.block="archive";self.started.clear();self.release.clear()
        self.assertEqual(self.dispatch("prepare",**choice)["state"],"running")
        self.assertTrue(self.started.wait(3))
        with self.assertRaises(CloseGateConflict):
            self.gate.prepare(*self.identity)
        self.release.set()
        self.assertTrue(self.wait()["entries"][0]["prepared"])
        self.assertFalse((self.cache/"selection").exists())
        self.started.clear();self.release.clear()
        original=web_selection.select_prepared_version
        def delayed(*args,**kwargs):
            result=original(*args,**kwargs)
            self.started.set()
            if not self.release.wait(5):
                raise TimeoutError("Fixture publication gate")
            return result
        with patch.object(web_selection,"select_prepared_version",side_effect=delayed):
            self.assertEqual(self.dispatch("select",**choice)["state"],"running")
            self.assertTrue(self.started.wait(3))
            # Even after atomic pending publication, readback/status still
            # runs. Do not let a close seal claim the operation completed.
            self.assertTrue((self.cache/"selection/pending.json").is_file())
            with self.assertRaises(CloseGateConflict):
                self.gate.prepare(*self.identity)
            self.release.set()
            self.assertEqual(self.wait()["selectionState"],"verified_pending")
        self.verify_gate_released()
        before=self.status()
        with self.assertRaises(CloseGateConflict):
            self.manager.dispatch(dict(api=1,action="check"))
        self.assertEqual(self.status(),before)
        self.assertEqual(self.gate.cancel(*self.identity)["status"],"released")
        self.assertFalse(list((self.root/"drafts").rglob("*.json")))

    def test_thread_start_failure_releases_lease(self):
        with patch("workflow_studio.runtime.web_resource_manager.threading.Thread.start",
                   side_effect=RuntimeError("fixture thread start failure")):
            self.assertEqual(self.dispatch("check")["state"],"failed")
        self.assertEqual(self.calls,[])
        self.verify_gate_released()

    def test_unexpected_worker_failure_releases_lease_but_reports_unknown(self):
        with patch.object(self.manager,"_perform",side_effect=RuntimeError("fixture projection failure")):
            self.dispatch("check")
            result=self.wait()
        self.assertEqual(result["state"],"failed")
        self.assertEqual(result["selectionState"],"unverified")
        self.assertIsNone(result["selection"])
        self.verify_gate_released()

    def test_local_check_failure_reports_unavailable_not_checking(self):
        with patch("workflow_studio.runtime.web_resource_manager.threading.Thread.start",
                   side_effect=RuntimeError("fixture thread start failure")):
            result=self.dispatch("check-local")
        self.assertEqual(result["state"],"failed")
        self.assertEqual(result["localState"],"unavailable")
        with patch.object(self.manager,"_perform",side_effect=RuntimeError("fixture projection failure")):
            self.dispatch("check-local")
            result=self.wait()
        self.assertEqual(result["state"],"failed")
        self.assertEqual(result["localState"],"unavailable")
        self.assertEqual(result["selectionState"],"unverified")
        self.verify_gate_released()
