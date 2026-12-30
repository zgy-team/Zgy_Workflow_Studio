"""Real subprocess HTTP receipt lifecycle, strictly isolated drafts and fault injection."""
import concurrent.futures
import hashlib
import http.client
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = "maya-fbx"

# Enter the actual launch script. Test instrumentation is confined to the exact
# temporary workspace replacement; normal validation, lock and persistence run.
OWNER = r"""
import os, runpy, sys
target, audit, fault = sys.argv[1:4]
target = os.path.normcase(os.path.abspath(target))
original_replace = os.replace
def replace(source, destination, *args, **kwargs):
    if os.path.normcase(os.path.abspath(os.fsdecode(destination))) == target:
        if fault == 'before':
            raise OSError('injected failure before final replace')
        result = original_replace(source, destination, *args, **kwargs)
        with open(audit, 'ab') as f: f.write(b'1'); f.flush()
        if fault == 'after':
            raise OSError('injected failure after final replace')
        return result
    return original_replace(source, destination, *args, **kwargs)
os.replace = replace
sys.argv = ['launch_web_studio.py'] + sys.argv[4:]
runpy.run_path('launch_web_studio.py', run_name='__main__')
"""


class Client:
    def __init__(self, folder, fault="none"):
        self.audit = folder / "audit.bin"
        self.disk = folder / "drafts" / WORKSPACE / "workspace.json"
        args = [sys.executable, "-B", "-u", "-c", OWNER, str(self.disk), str(self.audit), fault,
                "--authoring", "--no-browser", "--draft-directory", str(folder / "drafts"),
                "--module-directory", str(folder / "modules")]
        self.proc = subprocess.Popen(args, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        lines = queue.Queue()
        def reader():
            try:
                for line in self.proc.stdout:
                    lines.put(line)
            finally:
                lines.put(None)
        self.thread = threading.Thread(target=reader, daemon=True)
        self.thread.start()
        try:
            line = lines.get(timeout=20)
            match = re.search(rb"http://127\.0\.0\.1:(\d+)/", line or b"")
            if not match:
                raise AssertionError("Isolated authoring process not ready: {!r}".format(line))
            self.port = int(match.group(1))
            self.base = "http://127.0.0.1:" + str(self.port)
            with urllib.request.urlopen(self.base + "/", timeout=10) as response:
                self.token = re.search(rb'name="studio-session" content="([0-9a-f]{64})"', response.read()).group(1).decode()
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=8)
        self.thread.join(3)
        if self.proc.stdout is not None:
            self.proc.stdout.close()

    def headers(self):
        return {"Origin": self.base, "X-Studio-Session": self.token, "Content-Type": "application/json"}

    def call(self, action, status=200, **fields):
        result = self.request(dict(api=1, action=action, workspace=WORKSPACE, **fields))
        if result[0] != status:
            raise AssertionError("{} returned {} expected {}: {}".format(action, result[0], status, result[1]))
        return result[1]

    def request(self, payload):
        req = urllib.request.Request(self.base + "/api/authoring", data=json.dumps(payload).encode(), headers=self.headers())
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as response:
            with response:
                return response.code, json.loads(response.read())

    def send_without_receiving(self, payload, expected_writes):
        # Write a complete authentic HTTP request, then intentionally close
        # without ever reading its response. Never resend it automatically.
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("POST", "/api/authoring", body=json.dumps(payload).encode(), headers=self.headers())
            # Observe actual atomic replacement through test-only instrumentation,
            # not a receipt query that can race a still-unaccepted transaction.
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                if self.audit.exists() and len(self.audit.read_bytes()) >= expected_writes:
                    break
                time.sleep(0.01)
            else:
                raise AssertionError("sent gesture never reached atomic replacement")
        finally:
            conn.close()


def operation(dx=11, dy=7):
    return dict(kind="translate", ids=["source", "frames"], dx=dx, dy=dy)


def gesture(state, op=None, ident=None, workspace=WORKSPACE):
    return dict(api=1, action="gesture-commit", workspace=workspace, revision=state["revision"],
                gestureId=ident or uuid4().hex, operation=op or operation())


def query(request):
    return dict(request, action="gesture-receipt")


