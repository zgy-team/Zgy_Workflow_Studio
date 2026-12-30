"""Independent read-only connection probe. Pairing code is never echoed or saved."""
import argparse,getpass,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.runtime.bridge.client import BridgeClient
from workflow_studio.runtime.bridge.protocol import BridgeError
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--host",choices=("maya","blender"));parser.add_argument("--report",action="store_true",help="Explicit read-only inspection of the same host scene if supported");args=parser.parse_args()
    client=BridgeClient(getpass.getpass("Local pairing code: "),args.host)
    try:
        info=client.connect();snapshot=client.snapshot()
        result=dict(host=info["host"],dcc_version=info["dcc_version"],scene=snapshot.document())
        if args.report:
            if "scene.report" not in info["capabilities"]:raise BridgeError("unsupported","This host does not support current scene inspection")
            result["report"]=client.inspect_scene(snapshot)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:client.disconnect()
if __name__=="__main__":
    try:main()
    except BridgeError as exc:raise SystemExit(str(exc))
