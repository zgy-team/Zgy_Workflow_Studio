"""Finite typed current-scene count report over the actual paired local bridge."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
import unittest

from workflow_studio.runtime.bridge.client import BridgeClient
from workflow_studio.runtime.bridge.connections import ConnectionHub
from workflow_studio.runtime.bridge.protocol import (
    BridgeError,REPORT_CAPABILITY,auth_wrap,auth_unwrap,make_snapshot,new_id,
    request,report_binding,parse_request,parse_scene_report,snapshot_identity,
)
from workflow_studio.runtime.bridge.service import BridgeServer
from workflow_studio.runtime.bridge.transport import LOOPBACK,send,receive

ROOT=Path(__file__).resolve().parents[1]


class SceneReportBridgeTests(unittest.TestCase):
    def setUp(self):
        self.state=dict(scene_id=new_id(),frame=101.5)
        self.owner=threading.get_ident()
        self.count=0
        self.pool=ThreadPoolExecutor(max_workers=2)
        def read():
            self.assertEqual(threading.get_ident(),self.owner)
            return make_snapshot(self.state["scene_id"],"Fixture","",True,"OBJECT",self.state["frame"],
                                 [101,105],30,["Body"])
        def inspect():
            self.assertEqual(threading.get_ident(),self.owner)
            self.count+=1
            return dict(meshes=2,cameras=1,armatures=0,libraries=0,fps=30,playback=[101,105])
        self.server=BridgeServer("blender","fixture",read,inspector=inspect).start()
        self.addCleanup(self.pool.shutdown)
        self.addCleanup(self.server.stop)
        self.hub=ConnectionHub()
        self.addCleanup(self.hub.close)
        self.ident=self.hub.attach(self.server.pairing.code(),"blender")

    def pumped(self,action):
        future=self.pool.submit(action)
        deadline=time.monotonic()+8
        while not future.done() and time.monotonic()<deadline:
            self.server.pump();time.sleep(.005)
        return future.result(timeout=1)

    def signed(self,body):
        pairing=self.server.pairing
        with socket.create_connection((LOOPBACK,pairing.port),timeout=1) as conn:
            deadline=time.monotonic()+5
            nonce=receive(conn,deadline)["challenge"]
            send(conn,auth_wrap(pairing.secret,nonce,"request",body),deadline)
            return auth_unwrap(pairing.secret,nonce,"response",receive(conn,deadline))

    def test_report_exact_binding_stale_and_capability(self):
        self.assertIn(REPORT_CAPABILITY,self.hub.list_connections()[0]["capabilities"])
        snap=self.pumped(lambda:self.hub.snapshot(self.ident))
        report=self.pumped(lambda:self.hub.inspect_scene(self.ident,snap))
        self.assertEqual(report,dict(schema=1,host="blender",endpoint_id=self.server.endpoint_id,
                         scene_id=snap.scene_id,snapshot_sha256=snapshot_identity(snap),meshes=2,cameras=1,
                         armatures=0,libraries=0,fps=30.,playback=[101.,105.]))
        self.assertEqual(self.count,1)
        self.state["frame"]=102
        with self.assertRaises(BridgeError) as error:
            self.pumped(lambda:self.hub.inspect_scene(self.ident,snap))
        self.assertEqual(error.exception.code,"scene_changed")
        self.assertEqual(self.count,1)
        self.assertEqual(self.hub.list_connections()[0]["state"],"paired")
        fresh=self.pumped(lambda:self.hub.snapshot(self.ident))
        self.assertEqual(self.pumped(lambda:self.hub.inspect_scene(self.ident,fresh))["meshes"],2)
        self.assertEqual(self.count,2)

    def test_wrong_scope_or_duplicate_never_calls_inspector_twice(self):
        client=BridgeClient(self.server.pairing.code(),"blender");client.connect()
        snap=self.pumped(client.snapshot)
        binding=report_binding(snap,"blender",self.server.endpoint_id)
        good=request(new_id(),"inspect",client.session_id,binding)
        wrong=dict(good,request_id=new_id(),binding=dict(binding,endpoint_id=new_id()))
        self.assertEqual(self.signed(wrong)["error"]["code"],"bad_request")
        invalid=dict(good,request_id=new_id(),binding=dict(binding,path="forbidden"))
        with self.assertRaises(BridgeError):parse_request(invalid)
        self.assertEqual(self.signed(invalid)["error"]["code"],"bad_request")
        result=self.pumped(lambda:self.signed(good))
        self.assertTrue(result["ok"])
        self.assertEqual(self.count,1)
        self.assertEqual(self.signed(good)["error"]["code"],"duplicate")
        self.assertEqual(self.count,1)

    def test_timeout_removes_unconsumed_main_thread_job(self):
        snap=self.pumped(lambda:self.hub.snapshot(self.ident))
        with self.assertRaises(BridgeError) as error:
            self.hub.inspect_scene(self.ident,snap)
        self.assertEqual(error.exception.code,"busy")
        self.assertFalse(self.server.pump());self.assertEqual(self.count,0)
        self.assertEqual(self.pumped(lambda:self.hub.inspect_scene(self.ident,snap))["meshes"],2)
        self.assertEqual(self.count,1)

    def test_live_inventory_rejects_before_iterating_overlarge_scene(self):
        import sys
        import types
        from unittest.mock import patch
        from workflow_studio.runtime.scene_report import inspect_blender_live_counts,MAX_LIVE_INSPECTION_OBJECTS
        class TooMany:
            def __len__(self):return MAX_LIVE_INSPECTION_OBJECTS+1
            def __iter__(self):raise AssertionError("Oversized scene was enumerated")
        fake=types.SimpleNamespace(context=types.SimpleNamespace(scene=types.SimpleNamespace(objects=TooMany())))
        with patch.dict(sys.modules,{"bpy":fake}),self.assertRaises(BridgeError) as error:
            inspect_blender_live_counts()
        self.assertEqual(error.exception.code,"report_limit")

    def test_report_rejects_malformed_counts_and_unsupported_host(self):
        snap=self.pumped(lambda:self.hub.snapshot(self.ident))
        binding=report_binding(snap,"blender",self.server.endpoint_id)
        row=self.pumped(lambda:self.hub.inspect_scene(self.ident,snap))
        for bad in (dict(row,meshes=True),dict(row,meshes=-1),dict(row,path="forbidden"),
                    dict(row,scene_id=new_id()),dict(row,fps=24),dict(row,playback=[1,2])):
            with self.assertRaises(BridgeError):parse_scene_report(bad,binding,snap)
        with self.assertRaises(BridgeError):
            BridgeServer("maya","fixture",lambda:snap,inspector=lambda:{})
        maya=BridgeServer("maya","fixture",lambda:snap).start()
        try:
            client=BridgeClient(maya.pairing.code());info=client.connect()
            self.assertNotIn(REPORT_CAPABILITY,info["capabilities"])
            with self.assertRaises(BridgeError):client.inspect_scene(snap)
        finally:maya.stop()


@unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"),"set ZGY_TEST_BLENDER for actual Blender current scene")
class NativeBlenderReportTests(unittest.TestCase):
    def test_unsaved_scene_report_real_host_preserves_context(self):
        from bridge_native_smoke import wait_for
        with tempfile.TemporaryDirectory(prefix="studio_live_report_") as folder:
            root=Path(folder);hub=ConnectionHub()
            log=root/"native.log"
            env=dict(os.environ,BLENDER_USER_CONFIG=str(root/"blender_config"),PYTHONIOENCODING="utf8")
            with log.open("wb") as output:
                proc=subprocess.Popen([os.environ["ZGY_TEST_BLENDER"],"-b","--factory-startup","--disable-autoexec",
                    "--python-exit-code","17","--python",str(ROOT/"tests/bridge_native_host_fixture.py"),
                    "--","blender",str(root)],cwd=str(root),env=env,stdout=output,stderr=subprocess.STDOUT)
                try:
                    wait_for(root/"ready",proc)
                    code=(root/"ready").read_text(encoding="ascii");(root/"ready").unlink()
                    ident=hub.attach(code,"blender")
                    snapshot=hub.snapshot(ident)
                    self.assertEqual(snapshot.path,"")
                    self.assertEqual(snapshot.selection,("BridgeBody",))
                    report=hub.inspect_scene(ident,snapshot)
                    self.assertEqual((report["meshes"],report["cameras"],report["armatures"],report["libraries"]),(2,0,0,0))
                    self.assertEqual(report["playback"],[101.,105.])
                    self.assertEqual(report["fps"],30.)
                    self.assertEqual(hub.snapshot(ident),snapshot)
                    (root/"change").touch()
                    wait_for(root/"changed",proc)
                    with self.assertRaises(BridgeError) as error:
                        hub.inspect_scene(ident,snapshot)
                    self.assertEqual(error.exception.code,"scene_changed")
                    fresh=hub.snapshot(ident)
                    self.assertNotEqual(fresh.scene_id,snapshot.scene_id)
                    self.assertEqual(hub.inspect_scene(ident,fresh)["playback"],[111.,115.])
                    (root/"stop").touch()
                    self.assertEqual(proc.wait(timeout=40),0)
                finally:
                    hub.close();(root/"stop").touch()
                    if proc.poll() is None:
                        try:proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
            self.assertIn("main-thread fixture unchanged: blender",log.read_text(encoding="utf8",errors="replace"))
