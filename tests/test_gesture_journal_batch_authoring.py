"""Real local HTTP batch append: independent intent durability, not graph batching."""
import concurrent.futures
import copy
import http.client
import json
import tempfile
from pathlib import Path
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from uuid import uuid4

import test_gesture_receipt_authoring as transport
import test_gesture_journal_http_authoring as existing


# The original harness enters launch_web_studio.py with a real authenticated
# loopback HTTP session. Extend only the isolated journal replacement fault.
OWNER = existing.CRASH_OWNER.replace(
    "if os.path.normcase(os.path.abspath(os.fsdecode(destination))) == target:",
    """dest = os.path.normcase(os.path.abspath(os.fsdecode(destination)))
    if os.path.dirname(dest) == os.path.join(os.path.dirname(target), "gesture-journals") and dest.endswith(".json"):
        if fault == 'journal-crash-before': os._exit(93)
        if fault == 'journal-error-before': raise OSError("injected journal replace failure")
        result = original_replace(source, destination, *args, **kwargs)
        with open(audit, 'ab') as f: f.write(b'J'); f.flush()
        if fault == 'journal-crash-after': os._exit(94)
        if fault == 'journal-error-after': raise OSError("injected journal lost acknowledgement")
        return result
    if dest == target:"""
)


class JournalBatchHTTPTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="studio-journal-batch-")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def start(self, fault="none", durable=True):
        with patch.object(transport, "OWNER", OWNER if durable else transport.OWNER):
            client = transport.Client(self.folder, fault)
        self.addCleanup(client.close)
        return client

    def path(self, session):
        return self.folder / "drafts" / transport.WORKSPACE / "gesture-journals" / (session + ".json")

    def journal(self, client, session):
        return client.call("journal-load", sessionId=session)

    def batch(self, client, session, token, entries, status=200, **extra):
        return client.call("journal-append-batch", status=status, sessionId=session,
                           journalRevision=token, entries=entries, **extra)

    def translate(self, state, sequence=1, ids=None, dx=3, dy=2):
        rows = {n["id"]: n for n in state["graph"]["nodes"]}
        ids = ids or ["source", "frames"]
        before = [{k: rows[i][k] for k in ("id","x","y")} for i in ids]
        return dict(sequence=sequence, gestureId=uuid4().hex,
                    operation=dict(kind="translate", ids=ids, dx=dx, dy=dy),
                    before=before, after=[dict(row,x=row["x"]+dx,y=row["y"]+dy) for row in before])

    @staticmethod
    def project(state, entry):
        result = copy.deepcopy(state)
        rows = result["graph"]["nodes"] if entry["operation"]["kind"] == "translate" else result["layout"]["notes"]
        for point in entry["after"]:
            row = next(r for r in rows if r["id"] == point["id"])
            row.update(x=point["x"],y=point["y"])
        return result

    def series(self, state, first, count, ids=None):
        rows=[]
        for sequence in range(first,first+count):
            row=self.translate(state,sequence,ids)
            rows.append(row)
            state=self.project(state,row)
        return rows,state

    def test_atomic_append_exact_readonly_proof_and_individual_history(self):
        a=self.start()
        state=a.call("load")
        state=a.call("layout",revision=state["revision"],operation=dict(kind="add-note",id="source",text="同名但独立标注",x=5,y=6))
        baseline=copy.deepcopy(state)
        initial_disk=a.disk.read_bytes()
        first=self.translate(state,1)
        state=self.project(state,first)
        note=dict(sequence=2,gestureId=uuid4().hex,operation=dict(kind="move-note",id="source",x=35,y=40),
                  before=[dict(id="source",x=5,y=6)],after=[dict(id="source",x=35,y=40)])
        state=self.project(state,note)
        third=self.translate(state,3,ids=["frames"])
        session=uuid4().hex
        entries=[first,note,third]
        audit_before=a.audit.read_bytes()
        # Real authenticated HTTP write, discard its entire response after
        # observing one actual rename; recover via read-only full snapshot.
        a.send_without_receiving(dict(api=1,action="journal-append-batch",workspace=transport.WORKSPACE,
                                      sessionId=session,journalRevision=None,entries=entries),len(audit_before)+1)
        j=self.journal(a,session)
        self.assertEqual(j["entries"],[dict(e,revision=None,attempted=False) for e in entries])
        self.assertEqual(j["nextSequence"],4)
        self.assertEqual(a.audit.read_bytes(),audit_before+b"J")
        self.assertEqual(a.disk.read_bytes(),initial_disk)
        self.batch(a,session,None,entries,status=409)
        self.assertEqual(self.journal(a,session),j)
        self.assertEqual(a.audit.read_bytes(),audit_before+b"J")
        a.close();a=self.start()
        self.assertEqual(self.journal(a,session),j)
        expected=baseline
        checkpoints=[baseline]
        for row in entries:
            bound=a.call("journal-dispatch",sessionId=session,journalRevision=j["journalRevision"],sequence=row["sequence"],revision=expected["revision"])
            accepted=a.call("journal-commit",sessionId=session,journalRevision=bound["journalRevision"],sequence=row["sequence"])
            attempted=self.journal(a,session)
            proof=a.call("gesture-receipt",revision=bound["entries"][0]["revision"],gestureId=row["gestureId"],operation=row["operation"])
            self.assertEqual(proof["receipt"],accepted["receipt"])
            self.assertEqual(proof["status"],"current")
            actual=a.call("load")
            predicted=self.project(expected,row)
            self.assertEqual(actual["graph"],predicted["graph"])
            self.assertEqual(actual["layout"],predicted["layout"])
            j=a.call("journal-confirm",sessionId=session,journalRevision=attempted["journalRevision"],sequence=row["sequence"])
            self.assertEqual(j["confirmation"]["receipt"],proof["receipt"])
            expected=actual;checkpoints.append(actual)
        self.assertEqual(j["entries"],[])
        last=expected
        for target in reversed(checkpoints[:-1]):
            last=a.call("undo",revision=last["revision"])
            self.assertEqual(last["graph"],target["graph"]);self.assertEqual(last["layout"],target["layout"])
        for target in checkpoints[1:]:
            last=a.call("redo",revision=last["revision"])
            self.assertEqual(last["graph"],target["graph"]);self.assertEqual(last["layout"],target["layout"])

    def test_validation_and_bounds_are_all_or_none(self):
        a=self.start();state=a.call("load");session=uuid4().hex
        initial_rows,projected=self.series(state,1,2)
        j=self.batch(a,session,None,initial_rows)
        raw=self.path(session).read_bytes();audit=a.audit.read_bytes()
        valid,_=self.series(projected,3,2)
        malformed=copy.deepcopy(valid);malformed[-1]["after"][0]["x"]+=1
        reversed_order=list(reversed(valid))
        bad_sequence=copy.deepcopy(valid);bad_sequence[-1]["sequence"]=False
        repeated=copy.deepcopy(valid);repeated[-1]["gestureId"]=repeated[0]["gestureId"]
        prefix_repeat=copy.deepcopy(valid);prefix_repeat[-1]["gestureId"]=initial_rows[0]["gestureId"]
        bad_continuity,_=self.series(state,3,2) # valid individually; wrong prefix after
        bad_inside=copy.deepcopy(valid);bad_inside[-1]=self.translate(projected,4)
        extras=copy.deepcopy(valid);extras[-1]["revision"]=state["revision"]
        over,_=self.series(projected,3,17)
        for entries,code in [(malformed,400),(reversed_order,409),(bad_sequence,400),(repeated,400),
                             (prefix_repeat,400),(bad_continuity,400),(bad_inside,400),(extras,400),([],400),({},400),(over,400)]:
            with self.subTest(code=code,entries=str(entries)[:70]):
                self.batch(a,session,j["journalRevision"],entries,status=code)
                self.assertEqual(self.path(session).read_bytes(),raw)
                self.assertEqual(a.audit.read_bytes(),audit)
                self.assertEqual(self.journal(a,session),j)
        self.assertFalse(a.disk.exists())
        # Exact session count capacity, every valid new batch still one rename.
        next_sequence=3
        while next_sequence<=128:
            count=min(16,129-next_sequence)
            if count<16:
                over,_=self.series(projected,next_sequence,16)
                before=self.path(session).read_bytes()
                self.batch(a,session,j["journalRevision"],over,status=400)
                self.assertEqual(self.path(session).read_bytes(),before)
            rows,projected=self.series(projected,next_sequence,count)
            j=self.batch(a,session,j["journalRevision"],rows)
            next_sequence+=count
        self.assertEqual(len(j["entries"]),128)
        raw=self.path(session).read_bytes();audit=a.audit.read_bytes()
        extra,_=self.series(projected,129,1)
        self.batch(a,session,j["journalRevision"],extra,status=400)
        self.assertEqual(self.path(session).read_bytes(),raw);self.assertEqual(a.audit.read_bytes(),audit)
        # 16 independently valid large-coordinate lists exceed the byte cap.
        # Objects not in prior intents remain unassumed until actual dispatch.
        huge_session=uuid4().hex
        ids=[f"n_{n:062d}" for n in range(128)]
        huge=[]
        for sequence in range(1,17):
            before=[dict(id=ident,x=sequence-1,y=0) for ident in ids]
            huge.append(dict(sequence=sequence,gestureId=uuid4().hex,operation=dict(kind="translate",ids=ids,dx=1,dy=0),
                             before=before,after=[dict(r,x=r["x"]+1) for r in before]))
        too_large=self.batch(a,huge_session,None,huge,status=400)
        self.assertIn("超过容量",too_large["message"])
        self.assertFalse(self.path(huge_session).exists())
        self.assertEqual(self.journal(a,huge_session)["entries"],[])

    def test_two_real_servers_competing_cas_and_workspace_winner(self):
        a,b=self.start(),self.start();state=a.call("load");session=uuid4().hex
        first,_=self.series(state,1,2)
        second,_=self.series(state,1,3)
        def submit(c,rows):
            return c.request(dict(api=1,action="journal-append-batch",workspace=transport.WORKSPACE,
                                  sessionId=session,journalRevision=None,entries=rows))
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=[f.result(timeout=30) for f in [pool.submit(submit,a,first),pool.submit(submit,b,second)]]
        self.assertEqual(sum(status==200 for status,_ in outcomes),1)
        self.assertTrue(all(status in (200,409,503) for status,_ in outcomes))
        winner=next(body for status,body in outcomes if status==200)
        self.assertEqual(self.journal(a,session),winner)
        self.assertEqual(self.journal(b,session),winner)
        self.assertEqual(a.audit.read_bytes(),b"J")
        self.assertFalse(a.disk.exists())
        # A separate window owns a separate valid batch. Its journal cannot
        # overwrite the first winner after both bind against the same graph.
        other_session=uuid4().hex
        separate,_=self.series(state,1,3)
        other=self.batch(b,other_session,None,separate)
        first_bound=a.call("journal-dispatch",sessionId=session,journalRevision=winner["journalRevision"],sequence=1,revision=state["revision"])
        second_bound=b.call("journal-dispatch",sessionId=other_session,journalRevision=other["journalRevision"],sequence=1,revision=state["revision"])
        a.call("journal-commit",sessionId=session,journalRevision=first_bound["journalRevision"],sequence=1)
        winner_disk=a.disk.read_bytes()
        b.call("journal-commit",status=409,sessionId=other_session,journalRevision=second_bound["journalRevision"],sequence=1)
        uncertain=self.journal(b,other_session)
        self.assertTrue(uncertain["entries"][0]["attempted"])
        self.assertEqual(uncertain["entries"][1:],other["entries"][1:])
        b.call("journal-confirm",status=409,sessionId=other_session,journalRevision=uncertain["journalRevision"],sequence=1)
        self.assertEqual(self.journal(b,other_session),uncertain)
        self.assertEqual(a.disk.read_bytes(),winner_disk)

    def test_failing_or_killed_append_never_partially_mutates(self):
        for stage in ("journal-error-before","journal-error-after","journal-crash-before","journal-crash-after"):
            with self.subTest(stage=stage):
                with tempfile.TemporaryDirectory(prefix=stage) as sub:
                    folder=self.folder;self.folder=Path(sub)
                    try:
                        seed=self.start();state=seed.call("load");session=uuid4().hex
                        first,projected=self.series(state,1,1)
                        j=self.batch(seed,session,None,first)
                        original=self.path(session).read_bytes()
                        tail,_=self.series(projected,2,2)
                        seed.close();victim=self.start(stage)
                        if "crash" in stage:
                            with self.assertRaises((http.client.RemoteDisconnected,urllib.error.URLError,ConnectionError)):
                                self.batch(victim,session,j["journalRevision"],tail)
                            victim.proc.wait(timeout=10)
                            self.assertEqual(victim.proc.returncode,93 if stage.endswith("before") else 94)
                        else:
                            self.batch(victim,session,j["journalRevision"],tail,status=503)
                        victim.close();restarted=self.start()
                        actual=self.journal(restarted,session)
                        if stage.endswith("before"):
                            self.assertEqual(actual,j);self.assertEqual(self.path(session).read_bytes(),original)
                        else:
                            self.assertEqual(actual["entries"],j["entries"]+[dict(e,revision=None,attempted=False) for e in tail])
                            self.assertNotEqual(actual["journalRevision"],j["journalRevision"])
                            self.batch(restarted,session,j["journalRevision"],tail,status=409)
                        self.assertFalse(restarted.disk.exists())
                        restarted.close()
                    finally:self.folder=folder

    def test_single_append_compatibility_halted_and_corrupt_batch_rejected(self):
        a=self.start();state=a.call("load");session=uuid4().hex
        first,projected=self.series(state,1,1)
        j=a.call("journal-append",sessionId=session,journalRevision=None,**first[0])
        tail,_=self.series(projected,2,2)
        batch=self.batch(a,session,j["journalRevision"],tail)
        self.assertEqual(batch["entries"],j["entries"]+[dict(e,revision=None,attempted=False) for e in tail])
        self.assertEqual(a.audit.read_bytes(),b"JJ")
        bound=a.call("journal-dispatch",sessionId=session,journalRevision=batch["journalRevision"],sequence=1,revision=state["revision"])
        receipt=a.call("journal-commit",sessionId=session,journalRevision=bound["journalRevision"],sequence=1)
        a.call("edit",revision=receipt["revision"],operations=[dict(kind="rename",name="外部修改")])
        attempted=self.journal(a,session)
        stopped=a.call("journal-confirm",sessionId=session,journalRevision=attempted["journalRevision"],sequence=1)
        self.assertTrue(stopped["halted"])
        raw=self.path(session).read_bytes();disk=a.disk.read_bytes()
        extra,_=self.series(projected,4,1)
        self.batch(a,session,stopped["journalRevision"],extra,status=409)
        self.assertEqual(self.path(session).read_bytes(),raw);self.assertEqual(a.disk.read_bytes(),disk)
        corrupt=b'{"document":{}}'
        self.path(session).write_bytes(corrupt)
        self.batch(a,session,stopped["journalRevision"],extra,status=400)
        self.assertEqual(self.path(session).read_bytes(),corrupt);self.assertEqual(a.disk.read_bytes(),disk)

    def test_default_authoring_does_not_accept_batch(self):
        a=self.start(durable=False);state=a.call("load");entries,_=self.series(state,1,1)
        payload=dict(api=1,action="journal-append-batch",workspace=transport.WORKSPACE,
                     sessionId=uuid4().hex,journalRevision=None,entries=entries)
        request=urllib.request.Request(a.base+"/api/authoring",data=json.dumps(payload).encode(),headers=a.headers())
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(request,timeout=10)
        self.assertEqual(error.exception.code,404)
        error.exception.close()
        self.assertFalse(a.disk.exists())


if __name__ == "__main__":
    unittest.main()
