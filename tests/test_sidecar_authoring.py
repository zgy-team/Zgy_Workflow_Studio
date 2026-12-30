"""独立进程验收: 握手、管道生命期、编辑权限和草稿恢复."""
from http.client import HTTPConnection, IncompleteRead
import json
import queue
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from workflow_studio.version import __version__


ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "tools" / "studio_sidecar.py"
HELLO = dict(protocol=1, kind="hello", nonce="3c" * 16, version=__version__)
LOAD = dict(api=1, action="load", workspace="maya-fbx")


def frame(value):
    return json.dumps(value).encode("ascii") + b"\n"


def readline(proc):
    result = queue.Queue(1)
    threading.Thread(target=lambda: result.put(proc.stdout.readline(1025)), daemon=True).start()
    return result.get(timeout=10)


def cleanup(proc):
    try:
        if proc.poll() is None:
            proc.kill()
        proc.wait(5)
    finally:
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream is not None and not stream.closed:
                stream.close()


def http(origin, path, payload=None, token=None, browser_origin=None):
    addr = urlsplit(origin)
    if (addr.scheme, addr.hostname) != ("http", "127.0.0.1") or not addr.port:
        raise AssertionError("编辑入口不是固定回环地址")
    conn = HTTPConnection("127.0.0.1", addr.port, timeout=3)
    try:
        if payload is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, body=frame(payload), headers={
                "Origin": browser_origin or origin, "X-Studio-Session": token,
                "Content-Type": "application/json",
            })
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def listener_released(origin, timeout=8):
    """An interrupted response is not proof that the old socket stopped listening."""
    addr = urlsplit(origin)
    if (addr.scheme, addr.hostname) != ("http", "127.0.0.1") or not addr.port:
        raise AssertionError("编辑入口不是固定回环地址")
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        remaining = end - time.monotonic()
        if remaining <= 0:
            break
        try:
            with socket.create_connection(("127.0.0.1", addr.port), timeout=min(3, remaining)):
                pass
        except ConnectionRefusedError:
            # Only positive evidence of a refused new TCP connection passes.
            return True
        except socket.timeout:
            # An unresponsive/backlogged listener is still not proven closed.
            pass
        time.sleep(min(0.08, max(0, end - time.monotonic())))
    return False


def editor_token(case, origin):
    status, data = http(origin, "/")
    case.assertEqual(status, 200)
    case.assertNotIn(b'name="studio-execution"', data)
    match = re.search(rb'name="studio-session" content="([0-9a-f]{64})"', data)
    case.assertIsNotNone(match, "没有为本次会话签发编辑凭据")
    return match.group(1).decode("ascii")


class SidecarAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="studio-sidecar-")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / "测试 drafts"
        self.folder.mkdir()

    def raw(self):
        p = subprocess.Popen(
            [sys.executable, "-I", "-S", "-B", str(ENTRY), "--draft-directory", str(self.folder)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.temp.name,
        )
        self.addCleanup(cleanup, p)
        return p

    def test_valid_wire_handshake_eof_releases_server(self):
        p = self.raw()
        p.stdin.write(frame(HELLO))
        p.stdin.flush()
        line = readline(p)
        self.assertTrue(line.endswith(b"\n"))
        self.assertLessEqual(len(line), 1024)
        ready = json.loads(line)
        self.assertEqual(set(ready), {"protocol", "kind", "nonce", "version", "mode", "port"})
        self.assertEqual(ready["kind"], "ready")
        self.assertEqual(ready["mode"], "authoring")
        for key in ("protocol", "nonce", "version"):
            self.assertEqual(ready[key], HELLO[key])
        self.assertIs(type(ready["port"]), int)
        origin = "http://127.0.0.1:{}".format(ready["port"])
        editor_token(self, origin)
        p.stdin.close()
        self.assertEqual(p.wait(8), 0)
        self.assertEqual(p.stdout.read(), b"")
        with self.assertRaises(OSError):
            http(origin, "/")

    def test_startup_rejects_wrong_contract_without_announcing_ready(self):
        self.assertTrue(ENTRY.is_file(), "找不到真实子进程入口")
        for label, invalid in (
            ("empty", b""), ("bad-json", b"not-json\n"),
            ("different-version", frame(dict(HELLO, version="0.0.0-test"))),
            ("different-protocol", frame(dict(HELLO, protocol=2))),
            ("oversize", b" " * 1024 + frame(HELLO)),
        ):
            with self.subTest(label=label):
                p = self.raw()
                out, _ = p.communicate(invalid, timeout=8)
                self.assertNotEqual(p.returncode, 0)
                self.assertEqual(out, b"")
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_extra_input_is_not_a_command_channel(self):
        p = self.raw()
        p.stdin.write(frame(HELLO))
        p.stdin.flush()
        ready = json.loads(readline(p))
        p.stdin.write(frame({"action": "unknown"}))
        p.stdin.flush()
        self.assertNotEqual(p.wait(8), 0)
        self.assertEqual(p.stdout.read(), b"")
        with self.assertRaises(OSError):
            http("http://127.0.0.1:{}".format(ready["port"]), "/")

    def test_reopen_recovers_draft_but_not_authority(self):
        from workflow_studio.desktop_sidecar import SidecarSession
        with SidecarSession.start(draft_directory=self.folder) as first:
            self.assertGreater(first.pid, 0)
            old_origin = first.origin
            token = editor_token(self, old_origin)
            self.assertEqual(http(old_origin, "/api/execution", LOAD, token)[0], 404)
            self.assertEqual(http(old_origin, "/api/authoring", LOAD, token, "https://other.invalid")[0], 403)
            code, data = http(old_origin, "/api/authoring", LOAD, token)
            self.assertEqual(code, 200)
            edit = dict(LOAD, action="edit", revision=json.loads(data)["revision"],
                        operations=[dict(kind="move", id="source", x=57, y=62)])
            code, saved = http(old_origin, "/api/authoring", edit, token)
            self.assertEqual(code, 200)
        first.close()
        with self.assertRaises(OSError):
            http(old_origin, "/")
        with SidecarSession.start(draft_directory=self.folder) as second:
            fresh = editor_token(self, second.origin)
            self.assertNotEqual(fresh, token)
            self.assertEqual(http(second.origin, "/api/authoring", LOAD, token)[0], 403)
            code, recovered = http(second.origin, "/api/authoring", LOAD, fresh)
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(recovered), json.loads(saved))
            self.assertEqual(http(second.origin, "/api/execution", LOAD, fresh)[0], 404)

    def test_supervisor_reaps_own_child_after_failed_start(self):
        from workflow_studio.desktop_sidecar import SidecarError, SidecarSession
        spawn = subprocess.Popen
        def fixture(**changes):
            fields = dict(kind="ready", port=38521, mode="authoring")
            fields.update(changes)
            return ("import sys,json,time; h=json.loads(sys.stdin.buffer.readline()); "
                    "h.update(%r); print(json.dumps(h),flush=True); sys.stdin.buffer.read()" % fields)

        for label, behavior in (
            ("crash", "import sys; sys.exit(6)"),
            ("timeout", "import time; time.sleep(20)"),
            ("invalid-port", fixture(port=0)), ("invalid-mode", fixture(mode="execution")),
            ("out-of-date", fixture(version="0.0.0-test")), ("wrong-nonce", fixture(nonce="12" * 16)),
            ("different-protocol", fixture(protocol=2)),
        ):
            with self.subTest(label=label):
                children = []

                def substitute(argv, *args, **kwargs):
                    self.assertEqual(list(argv)[:5], [sys.executable, "-I", "-S", "-B", str(ENTRY)])
                    self.assertFalse(kwargs.get("shell", False))
                    p = spawn([sys.executable, "-I", "-S", "-B", "-c", behavior], *args, **kwargs)
                    children.append(p)
                    self.addCleanup(cleanup, p)
                    return p

                with mock.patch.object(subprocess, "Popen", side_effect=substitute):
                    with self.assertRaises((SidecarError, BrokenPipeError)):
                        SidecarSession.start(draft_directory=self.folder, timeout=1)
                self.assertEqual(len(children), 1)
                self.assertIsNotNone(children[0].poll(), "握手失败后，启动方必须回收自己的子进程")

    def test_ready_requires_live_authoring_home_not_just_a_port(self):
        from workflow_studio.desktop_sidecar import SidecarError, SidecarSession
        spawn = subprocess.Popen
        # 启动真正的回环 HTTP 服务。就绪帧本身正确，但网页不是纯编辑入口。
        fixture = """
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, sys
class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        body = sys.argv[1].encode("ascii")
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body)
with HTTPServer(("127.0.0.1", 0), Page) as server:
    hello = json.loads(sys.stdin.buffer.readline())
    hello.update(kind="ready", mode="authoring", port=server.server_port)
    print(json.dumps(hello), flush=True)
    server.handle_request()
    sys.stdin.buffer.read()
"""
        session_tag = '<meta name="studio-session" content="' + "3c" * 32 + '">'
        for body in ("<html>preview</html>", session_tag + '<meta name="studio-execution" content="enabled">'):
            with self.subTest(preview="preview" in body):
                children = []

                def substitute(argv, *args, **kwargs):
                    child = spawn([sys.executable, "-I", "-S", "-c", fixture, body], *args, **kwargs)
                    children.append(child)
                    self.addCleanup(cleanup, child)
                    return child

                with mock.patch.object(subprocess, "Popen", side_effect=substitute):
                    with self.assertRaises(SidecarError):
                        SidecarSession.start(draft_directory=self.folder, timeout=3)
                self.assertEqual(len(children), 1)
                self.assertIsNotNone(children[0].poll())

    def test_owner_loss_without_close_releases_port(self):
        script = ("from workflow_studio.desktop_sidecar import SidecarSession; "
                  "import sys, os; s=SidecarSession.start(draft_directory=sys.argv[1]); "
                  "print(s.origin,flush=True); sys.stdin.buffer.read(1); os._exit(23)")
        owner = subprocess.Popen([sys.executable, "-B", "-c", script, str(self.folder)], cwd=str(ROOT),
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(cleanup, owner)
        origin = readline(owner).decode("ascii").strip()
        editor_token(self, origin)
        owner.stdin.close()
        self.assertEqual(owner.wait(8), 23)
        self.assertTrue(listener_released(origin), "父进程退出后仍能连接旧端口或端口未明确拒绝新连接")

    def test_port_release_requires_refusal_after_partial_http_response(self):
        # Deterministic local server: a truncated HTTP body occurs while its
        # listener remains available. The next new TCP probe is accepted; only
        # then is the listener closed. That one accepted probe cannot pass.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(4)
            listener.settimeout(3)
            origin = "http://127.0.0.1:{}".format(listener.getsockname()[1])
            done = queue.Queue(1)

            def partial_then_close():
                try:
                    with listener.accept()[0] as conn:
                        conn.settimeout(3)
                        request = b""
                        while b"\r\n\r\n" not in request and len(request) <= 4096:
                            chunk = conn.recv(1024)
                            if not chunk:
                                break
                            request += chunk
                        if b"\r\n\r\n" not in request:
                            raise AssertionError("Fixture did not receive HTTP headers")
                        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 722\r\nConnection: close\r\n\r\n")
                    # The first subsequent probe reaches the still-live port.
                    with listener.accept()[0]:
                        pass
                    listener.close()
                    done.put(None)
                except Exception as exc:
                    done.put(exc)

            worker = threading.Thread(target=partial_then_close, daemon=True)
            worker.start()
            try:
                with self.assertRaises(IncompleteRead):
                    http(origin, "/")
                self.assertTrue(listener_released(origin), "端口未明确拒绝后续连接")
                self.assertIsNone(done.get(timeout=3), "未实际连接到仍存活的监听器")
            finally:
                worker.join(timeout=4)
            self.assertFalse(worker.is_alive())

    def test_port_release_does_not_accept_a_still_open_listener(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(16)
            origin = "http://127.0.0.1:{}".format(listener.getsockname()[1])
            self.assertFalse(listener_released(origin, timeout=0.2))


if __name__ == "__main__":
    unittest.main()
