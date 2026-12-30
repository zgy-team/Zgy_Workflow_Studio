"""Fixed entry for a native shell paired with this trusted local checkout."""
from http.client import HTTPException
from pathlib import Path
import sys


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit(2)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from workflow_studio.desktop_sidecar import SidecarError, serve_sidecar

    try:
        serve_sidecar(None, sys.stdin.buffer, sys.stdout.buffer, native=True)
    except (HTTPException, OSError, ValueError, SidecarError):
        print("Native authoring session unavailable.", file=sys.stderr)
        sys.exit(1)
