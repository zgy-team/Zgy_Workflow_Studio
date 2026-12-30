"""Trusted disposable HTTP fixture parent for actual Chromium artifact controls.

Optional ZGY_TEST_BLENDER selects actual Blender producers. Otherwise the
explicit synthetic producer still exercises native launch, receipt and HTTP.
The browser receives only the ordinary URL; mutation is fixed test-private stdin.
"""
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_artifact_integrity_web_authoring import ArtifactIntegrityEntryTests
from artifact_integrity_diagnostics import witness_status


def main():
    f = ArtifactIntegrityEntryTests("runTest")
    f.setUp()
    w = f.w
    real = os.environ.get("ZGY_TEST_BLENDER")
    try:
        if real:
            w.executable = Path(real).resolve(strict=True)
            script = ("import bpy,sys;bpy.ops.wm.read_factory_settings(use_empty=True);"
                      "bpy.ops.mesh.primitive_cube_add();bpy.context.object.name='Body';"
                      "bpy.context.scene.frame_start=1;bpy.context.scene.frame_end=3;"
                      "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])")
            subprocess.run([str(w.executable),"--background","--factory-startup","--disable-autoexec",
                           "--threads","1","--python-exit-code","17","--python-expr",script,"--",str(w.scene)],
                           cwd=w.root,env=dict(os.environ,BLENDER_USER_CONFIG=str(w.root/"cfg"),
                           BLENDER_USER_SCRIPTS=str(w.root/"scripts"),BLENDER_USER_DATAFILES=str(w.root/"data")),
                           check=True,timeout=90,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        producer = nullcontext(None) if real else f.trusted_fixture_producer()
        with w.serving() as session:
            with producer as marker:
                fbx = w.expect_ok(w.prepared_start())["runId"]
                a = w.terminal_state(fbx,90)
                assert a["status"] == "succeeded"
                w.workspace = "blender-obj"
                rev = w.configure()
                rev = w.expect_ok(dict(action="edit",workspace=w.workspace,revision=rev,operations=[
                    dict(kind="params",id="frames",values={"frames":[2,2]})]),"/api/authoring")["revision"]
                prepared = w.expect_ok(w.request_prepare(rev))
                obj = w.expect_ok(dict(action="start",workspace=w.workspace,revision=rev,
                                       ticket=prepared["ticket"]))["runId"]
                b = w.terminal_state(obj,90)
                assert b["status"] == "succeeded"
            paths = [Path(s["outputs"][0]) for s in (a,b)]
            if real:
                assert paths[0].read_bytes().startswith(b"Kaydara FBX Binary")
                assert b"\nv " in paths[1].read_bytes()
            expected = [dict(runId=rid,nodeIndex=f.result_node(s),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
                        for rid,s,p in zip((fbx,obj),(a,b),paths)]
            for kind,item in zip(("FBX","OBJ"),expected):
                diagnostic=witness_status(f.journal,item["runId"],item["nodeIndex"])
                if diagnostic != "ledger=succeeded seal=ready entry=ready":
                    print("ARTIFACT_TEST_DIAGNOSTIC browser="+kind+" "+diagnostic,file=sys.stderr,flush=True)
            tracked = (marker,) if marker else ()
            with patch("workflow_studio.native_run.prepare_run",side_effect=AssertionError("artifact UI replayed producer")):
                before = f.fingerprint(tracked)
                print("ARTIFACT_INTEGRITY_BROWSER_READY "+json.dumps(dict(url=session[1],real=bool(real),
                      fbx=expected[0],obj=expected[1]),ensure_ascii=True),flush=True)
                assert sys.stdin.buffer.readline(16) == b"tamper\n", "Missing fixed fixture mutation"
                assert f.fingerprint(tracked) == before, "Read-only controls changed existing output or history"
                body = paths[0].read_bytes()
                paths[0].write_bytes(bytes([body[0]^1])+body[1:])
                tampered = f.fingerprint(tracked)
                print("ARTIFACT_INTEGRITY_BROWSER_TAMPERED",flush=True)
                assert sys.stdin.buffer.readline(16) == b"", "Unexpected fixture command"
                assert f.fingerprint(tracked) == tampered, "Artifact refusal changed existing output or history"
                assert len(w.expect_ok(dict(action="history"))["items"]) == 2
                if marker:assert marker.read_bytes() == b"xx"
    finally:
        f.doCleanups()
    print("ARTIFACT_INTEGRITY_BROWSER_FIXTURE_CLEAN",flush=True)


if __name__ == "__main__":
    main()
