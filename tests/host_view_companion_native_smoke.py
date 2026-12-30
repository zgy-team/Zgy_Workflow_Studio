"""Real developer menu controller → actual output viewer.

Linux: actual Blender native background fixture and Chromium developer
viewer. Windows: synthetic DCC bridge and actual source-built WebView2.
Run only inside a disposable checkout marked for the test.
"""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tools.launch_host_view_companion import HostViewConsole
from bridge_native_smoke import wait_for

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--backend",choices=("native","browser"),required=True)
    parser.add_argument("--synthetic",action="store_true");args=parser.parse_args()
    marker=ROOT/".host-view-companion-test"
    if not marker.is_file() or marker.read_text(encoding="ascii")!="isolated-companion":
        raise SystemExit("Use a disposable companion test checkout")
    with tempfile.TemporaryDirectory(prefix="studio_companion_") as folder:
        root=Path(folder);host=None;console=None
        with (root/"native.log").open("wb") as log:
            try:
                if args.synthetic:
                    if (ROOT/".host-view-native-fixture").read_text(encoding="ascii")!="isolated-synthetic":
                        raise AssertionError("Synthetic fixture marker missing")
                    host=subprocess.Popen([sys.executable,"-I","-S","-B",str(ROOT/"tests/bridge_native_owner_synthetic_host.py")],
                        cwd=str(ROOT),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log)
                    code=json.loads(host.stdout.readline())["pairing_code"]
                else:
                    blender=os.environ.get("ZGY_TEST_BLENDER")
                    if not blender:raise SystemExit("Set ZGY_TEST_BLENDER for actual Blender")
                    host=subprocess.Popen([blender,"-b","--factory-startup","--disable-autoexec","--python-exit-code","17",
                        "--python",str(ROOT/"tests/bridge_native_host_fixture.py"),"--","blender",folder,"targets"],
                        cwd=folder,env=dict(os.environ,BLENDER_USER_CONFIG=str(root/"blender_config")),stdout=log,stderr=subprocess.STDOUT)
                    wait_for(root/"ready",host);code=(root/"ready").read_text(encoding="ascii");(root/"ready").unlink()
                console=HostViewConsole(args.backend)
                assert console.pair("blender",code)==dict(kind="paired",host="blender",report=True,targets=True)
                del code
                view=console.read()
                assert view["frame"]==102.5 and view["playback"]==[101.,105.] and view["selection_count"]==1
                report=console.report();assert report["meshes"]==4 and report["cameras"]==1
                active=console.check("obj-snapshot")
                assert active["checks"]==[dict(index=1,format="obj-snapshot",status="eligible")]
                targets=console.check("obj-snapshot",["PrivateCamera" if args.synthetic else "Camera","Missing"] )
                assert [x["status"] for x in targets["checks"]]==["not_mesh","missing"]
                if args.synthetic:
                    host.stdin.write(b"change\n");host.stdin.flush()
                    assert json.loads(host.stdout.readline())==dict(kind="scene-changed")
                else:
                    (root/"change").touch();wait_for(root/"changed",host)
                assert console.report() is None and console.receipt is None
                view=console.read();assert view["playback"]==[111.,115.] and view["frame"]==112.5
                assert console.disconnect()==dict(kind="disconnected")
                assert console.report() is None
                console.close();console=None
                if args.synthetic:host.stdin.close()
                else:(root/"stop").touch()
                assert host.wait(timeout=30)==0
            finally:
                if console:console.close()
                if host and host.poll() is None:
                    if args.synthetic:host.stdin.close()
                    else:(root/"stop").touch()
                    try:host.wait(timeout=10)
                    except subprocess.TimeoutExpired:host.terminate();host.wait(timeout=10)
        if not args.synthetic:
            assert "main-thread fixture unchanged: blender" in (root/"native.log").read_text(errors="replace")
    print("HOST_VIEW_COMPANION_SYNTHETIC_PASS" if args.synthetic else "HOST_VIEW_COMPANION_REAL_BLENDER_PASS")

if __name__=="__main__":main()
