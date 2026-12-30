"""Real HTTP commit receipt plus durable marker, without a second journal read."""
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


# Pause immediately after the existing real graph CAS, while the authoring
# service still holds the journal lock. Other servers use normal handlers.
OWNER = journal_http.CRASH_OWNER.replace(
    "sys.argv = ['launch_web_studio.py', '--durable-gestures'] + sys.argv[4:]",
    """from pathlib import Path
import time
from workflow_studio.authoring.service import GraphAuthoring
folder=Path(audit).parent
original_gesture=GraphAuthoring._gesture
def observed_gesture(self,*args):
    result=original_gesture(self,*args)
    if (folder/'hold-marker').exists():
        (folder/'marker-entered').write_text('graph CAS accepted',encoding='ascii')
        deadline=time.monotonic()+10
        while not (folder/'release-marker').exists():
            if time.monotonic()>deadline: raise RuntimeError('test marker lock timeout')
            time.sleep(.01)
    return result
GraphAuthoring._gesture=observed_gesture
sys.argv = ['launch_web_studio.py', '--durable-gestures'] + sys.argv[4:]"""
)


class CommitMarkerHTTPTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix="studio-commit-marker-")
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)

    def start(self, *, durable=True, observed=False):
        owner=OWNER if observed else journal_http.CRASH_OWNER if durable else transport.OWNER
        with patch.object(transport,"OWNER",owner):
            client=transport.Client(self.folder)
        self.addCleanup(client.close)
        return client

    def bind(self,client,state,count=2):
        session=uuid4().hex
        node=state["graph"]["nodes"][0]
        point=dict(id=node["id"],x=node["x"],y=node["y"])
        rows=[]
        for seq in range(1,count+1):
            after=dict(point,x=point["x"]+5,y=point["y"]+4)
            rows.append(dict(sequence=seq,gestureId=uuid4().hex,
                             operation=dict(kind="translate",ids=[point["id"]],dx=5,dy=4),
                             before=[point],after=[after]))
            point=after
        journal=client.call("journal-append-batch",sessionId=session,journalRevision=None,entries=rows)
        return client.call("journal-dispatch",sessionId=session,journalRevision=journal["journalRevision"],
                           sequence=1,revision=state["revision"])

    def commit(self,client,bound,action="journal-commit-with-marker",status=200):
        return client.call(action,status=status,sessionId=bound["sessionId"],journalRevision=bound["journalRevision"],sequence=1)

    def proof(self,client,marker):
        row=marker["entries"][0]
        return client.call("journal-proof-state",revision=row["revision"],gestureId=row["gestureId"],operation=row["operation"])

    def assert_marker(self,client,bound,response):
        marker=response["journal"]
        self.assertEqual(marker,client.call("journal-load",sessionId=bound["sessionId"]))
        self.assertEqual(marker["journalRevision"],response["journalRevision"])
        self.assertNotEqual(marker["journalRevision"],bound["journalRevision"])
        self.assertEqual(marker["entries"],[dict(bound["entries"][0],attempted=True)]+bound["entries"][1:])
        self.assertEqual(marker["nextSequence"],bound["nextSequence"])
        self.assertFalse(marker["halted"])
        self.assertEqual(response["receipt"],self.proof(client,marker)["receipt"])
        self.assertLess(len(json.dumps(response).encode()),2*1024*1024)
        return marker

    def test_success_exact_marker_legacy_shape_and_opt_in_gate(self):
        a=self.start();initial=a.call("load");bound=self.bind(a,initial)
        result=self.commit(a,bound)
        marker=self.assert_marker(a,bound,result)
        self.assertEqual(result["status"],"current")
        authoritative=a.disk.read_bytes();writes=a.audit.read_bytes()
        self.commit(a,bound,status=409);self.commit(a,marker,status=409)
        self.assertEqual(a.disk.read_bytes(),authoritative);self.assertEqual(a.audit.read_bytes(),writes)
        a.call("journal-confirm",sessionId=marker["sessionId"],journalRevision=marker["journalRevision"],sequence=1)
        old=self.bind(a,a.call("load"),count=1)
        legacy=self.commit(a,old,action="journal-commit")
        self.assertNotIn("journal",legacy)
        self.assertEqual(set(legacy),set(result)-{"journal"})
        default=self.start(durable=False)
        req=urllib.request.Request(default.base+"/api/authoring",
            data=json.dumps(dict(api=1,action="journal-commit-with-marker",workspace=transport.WORKSPACE,
                                 sessionId=old["sessionId"],journalRevision=old["journalRevision"],sequence=1)).encode(),
            headers=default.headers())
        with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(req,timeout=10)
        self.assertEqual(err.exception.code,404);err.exception.close()

    def test_lost_ack_restart_reads_marker_no_second_commit(self):
        a=self.start();state=a.call("load");bound=self.bind(a,state)
        a.send_without_receiving(dict(api=1,action="journal-commit-with-marker",workspace=transport.WORKSPACE,
                                      sessionId=bound["sessionId"],journalRevision=bound["journalRevision"],sequence=1),1)
        written=a.disk.read_bytes()
        a.close();reopened=self.start()
        actual=reopened.call("journal-load",sessionId=bound["sessionId"])
        self.assertEqual(actual["entries"],[dict(bound["entries"][0],attempted=True)]+bound["entries"][1:])
        self.assertNotEqual(actual["journalRevision"],bound["journalRevision"])
        proof=self.proof(reopened,actual)
        self.assertEqual(proof["status"],"current")
        self.assertEqual(proof["state"],reopened.call("load"))
        self.commit(reopened,actual,status=409)
        self.assertEqual(reopened.disk.read_bytes(),written)
        self.assertEqual(reopened.audit.read_bytes(),b"1")
        confirmed=reopened.call("journal-confirm",sessionId=actual["sessionId"],journalRevision=actual["journalRevision"],sequence=1)
        self.assertEqual(confirmed["confirmation"]["receipt"],proof["receipt"])

    def test_journal_lock_holds_marker_while_graph_can_advance(self):
        a=self.start(observed=True);other=self.start()
        initial=a.call("load");bound=self.bind(a,initial)
        (self.folder/"hold-marker").touch()
        entered=self.folder/"marker-entered";release=self.folder/"release-marker"
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            pending=pool.submit(self.commit,a,bound)
            try:
                deadline=time.monotonic()+8
                while not entered.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(entered.exists())
                # Another process cannot read/replace this journal during the
                # response construction. Graph-only authority can still move.
                other.call("journal-load",status=503,sessionId=bound["sessionId"])
                other.call("journal-close",status=503,sessionId=bound["sessionId"],journalRevision=bound["journalRevision"])
                newer=other.call("load")
                winner=other.call("edit",revision=newer["revision"],operations=[dict(kind="rename",name="外部权威")])
                raw=other.disk.read_bytes()
            finally:release.touch()
            result=pending.result(timeout=15)
        marker=result["journal"]
        self.assertEqual(marker,a.call("journal-load",sessionId=bound["sessionId"]))
        self.assertEqual(marker["entries"],[dict(bound["entries"][0],attempted=True)]+bound["entries"][1:])
        historical=self.proof(a,marker)
        self.assertEqual(historical["status"],"historical");self.assertIsNone(historical["state"])
        self.assertEqual(historical["revision"],winner["revision"])
        stopped=a.call("journal-confirm",sessionId=marker["sessionId"],journalRevision=marker["journalRevision"],sequence=1)
        self.assertTrue(stopped["halted"]);self.assertEqual(stopped["entries"],bound["entries"][1:])
        self.assertEqual(other.disk.read_bytes(),raw)


if __name__=="__main__":
    unittest.main()
