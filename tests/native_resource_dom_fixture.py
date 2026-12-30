"""External test publisher/owner for real browser protocol2 verification.

Only temporary synthetic projects and freshly generated keys are used.
The supplied archive must be built by the real Vite/resource package CLI.
"""
import base64
import hashlib
import json
from pathlib import Path
import queue
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.runtime import web_release, web_candidate, web_selection
from workflow_studio.version import __version__


def write_frame(stream, value):
    stream.write(json.dumps(value).encode("ascii") + b"\n")
    stream.flush()


def execute(artifact, fallback, scenario):
    manifest = (artifact / "studio-web-manifest.json").read_bytes()
    metadata = json.loads(manifest)
    assert metadata["schema"] == 2 and metadata["version"] == "web-900000002"
    assert metadata["core_version"] == __version__
    archive = (artifact / metadata["archive"]).read_bytes()
    digest = hashlib.sha256(manifest).hexdigest()

    with tempfile.TemporaryDirectory(prefix="native-resource-dom-fixture-") as tmp:
        root = Path(tmp)
        shutil.copytree(ROOT / "workflow_studio", root / "workflow_studio",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(fallback, root / "desktop/web/dist")
        (root / "tools").mkdir()
        shutil.copyfile(ROOT / "tools/studio_native_authoring.py", root / "tools/studio_native_authoring.py")
        shutil.copyfile(ROOT / "launch_web_studio.py", root / "launch_web_studio.py")
        config = root / "config/workflow_studio"
        cache = config / "web_resource_cache"
        drafts = config / "web_graph"
        service = GraphAuthoring(drafts, module_directory=config)
        state = service.dispatch(dict(api=1, action="load", workspace="maya-fbx"))
        name = "原生资源 DOM 验收草稿"
        service.dispatch(dict(api=1, action="edit", workspace="maya-fbx", revision=state["revision"],
                              operations=[dict(kind="rename", name=name)]))
        draft = drafts / "maya-fbx/workspace.json"
        saved_draft = draft.read_bytes()

        key = Ed25519PrivateKey.generate()
        public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        signature = key.sign(manifest)
        options = dict(cache_root=cache, expected_version=metadata["version"],
                       trusted_public_key=public)
        web_candidate.stage_signed_candidate(manifest, archive, signature, **options)
        web_candidate.prepare_signed_candidate(**options)
        web_selection.select_prepared_version(expected_manifest_sha256=digest,
                                              expected_core_version=__version__, **options)
        pointer = cache / "selection/pending.json"
        saved_pointer = pointer.read_bytes()
        if scenario == "bad-signature":
            signed = cache / "candidates" / metadata["version"] / "manifest.sig"
            changed = bytes([signature[0] ^ 1]) + signature[1:]
            signed.write_bytes(changed)
        else:
            signed = None
            changed = None

        nonce = secrets.token_hex(16)
        child = subprocess.Popen([sys.executable, "-I", "-S", "-B",
                                  str(root / "tools/studio_native_authoring.py")],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 cwd=root)
        replies = queue.Queue()

        def read_child():
            while True:
                line = child.stdout.readline(185001)
                replies.put(line)
                if not line:
                    return

        threading.Thread(target=read_child, daemon=True).start()
        seen = set()
        rejected_signature = False
        try:
            write_frame(child.stdin, dict(kind="native-hello", protocol=2, nonce=nonce,
                                          publisherKey=None if scenario == "null-key" else public.hex()))
            for _ in range(9):
                raw = replies.get(timeout=10)
                assert raw and len(raw) <= 185000
                value = json.loads(raw)
                assert value["protocol"] == 2 and value["nonce"] == nonce
                if value["kind"] == "native-ready":
                    break
                assert value["kind"] == "native-verify"
                ident = value["requestId"]
                assert re.fullmatch(r"[a-f0-9]{32}", ident) and ident not in seen
                seen.add(ident)
                supplied = base64.b64decode(value["manifestBase64"], validate=True)
                proof = base64.b64decode(value["signatureBase64"], validate=True)
                assert supplied == manifest
                assert value["manifestSha256"] == hashlib.sha256(supplied).hexdigest() == digest
                assert proof == (changed if scenario == "bad-signature" else signature)
                try:
                    key.public_key().verify(proof, supplied)
                    verified = True
                except InvalidSignature:
                    verified = False
                    rejected_signature = True
                assert verified == (scenario != "bad-signature")
                response_digest = "0" * 64 if scenario == "wrong-digest" else digest
                write_frame(child.stdin, dict(kind="native-verified", protocol=2, nonce=nonce,
                                              requestId=ident, manifestSha256=response_digest,
                                              verified=verified))
            else:
                raise AssertionError("Native resource verifier exceeded expected request budget")
            assert value["kind"] == "native-ready" and value["mode"] == "authoring"
            assert type(value["port"]) is int and 0 < value["port"] < 65536
            assert value["version"] == __version__
            expected = {"valid":"verified_snapshot", "bad-signature":"selection_unavailable",
                        "wrong-digest":"selection_unavailable", "null-key":"publisher_unconfigured"}
            assert value["resourceStatus"] == expected[scenario]
            if scenario == "valid":
                assert len(seen) >= 2
                assert value["resource"] == dict(resourceVersion=metadata["version"],
                   kitVersion=metadata["kit_version"], kitCommit=metadata["kit_commit"],
                   manifestSha256=digest, nativeApi=metadata["native_api"], coreVersion=__version__)
            else:
                assert value["resource"] is None
                assert len(seen) == (0 if scenario == "null-key" else 1)
                assert rejected_signature == (scenario == "bad-signature")
            print(json.dumps(dict(kind="fixture-ready", ready=value, checks=len(seen),
                                  draftName=name, scenario=scenario)), flush=True)
            assert sys.stdin.readline().strip() == "done"
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            child.stdout.close()
            child.stderr.close()
        assert child.returncode == 0
        assert pointer.read_bytes() == saved_pointer
        assert draft.read_bytes() == saved_draft
        if signed is not None:
            assert signed.read_bytes() == changed
        print(json.dumps(dict(kind="fixture-complete", preserved=True)), flush=True)


if __name__ == "__main__":
    assert len(sys.argv) == 4
    assert sys.argv[3] in ("valid", "bad-signature", "wrong-digest", "null-key")
    execute(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
