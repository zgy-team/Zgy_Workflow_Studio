"""Serve the static Web frontend and optional same-origin local authoring API."""
import argparse
import hmac
import http.server
import json
import mimetypes
from pathlib import Path
import secrets
import webbrowser

DIST = Path(__file__).resolve().parent / "desktop" / "web" / "dist"
MAX_REQUEST = 1024 * 1024


def server_for(folder=DIST, authoring_directory=None, *, module_directory=None):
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
        service = GraphAuthoring(authoring_directory, module_directory=module_directory)
        token = secrets.token_hex(32)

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
            item = paths.get(self.path)
            if item is None:
                self.send_error(404)
                return
            body = item.read_bytes()
            if self.path in ("/", "/index.html") and token is not None:
                # This ephemeral random capability is served only to the exact
                # localhost origin. Cross-site POSTs are rejected below.
                meta = ('<meta name="studio-session" content="' + token + '">').encode("ascii")
                body = body.replace(b"</head>", meta + b"</head>", 1)
            self.write_body(200, mimetypes.guess_type(item.name)[0] or "application/octet-stream", body, head)

        def do_GET(self):
            self.respond()

        def do_HEAD(self):
            self.respond(head=True)

        def do_POST(self):
            if self.path != "/api/authoring" or service is None:
                self.send_error(404)
                return
            origin = "http://127.0.0.1:" + str(self.server.server_port)
            if (not self.allowed_host() or self.headers.get("Origin") != origin
                    or not hmac.compare_digest(self.headers.get("X-Studio-Session", "").encode("utf8"), token.encode("ascii"))):
                self.send_error(403)
                return
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                self.send_error(415)
                return
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                self.send_error(400)
                return
            try:
                size = int(self.headers["Content-Length"])
                if not 0 < size <= MAX_REQUEST:
                    self.send_error(413)
                    return
            except (ValueError, TypeError):
                self.send_error(400)
                return
            from workflow_studio.authoring import RevisionConflict
            from workflow_studio.runtime.model import ValidationError, _pairs
            try:
                self.connection.settimeout(8)
                body = self.rfile.read(size)
                if len(body) != size:
                    raise ValidationError("Incomplete request")
                request = json.loads(body.decode("utf8"), object_pairs_hook=_pairs,
                                     parse_constant=lambda _: (_ for _ in ()).throw(ValidationError("Invalid constant")))
                result = service.dispatch(request)
                self.json_reply(200, result)
            except RevisionConflict as exc:
                self.json_reply(409, {"error": "revision_conflict", "message": str(exc)})
            except (ValidationError, ValueError, TypeError, RecursionError) as exc:
                self.json_reply(400, {"error": "invalid_graph", "message": str(exc)})
            except (OSError, RuntimeError) as exc:
                self.json_reply(503, {"error": "workspace_unavailable", "message": str(exc)})

        def log_message(self, fmt, *args):
            pass

    return http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--authoring", action="store_true", help="Enable local validated graph editing; no execution")
    parser.add_argument("--draft-directory", type=Path, help="Override authoring draft directory")
    parser.add_argument("--module-directory", type=Path, help="Override installed module configuration directory")
    args = parser.parse_args()
    if (args.draft_directory is not None or args.module_directory is not None) and not args.authoring:
        parser.error("Directory overrides require --authoring")
    directory = args.draft_directory or (DIST.parents[2] / "config/workflow_studio/web_graph")
    module_directory = args.module_directory if args.module_directory is not None else (DIST.parents[2] / "config/workflow_studio" if args.draft_directory is None else None)
    with server_for(authoring_directory=directory if args.authoring else None, module_directory=module_directory) as server:
        url = "http://127.0.0.1:" + str(server.server_port) + "/"
        print("Web Studio " + ("authoring" if args.authoring else "preview") + ": " + url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
