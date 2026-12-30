"""Private stdio entry for the independently supervised authoring service."""
import argparse
from pathlib import Path
import sys

if __name__ == "__main__":
    # Isolated Python (-I -S) deliberately does not import via cwd/site packages.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from workflow_studio.desktop_sidecar import SidecarError, serve_sidecar

    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--draft-directory", type=Path)
    args = parser.parse_args()
    try:
        serve_sidecar(args.draft_directory, sys.stdin.buffer, sys.stdout.buffer)
    except (OSError, SidecarError, ValueError):
        print("Authoring sidecar startup or control channel failed.", file=sys.stderr)
        sys.exit(1)
