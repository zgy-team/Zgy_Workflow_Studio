"""Trusted developer console/viewer boundary; synthetic loopback, no DCC SDK."""
from concurrent.futures import ThreadPoolExecutor
import threading,time,unittest,os,subprocess,sys,secrets
from unittest.mock import patch,Mock
from tools.launch_host_view_companion import HostViewConsole,ViewerProcess,read_pairing
from workflow_studio.runtime.bridge.protocol import new_id,make_snapshot
from workflow_studio.runtime.bridge.service import BridgeServer
from workflow_studio.runtime.bridge.view_projection import ViewerError,validate_view,project,hello
from workflow_studio.version import __version__


class FakeViewer:
    def __init__(self,kind,scope):
        self.scope=scope;self.views=[];self.dead=threading.Event();self.closed=False;self.was_user_close=True
    def project(self,view):self.views.append(validate_view(view))
    def close(self):self.closed=True;self.dead.set()
    def retire(self):self.close()


class CompanionContracts(unittest.TestCase):
    def test_strict_redacted_scope_and_no_non_tty_input(self):
        scope=dict(nonce=new_id(),window=new_id(),version=__version__)
        view=dict(kind="paired",host="blender",report=True,targets=True)
        frame=dict(kind="project",**scope,sequence=1,view=view)
        self.assertEqual(project(frame,scope,0),view)
        self.assertEqual(hello(dict(kind="host-view-start",**scope))["version"],__version__)
        for invalid in (dict(kind="host-view-start",nonce=scope["nonce"],window=scope["window"]),
                        dict(kind="host-view-start",nonce=scope["nonce"],window=scope["window"],version="0.0.0")):
            with self.assertRaises(ViewerError):hello(invalid)
        with self.assertRaises(ViewerError):project(dict(frame,version="0.0.0"),scope,0)
        for bad in (dict(frame,window=new_id()),dict(frame,sequence=2),
                    dict(frame,view=dict(view,pairing_code="private")),
                    dict(frame,receipt="private")):
            with self.assertRaises(ViewerError):project(bad,scope,0)
        with patch("tools.launch_host_view_companion.sys.stdin.isatty",return_value=False),patch("getpass.getpass") as read:
            with self.assertRaises(ViewerError):read_pairing()
            read.assert_not_called()

    def test_actual_owner_selection_expiry_stale_and_disconnect(self):
        clock=[100.];scene=[new_id()];names=["PrivateMesh"]
        def read():return make_snapshot(scene[0],"PrivateScene","Z:/private-file.blend",True,"OBJECT",102.5,[101,105],30,names)
        def report():return dict(meshes=2,cameras=0,armatures=0,libraries=0,fps=30,playback=[101,105])
        def check(rows):return [dict(row,status="eligible") for row in rows]
        host=BridgeServer("blender","synthetic",read,inspector=report,target_checker=check).start()
        self.addCleanup(host.stop)
        console=HostViewConsole("browser",viewer_factory=FakeViewer,clock=lambda:clock[0],watch=False)
        self.addCleanup(console.close)
        pool=ThreadPoolExecutor(1);self.addCleanup(pool.shutdown)
        def call(fn):
            future=pool.submit(fn);deadline=time.monotonic()+6
            while not future.done() and time.monotonic()<deadline:host.pump();time.sleep(.01)
            return future.result(timeout=1)
        code=host.pairing.code()
        self.assertEqual(call(lambda:console.pair("blender",code))["kind"],"paired")
        self.assertEqual(call(console.read)["selection_count"],1)
        self.assertEqual(call(lambda:console.check("fbx"))["checks"],[dict(index=1,format="fbx",status="eligible")])
        self.assertEqual(call(console.report)["meshes"],2)
        for forbidden in (code,"PrivateMesh","PrivateScene","private-file.blend",console.owner.nonce,console.owner.window,console.receipt):
            self.assertNotIn(forbidden,str(console.viewer.views))
        scene[0]=new_id()
        self.assertIsNone(call(console.report));self.assertIsNone(console.viewer.views[-1])
        call(console.read);clock[0]+=31
        self.assertIsNone(call(console.report));self.assertIsNone(console.viewer.views[-1])
        clock[0]+=1;names[:]=["mesh%d"%i for i in range(300)]
        call(console.read)
        self.assertIsNone(call(lambda:console.check("fbx")));self.assertIn("截断",console.status)
        self.assertEqual(call(console.disconnect),dict(kind="disconnected"))
        self.assertIsNone(call(console.report));self.assertIsNone(console.viewer.views[-1])

    def test_close_notice_exit_and_reader_are_all_required(self):
        import queue,io
        for notice,invalid,code,alive,extra,expected in [
            (False,False,4,False,False,False),
            (True,True,4,False,False,False),
            (True,False,1,False,False,False),
            (True,False,4,True,False,False),
            (True,False,4,False,True,False),
            (True,False,4,False,False,True),
        ]:
            with self.subTest(notice=notice,invalid=invalid,code=code,alive=alive,extra=extra):
                v=ViewerProcess.__new__(ViewerProcess)
                v._close_notice=notice;v._invalid=invalid;v.was_user_close=False;v._retired=False
                v.dead=threading.Event();v.dead.set();v._inbox=queue.Queue()
                if extra:v._inbox.put({"kind":"unexpected"})
                v.proc=Mock();v.proc.wait.return_value=code;v.proc.stdin=io.BytesIO();v.proc.stdout=io.BytesIO()
                v.reader=Mock();v.reader.is_alive.return_value=alive
                with patch.object(v,"_abort") as abort:
                    v.retire()
                    self.assertEqual(v.was_user_close,expected)
                    self.assertEqual(abort.called,not expected)

    def test_watcher_clears_expiry_and_retires_closed_view(self):
        clock=[0.]
        console=HostViewConsole("browser",viewer_factory=FakeViewer,clock=lambda:clock[0])
        try:
            with console.lock:
                console.receipt="private-receipt";console.until=30;console.viewer.project(dict(kind="disconnected"))
            clock[0]=31
            deadline=time.monotonic()+2
            while console.until is not None and time.monotonic()<deadline:time.sleep(.02)
            self.assertIsNone(console.receipt);self.assertIsNone(console.viewer.views[-1])
            console.viewer.dead.set();deadline=time.monotonic()+2
            while not console.closed and time.monotonic()<deadline:time.sleep(.02)
            self.assertTrue(console.closed)
            self.assertTrue(console.owner._closed)
        finally:console.close()


