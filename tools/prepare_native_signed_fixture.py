"""Prepare a test-only issuer and signed resource in an isolated *archive* checkout.

Never run against a working project, never write a private signing key. The
modified protocol source is intentionally built in a separate no-artifact CI job.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workflow_studio.runtime import web_candidate, web_release, web_selection
from workflow_studio.version import __version__


def prepare(root):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    root = Path(root).resolve()
    if root == ROOT or (root / ".git").exists() or not root.is_dir():
        raise ValueError("Use a fresh isolated git-archive checkout, not a working repository")
    protocol = root / "desktop/native/protocol/src/lib.rs"
    needle = "const PUBLISHER_KEY: Option<[u8; 32]> = None;"
    source = protocol.read_text(encoding="utf-8")
    cache = root / "config/workflow_studio/web_resource_cache"
    if source.count(needle) != 1 or cache.exists():
        raise ValueError("Expected an untouched fixture archive with no publisher or resource cache")
    kit = json.loads((root / "desktop/web/kit-lock.json").read_text(encoding="utf-8"))
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    with tempfile.TemporaryDirectory(prefix="studio-native-issuer-fixture-") as temp:
        dist = Path(temp) / "dist"
        shutil.copytree(root / "desktop/web/dist", dist)
        index = dist / "index.html"
        html = index.read_text(encoding="utf-8")
        if html.count("</head>") != 1 or "studio-resource-version" in html:
            raise ValueError("Expected an ordinary project HTML build")
        # This is a synthetic signed smoke fixture, not a distributable build.
        index.write_text(html.replace("</head>", '<meta name="studio-resource-version" content="web-1"></head>'),
                         encoding="utf-8")
        manifest, archive = web_release.build(dist, "web-1", kit["version"], "a" * 40,
                                               core_version=__version__, kit_commit=kit["commit"])
        opts = dict(trusted_public_key=public, expected_version="web-1", cache_root=cache)
        web_candidate.stage_signed_candidate(manifest, archive, key.sign(manifest), **opts)
        web_candidate.prepare_signed_candidate(**opts)
        web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(manifest),
                                              expected_core_version=__version__, **opts)
        # A second fully signed/HTTP-valid snapshot intentionally has no
        # executable frontend, so only true WebView DOM readiness can reject it.
        index.write_bytes(index.read_bytes().replace(b'content="web-1"', b'content="web-2"'))
        for script in (dist / "assets").glob("*.js"):
            script.write_bytes(b"/* isolated fixture: intentionally no application mount */")
        bad_manifest, bad_archive = web_release.build(
            dist, "web-2", kit["version"], "a" * 40,
            core_version=__version__, kit_commit=kit["commit"])
        bad_opts = dict(opts, expected_version="web-2")
        web_candidate.stage_signed_candidate(bad_manifest, bad_archive, key.sign(bad_manifest), **bad_opts)
        web_candidate.prepare_signed_candidate(**bad_opts)
        web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(bad_manifest),
                                              expected_core_version=__version__, **bad_opts)
        # Preserve both exact authenticated choices for separate CI runs.
        (root / "fixture-dom-pending.json").write_bytes((cache / "selection/pending.json").read_bytes())
        web_selection.select_prepared_version(expected_manifest_sha256=web_release.digest(manifest),
                                              expected_core_version=__version__, **opts)
    # Persist a real graph draft before the two launches.
    from workflow_studio.authoring import GraphAuthoring
    authoring = GraphAuthoring(root / "config/workflow_studio/web_graph")
    request = dict(api=1, action="load", workspace="maya-fbx")
    loaded = authoring.dispatch(request)
    authoring.dispatch(dict(request, action="edit", revision=loaded["revision"],
                            operations=[dict(kind="move", id="source", x=52, y=63)]))
    literal = "const PUBLISHER_KEY: Option<[u8; 32]> = Some([" + ",".join(map(str,public)) + "]);"
    protocol.write_text(source.replace(needle,literal),encoding="utf-8")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--root",type=Path,required=True)
    prepare(parser.parse_args().root)
