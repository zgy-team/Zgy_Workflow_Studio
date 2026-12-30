"""Opt-in pinned receipt + authoritative state HTTP proof, no graph mutations."""
import concurrent.futures
import json
from pathlib import Path
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from uuid import uuid4

import test_gesture_receipt_authoring as transport
import test_gesture_journal_http_authoring as journal_http

# Only isolated test service's state serialization is delayed. The real graph
# lock/CAS still runs in independent Python processes. A second test flag
# creates an oversized response to exercise the existing HTTP response cap.
OWNER = journal_http.CRASH_OWNER.replace(
    "sys.argv = ['launch_web_studio.py', '--durable-gestures'] + sys.argv[4:]",
    """from pathlib import Path
from workflow_studio.authoring.service import GraphAuthoring
import time
folder=Path(audit).parent
original_state=GraphAuthoring._state
def observed_state(self,*args):
    if (folder/'hold-proof').exists():
        (folder/'proof-entered').write_text('inside state construction',encoding='ascii')
        deadline=time.monotonic()+10
        while not (folder/'release-proof').exists():
            if time.monotonic()>deadline: raise RuntimeError('test proof lock timeout')
            time.sleep(.01)
    result=original_state(self,*args)
    if (folder/'oversized-proof').exists():
        result['test_only_oversized']='x'*(2*1024*1024)
    return result
GraphAuthoring._state=observed_state
sys.argv = ['launch_web_studio.py', '--durable-gestures'] + sys.argv[4:]"""
)


class GestureProofStateHTTPTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix="studio-proof-state-")
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)

    def start(self, *, durable=True, instrumented=False):
        owner=OWNER if instrumented else journal_http.CRASH_OWNER if durable else transport.OWNER
        with patch.object(transport,"OWNER",owner):
            client=transport.Client(self.folder)
        self.addCleanup(client.close)
        return client

    def intent(self,state):
        return dict(revision=state["revision"],gestureId=uuid4().hex,operation=transport.operation())

    def request(self,client,payload):
        return urllib.request.Request(client.base+"/api/authoring",data=json.dumps(payload).encode(),headers=client.headers())

    def test_current_same_state_non_current_no_state_strict_identity_and_gate(self):
        a=self.start();initial=a.call("load");intent=self.intent(initial)
        unknown=a.call("journal-proof-state",**intent)
        self.assertEqual(unknown["status"],"unknown");self.assertIsNone(unknown["state"])
        self.assertFalse(a.disk.exists())
        accepted=a.call("gesture-commit",**intent)
        original=a.disk.read_bytes();writes=a.audit.read_bytes()
        merged=a.call("journal-proof-state",**intent)
        self.assertEqual(merged["status"],"current")
        self.assertEqual({k:v for k,v in merged.items() if k!="state"},a.call("gesture-receipt",**intent))
        self.assertEqual(merged["receipt"],accepted["receipt"])
        self.assertEqual(merged["state"],a.call("load"))
        self.assertEqual(merged["state"]["revision"],merged["revision"])
        self.assertTrue(merged["state"]["canUndo"]);self.assertFalse(merged["state"]["canRedo"])
        for changed in (dict(intent,operation=transport.operation(dx=12)),dict(intent,revision="new:"+"a"*64),dict(intent,extra=True)):
            a.call("journal-proof-state",status=400,**changed)
        status,cross=a.request(dict(api=1,action="journal-proof-state",workspace="blender-blank",**intent))
        self.assertEqual(status,200);self.assertEqual(cross["status"],"unknown");self.assertIsNone(cross["state"])
        self.assertEqual(a.disk.read_bytes(),original);self.assertEqual(a.audit.read_bytes(),writes)
        baseline=a.call("edit",revision=merged["revision"],operations=[dict(kind="rename",name="外部修改")])
        historical=a.call("journal-proof-state",**intent)
        self.assertEqual(historical["status"],"historical");self.assertIsNone(historical["state"])
        self.assertEqual(historical["revision"],baseline["revision"])
        ordinary=self.start(durable=False)
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(self.request(ordinary,dict(api=1,action="journal-proof-state",workspace=transport.WORKSPACE,**intent)),timeout=10)
        self.assertEqual(err.exception.code,404);err.exception.close()
        self.assertEqual(ordinary.call("gesture-receipt",**intent)["status"],"historical")

    def test_concurrent_graph_writer_cannot_split_receipt_from_state(self):
        reader=self.start(instrumented=True);writer=self.start()
        original=reader.call("load");intent=self.intent(original)
        receipt=reader.call("gesture-commit",**intent)
        pinned=reader.call("load");raw=reader.disk.read_bytes();audit=reader.audit.read_bytes()
        hold=self.folder/"hold-proof";entered=self.folder/"proof-entered";release=self.folder/"release-proof"
        hold.touch()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(reader.call,"journal-proof-state",**intent)
            try:
                deadline=time.monotonic()+8
                while not entered.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(entered.exists(),"state construction did not reach graph lock")
                # State construction is between proof calculation and returning
                # the response. Existing writer must fail the held graph CAS.
                status,_=writer.request(dict(api=1,action="edit",workspace=transport.WORKSPACE,
                    revision=pinned["revision"],operations=[dict(kind="rename",name="竞争修改")]))
                self.assertIn(status,(409,503));self.assertEqual(reader.disk.read_bytes(),raw)
                self.assertEqual(reader.audit.read_bytes(),audit)
            finally:release.touch()
            proof=future.result(timeout=15)
        self.assertEqual(proof["receipt"],receipt["receipt"])
        self.assertEqual(proof["state"],pinned)
        advanced=writer.call("edit",revision=pinned["revision"],operations=[dict(kind="rename",name="新权威")])
        history=reader.call("journal-proof-state",**intent)
        self.assertEqual(history["status"],"historical");self.assertEqual(history["revision"],advanced["revision"]);self.assertIsNone(history["state"])

    def test_http_cap_fault_is_read_only(self):
        a=self.start(instrumented=True);initial=a.call("load");intent=self.intent(initial)
        a.call("gesture-commit",**intent)
        raw=a.disk.read_bytes();audit=a.audit.read_bytes()
        (self.folder/"oversized-proof").touch()
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(self.request(a,dict(api=1,action="journal-proof-state",workspace=transport.WORKSPACE,**intent)),timeout=10)
        self.assertEqual(err.exception.code,413);err.exception.close()
        self.assertEqual(a.disk.read_bytes(),raw);self.assertEqual(a.audit.read_bytes(),audit)


if __name__=="__main__":
    unittest.main()
