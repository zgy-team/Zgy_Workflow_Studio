"""End-to-end local protocol tests for restricted graph authoring."""
import json
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from launch_web_studio import server_for


class AuthoringHttpTests(unittest.TestCase):
    def test_authenticated_graph_write_and_conflict(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/"drafts"
            with server_for(authoring_directory=root) as server:
                worker=threading.Thread(target=server.serve_forever,daemon=True)
                worker.start()
                base="http://127.0.0.1:"+str(server.server_port)
                try:
                    with urllib.request.urlopen(base+"/") as response:
                        token=re.search(rb'name="studio-session" content="([0-9a-f]{64})"', response.read()).group(1).decode()
                    def call(payload, headers=None):
                        h={"Origin":base,"X-Studio-Session":token,"Content-Type":"application/json"}
                        h.update(headers or {})
                        req=urllib.request.Request(base+"/api/authoring",data=json.dumps(payload).encode(),headers=h)
                        with urllib.request.urlopen(req) as response:
                            return json.loads(response.read())
                    load=dict(api=1,action="load",workspace="maya-fbx")
                    for h in ({"Origin":"https://evil.example"},{"X-Studio-Session":"wrong"},{"Host":"evil.example"}):
                        with self.assertRaises(urllib.error.HTTPError) as exc:
                            call(load,h)
                        self.assertEqual(exc.exception.code,403)
                    self.assertFalse(root.exists())
                    a=call(load)
                    self.assertFalse(root.exists())
                    edit=dict(api=1,action="edit",workspace="maya-fbx",revision=a["revision"],
                              operations=[dict(kind="move",id="source",x=50,y=60)])
                    b=call(edit)
                    self.assertEqual(call(load),b)
                    with self.assertRaises(urllib.error.HTTPError) as exc:
                        call(edit)
                    self.assertEqual(exc.exception.code,409)
                    self.assertEqual(call(load),b)
                    with self.assertRaises(urllib.error.HTTPError) as exc:
                        call(dict(api=1,action="execute",workspace="maya-fbx"))
                    self.assertEqual(exc.exception.code,400)
                finally:
                    server.shutdown()
                    worker.join(3)


if __name__ == "__main__":
    unittest.main()
