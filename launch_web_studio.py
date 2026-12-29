"""Serve only bundled Web preview assets on a random local port; no scene APIs."""
import argparse
import http.server
import mimetypes
from pathlib import Path
import webbrowser

DIST = Path(__file__).resolve().parent / "desktop" / "web" / "dist"


def server_for(folder=DIST):
    folder = Path(folder).resolve()
    if not (folder / "index.html").is_file():
        raise FileNotFoundError("Web preview build missing. Run tools/build_web_studio.py.")
    paths = {"/": folder / "index.html", "/index.html": folder / "index.html"}
    for item in (folder / "assets").glob("*"):
        if item.is_file() and not item.is_symlink() and item.suffix in (".js", ".css", ".svg", ".png", ".woff2"):
            paths["/assets/" + item.name] = item

    class Handler(http.server.BaseHTTPRequestHandler):
        def respond(self, head=False):
            expected = "127.0.0.1:" + str(self.server.server_port)
            if self.headers.get("Host") != expected:
                self.send_error(403); return
            item = paths.get(self.path)
            if item is None:
                self.send_error(404); return
            body = item.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(item.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src https://api.github.com; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            if not head:
                self.wfile.write(body)

        def do_GET(self):
            self.respond()

        def do_HEAD(self):
            self.respond(head=True)

        def log_message(self, fmt, *args):
            pass

    return http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    with server_for() as server:
        url = "http://127.0.0.1:" + str(server.server_port) + "/"
        print("Web Studio preview: " + url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
