"""Real developer menu controller → actual output viewer.

Linux: actual Blender native background fixture and Chromium developer
viewer. Windows: synthetic DCC bridge and actual source-built WebView2.
Run only inside a disposable checkout marked for the test.
"""
import argparse,json,os,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tools.launch_host_view_companion import HostViewConsole
from bridge_native_smoke import wait_for

def close_owned_native_window(console):
    """Post actual OS close only to our exact owned companion window."""
    import ctypes
    from ctypes import wintypes as wt
    user=ctypes.WinDLL("user32",use_last_error=True)
    callback=ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
    user.EnumWindows.argtypes=[callback,wt.LPARAM];user.EnumWindows.restype=wt.BOOL
    user.GetWindowThreadProcessId.argtypes=[wt.HWND,ctypes.POINTER(wt.DWORD)];user.GetWindowThreadProcessId.restype=wt.DWORD
    user.IsWindowVisible.argtypes=[wt.HWND];user.IsWindowVisible.restype=wt.BOOL
    user.GetWindowTextW.argtypes=[wt.HWND,wt.LPWSTR,ctypes.c_int];user.GetWindowTextW.restype=ctypes.c_int
    user.PostMessageW.argtypes=[wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM];user.PostMessageW.restype=wt.BOOL
    pid=console.viewer.proc.pid;matches=[]
    @callback
    def visit(hwnd,_):
        owner=wt.DWORD();user.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
        if owner.value==pid and user.IsWindowVisible(hwnd):
            title=ctypes.create_unicode_buffer(256);user.GetWindowTextW(hwnd,title,256)
            if title.value=="宿主只读查看器 · 开发版":matches.append(hwnd)
        return True
    deadline=time.monotonic()+8
    while time.monotonic()<deadline and not matches:
        user.EnumWindows(visit,0);time.sleep(.05)
    assert len(matches)==1,"Owned native window not found"
    owner=wt.DWORD();user.GetWindowThreadProcessId(matches[0],ctypes.byref(owner))
    assert console.viewer.proc.poll() is None and owner.value==pid,"Owned window retired before test close"
    title=ctypes.create_unicode_buffer(256);user.GetWindowTextW(matches[0],title,256)
    assert title.value=="宿主只读查看器 · 开发版","Owned window identity changed"
    assert user.PostMessageW(matches[0],0x10,0,0),"Actual native close event unavailable"
    deadline=time.monotonic()+10
    assert console.stop.wait(max(0.,deadline-time.monotonic())),"Window close did not stop trusted prompts"
    console.watcher.join(timeout=max(0.,deadline-time.monotonic()))
    assert not console.watcher.is_alive() and console.owner._closed
    assert console.viewer.was_user_close and console.viewer.proc.returncode==4
    assert not console.viewer.reader.is_alive() and console.viewer.dead.is_set()
    console.close()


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
                paired_code=code # retained only by this trusted synthetic test driver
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
                if args.backend=="native" and args.synthetic and os.name=="nt":
                    # Real native window-manager close while no terminal action
                    # is outstanding; cancellation differs from normal q/EOF.
                    console=HostViewConsole("native")
                    assert console.pair("blender",paired_code)["kind"]=="paired"
                    assert console.read()["playback"]==[111.,115.]
                    close_owned_native_window(console);console=None
                    print("HOST_VIEW_COMPANION_OWNED_X_PASS")
                del paired_code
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
