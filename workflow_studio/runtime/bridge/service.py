"""Explicitly started, paired local host endpoint. Network thread is read-only."""
import queue,threading,time,socket
from dataclasses import dataclass,field
from .protocol import (HOSTS,CAPABILITIES,REPORT_CAPABILITIES,TARGET_CAPABILITIES,PROTOCOL,BridgeError,SceneSnapshot,auth_wrap,auth_unwrap,
                       report_binding,parse_scene_report,parse_target_report,
                       challenge,make_pairing,new_id,parse_request,success,failure)
from .transport import LOOPBACK,listener,send,receive

MAX_REQUESTS_PER_SESSION=4096
READ_TIMEOUT=2.5

@dataclass
class _Read:
    ready:threading.Event=field(default_factory=threading.Event)
    cancelled:threading.Event=field(default_factory=threading.Event)
    result:object=None
    error:object=None
    binding:object=None
    checks:object=None

class BridgeServer:
    """Only hello, ping and a bounded main-thread scene snapshot are supported."""
    def __init__(self,host,dcc_version,reader,*,inspector=None,target_checker=None):
        if threading.current_thread() is not threading.main_thread():raise BridgeError("host_read","Enable bridge on the DCC main thread")
        if not isinstance(host,str) or host not in HOSTS or not isinstance(dcc_version,str) or not dcc_version or len(dcc_version)>128 or not callable(reader):
            raise BridgeError("bad_request","Invalid local host bridge configuration")
        if inspector is not None and (host!="blender" or not callable(inspector)):
            raise BridgeError("bad_request","Unsupported host inspection capability")
        if target_checker is not None and (host!="blender" or inspector is None or not callable(target_checker)):
            raise BridgeError("bad_request","Unsupported target check capability")
        self.host=host;self.dcc_version=dcc_version;self._reader=reader;self._inspector=inspector;self._target_checker=target_checker
        self.endpoint_id=new_id();self._owner=threading.get_ident();self._session=None;self._seen=set()
        self._stop=threading.Event();self._started=False;self._socket=None;self._thread=None;self._pairing=None
        self._queue=queue.Queue(maxsize=1);self._lock=threading.Lock();self._connection=None;self._pending=None
    def start(self):
        self._require_owner()
        if self._started:raise BridgeError("closed","Create a fresh bridge for another session")
        self._socket=listener();self._pairing=make_pairing(self._socket.getsockname()[1]);self._started=True
        self._thread=threading.Thread(target=self._serve,name="StudioReadBridge",daemon=True)
        try:self._thread.start()
        except BaseException:self._socket.close();self._stop.set();raise
        return self
    @property
    def pairing(self):
        if not self.running:raise BridgeError("closed","Local bridge is stopped")
        return self._pairing
    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()
    @property
    def paired(self):return self.running and self._session is not None
    def _require_owner(self):
        if threading.get_ident()!=self._owner:raise BridgeError("host_read","Host snapshot must run on its owning main thread")
    def pump(self):
        """One nonblocking request per native host tick; no SDK work in worker."""
        self._require_owner()
        if not self.running:return False
        try:job=self._queue.get_nowait()
        except queue.Empty:return False
        if job.cancelled.is_set():return False
        try:
            snapshot=self._reader()
            if not isinstance(snapshot,SceneSnapshot):raise BridgeError("host_read","Invalid host snapshot")
            snapshot=SceneSnapshot.parse(snapshot.document())
            if job.binding is None:
                job.result=snapshot.document()
            else:
                if report_binding(snapshot,self.host,self.endpoint_id)!=job.binding:
                    raise BridgeError("scene_changed","Current scene summary changed; read a fresh snapshot")
                # SDK work runs only synchronously on its owner thread.
                # If the caller timed out before dispatch, do not start it.
                if job.cancelled.is_set():return False
                if job.checks is None:
                    report=self._inspector()
                else:
                    if snapshot.mode!="OBJECT":
                        raise BridgeError("host_read","Target check requires object mode")
                    report=dict(checks=self._target_checker(job.checks))
                if job.cancelled.is_set():return False
                after=self._reader()
                if not isinstance(after,SceneSnapshot) or report_binding(after,self.host,self.endpoint_id)!=job.binding:
                    raise BridgeError("scene_changed","Current scene summary changed during inspection")
                if job.checks is None:
                    job.result=parse_scene_report(dict(report,schema=1,**job.binding),job.binding,snapshot)
                else:
                    job.result=parse_target_report(dict(report,schema=1,**job.binding),job.binding,job.checks)
        except BridgeError as exc:
            # Only fixed, expected binding error is exposed. SDK errors and
            # arbitrary exception messages must never disclose scene contents.
            known={"scene_changed":"Current scene summary changed; read a fresh snapshot",
                   "report_limit":"Current scene exceeds the bounded inspection limit"}
            job.error=(exc.code,known[exc.code]) if exc.code in known else ("host_read","Current scene could not be read; retry while host is ready")
        except Exception:job.error=("host_read","Current scene could not be read; retry while host is ready")
        finally:job.ready.set()
        return True
    def _snapshot(self,binding=None,checks=None):
        job=_Read(binding=binding,checks=checks)
        with self._lock:
            if self._stop.is_set():raise BridgeError("closed","Local bridge is stopped")
            try:self._queue.put_nowait(job)
            except queue.Full:raise BridgeError("busy","Host snapshot is pending")
            self._pending=job
        try:
            if not job.ready.wait(READ_TIMEOUT):
                job.cancelled.set()
                # Remove an unconsumed request so a paused DCC can recover.
                try:self._queue.get_nowait()
                except queue.Empty:pass
                raise BridgeError("busy","Host main thread did not respond; retry when idle")
            if self._stop.is_set():raise BridgeError("closed","Local bridge stopped")
            if job.error:raise BridgeError(*job.error)
            if job.result is None:raise BridgeError("busy","Host snapshot is unavailable")
            return job.result
        finally:
            with self._lock:
                if self._pending is job:self._pending=None
    def _dispatch(self,req):
        ident=req["request_id"];session=req["session_id"];op=req["op"]
        if op=="hello":
            if self._stop.is_set():return failure(ident,None,"closed","Local bridge stopped")
            self._session=new_id();self._seen={ident}
            return success(ident,self._session,dict(host=self.host,dcc_version=self.dcc_version,capabilities=list(TARGET_CAPABILITIES if self._target_checker is not None else REPORT_CAPABILITIES if self._inspector is not None else CAPABILITIES),endpoint_id=self.endpoint_id))
        if session!=self._session or self._session is None:return failure(ident,session,"session","Bridge session expired; pair again")
        if ident in self._seen:return failure(ident,session,"duplicate","Duplicate bridge request")
        if len(self._seen)>=MAX_REQUESTS_PER_SESSION:return failure(ident,session,"session","Bridge session request limit; pair again")
        self._seen.add(ident)
        if op=="ping":return success(ident,session,{"alive":True})
        binding=None;checks=None
        if op in ("inspect","check_targets"):
            binding=req["binding"]
            if self._inspector is None or binding["host"]!=self.host or binding["endpoint_id"]!=self.endpoint_id:
                return failure(ident,session,"bad_request","Requested host inspection is unavailable")
            if op=="check_targets":
                if self._target_checker is None:return failure(ident,session,"bad_request","Requested target check is unavailable")
                checks=req["checks"]
        elif op!="snapshot":return failure(ident,session,"bad_request","Unsupported read-only operation")
        try:return success(ident,session,self._snapshot(binding,checks))
        except BridgeError as exc:return failure(ident,session,exc.code,str(exc))
    def _handle(self,connection):
        # Never receive or send executable data; a fresh challenge prevents
        # captured requests from authenticating again on a new connection.
        nonce=challenge();deadline=time.monotonic()+1.5
        send(connection,{"protocol":PROTOCOL,"challenge":nonce},deadline)
        envelope=receive(connection,deadline)
        body=auth_unwrap(self._pairing.secret,nonce,"request",envelope)
        try:req=parse_request(body)
        except BridgeError as exc:
            ident=body.get("request_id") if isinstance(body,dict) else None
            try:
                import re
                if not isinstance(ident,str) or not re.fullmatch(r"[0-9a-f]{32}",ident):return
                response=failure(ident,None,exc.code,str(exc))
            except (ValueError,TypeError):return
        else:response=self._dispatch(req)
        if not self._stop.is_set():send(connection,auth_wrap(self._pairing.secret,nonce,"response",response),time.monotonic()+1.0)
    def _serve(self):
        try:
            while not self._stop.is_set():
                try:conn,peer=self._socket.accept()
                except socket.timeout:continue
                except OSError:break
                with conn:
                    if peer[0]!=LOOPBACK or self._stop.is_set():continue
                    with self._lock:
                        if self._stop.is_set():continue
                        self._connection=conn
                    try:self._handle(conn)
                    except (OSError,BridgeError,ValueError,TypeError):pass  # no credential or scene logging
                    finally:
                        with self._lock:
                            if self._connection is conn:self._connection=None
        finally:
            self._session=None
            if self._socket is not None:self._socket.close()
    def stop(self):
        self._require_owner()
        self._stop.set()
        with self._lock:
            if self._pending is not None:
                self._pending.cancelled.set();self._pending.ready.set()
            conn=self._connection
            if conn is not None:
                try:conn.shutdown(socket.SHUT_RDWR)
                except OSError:pass
            if self._socket is not None:self._socket.close()
        try:
            job=self._queue.get_nowait();job.cancelled.set();job.ready.set()
        except queue.Empty:pass
        if self._thread is not None:
            self._thread.join(.5)
            if self._thread.is_alive():raise BridgeError("closed","Bridge worker is still closing; retry stop")
        self._session=None
