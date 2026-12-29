
import socket,threading,time,unittest
from concurrent.futures import ThreadPoolExecutor
from workflow_studio.runtime.bridge.protocol import (Pairing,BridgeError,SceneSnapshot,PROTOCOL,new_id,make_snapshot,
    parse_request,parse_response,auth_wrap,auth_unwrap,decode,MAX_FRAME,request)
from workflow_studio.runtime.bridge.service import BridgeServer
from workflow_studio.runtime.bridge.client import BridgeClient
from workflow_studio.runtime.bridge.connections import ConnectionHub
from workflow_studio.runtime.bridge.transport import LOOPBACK,send,receive

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.owner=threading.get_ident();self.servers=[];self.calls={};self.pool=ThreadPoolExecutor(max_workers=3)
    def tearDown(self):
        for server in self.servers:server.stop()
        self.pool.shutdown(wait=True)
    def server(self,host):
        data={"scene":new_id(),"selection":["Body"],"frame":1002.5};self.calls[host]=0
        def reader():
            self.assertEqual(threading.get_ident(),self.owner);self.calls[host]+=1
            return make_snapshot(data["scene"],"Synthetic","",True,"OBJECT",data["frame"],[1001,1003],30,data["selection"])
        server=BridgeServer(host,"fixture",reader).start();self.servers.append(server);return server,data
    def run_pumped(self,fn):
        future=self.pool.submit(fn);deadline=time.monotonic()+8
        while not future.done() and time.monotonic()<deadline:
            for server in self.servers:server.pump()
            time.sleep(.005)
        return future.result(timeout=1)
    def signed_call(self,pairing,body):
        with socket.create_connection((LOOPBACK,pairing.port),timeout=1) as conn:
            deadline=time.monotonic()+5
            greeting=receive(conn,deadline);nonce=greeting["challenge"]
            send(conn,auth_wrap(pairing.secret,nonce,"request",body),deadline)
            return auth_unwrap(pairing.secret,nonce,"response",receive(conn,deadline))

    def test_strict_messages_and_authentication(self):
        for value in ("http://evil.example:123","ZGY1-99999-"+"a"*43,"ZGY1-1-"+"a"*42):
            with self.assertRaises(BridgeError):Pairing.parse(value)
        with self.assertRaises(BridgeError):decode(b'{"op":"hello","op":"snapshot"}')
        with self.assertRaises(BridgeError):decode(b'{"number":NaN}')
        with self.assertRaises(BridgeError):decode(b'{"number":12345678901234567890}')
        with self.assertRaises(BridgeError):decode(b"x"*(MAX_FRAME+1))
        for bad in (dict(protocol=True,request_id=new_id(),op="hello",session_id=None),dict(protocol=1,request_id=new_id(),op="exec",session_id=None),dict(protocol=1,request_id=new_id(),op="snapshot",session_id=None),dict(protocol=1,request_id=new_id(),op="hello",session_id=None,code="arbitrary")):
            with self.assertRaises(BridgeError):parse_request(bad)
        pair=Pairing(1234,"a"*43);nonce="a"*64;body=request(new_id(),"hello")
        envelope=auth_wrap(pair.secret,nonce,"request",body)
        self.assertEqual(auth_unwrap(pair.secret,nonce,"request",envelope),body)
        with self.assertRaises(BridgeError):auth_unwrap(pair.secret,"b"*64,"request",envelope)
        envelope["body"]["op"]="snapshot"
        with self.assertRaises(BridgeError):auth_unwrap(pair.secret,nonce,"request",envelope)

    def test_two_hosts_with_exact_snapshot_and_switch(self):
        a,data=self.server("maya");b,_=self.server("blender")
        hub=ConnectionHub()
        x=self.run_pumped(lambda:hub.attach(a.pairing.code(),"maya"));y=self.run_pumped(lambda:hub.attach(b.pairing.code(),"blender"))
        self.assertNotEqual(x,y)
        self.assertEqual({r["host"] for r in hub.list_connections()},{"maya","blender"})
        self.assertTrue(all("secret" not in r and "pairing" not in r for r in hub.list_connections()))
        snap=self.run_pumped(lambda:hub.snapshot(x));self.assertEqual(snap.selection,("Body",));self.assertEqual(snap.frame,1002.5)
        data["scene"]=new_id();data["frame"]=1001.;data["selection"]=["Other"]
        changed=self.run_pumped(lambda:hub.snapshot(x));self.assertNotEqual(changed.scene_id,snap.scene_id);self.assertEqual(changed.selection,("Other",))
        other=self.run_pumped(lambda:hub.snapshot(y));self.assertEqual(other.selection,("Body",))
        hub.disconnect(x);self.assertEqual(len(hub.list_connections()),1);self.assertTrue(a.running)
        hub.close()

    def test_duplicate_session_and_invalid_operations_do_not_read(self):
        server,_=self.server("maya");pair=server.pairing
        first=BridgeClient(pair.code(),"maya");first.connect()
        wrong=BridgeClient(Pairing(pair.port,"b"*43).code())
        with self.assertRaises(BridgeError):wrong.connect()
        with self.assertRaises(BridgeError):BridgeClient(pair.code(),"blender").connect()
        # Explicit re-pair creates a different session; old one is rejected.
        second=BridgeClient(pair.code(),"maya");second.connect()
        self.assertNotEqual(first.session_id,second.session_id)
        with self.assertRaisesRegex(BridgeError,"expired"):first.snapshot()
        self.assertEqual(self.calls["maya"],0)
        body=request(new_id(),"snapshot",second.session_id)
        answer=self.run_pumped(lambda:self.signed_call(pair,body))
        self.assertTrue(answer["ok"]);self.assertEqual(self.calls["maya"],1)
        repeated=self.signed_call(pair,body);self.assertEqual(repeated["error"]["code"],"duplicate");self.assertEqual(self.calls["maya"],1)
        invalid=dict(protocol=1,request_id=new_id(),op="execute",session_id=second.session_id)
        self.assertEqual(self.signed_call(pair,invalid)["error"]["code"],"bad_request")
        self.assertEqual(self.calls["maya"],1)
        self.assertTrue(second.ping());self.assertEqual(self.calls["maya"],1)

    def test_timeout_main_thread_and_recovery(self):
        server,_=self.server("maya");client=BridgeClient(server.pairing.code());client.connect()
        with self.assertRaises(BridgeError) as e:client.snapshot()
        self.assertEqual(e.exception.code,"busy");self.assertEqual(self.calls["maya"],0)
        self.assertFalse(server.pump())
        future=self.pool.submit(server.pump)
        with self.assertRaises(BridgeError):future.result()
        self.assertEqual(self.run_pumped(client.snapshot).selection,("Body",))
        old=server.endpoint_id;server.stop();self.assertFalse(server.running);self.assertFalse(server._thread.is_alive())
        with self.assertRaises(BridgeError):client.ping()
        newer,_=self.server("maya");self.assertNotEqual(newer.endpoint_id,old)

    def test_reload_guard_refuses_live_host_connection(self):
        import sys
        import types
        from unittest.mock import patch
        import reload_workflow_studio as dev
        fake=types.SimpleNamespace(connection=lambda:types.SimpleNamespace(running=True))
        with patch.dict(sys.modules,{"workflow_studio.runtime.adapters.maya.bridge":fake}):
            with self.assertRaisesRegex(RuntimeError,"断开宿主连接"):dev._verify_bridge_idle()
        fake.connection=lambda:None
        with patch.dict(sys.modules,{"workflow_studio.runtime.adapters.maya.bridge":fake}):
            dev._verify_bridge_idle()

    def test_selection_bound_without_abbreviating(self):
        items=["x"*3000]+["Body%d"%i for i in range(300)]
        snap=make_snapshot(new_id(),"scene","",False,"OBJECT",1,[1,120],24,items)
        self.assertTrue(snap.selection_truncated);self.assertEqual(snap.selection_count,301)
        self.assertEqual(len(snap.selection),256);self.assertEqual(snap.selection[0],"Body0")

if __name__=="__main__":unittest.main()
