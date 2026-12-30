"""Actual loopback error response framing; rejected payloads never dispatch."""
import http.client
import json
from pathlib import Path
import re
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from launch_web_studio import MAX_REQUEST, server_for
from workflow_studio.authoring import GraphAuthoring


class EarlyPostRejectionTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.server=server_for(authoring_directory=self.root/"drafts", durable_gestures=True)
        thread=threading.Thread(target=self.server.serve_forever,args=(.05,),daemon=True)
        thread.start()
        def stop():
            self.server.shutdown()
            thread.join(5)
            self.server.server_close()
        self.addCleanup(stop)
        self.origin="http://127.0.0.1:%d"%self.server.server_port
        connection=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            connection.request("GET","/")
            response=connection.getresponse()
            self.assertEqual(response.status,200)
            self.token=re.search(rb'name="studio-session" content="([0-9a-f]{64})"',response.read())[1].decode()
        finally:
            connection.close()

    def raw(self,path,headers):
        request=("POST "+path+" HTTP/1.1\r\nHost: 127.0.0.1:"+str(self.server.server_port)
                 +"\r\nOrigin: "+self.origin+"\r\nX-Studio-Session: "+self.token+"\r\n"+headers+"\r\n\r\n").encode("ascii")
        sock=socket.create_connection(("127.0.0.1",self.server.server_port),timeout=5)
        self.addCleanup(sock.close)
        sock.sendall(request)
        return sock

    def read_status(self,sock,expected):
        response=http.client.HTTPResponse(sock)
        response.begin()
        self.assertEqual(response.status,expected)
        response.read()
        response.close()

    def test_fragmented_complete_rejected_post_receives_real_error(self):
        body=json.dumps(dict(api=1,action="edit",workspace="maya-fbx",
                             revision="new:"+"0"*64,operations=[])).encode()
        # Send headers with an empty capability, followed by a fragmented
        # body. A completed normal request receives a genuine 403 status,
        # without interpreting even syntactically valid JSON operations.
        raw_headers=("POST /api/authoring HTTP/1.1\r\nHost: 127.0.0.1:"+str(self.server.server_port)
                     +"\r\nOrigin: "+self.origin+"\r\nX-Studio-Session: \r\n"
                     +"Content-Type: application/json\r\nContent-Length: "+str(len(body))+"\r\n\r\n").encode("ascii")
        with patch.object(GraphAuthoring,"dispatch",side_effect=AssertionError("Rejected POST reached dispatcher")) as dispatch:
            for _ in range(3):
                with socket.create_connection(("127.0.0.1",self.server.server_port),timeout=5) as sock:
                    sock.sendall(raw_headers+body[:1])
                    sock.settimeout(.15)
                    # The handler should consume ordinary complete framing
                    # before closing, avoiding a reset on the remaining data.
                    with self.assertRaises(socket.timeout):
                        sock.recv(1)
                    sock.settimeout(5)
                    sock.sendall(body[1:])
                    self.read_status(sock,403)
            dispatch.assert_not_called()
        self.assertFalse(list((self.root/"drafts").rglob("*.json")))

    def test_unroutable_and_wrong_type_real_http_status(self):
        for path,ctype,status in [("/api/execution","application/json",404),
                                  ("/api/authoring","text/plain",415)]:
            body=b"x"*65536
            with patch.object(GraphAuthoring,"dispatch",side_effect=AssertionError("Rejected POST reached dispatcher")) as dispatch:
                connection=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
                try:
                    connection.request("POST",path,body,headers={"Origin":self.origin,"X-Studio-Session":self.token,
                                                                "Content-Type":ctype})
                    response=connection.getresponse()
                    self.assertEqual(response.status,status)
                    response.read()
                finally:
                    connection.close()
                dispatch.assert_not_called()

    def test_duplicate_capability_is_rejected_after_bounded_discard(self):
        with patch.object(GraphAuthoring,"dispatch",side_effect=AssertionError("Rejected POST reached dispatcher")) as dispatch:
            sock=self.raw("/api/authoring","Content-Type: application/json\r\nContent-Length: 2\r\nX-Studio-Session: "+self.token)
            sock.sendall(b"{}")
            self.read_status(sock,403)
            dispatch.assert_not_called()

    def test_incomplete_or_ambiguous_framing_is_bounded(self):
        # A withheld bounded body receives its error after the bounded drain,
        # but does not keep the thread indefinitely. No dispatch at any point.
        with patch.object(GraphAuthoring,"dispatch",side_effect=AssertionError("Rejected POST reached dispatcher")) as dispatch:
            start=time.monotonic()
            sock=self.raw("/unavailable","Content-Length: 99")
            self.read_status(sock,404)
            self.assertLess(time.monotonic()-start,3)
            for extra,status in [("Content-Length: 9\r\nContent-Length: 9",400),
                                 ("Transfer-Encoding: chunked\r\nContent-Length: 9",400),
                                 ("Content-Length: "+str(MAX_REQUEST+1),413),
                                 ("Content-Length: 9\r\nExpect: 100-continue",415)]:
                content_type="text/plain" if status==415 else "application/json"
                sock=self.raw("/api/authoring","Content-Type: "+content_type+"\r\n"+extra)
                self.read_status(sock,status)
            dispatch.assert_not_called()
