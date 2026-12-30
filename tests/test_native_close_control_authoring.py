"""Real isolated child/private pipe + native-only HTTP admission fixture.

The test launches an explicit owner adapter; current production P1/2/3 never
instantiate it. Only synthetic temporary workspace data is used.
"""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
from threading import Thread
import time
import unittest
from uuid import uuid4

from workflow_studio.authoring.native_close import NativeCloseGate, MAX_CLOSED_ATTEMPTS
from workflow_studio.model import ValidationError
from workflow_studio.native_close_control import NativeCloseControl


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = "maya-fbx"
OWNER = "a" * 32
FIXTURE = """
import sys,threading,time
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from launch_web_studio import server_for
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.native_close import NativeCloseGate
from workflow_studio.desktop_sidecar import _read_frame,_write_frame
from workflow_studio.model import ValidationError
from workflow_studio.native_close_control import NativeCloseControl
root=Path(sys.argv[2])
original=GraphAuthoring.dispatch
def dispatch(self, request):
    if request.get("action")=="edit":
        (root/"entered").touch()
        deadline=time.monotonic()+5
        while not (root/"release").exists() and time.monotonic()<deadline:
            time.sleep(.01)
    return original(self,request)
GraphAuthoring.dispatch=dispatch
with server_for(root/"dist",authoring_directory=root/"draft",native_project=True,
                native_close_gate=NativeCloseGate) as server:
    control=NativeCloseControl("a"*32,server.native_close_gate)
    worker=threading.Thread(target=server.serve_forever,daemon=True)
    worker.start()
    try:
        _write_frame(sys.stdout.buffer,{"port":server.server_port})
        while raw:=sys.stdin.buffer.readline(1025):
            import io
            try:
                result=control.dispatch(_read_frame(io.BytesIO(raw)))
            except ValidationError:
                result={"error":"invalid"}
            _write_frame(sys.stdout.buffer,result)
    finally:
        server.shutdown()
        worker.join(3)
"""


def frame(action, close_id, **fields):
    return dict(kind="native-close-control", protocol=1, nonce=OWNER,
                action=action, closeId=close_id, **fields)


class NativeCloseControlTests(unittest.TestCase):
    def test_expiry_no_rearm_or_release_without_exact_cancel(self):
        now = [0]
        gate = NativeCloseGate(lambda _workspace, _revision: True)
        control = NativeCloseControl(OWNER, gate, timeout=2, clock=lambda: now[0])
        close_id = uuid4().hex
        fields = dict(workspace=WORKSPACE, revision="new:"+"c"*64)
        self.assertEqual(control.dispatch(frame("arm", close_id))["status"],"armed")
        now[0] = 3
        self.assertEqual(control.dispatch(frame("prepare", close_id, **fields))["status"],"blocked")
        self.assertEqual(control.dispatch(frame("arm", uuid4().hex))["status"],"blocked")
        self.assertEqual(control.dispatch(frame("cancel", close_id, **fields))["status"],"released")
        self.assertEqual(control.dispatch(frame("status", close_id, **fields))["status"],"released")
        self.assertEqual(control.dispatch(frame("arm", close_id))["status"],"blocked")
        other = uuid4().hex
        self.assertEqual(control.dispatch(frame("arm", other))["status"],"armed")
        self.assertEqual(control.dispatch(frame("prepare", other, **fields))["status"],"sealed")
        now[0] = 100
        self.assertEqual(control.dispatch(frame("status", other, **fields))["status"],"sealed")
        self.assertEqual(control.dispatch(frame("cancel", close_id, **fields))["status"],"blocked")
        self.assertEqual(control.dispatch(frame("cancel", other, **fields))["status"],"released")

    def test_retired_capacity_and_exact_cancel_before_prepare(self):
        gate=NativeCloseGate(lambda *_: True)
        control=NativeCloseControl(OWNER,gate)
        fields=dict(workspace=WORKSPACE,revision="new:"+"f"*64)
        first="0"*32
        for i in range(MAX_CLOSED_ATTEMPTS):
            close_id=f"{i:032x}"
            self.assertEqual(control.dispatch(frame("arm",close_id))["status"],"armed")
            self.assertEqual(control.dispatch(frame("cancel",close_id,**fields))["status"],"released")
            self.assertEqual(control.dispatch(frame("prepare",close_id,**fields))["status"],"blocked")
        self.assertEqual(control.dispatch(frame("arm",first))["status"],"blocked")
        self.assertEqual(control.dispatch(frame("arm",uuid4().hex))["status"],"blocked")
        with gate.activity():
            pass

    def test_strict_nonce_shape_action_and_revision(self):
        control = NativeCloseControl(OWNER, NativeCloseGate(lambda *_: True))
        close_id=uuid4().hex
        for malformed in (dict(frame("arm", close_id), nonce="b"*32),
                          dict(frame("arm", close_id), protocol=True),
                          dict(frame("arm", close_id), path="ignored"),
                          frame("shell", close_id),
                          frame("arm", OWNER),
                          frame("prepare", close_id, workspace="../x", revision="new:"+"b"*64)):
            with self.assertRaises(ValidationError):
                control.dispatch(malformed)
        self.assertEqual(control.dispatch(frame("arm", close_id))["status"],"armed")
        self.assertEqual(control.dispatch(frame("arm", close_id))["status"],"blocked")


class NativeClosePrivateProcessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="studio-close-owner-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root/"dist").mkdir()
        (self.root/"draft").mkdir()
        (self.root/"dist"/"index.html").write_text("<html><head></head><body>fixture</body></html>")
        self.process = subprocess.Popen([sys.executable,"-I","-S","-B","-c",FIXTURE,str(ROOT),str(self.root)],
                                        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.addCleanup(self.stop)
        self.lines=queue.Queue()
        def reader():
            for line in self.process.stdout:
                self.lines.put(json.loads(line))
        Thread(target=reader,daemon=True).start()
        self.port=self.lines.get(timeout=8)["port"]
        connection=HTTPConnection("127.0.0.1",self.port,timeout=8)
        connection.request("GET","/")
        with connection.getresponse() as response:
            self.token=re.search(rb'name="studio-session" content="([0-9a-f]{64})"', response.read())[1].decode()
        connection.close()

    def stop(self):
        if not self.process.stdin.closed:
            self.process.stdin.close()
        try:
            self.process.wait(8)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()
        self.process.stderr.close()

    def command(self, payload):
        self.process.stdin.write(json.dumps(payload).encode()+b"\n")
        self.process.stdin.flush()
        return self.lines.get(timeout=8)

    def request(self, action, path="/api/authoring", **fields):
        connection=HTTPConnection("127.0.0.1",self.port,timeout=8)
        try:
            connection.request("POST",path,json.dumps(dict(api=1,action=action,workspace=WORKSPACE,**fields)),
                               {"Content-Type":"application/json","X-Studio-Session":self.token,
                                "Origin":f"http://127.0.0.1:{self.port}"})
            with connection.getresponse() as response:
                data=response.read()
                return response.status,json.loads(data) if response.status==200 else data
        finally:
            connection.close()

    def test_real_http_inflight_seal_lost_reply_cancel_and_no_replay(self):
        code,initial=self.request("load")
        self.assertEqual(code,200)
        old=dict(workspace=WORKSPACE,revision=initial["revision"])
        first=uuid4().hex
        self.assertEqual(self.command(frame("arm",first))["status"],"armed")
        with ThreadPoolExecutor(max_workers=1) as pool:
            writing=pool.submit(self.request,"edit",revision=initial["revision"],
                                operations=[dict(kind="rename",name="accepted edit")])
            try:
                deadline=time.monotonic()+5
                while not (self.root/"entered").exists() and time.monotonic()<deadline:
                    time.sleep(.01)
                self.assertTrue((self.root/"entered").exists())
                self.assertEqual(self.command(frame("prepare",first,**old))["status"],"blocked")
                self.assertEqual(self.command(frame("status",first,**old))["status"],"not-sealed")
                self.assertEqual(self.command(frame("cancel",first,**old))["status"],"released")
                self.assertEqual(self.command(frame("prepare",first,**old))["status"],"blocked")
            finally:
                (self.root/"release").touch()
            code,committed=writing.result(timeout=8)
        self.assertEqual(code,200)
        disk=self.root/"draft"/WORKSPACE/"workspace.json"
        before=disk.read_bytes()
        now=dict(workspace=WORKSPACE,revision=committed["revision"])
        # A real intervening CAS changed the revision. The private adapter
        # must reject the old checkpoint without terminating the child pipe,
        # and allow exact cancellation before a new attempt.
        stale=uuid4().hex
        self.assertEqual(self.command(frame("arm",stale))["status"],"armed")
        self.assertEqual(self.command(frame("prepare",stale,**old))["status"],"blocked")
        self.assertEqual(self.command(frame("status",stale,**old))["status"],"not-sealed")
        self.assertEqual(self.command(frame("cancel",stale,**old))["status"],"released")
        self.assertEqual(self.request("load")[1]["revision"],committed["revision"])
        self.assertIsNone(self.process.poll())
        second=uuid4().hex
        self.assertEqual(self.command(frame("arm",second))["status"],"armed")
        self.command(frame("prepare",second,**now)) # deliberately discard ACK
        self.assertEqual(self.command(frame("status",second,**now))["status"],"sealed")
        self.assertEqual(self.command(frame("prepare",second,**now))["status"],"blocked")
        self.assertEqual(self.command(frame("cancel",second,**old))["status"],"blocked")
        self.assertEqual(self.request("load")[0],409)
        self.assertEqual(self.request("prepare",path="/api/native-close",closeId=second,revision=committed["revision"])[0],404)
        self.assertEqual(disk.read_bytes(),before)
        self.command(frame("cancel",second,**now)) # deliberately discard ACK
        self.assertEqual(self.command(frame("status",second,**now))["status"],"released")
        self.assertEqual(self.command(frame("cancel",second,**now))["status"],"released")
        self.assertEqual(self.command(frame("prepare",second,**now))["status"],"blocked")
        self.assertEqual(self.request("load")[1]["revision"],committed["revision"])
        self.assertEqual(disk.read_bytes(),before)
        self.assertIsNone(self.process.poll())


if __name__ == "__main__":
    unittest.main()
