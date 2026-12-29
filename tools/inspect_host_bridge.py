"""Independent read-only connection probe. Pairing code is never echoed or saved."""
import argparse,getpass,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.runtime.bridge.client import BridgeClient
from workflow_studio.runtime.bridge.protocol import BridgeError
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--host",choices=("maya","blender"));args=parser.parse_args()
    client=BridgeClient(getpass.getpass("Local pairing code: "),args.host)
    try:
        info=client.connect();snapshot=client.snapshot()
        print(json.dumps(dict(host=info["host"],dcc_version=info["dcc_version"],scene=snapshot.document()),ensure_ascii=False,indent=2))
    finally:client.disconnect()
if __name__=="__main__":
    try:main()
    except BridgeError as exc:raise SystemExit(str(exc))
