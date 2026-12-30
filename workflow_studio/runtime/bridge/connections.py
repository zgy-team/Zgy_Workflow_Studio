
"""In-memory registry for a standalone client's explicitly paired local hosts."""
from dataclasses import dataclass,field
import threading
from .client import BridgeClient
from .protocol import BridgeError,new_id

@dataclass
class _Connection:
    client:BridgeClient=field(repr=False)
    info:dict
    lock:object=field(default_factory=threading.RLock,repr=False)
    state:str="paired"

class ConnectionHub:
    """No discovery, network listeners, credentials on disk or DCC SDK imports."""
    def __init__(self):
        self._connections={};self._lock=threading.RLock();self._attach_lock=threading.Lock()
    def attach(self,pairing_code,expected_host=None):
        # Two concurrent attach requests must not publish a superseded
        # session after the newer handshake. Other host reads stay independent.
        with self._attach_lock:
            client=BridgeClient(pairing_code,expected_host);info=client.connect()
            with self._lock:
                for ident,record in list(self._connections.items()):
                    if record.info["endpoint_id"]==info["endpoint_id"]:self._connections.pop(ident)
                ident=new_id();self._connections[ident]=_Connection(client,info)
            return ident
    def _get(self,ident):
        with self._lock:
            if ident not in self._connections:raise BridgeError("session","Unknown local connection")
            return self._connections[ident]
    def list_connections(self):
        with self._lock:
            return [dict(id=ident,host=r.info["host"],dcc_version=r.info["dcc_version"],endpoint_id=r.info["endpoint_id"],capabilities=list(r.info["capabilities"]),state=r.state)
                    for ident,r in self._connections.items()]
    def snapshot(self,ident):
        record=self._get(ident)
        with record.lock:
            try:
                result=record.client.snapshot()
                with self._lock:
                    if self._connections.get(ident) is not record:raise BridgeError("session","Local session was replaced")
                record.state="paired";return result
            except BridgeError as exc:
                record.state="busy" if exc.code=="busy" else "disconnected"
                raise
    def inspect_scene(self,ident,snapshot):
        record=self._get(ident)
        with record.lock:
            try:
                result=record.client.inspect_scene(snapshot)
                with self._lock:
                    if self._connections.get(ident) is not record:raise BridgeError("session","Local session was replaced")
                record.state="paired";return result
            except BridgeError as exc:
                record.state="busy" if exc.code=="busy" else "paired" if exc.code in ("scene_changed","bad_request","host_read","report_limit") else "disconnected"
                raise
    def check_targets(self,ident,snapshot,checks):
        record=self._get(ident)
        with record.lock:
            try:
                result=record.client.check_targets(snapshot,checks)
                with self._lock:
                    if self._connections.get(ident) is not record:raise BridgeError("session","Local session was replaced")
                record.state="paired";return result
            except BridgeError as exc:
                record.state="busy" if exc.code=="busy" else "paired" if exc.code in ("scene_changed","bad_request","host_read") else "disconnected"
                raise
    def ping(self,ident):
        record=self._get(ident)
        with record.lock:
            try:
                result=record.client.ping();record.state="paired";return result
            except BridgeError as exc:
                record.state="busy" if exc.code=="busy" else "disconnected";raise
    def disconnect(self,ident):
        with self._lock:record=self._connections.pop(ident,None)
        if record:
            with record.lock:record.client.disconnect()
    def close(self):
        with self._attach_lock:
            with self._lock:ids=list(self._connections)
            for ident in ids:self.disconnect(ident)
