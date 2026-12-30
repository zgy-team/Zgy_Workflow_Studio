"""Explicit trusted publisher deployment: fetch and prepare one official resource.

This command does not select, install, open or execute the downloaded resource.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from workflow_studio.runtime.web_launcher_config import deployment_status
from workflow_studio.runtime.web_download import download_and_prepare
from workflow_studio.version import __version__


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("resource_version", help="Exact official web-N release ID")
    args = parser.parse_args()
    status, config = deployment_status(ROOT)
    if config is None:
        parser.exit(1, "Publisher unavailable: " + status + "\n")
    try:
        result = download_and_prepare(config, resource_version=args.resource_version,
                                      core_version=__version__)
    except Exception:
        # Do not expose signed CDN URLs, local paths, or publisher key bytes.
        parser.exit(1, "Official Web resource could not be verified and prepared. Selection unchanged.\n")
    print(json.dumps(dict(result, state="prepared_only"), ensure_ascii=True))


if __name__ == "__main__":
    main()
