"""Fixed entry for a native shell paired with this trusted local checkout."""
from http.client import HTTPException
from pathlib import Path
import sys


if __name__ == "__main__":
    developer_owner = sys.argv[1:] == ["--developer-owner"]
    if len(sys.argv) != 1 and not developer_owner:
        sys.exit(2)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from workflow_studio.desktop_sidecar import SidecarError, serve_sidecar

    try:
        # Unbuffered pipe handles make the protocol3 reader/writer owners
        # safe to abandon on a terminal transport timeout. Legacy framing is
        # byte-for-byte unchanged; _write_frame handles short writes.
        serve_sidecar(None, sys.stdin.buffer.raw, sys.stdout.buffer.raw, native=True,
                      developer_owner=developer_owner)
    except (HTTPException, OSError, ValueError, SidecarError):
        print("Native authoring session unavailable.", file=sys.stderr)
        sys.exit(1)
