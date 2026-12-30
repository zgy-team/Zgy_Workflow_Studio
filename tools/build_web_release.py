"""Create a complete, verified frontend bundle, not a published release."""
import argparse
import json
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from workflow_studio.runtime.web_release import RESOURCE_VERSION, build, digest
from workflow_studio.version import __version__


class BuildIdentityReader(HTMLParser):
    """Collect explicit build identity without accepting duplicate metadata."""
    def __init__(self, expected):
        super().__init__(convert_charrefs=True)
        self.expected = expected
        self.found = {}
        self.standalone = False

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        names = [v for k, v in attrs if k == "name"]
        recognized = [v for v in names if v in self.expected]
        if "studio-resource-version" in names:
            self.standalone = True
        if not recognized:
            return
        values = [v for k, v in attrs if k == "content"]
        if len(names) != 1 or len(values) != 1 or names[0] in self.found:
            raise ValueError("Duplicate or malformed Web build identity")
        self.found[names[0]] = values[0]


def verify_build_identity(index, version, kit, resource_version=None):
    """Catch stale dist mislabeled with a new lock; not a signature check."""
    expected = {"studio-product-version": version,
                "studio-ui-kit-version": kit["version"],
                "studio-ui-kit-commit": kit["commit"]}
    if resource_version is not None:
        expected["studio-resource-version"] = resource_version
    reader = BuildIdentityReader(expected)
    reader.feed(index.read_text(encoding="utf8"))
    reader.close()
    if reader.found != expected or (resource_version is None and reader.standalone):
        raise ValueError("Web build identity differs from the current product or UI Kit lock; rebuild dist")


def build_resource_archive(dist, *, resource_version, core_version, kit, commit):
    """Package only the exact resource identity emitted by the Vite build."""
    if type(resource_version) is not str or not RESOURCE_VERSION.fullmatch(resource_version):
        raise ValueError("An exact independent Web resource version is required")
    dist = Path(dist)
    if dist.is_symlink() or not dist.is_dir() or (dist / "index.html").is_symlink():
        raise ValueError("Invalid Web build folder")
    verify_build_identity(dist / "index.html", core_version, kit, resource_version)
    return build(dist, resource_version, kit["version"], commit,
                 core_version=core_version, kit_commit=kit["commit"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resource-version", help="Independent full Web resource ID (e.g. web-1)")
    args = parser.parse_args()
    kit = json.loads((ROOT / "desktop/web/kit-lock.json").read_text(encoding="utf8"))
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT), text=True).strip()
    dist = ROOT / "desktop/web/dist"
    if args.resource_version is None:
        verify_build_identity(dist / "index.html", __version__, kit)
        manifest, archive = build(dist, __version__, kit["version"], commit)
    else:
        manifest, archive = build_resource_archive(dist, resource_version=args.resource_version,
                                                   core_version=__version__, kit=kit, commit=commit)
    m = json.loads(manifest)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "studio-web-manifest.json").write_bytes(manifest)
    (output / m["archive"]).write_bytes(archive)
    (output / "WEB-MANIFEST-SHA256.txt").write_text(digest(manifest) + "  studio-web-manifest.json\n", encoding="ascii")
    print(m["archive"], len(archive), "bytes", len(m["files"]), "files")


if __name__ == "__main__":
    main()
