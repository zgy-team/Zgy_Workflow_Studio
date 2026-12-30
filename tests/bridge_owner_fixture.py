"""Isolated owner private-pipe trial entry. Not shipped in the native launcher."""
import sys,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from workflow_studio.runtime.bridge.owner import HostViewOwner
from workflow_studio.runtime.bridge.protocol import MAX_FRAME,decode


def read():
    raw=sys.stdin.buffer.readline(MAX_FRAME+2)
    if not raw:return None
    if len(raw)>MAX_FRAME+1 or not raw.endswith(b"\n"):raise ValueError("invalid")
    frame=decode(raw[:-1])
    if not isinstance(frame,dict):raise ValueError("invalid")
    return frame


def write(value):
    raw=json.dumps(value,ensure_ascii=True,allow_nan=False,separators=(",",":"))
    if len(raw)>MAX_FRAME:raise ValueError("invalid")
    sys.stdout.write(raw+"\n");sys.stdout.flush()


def main():
    owner=None
    try:
        hello=read()
        if set(hello)!={"nonce","window","kind"} or hello["kind"]!="host-view-fixture":return 2
        owner=HostViewOwner(hello["nonce"],hello["window"])
        write(dict(kind="host-view-fixture-ready",nonce=owner.nonce,window=owner.window))
        while True:
            frame=read()
            if frame is None:break
            write(dict(nonce=owner.nonce,window=owner.window,id=frame.get("id") if isinstance(frame.get("id"),str) and re.fullmatch(r"[0-9a-f]{32}",frame["id"]) else None,
                       **owner.dispatch(frame)))
        return 0
    except Exception:
        # No private frame or exception trace on stdout/stderr.
        return 2
    finally:
        if owner:owner.close()


if __name__=="__main__":raise SystemExit(main())
