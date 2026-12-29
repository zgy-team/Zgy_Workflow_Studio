"""Create a complete, verified frontend bundle, not a published release."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from workflow_studio.runtime.web_release import build, digest
from workflow_studio.version import __version__


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    kit = json.loads((ROOT / "desktop/web/kit-lock.json").read_text(encoding="utf8"))
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT), text=True).strip()
    manifest, archive = build(ROOT / "desktop/web/dist", __version__, kit["version"], commit)
    m = json.loads(manifest)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "studio-web-manifest.json").write_bytes(manifest)
    (output / m["archive"]).write_bytes(archive)
    (output / "WEB-MANIFEST-SHA256.txt").write_text(digest(manifest) + "  studio-web-manifest.json\n", encoding="ascii")
    print(m["archive"], len(archive), "bytes", len(m["files"]), "files")


if __name__ == "__main__":
    main()
