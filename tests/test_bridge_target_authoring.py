"""Narrow current-scene object qualification: graph projection and paired wire contract."""
from concurrent.futures import ThreadPoolExecutor
import copy
import time
import unittest
from workflow_studio.bridge_target_preview import target_requests
from workflow_studio.templates import build
from workflow_studio.runtime.bridge.protocol import (BridgeError, TARGET_CAPABILITY, make_snapshot,new_id,
    report_binding, parse_target_checks, parse_target_report, parse_request, request)
from workflow_studio.runtime.bridge.service import BridgeServer
from workflow_studio.runtime.bridge.client import BridgeClient


def snapshot(scene=None, names=("Body",), mode="OBJECT"):
    return make_snapshot(scene or new_id(),"Fixture","",True,mode,1,[1,10],30,names)


class TargetProjectionTests(unittest.TestCase):
    def test_explicit_no_local_path_io_and_live_selection(self):
        s=snapshot(names=("Other",))
        g=build("blender-obj",{"source":"Z:/missing.blend","directory":"Z:/missing","targets":["Exact.Mesh"]})
        before=g.document()
        rows,checks=target_requests(g,s)
        self.assertEqual(rows,(("result","obj-snapshot",True,("Exact.Mesh",)),))
        self.assertEqual(checks,[{"format":"obj-snapshot","name":"Exact.Mesh"}])
        self.assertEqual(g.document(),before)
        self.assertEqual(target_requests(build("blender-fbx"),s)[0],(("result","fbx",False,("Other",)),))

    def test_truncation_never_silently_uses_subset(self):
        s=snapshot(names=["mesh%d"%i for i in range(300)])
        self.assertTrue(s.selection_truncated)
        with self.assertRaisesRegex(ValueError,"截断"):target_requests(build("blender-fbx"),s)
        self.assertEqual(target_requests(build("blender-fbx",{"targets":["Explicit"]}),s)[1],
                         [{"format":"fbx","name":"Explicit"}])

    def test_wrong_host_missing_wire_empty_and_wrong_mode(self):
        g=build("blender-fbx").document()
        g["edges"]=[e for e in g["edges"] if e["input"]!="selection"]
        with self.assertRaises(ValueError):target_requests(g,snapshot())
        with self.assertRaises(ValueError):target_requests(build("blender-fbx"),snapshot(names=[]))
        with self.assertRaises(ValueError):target_requests(build("blender-obj"),snapshot(mode="EDIT_MESH"))
        with self.assertRaises(ValueError):target_requests(build("maya-fbx"),snapshot())

    def test_protocol_rejects_excess_unknown_extra_and_mismatched_rows(self):
        s=snapshot();binding=report_binding(s,"blender",new_id())
        checks=[{"name":"Body","format":"fbx"}]
        for bad in ([{"name":"Body","format":"abc"}], [{"name":"Body","format":"fbx","path":"/x"}],
                    checks*2,[{"name":str(i),"format":"fbx"} for i in range(129)],
                    [{"name":"x"*2000+str(i),"format":"fbx"} for i in range(20)]):
            with self.assertRaises(BridgeError):parse_target_checks(bad)
        message=request(new_id(),"check_targets",new_id(),binding,checks)
        with self.assertRaises(BridgeError):parse_request(dict(message,extra="no"))
        result=dict(schema=1,**binding,checks=[dict(checks[0],status="eligible")])
        self.assertEqual(parse_target_report(result,binding,checks),result)
        for bad in (dict(result,scene_id=new_id()),dict(result,checks=[dict(checks[0],status="not_mesh")]),
                    dict(result,checks=[dict(checks[0],name="Other",status="eligible")])):
            with self.assertRaises(BridgeError):parse_target_report(bad,binding,checks)


class TargetWireTests(unittest.TestCase):
    def test_paired_owner_scope_and_inflight_scene_change(self):
        from threading import get_ident
        owner=get_ident();state={"s":snapshot(),"calls":0,"change":False}
        def read():self.assertEqual(get_ident(),owner);return state["s"]
        def check(rows):
            self.assertEqual(get_ident(),owner);state["calls"]+=1
            if state["change"]:state["s"]=snapshot()
            return [dict(row,status="eligible") for row in rows]
        server=BridgeServer("blender","synthetic",read,inspector=lambda:{},target_checker=check).start()
        self.addCleanup(server.stop)
        pool=ThreadPoolExecutor(1);self.addCleanup(pool.shutdown)
        client=BridgeClient(server.pairing.code());self.assertIn(TARGET_CAPABILITY,client.connect()["capabilities"])
        def pumped(f):
            future=pool.submit(f);deadline=time.monotonic()+5
            while not future.done() and time.monotonic()<deadline:
                server.pump();time.sleep(.01)
            return future.result(timeout=1)
        s=pumped(client.snapshot);checks=[dict(name="Body",format="obj-snapshot")]
        self.assertEqual(pumped(lambda:client.check_targets(s,checks))["checks"][0]["status"],"eligible")
        with self.assertRaises(BridgeError) as e:pumped(lambda:client.check_targets(snapshot(),checks))
        self.assertEqual(e.exception.code,"scene_changed");self.assertEqual(state["calls"],1)
        wrong=report_binding(s,"blender",new_id())
        with self.assertRaises(BridgeError) as e:client._call("check_targets",wrong,checks)
        self.assertEqual(e.exception.code,"bad_request");self.assertEqual(state["calls"],1)
        state["s"]=snapshot(mode="EDIT_MESH")
        mode_snapshot=pumped(client.snapshot)
        with self.assertRaises(BridgeError) as e:pumped(lambda:client.check_targets(mode_snapshot,checks))
        self.assertEqual(e.exception.code,"host_read");self.assertEqual(state["calls"],1)
        state["s"]=s
        state["change"]=True
        with self.assertRaises(BridgeError) as e:pumped(lambda:client.check_targets(s,checks))
        self.assertEqual(e.exception.code,"scene_changed");self.assertEqual(state["calls"],2)

    def test_old_blender_and_maya_never_offer_target_check(self):
        for host in ("blender","maya"):
            with self.subTest(host=host):
                server=BridgeServer(host,"legacy",snapshot).start()
                try:
                    client=BridgeClient(server.pairing.code());self.assertNotIn(TARGET_CAPABILITY,client.connect()["capabilities"])
                    with self.assertRaises(BridgeError):client.check_targets(snapshot(),[dict(name="Body",format="fbx")])
                finally:server.stop()