def digest(request):
    canonical = json.dumps(dict(workspace=request["workspace"], id=request["gestureId"],
                                baseRevision=request["revision"], operation=request["operation"]),
                           ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    return hashlib.sha256(canonical).hexdigest()


class GestureReceiptHttpTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="studio-gesture-receipt-")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def start(self, fault="none"):
        client = Client(self.folder, fault)
        self.addCleanup(client.close)
        return client

    def writes(self):
        path = self.folder / "audit.bin"
        return len(path.read_bytes()) if path.exists() else 0

    @property
    def disk(self):
        return self.folder / "drafts" / WORKSPACE / "workspace.json"

    def assert_receipt(self, client, request, status, previous=None):
        code, response = client.request(query(request))
        self.assertEqual(code, 200, response)
        self.assertEqual(set(response), {"api", "workspace", "revision", "gestureId", "requestDigest", "status", "receipt"})
        self.assertEqual((response["api"], response["workspace"], response["gestureId"], response["requestDigest"], response["status"]),
                         (1, request["workspace"], request["gestureId"], digest(request), status))
        if status == "unknown":
            self.assertIsNone(response["receipt"])
        else:
            receipt = response["receipt"]
            self.assertEqual(set(receipt), {"id", "baseRevision", "requestDigest", "resultGeneration"})
            self.assertEqual((receipt["id"], receipt["baseRevision"], receipt["requestDigest"]),
                             (request["gestureId"], request["revision"], digest(request)))
            self.assertRegex(receipt["resultGeneration"], r"^[0-9a-f]{32}$")
            if previous is not None:
                self.assertEqual(receipt, previous)
        return response

    def assert_commit(self, client, request):
        code, result = client.request(request)
        self.assertEqual(code, 200, result)
        self.assertEqual(result, self.assert_receipt(client, request, "current"))
        return result["receipt"], client.call("load")

    def assert_position(self, before, after, op):
        previous = {n["id"]: n for n in before["graph"]["nodes"]}
        current = {n["id"]: n for n in after["graph"]["nodes"]}
        for ident, node in previous.items():
            expected = dict(node)
            if ident in op["ids"]:
                expected["x"] += op["dx"]
                expected["y"] += op["dy"]
            self.assertEqual(current[ident], expected)

    def test_lost_ack_restart_duplicate_and_history(self):
        client = self.start()
        initial = client.call("load")
        request = gesture(initial)
        self.assert_receipt(client, request, "unknown")
        self.assertFalse(self.disk.exists())
        client.send_without_receiving(request, expected_writes=1)
        self.assertEqual(self.writes(), 1)
        reply = self.assert_receipt(client, request, "current")
        receipt = reply["receipt"]
        raw = self.disk.read_bytes()
        client.close()
        restarted = self.start()
        current = restarted.call("load")
        self.assert_position(initial, current, request["operation"])
        self.assert_receipt(restarted, request, "current", receipt)
        self.assertEqual(restarted.request(request), (200, restarted.request(query(request))[1]))
        self.assertEqual(self.writes(), 1)
        self.assertEqual(self.disk.read_bytes(), raw)
        # Same ID different content must fail whether called commit or query.
        changed = dict(request, operation=operation(999, 7))
        for payload in (changed, query(changed)):
            self.assertEqual(restarted.request(payload)[0], 400)
        stale = dict(request, gestureId=uuid4().hex)
        self.assertEqual(restarted.request(stale)[0], 409)
        self.assert_receipt(restarted, stale, "unknown")
        self.assertEqual(self.writes(), 1)
        undone = restarted.call("undo", revision=current["revision"])
        self.assertEqual(undone["graph"], initial["graph"])
        self.assert_receipt(restarted, request, "historical", receipt)
        redone = restarted.call("redo", revision=undone["revision"])
        self.assertEqual(redone["graph"], current["graph"])
        self.assert_receipt(restarted, request, "historical", receipt)
        self.assertEqual(restarted.request(request), (200, restarted.request(query(request))[1]))
        self.assertEqual(self.writes(), 3)
        self.assertEqual(restarted.call("load"), redone)

    def test_note_receipt_and_old_api_share_history(self):
        client = self.start()
        initial = client.call("load")
        with_note = client.call("layout", revision=initial["revision"], operation=dict(kind="add-note", id="note", text="原文字", x=30,y=40))
        request = gesture(with_note, dict(kind="move-note", id="note", x=90,y=110))
        receipt, moved = self.assert_commit(client, request)
        self.assertEqual(moved["graph"], with_note["graph"])
        self.assertEqual(moved["layout"]["notes"], [dict(id="note", text="原文字", x=90,y=110)])
        self.assertEqual(self.writes(), 2)
        legacy_edit = client.call("edit", revision=moved["revision"], operations=[dict(kind="rename", name="普通提交")])
        self.assert_receipt(client, request, "historical", receipt)
        client.close()
        reopened = self.start()
        self.assertEqual(reopened.call("load"), legacy_edit)
        once = reopened.call("undo", revision=legacy_edit["revision"])
        twice = reopened.call("undo", revision=once["revision"])
        self.assertEqual(twice["layout"], with_note["layout"])
        self.assert_receipt(reopened, request, "historical", receipt)
        replayed = reopened.call("redo", revision=twice["revision"])
        self.assertEqual(replayed["layout"], moved["layout"])
        self.assert_receipt(reopened, request, "historical", receipt)
        self.assertEqual(self.writes(), 6)

    def test_exact_shape_and_unknown_scope(self):
        client = self.start()
        state = client.call("load")
        request = gesture(state)
        for patch in (dict(api=True), dict(gestureId="A"*32), dict(gestureId="id"), dict(revision="x"),
                      dict(operation=dict(kind="rename", name="not allowed")),
                      dict(operation=dict(kind="translate", ids=["source"], dx=True,dy=1)), dict(extra=True)):
            for action in ("gesture-commit", "gesture-receipt"):
                bad = dict(request, action=action, **patch)
                self.assertEqual(client.request(bad)[0], 400, bad)
        noop = dict(request, gestureId=uuid4().hex, operation=operation(0,0))
        self.assertEqual(client.request(noop)[0],400)
        self.assertEqual(client.request(query(noop))[0],400)
        receipt, moved = self.assert_commit(client, request)
        # Known alternate workflow cannot reveal the first workspace receipt.
        other = dict(request, workspace="maya-abc")
        self.assert_receipt(client,other,"unknown")
        unknown = dict(request, workspace="unknown-workflow-for-test")
        self.assertEqual(client.request(query(unknown))[0],400)
        self.assertEqual(client.request(unknown)[0],400)
        changed_revision = dict(request, revision=moved["revision"])
        self.assertEqual(client.request(query(changed_revision))[0], 400)
        self.assertEqual(client.request(changed_revision)[0], 400)
        self.assert_receipt(client, request, "current", receipt)
        self.assertEqual(self.writes(), 1)

    def test_two_process_same_revision_has_one_durable_winner(self):
        a,b = self.start(),self.start()
        base = a.call("load")
        self.assertEqual(b.call("load"),base)
        left,right = gesture(base,operation(12,7)),gesture(base,operation(27,-6))
        barrier = threading.Barrier(2)
        def race(client, payload):
            barrier.wait(5)
            return client.request(payload)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            one = pool.submit(race,a,left);two = pool.submit(race,b,right)
            outcomes = [one.result(20),two.result(20)]
        self.assertEqual([x[0] for x in outcomes].count(200),1,outcomes)
        winner_index = 0 if outcomes[0][0]==200 else 1
        winner,loser = ((left,right) if winner_index==0 else (right,left))
        self.assertIn(outcomes[1-winner_index][0], (409,503))
        self.assertEqual(self.writes(),1)
        self.assert_receipt(a,winner,"current")
        self.assert_receipt(b,loser,"unknown")
        self.assertEqual(b.request(loser)[0],409)
        self.assert_position(base,a.call("load"),winner["operation"])
        self.assertEqual(a.call("load"),b.call("load"))
        self.assertEqual(self.writes(),1)

    def test_before_and_after_atomic_replacement_faults(self):
        seed = self.start()
        base = seed.call("load")
        # Ensure there is a prior durable document; no synthetic fixture edits.
        base = seed.call("edit",revision=base["revision"],operations=[dict(kind="rename",name="原工作流")])
        raw = self.disk.read_bytes()
        seed.close()
        request = gesture(base)
        failing = self.start("before")
        self.assertEqual(failing.request(request)[0],503)
        self.assertEqual(self.disk.read_bytes(),raw)
        self.assertEqual(self.writes(),1)
        failing.close()
        after = self.start("after")
        self.assert_receipt(after,request,"unknown")
        # Real replace succeeds, then injected error before response.
        self.assertEqual(after.request(request)[0],503)
        self.assertEqual(self.writes(),2)
        after.close()
        normal = self.start()
        self.assert_receipt(normal,request,"current")
        self.assert_position(base,normal.call("load"),request["operation"])
        self.assertEqual(normal.request(request),(200,normal.request(query(request))[1]))
        self.assertEqual(self.writes(),2)

    def test_bounded_receipt_eviction_unknown_not_replay(self):
        client=self.start()
        base=client.call("load")
        first=gesture(base,operation(1,1))
        _,current=self.assert_commit(client,first)
        # Exactly 128 subsequent successful operations; no synthetic receipt row.
        latest=None
        for _ in range(128):
            latest=gesture(current,operation(1,1))
            code,result=client.request(latest)
            self.assertEqual(code,200,result)
            current=client.call("load")
        self.assertEqual(self.writes(),129)
        self.assert_receipt(client,first,"unknown")
        self.assertEqual(client.request(first)[0],409)
        self.assert_receipt(client,latest,"current")
        self.assertEqual(self.writes(),129)
        client.close()
        restarted=self.start()
        self.assert_receipt(restarted,first,"unknown")
        self.assert_receipt(restarted,latest,"current")
        self.assertEqual(restarted.call("load"),current)


if __name__ == "__main__":
    unittest.main()
