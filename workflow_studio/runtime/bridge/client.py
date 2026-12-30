"""Read-only host connection client, independent of Qt and all DCC SDKs."""
import socket,time
from .protocol import (Pairing,PROTOCOL,HOSTS,BridgeError,SceneSnapshot,new_id,request,auth_wrap,auth_unwrap,parse_response,parse_hello,report_binding,parse_scene_report,REPORT_CAPABILITY,TARGET_CAPABILITY,parse_target_report,parse_target_checks)
from .transport import LOOPBACK,send,receive

class BridgeClient:
    def __init__(self,pairing_code,expected_host=None):
        self._pairing=Pairing.parse(pairing_code)
        if expected_host is not None and (not isinstance(expected_host,str) or expected_host not in HOSTS):raise BridgeError("bad_request","Unknown DCC")
        self.expected_host=expected_host;self.session_id=None;self.info=None
    def _call(self,op,binding=None,checks=None):
        ident=new_id();session=None if op=="hello" else self.session_id
        if op!="hello" and session is None:raise BridgeError("session","Pair with the host first")
        req=request(ident,op,session,binding,checks);connected=False
        try:
            with socket.create_connection((LOOPBACK,self._pairing.port),timeout=1.0) as conn:
                connected=True
                deadline=time.monotonic()+5
                greeting=receive(conn,deadline)
                if not isinstance(greeting,dict) or set(greeting)!={"protocol","challenge"} or type(greeting["protocol"]) is not int or greeting["protocol"]!=PROTOCOL:
                    raise BridgeError("protocol","Bridge handshake mismatch")
                nonce=greeting["challenge"]
                send(conn,auth_wrap(self._pairing.secret,nonce,"request",req),deadline)
                body=auth_unwrap(self._pairing.secret,nonce,"response",receive(conn,deadline))
                return parse_response(body,ident,session)
        except (TimeoutError,socket.timeout) as exc:
            if not connected:raise BridgeError("disconnected","Local host disconnected or unavailable") from exc
            raise BridgeError("busy","Local host did not respond; retry when ready") from exc
        except OSError as exc:raise BridgeError("disconnected","Local host disconnected or pairing rejected") from exc
    def connect(self):
        self.session_id=None;self.info=None
        reply=self._call("hello");info=parse_hello(reply["result"])
        if self.expected_host is not None and info["host"]!=self.expected_host:raise BridgeError("protocol","Paired DCC does not match expected host")
        if reply["session_id"] is None:raise BridgeError("protocol","Missing host session")
        self.session_id=reply["session_id"];self.info=dict(info)
        return dict(info)
    def ping(self):
        result=self._call("ping")["result"]
        if result!={"alive":True}:raise BridgeError("protocol","Invalid host ping")
        return True
    def snapshot(self):return SceneSnapshot.parse(self._call("snapshot")["result"])
    def inspect_scene(self,snapshot):
        if not self.info or REPORT_CAPABILITY not in self.info["capabilities"]:
            raise BridgeError("bad_request","Current scene report capability is unavailable")
        binding=report_binding(snapshot,self.info["host"],self.info["endpoint_id"])
        return parse_scene_report(self._call("inspect",binding)["result"],binding,snapshot)
    def check_targets(self,snapshot,checks):
        if not self.info or TARGET_CAPABILITY not in self.info["capabilities"]:
            raise BridgeError("bad_request","Local host target check is unavailable")
        binding=report_binding(snapshot,self.info["host"],self.info["endpoint_id"])
        checks=parse_target_checks(checks)
        return parse_target_report(self._call("check_targets",binding,checks)["result"],binding,checks)
    def disconnect(self):
        self.session_id=None;self.info=None
