"""Private owner binding contract over actual loopback; no browser auth."""
from concurrent.futures import ThreadPoolExecutor
import time
import unittest
from workflow_studio.runtime.bridge.owner import HostViewOwner
from workflow_studio.runtime.bridge.protocol import new_id,make_snapshot
from workflow_studio.runtime.bridge.service import BridgeServer


class PrivateOwnerTests(unittest.TestCase):
    def setUp(self):
        self.t=1.;self.s=make_snapshot(new_id(),"private scene name","Z:/private/file.blend",True,"OBJECT",102,[101,105],30,["secret-object-name"])
        self.server=BridgeServer("blender","fixture",lambda:self.s,
            inspector=lambda:dict(meshes=2,cameras=1,armatures=0,libraries=0,fps=30,playback=[101,105]),
            target_checker=lambda checks:[dict(row,status="eligible") for row in checks]).start()
        self.addCleanup(self.server.stop)
        self.pool=ThreadPoolExecutor(1);self.addCleanup(self.pool.shutdown)
        self.owner=HostViewOwner(new_id(),new_id(),clock=lambda:self.t);self.addCleanup(self.owner.close)

    def call(self,op,body=None,*,owner=None,overrides=None):
        owner=owner or self.owner
        req=dict(nonce=owner.nonce,window=owner.window,id=new_id(),op=op,body=body if body is not None else {})
        req.update(overrides or {})
        future=self.pool.submit(owner.dispatch,req)
        deadline=time.monotonic()+5
        while not future.done() and time.monotonic()<deadline:
            self.server.pump();time.sleep(.005)
        return future.result(timeout=1)

    def pair(self,owner=None):
        return self.call("pair",dict(pairing_code=self.server.pairing.code(),host="blender"),owner=owner)

    def test_private_binding_expiry_replay_and_minimum_projection(self):
        self.assertTrue(self.pair()["ok"])
        value=self.call("read");receipt=value["receipt"]
        self.assertEqual(value["view"]["selection_count"],1)
        for secret in ("private","secret-object",self.server.pairing.code(),self.server.endpoint_id,self.owner.window,self.owner.nonce,receipt):
            self.assertNotIn(secret,str(value["view"]))
        for kind in ("window","nonce"):
            self.assertEqual(self.call("report",dict(receipt=receipt),overrides={kind:new_id()})["error"],"scope")
        self.assertEqual(self.call("report",dict(receipt=receipt))["view"]["meshes"],2)
        checks=[dict(name="secret-object-name",format="fbx")]
        result=self.call("check",dict(receipt=receipt,checks=checks))
        self.assertEqual(result["view"],dict(kind="targets",host="blender",checks=[dict(index=1,format="fbx",status="eligible")]))
        ident=new_id();self.assertTrue(self.call("read",overrides={"id":ident})["ok"])
        self.assertEqual(self.call("read",overrides={"id":ident})["error"],"replay")
        receipt=self.call("read")["receipt"];self.t+=30
        self.assertEqual(self.call("report",dict(receipt=receipt))["error"],"stale")
        receipt=self.call("read")["receipt"]
        self.assertTrue(self.call("disconnect")["ok"])
        self.assertEqual(self.call("report",dict(receipt=receipt))["error"],"unpaired")

    def test_second_window_replaces_same_endpoint_session_and_stale_scene(self):
        self.pair();r=self.call("read")["receipt"]
        second=HostViewOwner(new_id(),new_id());self.addCleanup(second.close)
        self.assertTrue(self.pair(second)["ok"])
        self.assertEqual(self.call("report",dict(receipt=r))["error"],"session")
        r2=self.call("read",owner=second)["receipt"]
        changed=self.s.document();changed["scene_id"]=new_id()
        from workflow_studio.runtime.bridge.protocol import SceneSnapshot
        self.s=SceneSnapshot.parse(changed)
        self.assertEqual(self.call("report",dict(receipt=r2),owner=second)["error"],"scene_changed")
        self.assertEqual(self.call("report",dict(receipt=r2),owner=second)["error"],"stale")
        self.assertTrue(self.call("read",owner=second)["ok"])

    def test_bad_scope_and_unadvertised_operation_are_not_commands(self):
        self.assertEqual(self.call("pair",dict(pairing_code=self.server.pairing.code(),host="blender"),
                                  overrides={"window":new_id()})["error"],"scope")
        self.assertEqual(self.call("read")["error"],"unpaired")
        self.assertEqual(self.call("execute",dict(script="ignored"))["error"],"invalid")
        self.assertEqual(self.call("pair",dict(pairing_code=self.server.pairing.code(),host="blender",path="/tmp"))["error"],"invalid")
        self.assertTrue(self.pair()["ok"])
        receipt=self.call("read")["receipt"]
        self.assertEqual(self.call("check",dict(receipt=receipt,checks=[dict(name="A",format="abc")]))["error"],"invalid")

    def test_maya_snapshot_only(self):
        maya=BridgeServer("maya","fixture",lambda:make_snapshot(new_id(),"untitled","",False,"maya",1,[1,2],24,[])).start()
        try:
            self.assertTrue(self.call("pair",dict(pairing_code=maya.pairing.code(),host="maya"))["ok"])
            # No SDK calls outside the actual loopback owner pump.
            f=self.pool.submit(self.owner.dispatch,dict(nonce=self.owner.nonce,window=self.owner.window,id=new_id(),op="read",body={}))
            deadline=time.monotonic()+5
            while not f.done() and time.monotonic()<deadline:maya.pump();time.sleep(.005)
            value=f.result(timeout=1);self.assertEqual(value["view"]["host"],"maya")
            self.assertEqual(self.call("report",dict(receipt=value["receipt"]))["error"],"unsupported")
            self.assertEqual(self.call("check",dict(receipt=value["receipt"],checks=[dict(name="A",format="fbx")]))["error"],"unsupported")
        finally:maya.stop()
