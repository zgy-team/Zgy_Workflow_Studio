"""Fixed private-owner host viewer slice. No HTTP, browser auth or execution.

This controller is for a trusted local launcher. It does not authenticate a
renderer: only an already private, owner-held transport may call dispatch.
Production desktop startup does not instantiate it yet.
"""
from dataclasses import dataclass
import time
from .connections import ConnectionHub
from .protocol import (BridgeError, HOSTS, Pairing, TARGET_CAPABILITY, REPORT_CAPABILITY, TARGET_FORMATS,
                       snapshot_identity, parse_target_checks, new_id, _id)

MAX_OWNER_REQUESTS=4096
RECEIPT_SECONDS=30.


class OwnerError(RuntimeError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)


@dataclass(frozen=True)
class _ReadReceipt:
    ident:str
    connection:str
    endpoint:str
    snapshot:object
    summary_sha:str
    expires:float


class HostViewOwner:
    """One trusted owner, one immutable window, one explicit pairing.

    Credentials and exact receipt identity remain private. The fixed 'view'
    portion of responses is safe to project by the owner: no paths, raw object
    names, nonce, window/endpoint/scene ID, secrets, or receipt.
    """
    def __init__(self,nonce,window,*,clock=time.monotonic):
        _id(nonce);_id(window)
        self.nonce=nonce;self.window=window;self.hub=ConnectionHub()
        self._clock=clock;self._seen=set();self._connection=None;self._endpoint=None
        self._receipt=None;self._closed=False

    def _drop(self):
        self._receipt=None
        if self._connection is not None:self.hub.disconnect(self._connection)
        self._connection=None;self._endpoint=None

    def forget_read(self):
        """Explicit local display clear; no host call or new transport operation."""
        self._receipt=None

    def close(self):
        self._drop();self.hub.close();self._closed=True

    def _record(self):
        if self._connection is None:raise OwnerError("unpaired")
        record=next((r for r in self.hub.list_connections() if r["id"]==self._connection),None)
        if record is None or record["endpoint_id"]!=self._endpoint:
            self._drop();raise OwnerError("unpaired")
        return record

    def _require_receipt(self,body):
        record=self._record();r=self._receipt
        if (r is None or body["receipt"]!=r.ident or r.connection!=self._connection or
                r.endpoint!=self._endpoint or r.summary_sha!=snapshot_identity(r.snapshot) or
                self._clock()>=r.expires or record["state"]!="paired"):
            self._receipt=None;raise OwnerError("stale")
        return record,r

    @staticmethod
    def _view(snapshot,host):
        return dict(kind="snapshot",host=host,mode="object" if snapshot.mode=="OBJECT" else "other",
                    saved=bool(snapshot.path),dirty=snapshot.dirty,frame=snapshot.frame,playback=list(snapshot.playback),
                    fps=snapshot.fps,selection_count=snapshot.selection_count,selection_truncated=snapshot.selection_truncated)

    def _handle(self,op,body):
        if op=="pair":
            if set(body)!={"pairing_code","host"} or not isinstance(body["host"],str) or body["host"] not in HOSTS:
                raise OwnerError("invalid")
            Pairing.parse(body["pairing_code"]) # strict fixed local opaque pairing
            self._drop()
            self._connection=self.hub.attach(body["pairing_code"],body["host"])
            records=self.hub.list_connections()
            if len(records)!=1 or records[0]["id"]!=self._connection:
                self._drop();raise OwnerError("unpaired")
            rec=records[0];self._endpoint=rec["endpoint_id"]
            return dict(kind="paired",host=rec["host"],report=REPORT_CAPABILITY in rec["capabilities"],
                        targets=TARGET_CAPABILITY in rec["capabilities"]),None
        if op=="disconnect":
            if body:raise OwnerError("invalid")
            self._drop();return dict(kind="disconnected"),None
        if op=="read":
            if body:raise OwnerError("invalid")
            self._receipt=None;rec=self._record();s=self.hub.snapshot(self._connection)
            self._record()
            r=_ReadReceipt(new_id(),self._connection,self._endpoint,s,snapshot_identity(s),self._clock()+RECEIPT_SECONDS)
            self._receipt=r
            return self._view(s,rec["host"]),r.ident
        if op in ("report","check","check_selected"):
            keys={"receipt"} if op=="report" else {"receipt","format"} if op=="check_selected" else {"receipt","checks"}
            if set(body)!=keys:
                raise OwnerError("invalid")
            _id(body["receipt"]);rec,r=self._require_receipt(body)
            if op=="report":
                if REPORT_CAPABILITY not in rec["capabilities"]:raise OwnerError("unsupported")
                value=self.hub.inspect_scene(r.connection,r.snapshot)
                view=dict(kind="report",host="blender",meshes=value["meshes"],cameras=value["cameras"],
                          armatures=value["armatures"],libraries=value["libraries"])
            else:
                if TARGET_CAPABILITY not in rec["capabilities"]:raise OwnerError("unsupported")
                if r.snapshot.mode!="OBJECT":raise OwnerError("mode")
                if op=="check_selected":
                    if not isinstance(body["format"],str) or body["format"] not in TARGET_FORMATS:
                        raise OwnerError("invalid")
                    if r.snapshot.selection_truncated:raise OwnerError("selection_truncated")
                    if not r.snapshot.selection:raise OwnerError("empty_selection")
                    checks=parse_target_checks([dict(format=body["format"],name=name) for name in r.snapshot.selection])
                else:
                    checks=parse_target_checks(body["checks"])
                value=self.hub.check_targets(r.connection,r.snapshot,checks)
                # Names may themselves contain scene-private text. Only the
                # fixed format/status and ordinal are projected in this slice.
                view=dict(kind="targets",host="blender",checks=[
                    dict(index=i+1,format=row["format"],status=row["status"])
                    for i,row in enumerate(value["checks"])])
            self._require_receipt(body)
            return view,r.ident
        raise OwnerError("invalid")

    def dispatch(self,request):
        """Private transport messages only; renderer never supplies commands."""
        try:
            if (not isinstance(request,dict) or set(request)!={"nonce","window","id","op","body"}
                or request["nonce"]!=self.nonce or request["window"]!=self.window
                or not isinstance(request["body"],dict) or not isinstance(request["op"],str)):
                raise OwnerError("scope")
            if self._closed:raise OwnerError("closed")
            ident=_id(request["id"])
            if ident in self._seen or len(self._seen)>=MAX_OWNER_REQUESTS:raise OwnerError("replay")
            self._seen.add(ident)
            view,receipt=self._handle(request["op"],request["body"])
            return dict(ok=True,view=view,receipt=receipt,error=None)
        except OwnerError as exc:
            return dict(ok=False,view=None,receipt=None,error=exc.code)
        except (BridgeError,OSError,ValueError,TypeError) as exc:
            self._receipt=None
            code=getattr(exc,"code",None)
            # Never return raw exception strings: may contain credentials or DCC names.
            code=code if code in {"scene_changed","session","disconnected","busy","host_read","report_limit","auth"} else "invalid"
            return dict(ok=False,view=None,receipt=None,error=code)
