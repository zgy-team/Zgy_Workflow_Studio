"""Serve the static Web frontend and optional same-origin local authoring API."""
import argparse
import hmac
import http.server
import json
import mimetypes
from pathlib import Path
import re
import secrets
import time
import webbrowser

DIST = Path(__file__).resolve().parent / "desktop" / "web" / "dist"
MAX_REQUEST = 1024 * 1024


def server_for(folder=DIST, authoring_directory=None, *, module_directory=None, execution=False,
               execution_source_root=None, execution_output_root=None, executables=None, native_project=False, signed_resources=None, resource_deployment_status=None, resource_manager=False,
               durable_gestures=False, native_resource_manager=False, native_close_gate=None):
    close_gate = None
    if native_close_gate is not None:
        from workflow_studio.authoring.native_close import NativeCloseGate
        if (native_close_gate is not NativeCloseGate or native_project is not True
                or authoring_directory is None or execution or durable_gestures):
            raise ValueError("Native close admission requires a trusted native authoring launcher")
    if type(resource_manager) is not bool or type(native_resource_manager) is not bool:
        raise ValueError("Resource manager capabilities must be explicit booleans")
    if native_resource_manager and not (native_project and resource_manager):
        raise ValueError("Native resource management requires explicit native authoring")
    if resource_manager:
        from workflow_studio.runtime.web_download import _validate_config
        from workflow_studio.runtime.web_candidate import NativeManifestVerifier
        _validate_config(signed_resources)
        if (authoring_directory is None or execution or durable_gestures
                or (native_project and (not native_resource_manager
                                       or type(signed_resources.verifier) is not NativeManifestVerifier))
                or (not native_project and signed_resources.verifier is not None)):
            raise ValueError("Web resource management requires an explicit trusted launcher")
    if type(durable_gestures) is not bool:
        raise ValueError("Durable gesture capability must be an explicit boolean")
    if durable_gestures and (authoring_directory is None or native_project or execution
                             or signed_resources is not None or resource_deployment_status is not None
                             or resource_manager):
        raise ValueError("Durable gesture trial requires explicit local browser authoring")
    folder = Path(folder).resolve()
    if not (folder / "index.html").is_file():
        raise FileNotFoundError("Web preview build missing. Run tools/build_web_studio.py.")
    paths = {"/": folder / "index.html", "/index.html": folder / "index.html"}
    for item in (folder / "assets").glob("*"):
        if item.is_file() and not item.is_symlink() and item.suffix in (".js", ".css", ".svg", ".png", ".woff2"):
            paths["/assets/" + item.name] = item
    service = None
    token = None
    if authoring_directory is not None:
        from workflow_studio.authoring import GraphAuthoring
        from workflow_studio.version import __version__ as core_version
        service = GraphAuthoring(authoring_directory, module_directory=module_directory)
        token = secrets.token_hex(32)
        if native_close_gate is not None:
            close_gate = native_close_gate(service.verify_close_checkpoint)

    snapshot = None
    resource_status = "project"
    if resource_deployment_status is not None:
        if (service is None or execution or signed_resources is not None
                or resource_deployment_status not in {
                    "publisher_unconfigured", "publisher_invalid", "verification_unavailable",
                    "project_requested", "readiness_rollback"}):
            raise ValueError("Invalid trusted resource deployment status")
        resource_status = resource_deployment_status
    if signed_resources is not None:
        if service is None or execution:
            raise ValueError("Signed resource serving requires an explicit trusted authoring launcher")
        from workflow_studio.runtime.web_resource_snapshot import load_selected_snapshot
        try:
            snapshot = load_selected_snapshot(signed_resources, core_version=core_version)
            if (native_project and getattr(signed_resources,"verifier",None) is not None
                    and snapshot is not None):
                from workflow_studio.runtime.web_release import RESOURCE_VERSION
                if not RESOURCE_VERSION.fullmatch(snapshot.resource_version):
                    raise ValueError("Native resource selection requires an independent Web version")
            resource_status = "verified_snapshot" if snapshot is not None else "no_selection"
        except (ValueError, OSError, RuntimeError):
            snapshot = None
            resource_status = "selection_unavailable"

    manager = None
    if resource_manager:
        from workflow_studio.runtime.web_resource_manager import WebResourceManager
        manager = WebResourceManager(signed_resources,core_version=core_version,loaded=snapshot,
                                     activity=None if close_gate is None else close_gate.activity)

    execution_service = None
    if execution:
        if service is None:
            raise ValueError("后台执行必须与本地编辑模式一起显式启用")
        from workflow_studio.web_execution import WebExecution
        execution_service = WebExecution(service, execution_source_root, execution_output_root, executables)
    elif any(v is not None for v in (execution_source_root, execution_output_root, executables)):
        raise ValueError("执行配置需要显式启用后台执行")

    class Handler(http.server.BaseHTTPRequestHandler):
        def allowed_host(self):
            return self.headers.get("Host") == "127.0.0.1:" + str(self.server.server_port)

        def write_body(self, status, content_type, body, head=False):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' https://api.github.com; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            if not head:
                self.wfile.write(body)

        def json_reply(self, status, value):
            body = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf8")
            if len(body) > MAX_REQUEST * 2:
                self.send_error(413)
                return
            self.write_body(status, "application/json; charset=utf-8", body)

        def respond(self, head=False):
            if not self.allowed_host():
                self.send_error(403)
                return
            if snapshot is not None:
                name = "index.html" if self.path == "/" else self.path.lstrip("/")
                # Never mix project assets and selected assets, and expose
                # only exact canonical paths from the verified snapshot.
                body = snapshot.files.get(name) if self.path == "/" or self.path == "/" + name else None
                if body is None:
                    self.send_error(404)
                    return
                content_type = mimetypes.guess_type(name)[0]
            else:
                item = paths.get(self.path)
                if item is None:
                    self.send_error(404)
                    return
                body = item.read_bytes()
                content_type = mimetypes.guess_type(item.name)[0]
            if self.path in ("/", "/index.html") and token is not None:
                # This ephemeral random capability is served only to the exact
                # localhost origin. Cross-site POSTs are rejected below.
                meta = ('<meta name="studio-session" content="' + token + '">').encode("ascii")
                meta += ('<meta name="studio-core-version" content="' + core_version + '">').encode("ascii")
                if signed_resources is not None or resource_deployment_status is not None:
                    meta += ('<meta name="studio-resource-status" content="' + resource_status + '">').encode("ascii")
                if manager is not None:
                    meta += b'<meta name="studio-resource-manager" content="enabled">'
                    if native_resource_manager:
                        meta += b'<meta name="studio-native-resource-manager" content="enabled">'
                if durable_gestures:
                    meta += b'<meta name="studio-durable-gestures" content="enabled">'
                if native_project:
                    meta += b'<meta name="studio-host" content="local-project">'
                    if snapshot is not None:
                        meta += ('<meta name="studio-resource-manifest" content="' + snapshot.manifest_sha256
                                 + '"><meta name="studio-resource-native-api" content="' + str(signed_resources.native_api)
                                 + '">').encode("ascii")
                if execution_service is not None:
                    meta += b'<meta name="studio-execution" content="enabled">'
                body = body.replace(b"</head>", meta + b"</head>", 1)
            self.write_body(200, content_type or "application/octet-stream", body, head)

        def do_GET(self):
            self.respond()

        def do_HEAD(self):
            self.respond(head=True)

        def reject_post(self, status):
            # HTTP/1.0 closes the connection after an error. On Windows a
            # close with already-sent unread POST bytes can abort the TCP
            # connection before the client receives even the status line.
            # Discard only unambiguous bounded request framing. This is NOT
            # application parsing or authorization: no rejected payload
            # reaches a dispatcher. Ambiguous/oversized/slow streams are
            # still rejected without attempting an unlimited drain.
            lengths = self.headers.get_all("Content-Length", [])
            if (not self.headers.get_all("Transfer-Encoding", [])
                    and not self.headers.get_all("Expect", [])
                    and len(lengths) == 1 and re.fullmatch(r"[0-9]{1,7}", lengths[0])):
                remaining = int(lengths[0])
                if 0 < remaining <= MAX_REQUEST:
                    deadline = time.monotonic() + 1.0
                    previous = self.connection.gettimeout()
                    try:
                        while remaining:
                            budget = deadline - time.monotonic()
                            if budget <= 0:
                                break
                            self.connection.settimeout(budget)
                            block = self.rfile.read1(min(remaining, 16384))
                            if not block:
                                break
                            remaining -= len(block)
                    except OSError:
                        # The peer may disconnect or withhold the remainder.
                        # It must not be allowed to keep this handler waiting.
                        pass
                    finally:
                        self.connection.settimeout(previous)
            self.send_error(status)

        def do_POST(self):
            endpoint = {"/api/authoring": service, "/api/execution": execution_service, "/api/web-resources": manager}.get(self.path)
            if endpoint is None:
                self.reject_post(404)
                return
            origin = "http://127.0.0.1:" + str(self.server.server_port)
            if (not self.allowed_host() or self.headers.get("Origin") != origin
                    or not hmac.compare_digest(self.headers.get("X-Studio-Session", "").encode("utf8"), token.encode("ascii"))):
                self.reject_post(403)
                return
            if (endpoint is manager or close_gate is not None or (endpoint is service and durable_gestures)) and any(
                        len(self.headers.get_all(key, [])) != 1 for key in ("Host","Origin","X-Studio-Session")):
                self.reject_post(403)
                return
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                self.reject_post(415)
                return
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                self.reject_post(400)
                return
            try:
                size = int(self.headers["Content-Length"])
                if not 0 < size <= MAX_REQUEST:
                    self.reject_post(413)
                    return
            except (ValueError, TypeError):
                self.reject_post(400)
                return
            if close_gate is None:
                return self.dispatch_post(endpoint, size)
            # Count every accepted ordinary request from before body read
            # until result/response computation completes. The private seal
            # cannot race a handler which already acquired admission. Static
            # GET assets have no application action and remain available.
            from workflow_studio.authoring.native_close import CloseGateConflict
            try:
                with close_gate.activity():
                    self.dispatch_post(endpoint, size)
            except CloseGateConflict:
                # Only an admission refusal reaches here; dispatch_post
                # already normalizes application-level errors separately.
                self.reject_post(409)

        def dispatch_post(self, endpoint, size):
            from workflow_studio.authoring import RevisionConflict
            from workflow_studio.authoring.service import InsertChoicesBusy
            from workflow_studio.runtime.model import ValidationError, _pairs
            request = None

            def authoring_reply(status, value):
                try:
                    self.json_reply(status, value)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    if not (endpoint is service and isinstance(request, dict)
                            and request.get("action") == "insert-choices"):
                        raise
                    # This dedicated read can be cancelled by its peer even
                    # while Python finishes the calculation. Do not convert
                    # a failed response send into a second HTTP response.
                    self.close_connection = True

            try:
                self.connection.settimeout(8)
                body = self.rfile.read(size)
                if len(body) != size:
                    raise ValidationError("Incomplete request")
                request = json.loads(body.decode("utf8"), object_pairs_hook=_pairs,
                                     parse_constant=lambda _: (_ for _ in ()).throw(ValidationError("Invalid constant")))
                if (endpoint is service and isinstance(request, dict)
                        and isinstance(request.get("action"), str)
                        and request["action"].startswith("journal-") and not durable_gestures):
                    self.send_error(404)
                    return
                if endpoint is manager:
                    from workflow_studio.runtime.web_resource_manager import ResourceBusy
                    try:
                        result = manager.dispatch(request)
                    except ResourceBusy as exc:
                        self.json_reply(409, exc.status)
                        return
                    except (ValueError, TypeError, RecursionError):
                        self.json_reply(400, {"error":"invalid_resource_request","message":"资源请求无效，请重新检查或准备资源。"})
                        return
                else:
                    result = endpoint.dispatch(request)
                authoring_reply(200, result)
            except InsertChoicesBusy as exc:
                authoring_reply(429, {"error": "insert_choices_busy", "message": str(exc)})
            except RevisionConflict as exc:
                authoring_reply(409, {"error": "revision_conflict", "message": str(exc)})
            except (ValidationError, ValueError, TypeError, RecursionError) as exc:
                authoring_reply(400, {"error": "invalid_graph", "message": str(exc)})
            except (OSError, RuntimeError) as exc:
                authoring_reply(503, {"error": "workspace_unavailable", "message": str(exc)})

        def log_message(self, fmt, *args):
            pass

    class LocalServer(http.server.ThreadingHTTPServer):
        def server_close(self):
            try:
                if manager is not None:
                    manager.close()
                if execution_service is not None:
                    execution_service.close()
            finally:
                super().server_close()

    server = LocalServer(("127.0.0.1", 0), Handler)
    # Only the trusted owning Python sidecar can access this object; no
    # HTTP action, origin header or request payload can create or manipulate it.
    server.native_close_gate = close_gate
    server.resource_status = resource_status
    server.resource_identity = None if snapshot is None else {
        "resourceVersion":snapshot.resource_version,"kitVersion":snapshot.kit_version,
        "kitCommit":snapshot.kit_commit,"manifestSha256":snapshot.manifest_sha256,
        "nativeApi":signed_resources.native_api,"coreVersion":snapshot.version}
    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--authoring", action="store_true", help="Enable local validated graph editing; no execution")
    parser.add_argument("--durable-gestures", action="store_true",
                        help="Opt into local durable gesture recovery trial (authoring only; no execution)")
    parser.add_argument("--draft-directory", type=Path, help="Override authoring draft directory")
    parser.add_argument("--module-directory", type=Path, help="Override installed module configuration directory")
    parser.add_argument("--execution", action="store_true", help="Enable explicitly confirmed local background FBX / single-frame OBJ export")
    parser.add_argument("--execution-source-root", type=Path, help="Trusted existing source scene directory")
    parser.add_argument("--execution-output-root", type=Path, help="Separate existing export directory")
    parser.add_argument("--blender-program", type=Path, help="Trusted absolute path to Blender")
    parser.add_argument("--maya-program", type=Path, help="Trusted absolute path to mayapy")
    args = parser.parse_args()
    if args.durable_gestures and (not args.authoring or args.execution):
        parser.error("--durable-gestures requires --authoring without --execution")
    programs = {host: exe for host, exe in (("blender", args.blender_program), ("maya", args.maya_program)) if exe}
    if args.execution:
        if not (args.authoring and args.execution_source_root and args.execution_output_root and programs):
            parser.error("--execution requires --authoring, both execution roots, and a trusted host program")
    elif args.execution_source_root or args.execution_output_root or programs:
        parser.error("Execution options require --execution")
    if (args.draft_directory is not None or args.module_directory is not None) and not args.authoring:
        parser.error("Directory overrides require --authoring")
    directory = args.draft_directory or (DIST.parents[2] / "config/workflow_studio/web_graph")
    module_directory = args.module_directory if args.module_directory is not None else (DIST.parents[2] / "config/workflow_studio" if args.draft_directory is None else None)
    with server_for(authoring_directory=directory if args.authoring else None, module_directory=module_directory,
                    execution=args.execution, execution_source_root=args.execution_source_root,
                    execution_output_root=args.execution_output_root, executables=programs or None,
                    durable_gestures=args.durable_gestures) as server:
        url = "http://127.0.0.1:" + str(server.server_port) + "/"
        print("Web Studio " + ("execution" if args.execution else "authoring" if args.authoring else "preview") + ": " + url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
