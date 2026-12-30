"""Private, bounded protocol2 signature exchange with the trusted native owner.

The parent owns both local pipes and its compiled-in trust configuration.
This module does not use a network, read credentials, load a crypto package,
or accept a path, URL or command from the peer.
"""
import base64
import hashlib
import re
import secrets

from .desktop_sidecar import SidecarError, _read_frame, _write_frame


_HEX32 = re.compile(r"[0-9a-f]{32}\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_MAX_MANIFEST = 128 * 1024
_MAX_REQUESTS = 8


class NativeResourceProtocol:
    def __init__(self, hello, reader, writer):
        if (set(hello) != {"kind", "protocol", "nonce", "publisherKey"}
                or hello["kind"] != "native-hello"
                or type(hello["protocol"]) is not int or hello["protocol"] != 2
                or not isinstance(hello["nonce"], str) or not _HEX32.fullmatch(hello["nonce"])):
            raise SidecarError("Invalid native resource startup handshake")
        key = hello["publisherKey"]
        if key is not None and (type(key) is not str or not _HEX64.fullmatch(key)):
            raise SidecarError("Malformed native publisher identity")
        self.nonce = hello["nonce"]
        self.key = None if key is None else bytes.fromhex(key)
        self.reader = reader
        self.writer = writer
        self.count = 0
        self.failed = False

    def exchange(self, manifest, signature):
        if (self.failed or self.key is None or self.count >= _MAX_REQUESTS
                or type(manifest) is not bytes or not 0 < len(manifest) <= _MAX_MANIFEST
                or type(signature) is not bytes or len(signature) != 64):
            raise SidecarError("Native signature exchange unavailable")
        self.count += 1
        request_id = secrets.token_hex(16)
        digest = hashlib.sha256(manifest).hexdigest()
        try:
            _write_frame(self.writer, {
                "kind": "native-verify", "protocol": 2, "nonce": self.nonce,
                "requestId": request_id, "manifestSha256": digest,
                "manifestBase64": base64.b64encode(manifest).decode("ascii"),
                "signatureBase64": base64.b64encode(signature).decode("ascii"),
            })
            reply = _read_frame(self.reader)
            if (set(reply) != {"kind","protocol","nonce","requestId","manifestSha256","verified"}
                    or reply["kind"] != "native-verified"
                    or type(reply["protocol"]) is not int or reply["protocol"] != 2
                    or reply["nonce"] != self.nonce or reply["requestId"] != request_id
                    or reply["manifestSha256"] != digest
                    or type(reply["verified"]) is not bool):
                raise SidecarError("Native signature verification reply mismatch")
        except Exception:
            self.failed = True
            raise
        if not reply["verified"]:
            self.failed = True
        return {"manifestSha256":digest, "verified":reply["verified"]}

    def ready(self, port, version, status, resource):
        return {"kind":"native-ready","protocol":2,"nonce":self.nonce,"version":version,
                "mode":"authoring","port":port,"resourceStatus":status,"resource":resource}


class NativeLiveResourceProtocol(NativeResourceProtocol):
    """Protocol3: a single read owner and serialized, bounded verification.

    No post-ready command or path channel. A valid negative signature reply
    rejects the candidate without ending the session; malformed framing or a
    lost owner is terminal. The only idle read is on the parent's private pipe.
    """
    _LIFETIME_LIMIT = 4096
    _REPLY_TIMEOUT = 8
    _LIVE_PROTOCOL = 3

    def __init__(self, hello, reader, writer):
        import threading
        if type(hello.get("protocol")) is not int or hello["protocol"] != self._LIVE_PROTOCOL:
            raise SidecarError("Invalid native live startup protocol")
        self.project_only = "startupMode" in hello
        if self.project_only and (
                hello["startupMode"] != "project-only" or hello.get("publisherKey") is not None
                or set(hello) != {"kind","protocol","nonce","publisherKey","startupMode"}):
            raise SidecarError("Invalid native project-only startup")
        # Normal protocol3 and legacy P2 retain their exact previous shape.
        normalized = dict(hello, protocol=2)
        if self.project_only:
            del normalized["startupMode"]
        super().__init__(normalized, reader, writer)
        self._state = threading.Lock()
        self._serial = threading.Lock()
        self._done = threading.Event()
        self._ready = False
        self._error = None
        self._pending = None
        self._ids = set()
        threading.Thread(target=self._read_owner,daemon=True).start()

    def _end(self, error=None):
        with self._state:
            if self._done.is_set():
                return
            self._error = error
            pending = self._pending
            self._pending = None
            self._done.set()
            if pending is not None:
                pending[2].put_nowait(SidecarError("Native signature owner disconnected"))

    def _read_owner(self):
        import io
        try:
            while not self._done.is_set():
                raw = self.reader.readline(1025)
                if not raw:
                    self._end()
                    return
                reply = _read_frame(io.BytesIO(raw))
                if self._handle_owner_control(reply):
                    continue
                with self._state:
                    pending = self._pending
                    if (pending is None
                            or set(reply) != {"kind","protocol","nonce","requestId","manifestSha256","verified"}
                            or reply["kind"] != "native-verified"
                            or type(reply["protocol"]) is not int or reply["protocol"] != self._LIVE_PROTOCOL
                            or reply["nonce"] != self.nonce or reply["requestId"] != pending[0]
                            or reply["manifestSha256"] != pending[1]
                            or type(reply["verified"]) is not bool):
                        raise SidecarError("Native live verification reply mismatch")
                    self._pending = None
                    pending[2].put_nowait({"manifestSha256":pending[1],"verified":reply["verified"]})
        except Exception:
            self._end("Native live verification transport failed")

    def _handle_owner_control(self, frame):
        return False

    def _write(self, frame, *, ready=False):
        import threading
        # The raw private pipe can block if its owner stops reading. Do not
        # hold the service indefinitely; a terminal event ends the child.
        finished = threading.Event()
        def send():
            try:
                _write_frame(self.writer, frame)
            except Exception:
                self._end("Native live verification write failed")
            finally:
                finished.set()
        threading.Thread(target=send,daemon=True).start()
        if not finished.wait(self._REPLY_TIMEOUT):
            self._end("Native live verification write timed out")
        if self._done.is_set() and not (ready and finished.is_set() and self._error is None):
            raise SidecarError("Native verification owner unavailable")

    def exchange(self, manifest, signature):
        import queue
        with self._serial:
            if (self.key is None or self._done.is_set()
                    or self.count >= (self._LIFETIME_LIMIT if self._ready else _MAX_REQUESTS)
                    or type(manifest) is not bytes or not 0 < len(manifest) <= _MAX_MANIFEST
                    or type(signature) is not bytes or len(signature) != 64):
                raise SidecarError("Native live signature exchange unavailable")
            self.count += 1
            request_id = secrets.token_hex(16)
            if request_id in self._ids:
                self._end("Native live request identity collision")
                raise SidecarError("Native live request identity collision")
            self._ids.add(request_id)
            digest = hashlib.sha256(manifest).hexdigest()
            replies = queue.Queue(1)
            with self._state:
                if self._done.is_set():
                    raise SidecarError("Native verification owner unavailable")
                self._pending = request_id,digest,replies
            self._write({
                "kind":"native-verify","protocol":self._LIVE_PROTOCOL,"nonce":self.nonce,
                "requestId":request_id,"manifestSha256":digest,
                "manifestBase64":base64.b64encode(manifest).decode("ascii"),
                "signatureBase64":base64.b64encode(signature).decode("ascii"),
            })
            try:
                result = replies.get(timeout=self._REPLY_TIMEOUT)
            except queue.Empty:
                self._end("Native live verification reply timed out")
                raise SidecarError("Native live verification reply timed out") from None
            if isinstance(result, Exception) or self._done.is_set():
                raise SidecarError("Native verification owner unavailable")
            return result

    def ready(self, port, version, status, resource):
        return dict(super().ready(port,version,status,resource),protocol=self._LIVE_PROTOCOL)

    def send_ready(self, frame):
        with self._serial:
            if self._ready:
                raise SidecarError("Native live already announced readiness")
            self._write(frame,ready=True)
            self._ready = True

    def wait_closed(self):
        self._done.wait()
        if self._error is not None:
            raise SidecarError(self._error)


class NativeCloseOwnerProtocol(NativeLiveResourceProtocol):
    """Explicit P4 owner negotiation; no Web route or window-close signal.

    One reader continues matching exact verification replies even while the
    private control worker examines the graph gate. A separate output lock
    prevents byte interleaving without blocking the reader on graph work.
    """
    _LIVE_PROTOCOL = 4

    def __init__(self, hello, reader, writer):
        import queue
        import threading
        if (set(hello) != {"kind", "protocol", "nonce", "publisherKey", "closeControl"}
                or type(hello["closeControl"]) is not int or hello["closeControl"] != 1):
            raise SidecarError("Invalid native close negotiation")
        self._output_lock = threading.Lock()
        self._controls = queue.Queue(1)
        self._control = None
        self._accept_controls = False
        normalized = dict(hello)
        del normalized["closeControl"]
        super().__init__(normalized, reader, writer)
        threading.Thread(target=self._control_owner, daemon=True).start()

    def bind_close_gate(self, gate):
        from .native_close_control import NativeCloseControl
        with self._state:
            if self._ready or self._control is not None or self._done.is_set():
                raise SidecarError("Native close context already bound or unavailable")
            self._control = NativeCloseControl(self.nonce, gate)

    def _handle_owner_control(self, frame):
        if frame.get("kind") != "native-close-control":
            return False
        with self._state:
            if self._control is None or not self._accept_controls or self._done.is_set():
                raise SidecarError("Native close context not ready")
            # Only one queued frame; malformed/overrun private transport
            # ends this negotiated session rather than accepting arbitrary work.
            self._controls.put_nowait(frame)
        return True

    def _end(self, error=None):
        import queue
        super()._end(error)
        try:
            self._controls.put_nowait(None)
        except queue.Full:
            pass

    def _control_owner(self):
        try:
            while not self._done.is_set():
                frame = self._controls.get()
                if self._done.is_set() or frame is None:
                    return
                result = self._control.dispatch(frame)
                self._write(result)
        except Exception:
            self._end("Native close control transport failed")

    def _write(self, frame, *, ready=False):
        with self._output_lock:
            if self._done.is_set():
                raise SidecarError("Native owner unavailable")
            super()._write(frame, ready=ready)

    def ready(self, port, version, status, resource):
        return dict(super().ready(port,version,status,resource),closeControl=1)

    def send_ready(self, frame):
        # Hold the output lock until the readiness frame has been transmitted.
        # The peer may send the first command as soon as it sees that frame.
        with self._serial, self._output_lock:
            with self._state:
                if self._ready or self._control is None or self._done.is_set():
                    raise SidecarError("Native close owner readiness unavailable")
                self._accept_controls = True
            super()._write(frame,ready=True)
            self._ready = True