@unittest.skipUnless(os.name!="nt","PTY regression uses POSIX terminal")
class PairingTerminalTest(unittest.TestCase):
    def test_real_tty_hides_pairing_input(self):
        import pty,select,errno
        master,slave=pty.openpty()
        secret=secrets.token_hex(24)
        child=subprocess.Popen([sys.executable,"-B","-c",
            "from tools.launch_host_view_companion import read_pairing; assert len(read_pairing())==48; print('PAIR_INPUT_OK')"],
            stdin=slave,stdout=slave,stderr=slave)
        os.close(slave)
        transcript=bytearray()
        try:
            deadline=time.monotonic()+8
            while "隐私输入".encode("utf8") not in transcript and time.monotonic()<deadline:
                if select.select([master],[],[],.2)[0]:transcript.extend(os.read(master,4096))
            self.assertIn("隐私输入".encode("utf8"),transcript)
            os.write(master,secret.encode("ascii")+b"\n")
            while child.poll() is None and time.monotonic()<deadline:
                if select.select([master],[],[],.2)[0]:
                    try:transcript.extend(os.read(master,4096))
                    except OSError as exc:
                        if exc.errno!=errno.EIO:raise
                        break
            self.assertEqual(child.wait(timeout=2),0)
            while select.select([master],[],[],0)[0]:
                try:
                    block=os.read(master,4096)
                    if not block:break
                    transcript.extend(block)
                except OSError as exc:
                    if exc.errno!=errno.EIO:raise
                    break
            self.assertIn(b"PAIR_INPUT_OK",transcript)
            self.assertNotIn(secret.encode("ascii"),transcript)
        finally:
            if child.poll() is None:child.terminate();child.wait(timeout=3)
            os.close(master)


@unittest.skipUnless(os.name!="nt","requires POSIX PTY")
class TerminalCancellationTest(unittest.TestCase):
    def test_cancel_partial_secret_without_waiting_or_echo(self):
        import pty,select,termios,errno
        master,slave=pty.openpty()
        original=termios.tcgetattr(slave)
        secret=secrets.token_hex(12)
        child=subprocess.Popen([sys.executable,"-B","-c",
            "import threading;from workflow_studio.runtime.bridge.terminal_input import read_terminal,TerminalCancelled;stop=threading.Event();threading.Timer(.6,stop.set).start();\ntry:read_terminal('隐私输入：',secret=True,stop=stop)\nexcept TerminalCancelled:print('CANCELLED_OK')"],
            stdin=slave,stdout=slave,stderr=slave)
        data=bytearray();end=time.monotonic()+5
        try:
            while "隐私输入".encode("utf8") not in data and time.monotonic()<end:
                if select.select([master],[],[],.1)[0]:data.extend(os.read(master,4096))
            self.assertIn("隐私输入".encode("utf8"),data)
            # A partially typed code with no Enter must not hold up retirement.
            os.write(master,secret.encode("ascii"))
            self.assertEqual(child.wait(timeout=3),0)
            self.assertEqual(termios.tcgetattr(slave),original)
            while select.select([master],[],[],0)[0]:
                try:
                    part=os.read(master,4096)
                    if not part:break
                    data.extend(part)
                except OSError as exc:
                    if exc.errno!=errno.EIO:raise
                    break
            self.assertIn(b"CANCELLED_OK",data);self.assertNotIn(secret.encode("ascii"),data)
        finally:
            if child.poll() is None:child.terminate();child.wait(timeout=3)
            os.close(master);os.close(slave)
