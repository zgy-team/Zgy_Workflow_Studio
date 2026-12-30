"""Real disposable host static-page shutdown under live incomplete sockets."""
import json
import os
from pathlib import Path
import queue
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]


class StaticFixtureShutdownTests(unittest.TestCase):
    def test_idle_and_half_request_do_not_hold_private_eof_open(self):
        for prefix in (b"", b"GET / HTTP/1.0\r\n"):
            with self.subTest(partial=bool(prefix)), tempfile.TemporaryDirectory(prefix="studio_static_shutdown_") as folder:
                root=Path(folder);(root/"tests").mkdir()
                for name in ("bridge_native_owner_synthetic_host.py","bridge_owner_web_view.html"):
                    shutil.copyfile(ROOT/"tests"/name,root/"tests"/name)
                shutil.copytree(ROOT/"workflow_studio",root/"workflow_studio",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
                (root/".host-view-native-fixture").write_text("isolated-synthetic",encoding="ascii")
                proc=subprocess.Popen([sys.executable,"-I","-S","-B",str(root/"tests/bridge_native_owner_synthetic_host.py")],
                    cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1"))
                owned=[]
                try:
                    ready=queue.Queue(1)
                    def read_ready():
                        try:ready.put(json.loads(proc.stdout.readline()))
                        except Exception:ready.put(None)
                    reader=threading.Thread(target=read_ready,daemon=True);reader.start()
                    info=ready.get(timeout=8)
                    self.assertIsNotNone(info)
                    self.assertEqual(info["kind"],"host-view-synthetic-ready")
                    port=info["port"]
                    # The idle/partial sockets remain OPEN until after exit.
                    idle=socket.create_connection(("127.0.0.1",port),timeout=2);owned.append(idle)
                    if prefix:idle.sendall(prefix)
                    time.sleep(.05)
                    # An accepted incomplete connection must not stall another
                    # actual static page request. This used to block serial HTTPServer.
                    complete=socket.create_connection(("127.0.0.1",port),timeout=2);owned.append(complete)
                    complete.sendall(b"GET / HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
                    with complete.makefile("rb") as response:
                        self.assertIn(b"200 OK",response.readline(1024))
                    # Open another preconnection precisely at teardown, so it
                    # cannot simply expire while waiting for the complete GET.
                    last=socket.create_connection(("127.0.0.1",port),timeout=2);owned.append(last)
                    if prefix:last.sendall(prefix)
                    start=time.monotonic();proc.stdin.close()
                    self.assertEqual(proc.wait(timeout=8),0)
                    self.assertLess(time.monotonic()-start,8)
                    reader.join(timeout=1);self.assertFalse(reader.is_alive())
                    self.assertEqual(proc.stdout.read(),b"")
                finally:
                    for conn in owned:conn.close()
                    if proc.poll() is None:
                        # Cleanup ONLY on test failure; process kill never passes.
                        proc.terminate();proc.wait(timeout=5)
                    if proc.stdin and not proc.stdin.closed:proc.stdin.close()
                    proc.stdout.close()
