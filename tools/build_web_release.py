"""Create a complete, verified frontend bundle, not a published release."""
import argparse
import json
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from workflow_studio.runtime.web_release import build, digest
from workflow_studio.version import __version__


class BuildIdentityReader(HTMLParser):
    """Collect explicit build identity without accepting duplicate metadata."""
    def __init__(self, expected):
        super().__init__(convert_charrefs=True)
        self.expected = expected
        self.found = {}

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        names = [v for k, v in attrs if k == "name"]
        recognized = [v for v in names if v in self.expected]
        if not recognized:
            return
        values = [v for k, v in attrs if k == "content"]
        if len(names) != 1 or len(values) != 1 or names[0] in self.found:
            raise ValueError("Duplicate or malformed Web build identity")
        self.found[names[0]] = values[0]


def verify_build_identity(index, version, kit):
    """Catch stale dist mislabeled with a new lock; not a signature check."""
    expected = {"studio-product-version": version,
                "studio-ui-kit-version": kit["version"],
                "studio-ui-kit-commit": kit["commit"]}
    reader = BuildIdentityReader(expected)
    reader.feed(index.read_text(encoding="utf8"))
    reader.close()
    if reader.found != expected:
        raise ValueError("Web build identity differs from the current product or UI Kit lock; rebuild dist")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    kit = json.loads((ROOT / "desktop/web/kit-lock.json").read_text(encoding="utf8"))
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT), text=True).strip()
    dist = ROOT / "desktop/web/dist"
    verify_build_identity(dist / "index.html", __version__, kit)
    manifest, archive = build(dist, __version__, kit["version"], commit)
    m = json.loads(manifest)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "studio-web-manifest.json").write_bytes(manifest)
    (output / m["archive"]).write_bytes(archive)
    (output / "WEB-MANIFEST-SHA256.txt").write_text(digest(manifest) + "  studio-web-manifest.json\n", encoding="ascii")
    print(m["archive"], len(archive), "bytes", len(m["files"]), "files")


if __name__ == "__main__":
    main()
