"""Owned Python sidecar for standalone graph authoring; no DCC execution.

The trusted desktop launcher owns both pipes. stdout is only a handshake,
never a command, URL or log channel. Closing stdin ends the editing session.
"""
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import queue
import re
import secrets
import subprocess
import sys
import threading

from .module_paths import safe_path
from .runtime.model import _pairs
from .version import __version__


_ROOT = Path(__file__).resolve().parents[1]
_ENTRY = _ROOT / "tools" / "studio_sidecar.py"
_LIMIT = 1024
_PROTOCOL = 1
_HELLO_KEYS = {"kind", "protocol", "version", "nonce"}


class SidecarError(RuntimeError):
    """Could not establish the private authoring session."""


def _read_frame(stream):
    raw = stream.readline(_LIMIT + 1)
    if not raw.endswith(b"\n") or len(raw) > _LIMIT:
        raise SidecarError("Missing or incomplete sidecar handshake")
    try:
        frame = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs)
    except (UnicodeError, ValueError, RecursionError):
        raise SidecarError("Invalid sidecar handshake") from None
    if not isinstance(frame, dict):
        raise SidecarError("Invalid sidecar handshake")
    return frame


def _write_frame(stream, frame):
    raw = json.dumps(frame, allow_nan=False, separators=(",", ":")).encode("ascii") + b"\n"
    view = memoryview(raw)
    while view:
        written = stream.write(view)
        if not written:
            raise SidecarError("Incomplete private control frame write")
        view = view[written:]
    stream.flush()


def _check_frame(frame, ready=False, nonce=None):
    keys = _HELLO_KEYS | ({"port", "mode"} if ready else set())
    if (set(frame) != keys or frame["kind"] != ("ready" if ready else "hello")
            or type(frame["protocol"]) is not int or frame["protocol"] != _PROTOCOL
            or frame["version"] != __version__):
        raise SidecarError("Sidecar protocol or version mismatch")
    challenge = frame["nonce"]
    if not isinstance(challenge, str) or not re.fullmatch(r"[0-9a-f]{32}", challenge):
        raise SidecarError("Invalid handshake nonce")
    if ready and (challenge != nonce or frame["mode"] != "authoring"
                  or type(frame["port"]) is not int or not 1 <= frame["port"] <= 65535):
        raise SidecarError("Invalid authoring session")


def _verify_home(port, timeout, expected_version=None):
    # HTTPConnection uses neither system proxies nor redirects. Check the
    # actual authoring page, not a bare listening port; never return its token.
    connection = HTTPConnection("127.0.0.1", port, timeout=min(timeout, 2.0))
    try:
        connection.request("GET", "/")
        with connection.getresponse() as response:
            if response.status != 200 or response.getheader("Content-Type", "").split(";")[0] != "text/html":
                raise SidecarError("Authoring page is unavailable")
            head, closing, _ = response.read(32768).partition(b"</head>")
            if (not closing or not re.search(rb'<meta name="studio-session" content="[0-9a-f]{64}">', head)
                    or b'name="studio-execution"' in head):
                raise SidecarError("Sidecar did not serve an authoring-only page")
            if expected_version is not None:
                versions = re.findall(rb'<meta name="studio-product-version" content="([^"]+)"\s*/?>', head)
                if versions != [expected_version.encode("ascii")]:
                    raise SidecarError("Built Web assets do not match this core version")
            return head
    finally:
        connection.close()


def _draft_directory(value):
    if value is None:
        return None
    path = Path(value)
    if not path.is_absolute() or not safe_path(path).is_dir():
        raise SidecarError("Draft directory must be an existing absolute directory")
    return path


def _developer_owner_marker():
    from .module_paths import read_bytes
    return read_bytes(_ROOT / ".p4-owner-dev", limit=64) == b"developer-safe-close"


