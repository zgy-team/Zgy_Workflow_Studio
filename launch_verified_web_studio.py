"""Explicit trusted browser launcher for locally prepared signed resources.

Use a trusted installed Python with -I and a reviewed cryptography dependency.
This is not the fixed native EXE, a production downloader, or a hot updater.
"""
import argparse
from http.client import HTTPException
from pathlib import Path
import sys
import threading
import webbrowser

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from launch_web_studio import server_for
from workflow_studio.desktop_sidecar import _verify_home, SidecarError
from workflow_studio.runtime.web_launcher_config import deployment_status
from workflow_studio.version import __version__


def _open_verified(root, force_project=False, fallback=False):
    if force_project:
        status, publisher = ("readiness_rollback" if fallback else "project_requested"), None
    else:
        status, publisher = deployment_status(root)
    directory = root / "config" / "workflow_studio"
    server = server_for(folder=root / "desktop" / "web" / "dist",
                        authoring_directory=directory / "web_graph",
                        module_directory=directory, signed_resources=publisher,
                        resource_deployment_status=status if publisher is None else None,
                        resource_manager=publisher is not None)
    if publisher is not None:
        status = server.resource_status
    return server, status


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--project", action="store_true",
                        help="Use the original project build for this session; retain the selection")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    server, status = _open_verified(ROOT, args.project)
    for attempt in range(2):
        with server:
            worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            worker.start()
            try:
                try:
                    _verify_home(server.server_port, 2, expected_version=__version__)
                except (SidecarError, OSError, HTTPException):
                    if status != "verified_snapshot" or attempt:
                        raise
                else:
                    url = "http://127.0.0.1:%d/" % server.server_port
                    # This is an actual HTTP readiness check, not a claim that
                    # a native WebView has rendered or that installation succeeded.
                    print("Verified Web Studio %s: %s" % (status, url), flush=True)
                    if not args.no_browser:
                        webbrowser.open(url)
                    try:
                        while worker.is_alive():
                            worker.join(0.5)
                    except KeyboardInterrupt:
                        pass
                    return
            finally:
                server.shutdown()
                worker.join()
        server, _ = _open_verified(ROOT, True, fallback=True)
        status = "readiness_rollback"


if __name__ == "__main__":
    main()
