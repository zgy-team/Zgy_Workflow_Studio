"""Isolated Windows host fixture: real loopback bridge, synthetic DCC reads.

Static HTML is the only HTTP resource. No dynamic RPC, pairing data or scene data
over HTTP; control is solely the trusted test parent's private pipe.
"""
import json,queue,socket,sys,threading,time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.runtime.bridge.protocol import make_snapshot,new_id
from workflow_studio.runtime.bridge.service import BridgeServer


class FixtureStaticServer(ThreadingHTTPServer):
    """Disposable static-page fixture only; drain actual accepted sockets.

    WebView2 may preconnect without sending a request (or leave a half header).
    A serial HTTPServer blocks in its handler, so shutdown waits forever even
    after the trusted pipe's EOF. Parallel bounded reads + explicit close of
    all accepted sockets let the worker threads actually join.
    """
    daemon_threads=False
    block_on_close=True
    max_clients=16

    def __init__(self,address,handler):
        self._clients=set()
        self._client_lock=threading.Lock()
        super().__init__(address,handler)

    def get_request(self):
        conn,address=super().get_request()
        try:conn.settimeout(1.0)
        except OSError:conn.close();raise
        with self._client_lock:
            if len(self._clients)>=self.max_clients:
                conn.close()
                raise OSError("static fixture connection limit")
            self._clients.add(conn)
        return conn,address

    def shutdown_request(self,request):
        try:super().shutdown_request(request)
        finally:
            with self._client_lock:self._clients.discard(request)

    def drain_clients(self):
        # Called only after accept loop shutdown. Wake any reader stalled in
        # headers/idle sockets, including clients trickling partial requests.
        with self._client_lock:clients=tuple(self._clients)
        for conn in clients:
            try:conn.shutdown(socket.SHUT_RDWR)
            except OSError:pass
        self.server_close()  # ThreadingMixIn joins non-daemon request threads.
        with self._client_lock:
            if self._clients:raise RuntimeError("static fixture client not drained")

    def handle_error(self,*_):
        # No raw request / socket logs in this disposable fixture.
        pass

def main():
    if (ROOT/".host-view-native-fixture").read_text(encoding="ascii")!="isolated-synthetic":return 2
    state={"id":new_id(),"lo":101,"hi":105}
    page=(ROOT/"tests/bridge_owner_web_view.html").read_bytes()
    class StaticPage(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path!="/":self.send_error(404);return
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(page)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.end_headers();self.wfile.write(page)
        def log_message(self,*_):pass
    http=FixtureStaticServer(("127.0.0.1",0),StaticPage)
    worker=threading.Thread(target=http.serve_forever,args=(.05,))
    def read():
        return make_snapshot(state["id"],"Private synthetic name","Z:/fixture-private.blend",True,"OBJECT",
            state["lo"]+1.5,[state["lo"],state["hi"]],30,["PrivateMesh"])
    def report():
        return dict(meshes=4,cameras=1,armatures=0,libraries=0,fps=30,playback=[state["lo"],state["hi"]])
    def check(rows):
        return [dict(r,status=("eligible" if r["name"]=="PrivateMesh" else
                               "not_mesh" if r["name"]=="PrivateCamera" and r["format"]=="obj-snapshot" else
                               "missing")) for r in rows]
    try:host=BridgeServer("blender","synthetic-windows",read,inspector=report,target_checker=check).start()
    except BaseException:http.server_close();raise
    commands=queue.Queue(maxsize=1)
    def input_read():
        while True:
            raw=sys.stdin.buffer.readline(40)
            if raw!=b"change\n":commands.put("stop" if not raw else "invalid");return
            commands.put("change")
    reader=threading.Thread(target=input_read,daemon=True)
    def send(value):print(json.dumps(value,ensure_ascii=True,separators=(",",":")),flush=True)
    status=1;worker_started=False
    try:
        worker.start();worker_started=True;reader.start()
        send(dict(kind="host-view-synthetic-ready",port=http.server_port,pairing_code=host.pairing.code()))
        deadline=time.monotonic()+110
        while time.monotonic()<deadline:
            host.pump()
            try:
                command=commands.get_nowait()
            except queue.Empty:time.sleep(.01);continue
            if command=="change":
                state.update(id=new_id(),lo=111,hi=115);send(dict(kind="scene-changed"));continue
            status=0 if command=="stop" else 2;break
    finally:
        try:host.stop()
        finally:
            if worker_started:http.shutdown()
            http.drain_clients()
            if worker_started:worker.join(timeout=2)
        if worker.is_alive():raise RuntimeError("static fixture accept worker still running")
        if status==0:
            reader.join(timeout=2)
            if reader.is_alive():raise RuntimeError("private EOF reader still running")
    return status

if __name__=="__main__":
    try:raise SystemExit(main())
    except Exception:raise SystemExit(2)
