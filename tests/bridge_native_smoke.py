"""Two *real* simultaneous DCC processes paired by an independent Python client."""
import argparse,os,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.runtime.bridge.connections import ConnectionHub
from workflow_studio.runtime.bridge.protocol import BridgeError

def wait_for(path,proc,limit=50):
    deadline=time.monotonic()+limit
    while time.monotonic()<deadline:
        if path.is_file():return
        if proc.poll() is not None:raise AssertionError("Native fixture exited before "+str(path.name))
        time.sleep(.04)
    raise AssertionError("Native fixture timeout: "+str(path.name))

def main():
    p=argparse.ArgumentParser();p.add_argument("--maya",required=True);p.add_argument("--blender",required=True);args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="studio_bridge_native_") as td:
        root=Path(td);hub=ConnectionHub();processes={};logs={};connections={}
        try:
            for host in ("maya","blender"):
                folder=root/host;folder.mkdir();env=dict(os.environ,MAYA_APP_DIR=str(folder/"maya_app"),BLENDER_USER_CONFIG=str(folder/"blender_config"),PYTHONIOENCODING="utf8")
                fixture=str(ROOT/"tests"/"bridge_native_host_fixture.py")
                argv=[args.maya,fixture,host,str(folder)] if host=="maya" else [args.blender,"-b","--factory-startup","--disable-autoexec","--python-exit-code","17","--python",fixture,"--",host,str(folder)]
                logs[host]=(folder/"native.log").open("wb")
                processes[host]=subprocess.Popen(argv,cwd=str(folder),env=env,stdout=logs[host],stderr=subprocess.STDOUT)
            for host,proc in processes.items():
                folder=root/host;wait_for(folder/"ready",proc)
                code=(folder/"ready").read_text(encoding="ascii");(folder/"ready").unlink()
                connections[host]=hub.attach(code,host)
            assert {row["host"] for row in hub.list_connections()}=={"maya","blender"}
            snapshots={}
            for host,ident in connections.items():
                snapshot=hub.snapshot(ident);snapshots[host]=snapshot
                assert snapshot.path=="" and snapshot.selection==(("|BridgeBody",) if host=="maya" else ("BridgeBody",)),snapshot
                assert snapshot.playback==((1001.,1005.) if host=="maya" else (101.,105.)),snapshot
                assert snapshot.frame==(1002.5 if host=="maya" else 102.5) and abs(snapshot.fps-30)<.001,snapshot
                assert hub.ping(ident)
            for host,proc in processes.items():(root/host/"change").touch()
            for host,proc in processes.items():
                wait_for(root/host/"changed",proc)
                new=hub.snapshot(connections[host]);old=snapshots[host]
                assert new.scene_id!=old.scene_id and new.frame==old.frame+10 and new.path=="",new
                assert new.selection==(("|BridgeNext",) if host=="maya" else ("BridgeNext",)),new
            for host,proc in processes.items():(root/host/"stop").touch()
            for host,proc in processes.items():
                assert proc.wait(timeout=45)==0,host
                try:hub.snapshot(connections[host])
                except BridgeError as exc:assert exc.code=="disconnected",exc
                else:raise AssertionError("Disconnected host reported current scene")
            print("NATIVE BRIDGE: simultaneous Maya + Blender, exact times/selection, new untitled scenes, source context unchanged and disconnect PASS",flush=True)
        finally:
            hub.close()
            for host,proc in processes.items():
                (root/host/"stop").touch()
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
            for f in logs.values():f.close()
            if sys.exc_info()[0] is not None:
                for host in logs:
                    print(host,(root/host/"native.log").read_text(encoding="utf8",errors="replace")[-4000:],flush=True)
if __name__=="__main__":main()
