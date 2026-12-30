"""Independent real HTTP/child-process recovery journal gates; no production projects."""
import copy
import http.client
import json
from pathlib import Path
import tempfile
import unittest
import subprocess
import sys
import urllib.request
import urllib.error
from unittest.mock import patch
from uuid import uuid4

import test_gesture_receipt_authoring as transport

WORKSPACE = transport.WORKSPACE
# Only the exact synthetic graph file replacement is affected. These exits
# deliberately model a real process death, not an HTTP failure mock.
CRASH_OWNER = transport.OWNER.replace(
    "if fault == 'before':", "if fault == 'crash-before': os._exit(91)\n        if fault == 'before':"
).replace(
    "if fault == 'after':", "if fault == 'crash-after': os._exit(92)\n        if fault == 'after':"
).replace(
    "sys.argv = ['launch_web_studio.py'] + sys.argv[4:]",
    "sys.argv = ['launch_web_studio.py', '--durable-gestures'] + sys.argv[4:]"
)


class JournalHTTPTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="studio-journal-http-")
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def start(self, fault="none"):
        with patch.object(transport, "OWNER", CRASH_OWNER):
            client = transport.Client(self.folder, fault)
        self.addCleanup(client.close)
        return client

    def path(self, session):
        return self.folder / "drafts" / WORKSPACE / "gesture-journals" / (session + ".json")

    @property
    def disk(self):
        return self.folder / "drafts" / WORKSPACE / "workspace.json"

    def call(self, client, action, session, result=None, status=200, **extra):
        if result is not None:
            extra["journalRevision"] = result["journalRevision"]
        return client.call("journal-" + action, status=status, sessionId=session, **extra)

    def entry(self, state, dx=11, dy=7, gesture=None, ids=None):
        ids = ids or ["source", "frames"]
        rows = {n["id"]: n for n in state["graph"]["nodes"]}
        before = [{"id":i, "x":rows[i]["x"], "y":rows[i]["y"]} for i in ids]
        return dict(gestureId=gesture or uuid4().hex, operation=dict(kind="translate", ids=ids, dx=dx,dy=dy),
                    before=before, after=[dict(r,x=r["x"]+dx,y=r["y"]+dy) for r in before])

    def append(self, client, session, journal, entry):
        return self.call(client,"append",session,journal,sequence=journal["nextSequence"], **entry)

    def bind(self, client, session, journal, state):
        return self.call(client,"dispatch",session,journal,sequence=journal["entries"][0]["sequence"],revision=state["revision"])

    def query(self, client, journal):
        row = journal["entries"][0]
        return client.call("gesture-receipt", revision=row["revision"],gestureId=row["gestureId"],operation=row["operation"])

    def commit(self, client, session, journal, status=200):
        return self.call(client,"commit",session,journal,status=status,sequence=journal["entries"][0]["sequence"])

    def assert_identity(self, saved, entry):
        row = saved["entries"][0]
        self.assertEqual({k: row[k] for k in entry}, entry)

    def test_explicit_trial_entry_and_authentication(self):
        from launch_web_studio import server_for
        for invalid in (
            dict(durable_gestures=True),
            dict(authoring_directory=self.folder, durable_gestures=True, native_project=True),
            dict(authoring_directory=self.folder, durable_gestures=True, execution=True),
            dict(authoring_directory=self.folder, durable_gestures=True, signed_resources=object()),
            dict(authoring_directory=self.folder, durable_gestures=1),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                server_for(**invalid)
        result = subprocess.run([sys.executable, "-B", "launch_web_studio.py", "--durable-gestures", "--no-browser"],
                                cwd=str(transport.ROOT), capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 2)

        ordinary = transport.Client(self.folder)
        self.addCleanup(ordinary.close)
        with urllib.request.urlopen(ordinary.base + "/", timeout=8) as response:
            self.assertNotIn(b'name="studio-durable-gestures"', response.read())
        payload = json.dumps(dict(api=1, action="journal-list", workspace=WORKSPACE)).encode()
        req = urllib.request.Request(ordinary.base + "/api/authoring", data=payload, headers=ordinary.headers())
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(req, timeout=8)
        self.assertEqual(error.exception.code, 404)
        error.exception.close()
        ordinary.close()

        explicit = self.start()
        with urllib.request.urlopen(explicit.base + "/", timeout=8) as response:
            self.assertIn(b'name="studio-durable-gestures" content="enabled"', response.read())
        self.assertEqual(explicit.call("journal-list")["sessions"], [])
        for override in ({"Origin": "https://invalid.local"}, {"X-Studio-Session": "f" * 64}):
            req = urllib.request.Request(explicit.base + "/api/authoring", data=payload,
                                         headers=dict(explicit.headers(), **override))
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(req, timeout=8)
            self.assertEqual(error.exception.code, 403)
            error.exception.close()

    def test_process_restart_append_bind_commit_confirm_and_close(self):
        a=self.start(); initial=a.call("load"); session=uuid4().hex
        empty=self.call(a,"load",session)
        self.assertIsNone(empty["journalRevision"]);self.assertEqual(empty["entries"],[])
        first=self.entry(initial)
        journal=self.append(a,session,empty,first)
        self.assert_identity(journal,first)
        self.assertFalse(self.disk.exists())
        self.assertEqual(a.call("journal-list")["sessions"],[dict(sessionId=session,status="pending",count=1)])
        # A real process terminates after append; fresh session must identify pending intent.
        a.close(); b=self.start()
        self.assertEqual(self.call(b,"load",session),journal)
        bound=self.bind(b,session,journal,initial)
        self.assertEqual(bound["entries"][0]["revision"],initial["revision"])
        self.assertFalse(bound["entries"][0]["attempted"])
        self.assertEqual(self.call(b,"dispatch",session,journal,status=409,sequence=1,revision=initial["revision"])["error"],"revision_conflict")
        self.assertEqual(self.call(b,"dispatch",session,bound,status=409,sequence=1,revision=initial["revision"])["error"],"revision_conflict")
        b.close(); c=self.start()
        self.assertEqual(self.call(c,"load",session),bound)
        self.assertEqual(self.query(c,bound)["status"],"unknown")
        self.assertEqual(self.call(c,"confirm",session,bound,status=400,sequence=1)["error"],"invalid_graph")
        accepted=self.commit(c,session,bound)
        self.assertEqual(accepted["status"],"current")
        durable=self.disk.read_bytes()
        committed=self.call(c,"load",session)
        self.assertTrue(committed["entries"][0]["attempted"])
        self.assertEqual(committed["journalRevision"],accepted["journalRevision"])
        c.close(); d=self.start()
        self.assertEqual(self.call(d,"load",session),committed)
        self.assertEqual(self.query(d,committed)["receipt"],accepted["receipt"])
        self.assertEqual(self.commit(d,session,committed,status=409)["error"],"revision_conflict")
        self.assertEqual(self.disk.read_bytes(),durable)
        confirmed=self.call(d,"confirm",session,committed,sequence=1)
        self.assertEqual(confirmed["entries"],[])
        self.assertEqual(confirmed["confirmation"]["receipt"],accepted["receipt"])
        d.close(); e=self.start()
        final=self.call(e,"load",session)
        self.assertEqual(final["entries"],[]);self.assertEqual(final["nextSequence"],2)
        self.assertEqual(self.path(session).is_file(),True)
        self.assertEqual(e.call("journal-list")["sessions"],[dict(sessionId=session,status="empty",count=0)])
        self.call(e,"close",session,final)
        self.assertFalse(self.path(session).exists())
        self.assertEqual(self.disk.read_bytes(),durable)

    def test_two_server_sessions_and_stale_journal_cas(self):
        a,b=self.start(),self.start()
        initial=a.call("load"); self.assertEqual(initial,b.call("load"))
        s1,s2=uuid4().hex,uuid4().hex
        j1=self.call(a,"load",s1); j2=self.call(b,"load",s2)
        one,two=self.entry(initial,12,8),self.entry(initial,24,3)
        created=self.append(a,s1,j1,one)
        self.call(b,"append",s1,j1,status=409,sequence=1,**two)
        other=self.append(b,s2,j2,two)
        self.assertEqual(self.call(a,"load",s1),created)
        self.assertEqual(self.call(b,"load",s2),other)
        first=self.bind(a,s1,created,initial); second=self.bind(b,s2,other,initial)
        self.assertEqual(self.commit(a,s1,first)["status"],"current")
        winner=self.disk.read_bytes()
        self.commit(b,s2,second,status=409)
        uncertain=self.call(b,"load",s2)
        self.assertTrue(uncertain["entries"][0]["attempted"])
        self.assertEqual(self.query(b,uncertain)["status"],"unknown")
        self.call(b,"confirm",s2,uncertain,status=409,sequence=1)
        self.commit(b,s2,uncertain,status=409)
        self.call(b,"close",s2,uncertain,status=400)
        self.assertEqual(self.disk.read_bytes(),winner)
        self.assertEqual(self.call(b,"load",s2),uncertain)

    def test_real_process_death_before_and_after_graph_replace(self):
        for stage in ("crash-before","crash-after"):
            with self.subTest(stage=stage):
                # Each trial uses a separate isolated temp tree and process set.
                with tempfile.TemporaryDirectory(prefix=stage+"-") as sub:
                    folder = self.folder
                    self.folder=Path(sub)
                    try:
                        seed=self.start(); base=seed.call("load")
                        base=seed.call("edit",revision=base["revision"],operations=[dict(kind="rename",name="真实原稿")])
                        old=self.disk.read_bytes()
                        session=uuid4().hex
                        row=self.entry(base)
                        j=self.append(seed,session,self.call(seed,"load",session),row)
                        bound=self.bind(seed,session,j,base);seed.close()
                        victim=self.start(stage)
                        with self.assertRaises((http.client.RemoteDisconnected,urllib.error.URLError,ConnectionError)):
                            self.commit(victim,session,bound)
                        victim.proc.wait(timeout=10)
                        self.assertEqual(victim.proc.returncode,91 if stage=="crash-before" else 92)
                        victim.close()
                        restarted=self.start()
                        pending=self.call(restarted,"load",session)
                        self.assertTrue(pending["entries"][0]["attempted"])
                        proof=self.query(restarted,pending)
                        self.assertEqual(proof["status"],"unknown" if stage=="crash-before" else "current")
                        self.commit(restarted,session,pending,status=409)
                        if stage=="crash-before":
                            self.assertEqual(self.disk.read_bytes(),old)
                            self.call(restarted,"confirm",session,pending,status=409,sequence=1)
                            self.assertEqual(self.call(restarted,"load",session),pending)
                        else:
                            new=self.disk.read_bytes()
                            self.assertNotEqual(new,old)
                            self.assertEqual(self.call(restarted,"confirm",session,pending,sequence=1)["entries"],[])
                            self.assertEqual(self.disk.read_bytes(),new)
                        restarted.close()
                    finally:self.folder=folder

    def test_identity_shape_order_capacity_and_corrupt_log_no_overwrite(self):
        a=self.start(); state=a.call("load"); session=uuid4().hex
        j=self.call(a,"load",session); row=self.entry(state)
        malformed=copy.deepcopy(row);malformed["after"][0]["x"]+=1
        for altered in (malformed,dict(row,gestureId="X"*32),dict(row,before=list(reversed(row["before"])))):
            self.call(a,"append",session,j,status=400,sequence=1,**altered)
            self.assertEqual(self.call(a,"load",session),j)
        first=self.append(a,session,j,row)
        self.call(a,"append",session,first,status=409,sequence=3,**self.entry(state))
        self.call(a,"append",session,first,status=400,sequence=2,**row)
        for _ in range(127):
            first=self.append(a,session,first,self.entry(state))
        self.assertEqual(len(first["entries"]),128)
        raw=self.path(session).read_bytes()
        self.call(a,"append",session,first,status=400,sequence=129,**self.entry(state))
        self.assertEqual(self.path(session).read_bytes(),raw)
        self.call(a,"dispatch",session,first,status=409,sequence=2,revision=state["revision"])
        self.call(a,"close",session,first,status=400)
        # Corrupt only this test's own synthetic journal. All subsequent mutation
        # paths reject and preserve exact bytes; list exposes invalid evidence.
        invalid=b'{"schema": 1, "corrupt": true}'
        self.path(session).write_bytes(invalid)
        self.assertEqual(a.call("journal-list")["sessions"],[dict(sessionId=session,status="invalid")])
        self.call(a,"load",session,status=400)
        self.call(a,"append",session,first,status=400,sequence=129,**self.entry(state))
        self.call(a,"close",session,first,status=400)
        self.assertEqual(self.path(session).read_bytes(),invalid)
        self.assertFalse(self.disk.exists())

    def test_note_and_historical_receipt_only_confirm_exact_head(self):
        a=self.start(); state=a.call("load")
        state=a.call("layout",revision=state["revision"],operation=dict(kind="add-note",id="note",text="保持文本",x=5,y=6))
        session=uuid4().hex
        row=dict(gestureId=uuid4().hex,operation=dict(kind="move-note",id="note",x=30,y=40),
                 before=[dict(id="note",x=5,y=6)],after=[dict(id="note",x=30,y=40)])
        j=self.append(a,session,self.call(a,"load",session),row)
        tail=dict(gestureId=uuid4().hex,operation=dict(kind="move-note",id="note",x=55,y=62),
                  before=[dict(id="note",x=30,y=40)],after=[dict(id="note",x=55,y=62)])
        j=self.append(a,session,j,tail)
        after=self.bind(a,session,j,state);result=self.commit(a,session,after)
        attempted=self.call(a,"load",session)
        self.assertEqual(result["status"],"current")
        move=a.call("load")
        self.assertEqual(move["layout"]["notes"],[dict(id="note",text="保持文本",x=30,y=40)])
        # A later ordinary edit makes the receipt historical, but exact head
        # can be confirmed without reverting the later winner.
        final=a.call("edit",revision=move["revision"],operations=[dict(kind="rename",name="其他编辑")])
        authoritative=self.disk.read_bytes()
        self.assertEqual(self.query(a,attempted)["status"],"historical")
        confirmed=self.call(a,"confirm",session,attempted,sequence=1)
        self.assertEqual(confirmed["confirmation"]["status"],"historical")
        self.assertEqual(len(confirmed["entries"]),1)
        self.assertEqual(confirmed["entries"][0]["gestureId"],tail["gestureId"])
        self.assertTrue(confirmed["halted"])
        self.call(a,"dispatch",session,confirmed,status=409,sequence=2,revision=final["revision"])
        self.call(a,"append",session,confirmed,status=409,sequence=3,**tail)
        self.assertEqual(self.call(a,"load",session),{k:v for k,v in confirmed.items() if k!="confirmation"})
        self.assertEqual(self.disk.read_bytes(),authoritative)
        self.assertEqual(a.call("load"),final)

    def test_current_confirmation_pins_next_base_against_unrelated_external_edit(self):
        a,b=self.start(),self.start()
        initial=a.call("load");session=uuid4().hex
        row=self.entry(initial)
        j=self.append(a,session,self.call(a,"load",session),row)
        projected=copy.deepcopy(initial)
        for node in projected["graph"]["nodes"]:
            if node["id"] in row["operation"]["ids"]:
                node["x"] += row["operation"]["dx"]
                node["y"] += row["operation"]["dy"]
        tail=self.entry(projected,5,3)
        j=self.append(a,session,j,tail)
        bound=self.bind(a,session,j,initial)
        self.commit(a,session,bound)
        attempted=self.call(a,"load",session)
        confirmed=self.call(a,"confirm",session,attempted,sequence=1)
        self.assertFalse(confirmed["halted"])
        # A later rename leaves positional before-image identical but advances
        # revision. The server must still refuse automatic rebase of history.
        checkpoint=a.call("load")
        winner=b.call("edit",revision=checkpoint["revision"],operations=[dict(kind="rename",name="并发外部编辑")])
        raw=self.disk.read_bytes()
        self.call(a,"dispatch",session,confirmed,status=409,sequence=2,revision=winner["revision"])
        self.call(a,"dispatch",session,confirmed,status=409,sequence=2,revision=checkpoint["revision"])
        self.assertEqual(self.call(a,"load",session),{k:v for k,v in confirmed.items() if k!="confirmation"})
        self.assertEqual(self.disk.read_bytes(),raw)


if __name__ == "__main__":
    unittest.main()
