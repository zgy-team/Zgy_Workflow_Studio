"""Explicit host-report CLI uses fixed client operation and no printed credentials."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch
from workflow_studio.runtime.bridge.protocol import BridgeError, make_snapshot, new_id
from tools import inspect_host_bridge

class ClientFixture:
    def __init__(self,case,code,host,caps):
        self.case=case;self.code=code;self.host=host;self.caps=caps
        self.disconnected=False;self.calls=[]
        self.snapshot_value=make_snapshot(new_id(),"CLI fixture","",True,"OBJECT",101,[100,120],30,["Body"])
    def connect(self):
        self.calls.append("connect")
        return {"host":self.host,"dcc_version":"fixture","capabilities":self.caps}
    def snapshot(self):
        self.calls.append("snapshot");return self.snapshot_value
    def inspect_scene(self,snapshot):
        self.case.assertIs(snapshot,self.snapshot_value);self.calls.append("inspect")
        return dict(schema=1,host=self.host,meshes=2,cameras=0,armatures=0,libraries=0,
                    scene_id=snapshot.scene_id,fps=snapshot.fps,playback=list(snapshot.playback))
    def disconnect(self):
        self.disconnected=True;self.calls.append("disconnect")

class InspectCLIReportTests(unittest.TestCase):
    def invoke(self,host,caps,report):
        fixture=None
        def factory(code,expected_host):
            nonlocal fixture
            fixture=ClientFixture(self,code,expected_host,caps)
            return fixture
        argv=["inspect_host_bridge","--host",host]+(["--report"] if report else [])
        out=io.StringIO();error=None
        with patch.object(inspect_host_bridge,"BridgeClient",side_effect=factory),patch.object(inspect_host_bridge.getpass,"getpass",return_value="fixture-private-pairing-code"),patch.object(inspect_host_bridge.sys,"argv",argv),contextlib.redirect_stdout(out):
            try:inspect_host_bridge.main()
            except BridgeError as exc:error=exc
        self.assertTrue(fixture.disconnected)
        self.assertNotIn(fixture.code,out.getvalue())
        return fixture.calls,out.getvalue(),error
    def test_default_only_snapshot_and_explicit_report(self):
        caps=["scene.snapshot","connection.ping","scene.report"]
        calls,output,error=self.invoke("blender",caps,False)
        self.assertIsNone(error);self.assertEqual(calls,["connect","snapshot","disconnect"])
        self.assertNotIn("report",json.loads(output))
        calls,output,error=self.invoke("blender",caps,True)
        self.assertIsNone(error);self.assertEqual(calls,["connect","snapshot","inspect","disconnect"])
        self.assertEqual(json.loads(output)["report"]["meshes"],2)
    def test_unsupported_report_does_not_attempt_other_operation(self):
        calls,output,error=self.invoke("maya",["scene.snapshot","connection.ping"],True)
        self.assertIsNotNone(error)
        self.assertEqual(calls,["connect","snapshot","disconnect"])
        self.assertEqual(output,"")
