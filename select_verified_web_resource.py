"""Explicitly select one already prepared, publisher-authenticated Web resource.

The pending choice is used only by a later trusted launch. This command does
not download, start, hot reload, run or force-repair anything.
"""
import argparse
import io
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from workflow_studio.runtime import web_candidate, web_release, web_selection
from workflow_studio.runtime.web_identity import check_html
from workflow_studio.runtime.web_launcher_config import deployment_status
from workflow_studio.version import __version__


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("resource_version", help="Exact prepared web-N resource ID")
    parser.add_argument("manifest_sha256", help="Exact manifest SHA-256 reported by preparation")
    args = parser.parse_args()
    if not web_release.RESOURCE_VERSION.fullmatch(args.resource_version):
        parser.error("Expected an independent web-N resource version")
    if not web_release.SHA.fullmatch(args.manifest_sha256):
        parser.error("Expected an exact lowercase SHA-256")
    status, config = deployment_status(ROOT)
    if config is None:
        parser.exit(1, "Publisher unavailable: " + status + "\n")

    trust = dict(cache_root=config.cache_root, trusted_public_key=config.public_key,
                 native_api=config.native_api)
    try:
        web_selection.read_selected_version(**trust)
    except Exception:
        parser.exit(1, "Existing pending selection cannot be verified; no automatic replacement or repair.\n")

    try:
        archive, _, digest, manifest = web_candidate._verified_payload(
            config.cache_root, args.resource_version, config.public_key,
            config.native_api, include_manifest=True)
        if digest != args.manifest_sha256 or web_release.core_version(manifest) != __version__:
            raise ValueError("Resource identity mismatch")
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            check_html(zipped.read("index.html"), manifest)
        choice = web_selection.select_prepared_version(
            expected_version=args.resource_version,
            expected_manifest_sha256=args.manifest_sha256,
            expected_core_version=__version__, **trust)
    except Exception:
        parser.exit(1, "Prepared resource could not be reverified and selected. No forced replacement.\n")

    print(json.dumps(dict(choice, state="verified_pending"), ensure_ascii=True))


if __name__ == "__main__":
    main()