def serve_sidecar(draft_directory, reader, writer, *, native=False, developer_owner=False):
    """Private child entry: bind only after validating the owner's handshake."""
    from launch_web_studio import server_for

    if type(developer_owner) is not bool or (developer_owner and (native is not True or draft_directory is not None)):
        raise SidecarError("Invalid developer owner entry")
    directory = _draft_directory(draft_directory)
    hello = _read_frame(reader)
    if developer_owner:
        # Fixed local checkout opt-in; never accept a path, issuer, or project
        # URL from the page or from an arbitrary private frame.
        if (native is not True or type(hello.get("protocol")) is not int or hello["protocol"] != 4
                or hello.get("publisherKey") is not None
                or _developer_owner_marker() is not True):
            raise SidecarError("Developer owner requires explicit local P4 opt-in")
    if native and type(hello.get("protocol")) is int and hello["protocol"] in (2, 3, 4):
        return _serve_native_resources(directory, reader, writer, hello, developer_owner=developer_owner)
    if native:
        if set(hello) != {"kind", "protocol", "nonce"} or hello["kind"] != "native-hello":
            raise SidecarError("Invalid native authoring handshake")
        hello = dict(hello, kind="hello", version=__version__)
    _check_frame(hello)
    config = _ROOT / "config" / "workflow_studio"
    with server_for(authoring_directory=directory or safe_path(config / "web_graph"),
                    module_directory=None if directory else safe_path(config), native_project=native) as server:
        worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            if native:
                _verify_home(server.server_port, 2, expected_version=__version__)
            _write_frame(writer, dict(hello, kind="native-ready" if native else "ready",
                                      mode="authoring", port=server.server_port))
            if reader.read(1):
                raise SidecarError("Unexpected data after hello")
        finally:
            server.shutdown()
            worker.join()


def _native_cache_root(root):
    """Normalize only the trusted native checkout's local Win32 drive alias.

    Rust canonicalize uses extended-length Windows paths. CPython preserves
    an already extended prefix, whereas the generic signed cache deliberately
    rejects all UNC/device namespace paths. Convert only a local drive alias
    if it resolves to precisely the same checkout; every cache ancestor still
    undergoes the original reparse/link checks. No caller-supplied cache path.
    """
    if os.name == "nt" and re.fullmatch(r"\\\\\?\\[A-Za-z]:\\", root.anchor):
        try:
            ordinary = Path(str(root)[4:])
            if ordinary.is_absolute() and ordinary.samefile(root):
                root = ordinary
        except (OSError, ValueError):
            # Leave the unsupported namespace unchanged; cache validation
            # will reject it rather than trusting a different location.
            pass
    return root / "config" / "workflow_studio" / "web_resource_cache"


def _serve_native_resources(directory, reader, writer, hello, *, developer_owner=False):
    """Private startup verification; P4 explicitly negotiates owner close control."""
    from launch_web_studio import server_for
    from .native_resource_protocol import NativeResourceProtocol, NativeLiveResourceProtocol, NativeCloseOwnerProtocol
    from .authoring.native_close import NativeCloseGate
    from .runtime.web_candidate import NativeManifestVerifier
    from .runtime.web_resource_snapshot import SignedResourceConfig

    live = hello["protocol"] in (3, 4)
    close_owner = hello["protocol"] == 4
    protocol = NativeCloseOwnerProtocol if close_owner else NativeLiveResourceProtocol if live else NativeResourceProtocol
    parent = protocol(hello, reader, writer)
    config = _ROOT / "config" / "workflow_studio"
    project_only = live and parent.project_only
    signed = None
    if parent.key is not None:
        verifier = NativeManifestVerifier(parent.key, parent.exchange)
        signed = SignedResourceConfig(_native_cache_root(_ROOT), parent.key, verifier=verifier)
    folder = safe_path(_ROOT / "desktop" / "web" / "owner-dev-dist") if developer_owner else _ROOT / "desktop" / "web" / "dist"
    for attempt in range(2):
        with server_for(folder, authoring_directory=directory or safe_path(config / "web_graph"),
                        module_directory=None if directory else safe_path(config), native_project=True,
                        signed_resources=signed,
                        resource_deployment_status=("readiness_rollback" if attempt else
                                                    "project_requested" if project_only else "publisher_unconfigured")
                        if signed is None else None,
                        resource_manager=live and signed is not None,
                        native_resource_manager=live and signed is not None,
                        native_close_gate=NativeCloseGate if close_owner else None) as server:
            worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            worker.start()
            try:
                try:
                    head = _verify_home(server.server_port, 2, expected_version=__version__)
                    _verify_native_resource_identity(head, server.resource_status, server.resource_identity,
                                                    manager_enabled=live and signed is not None)
                    if developer_owner and re.findall(rb'<meta name="studio-owner-dev" content="([^"]+)"\s*/?>',head)!=[b"enabled"]:
                        raise SidecarError("Developer owner bundle not enabled")
                except (HTTPException, OSError, SidecarError):
                    if attempt or server.resource_status != "verified_snapshot":
                        raise
                else:
                    frame = parent.ready(server.server_port,__version__,server.resource_status,
                                         server.resource_identity)
                    if live:
                        if close_owner:
                            parent.bind_close_gate(server.native_close_gate)
                        parent.send_ready(frame)
                        parent.wait_closed()
                    else:
                        _write_frame(writer,frame)
                        if reader.read(1):
                            raise SidecarError("Unexpected data after native resource readiness")
                    return
            finally:
                server.shutdown()
                worker.join()
        signed = None


def _verify_native_resource_identity(head, status, identity, *, manager_enabled=False):
    def values(name):
        return re.findall(rb'<meta name="' + name.encode("ascii") + rb'" content="([^"]+)"\s*/?>',head)
    expected = {"studio-core-version":__version__,"studio-host":"local-project",
                "studio-resource-status":status}
    for name in ("studio-resource-manager","studio-native-resource-manager"):
        if values(name) != ([b"enabled"] if manager_enabled else []):
            raise SidecarError("Native HTTP resource manager capability mismatch")
    if identity is not None:
        if status != "verified_snapshot":
            raise SidecarError("Unexpected native resource readiness state")
        expected.update({"studio-resource-version":identity["resourceVersion"],
                         "studio-ui-kit-version":identity["kitVersion"],
                         "studio-ui-kit-commit":identity["kitCommit"],
                         "studio-resource-manifest":identity["manifestSha256"],
                         "studio-resource-native-api":str(identity["nativeApi"])})
    else:
        if status not in ("publisher_unconfigured","no_selection","selection_unavailable","readiness_rollback","project_requested"):
            raise SidecarError("Unexpected native project readiness state")
        if any(values(name) for name in ("studio-resource-version","studio-resource-manifest",
                                        "studio-resource-native-api")):
            raise SidecarError("Project fallback claimed signed resource")
    for name, value in expected.items():
        if values(name) != [value.encode("ascii")]:
            raise SidecarError("Native HTTP readiness identity mismatch")


def _reap(process):
    """EOF first; never signal a process we did not start."""
    try:
        try:
            process.stdin.close()
        except OSError:
            pass
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    finally:
        process.stdout.close()


class SidecarSession:
    """Owned local authoring server. Use as a context manager or call close()."""

    def __init__(self, process, port):
        self._process = process
        self.pid = process.pid
        self.origin = "http://127.0.0.1:%d" % port

    @classmethod
    def start(cls, draft_directory=None, *, timeout=8):
        """Launch only this checkout's fixed entry in an isolated interpreter."""
        if type(timeout) not in (int, float) or not 0 < timeout <= 60:
            raise ValueError("Startup timeout must be between 0 and 60 seconds")
        directory = _draft_directory(draft_directory)
        interpreter = Path(sys.executable)
        if not interpreter.is_absolute() or not interpreter.is_file():
            raise SidecarError("Trusted local Python interpreter is unavailable")
        argv = [str(interpreter), "-I", "-S", "-B", str(_ENTRY)]
        if directory is not None:
            argv.extend(["--draft-directory", str(directory)])
        nonce = secrets.token_hex(16)
        process = subprocess.Popen(
            argv, cwd=str(_ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, shell=False, close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            replies = queue.Queue(1)

            def receive():
                try:
                    result = _read_frame(process.stdout)
                    _check_frame(result, ready=True, nonce=nonce)
                    _verify_home(result["port"], timeout)
                except (HTTPException, OSError, ValueError, SidecarError) as exc:
                    result = exc
                replies.put_nowait(result)

            threading.Thread(target=receive, daemon=True).start()
            try:
                _write_frame(process.stdin, {"kind": "hello", "protocol": _PROTOCOL,
                                              "version": __version__, "nonce": nonce})
            except OSError:
                raise SidecarError("Sidecar exited before handshake") from None
            try:
                ready = replies.get(timeout=timeout)
            except queue.Empty:
                raise SidecarError("Timed out waiting for sidecar readiness") from None
            if isinstance(ready, SidecarError):
                raise ready
            if isinstance(ready, Exception):
                raise SidecarError("Sidecar exited or its authoring page is unavailable") from None
            if process.poll() is not None:
                raise SidecarError("Sidecar exited before the session started")
            return cls(process, ready["port"])
        except BaseException:
            _reap(process)
            raise

    def close(self):
        if self._process is not None:
            _reap(self._process)
            self._process = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
