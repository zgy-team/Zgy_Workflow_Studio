"""Use the real loopback service and compare flattened graph semantics, not random IDs."""
from contextlib import ExitStack
import json
import re
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from launch_web_studio import server_for
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import flatten_graph


def semantics(doc):
    graph, _ = flatten_graph(GraphWorkflow.parse(doc))
    nodes = {n.id: (n.instance.ref, json.dumps(n.instance.params, sort_keys=True)) for n in graph.nodes}
    return sorted(nodes.values()), sorted((nodes[e.source], e.output, nodes[e.target], e.input)
                                           for e in graph.edges)


class ExpandHttpTests(unittest.TestCase):
    def test_expand_nested_instance_and_conflicting_clients(self):
        with tempfile.TemporaryDirectory() as tmp:
            drafts = Path(tmp) / "drafts"
            with server_for(authoring_directory=drafts) as server, ExitStack() as cleanup:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                cleanup.callback(thread.join, 2)
                cleanup.callback(server.shutdown)
                base = "http://127.0.0.1:%d" % server.server_port
                with urlopen(base) as response:
                    token = re.search(rb'name="studio-session" content="([0-9a-f]{64})"', response.read())[1].decode()

                def call(action, state=None, **args):
                    data = dict(api=1, workspace="maya-fbx", action=action, **args)
                    if state is not None:
                        data["revision"] = state["revision"]
                    req = Request(base+"/api/authoring", data=json.dumps(data).encode(),
                                  headers={"Origin":base, "X-Studio-Session":token, "Content-Type":"application/json"})
                    with urlopen(req) as response:
                        return json.load(response)

                s = call("load")
                s = call("edit", s, operations=[dict(kind="params", id="frames", values={"frames":[4, 27]})])
                a = call("compose", s, ids=["frames","output"], name="内部")
                inner = next(n for n in a["graph"]["nodes"] if n["ref"]==a["embedded"][0]["ref"])
                b = call("compose", a, ids=[inner["id"]], name="外层")
                outer = next(n for n in b["graph"]["nodes"] if n["ref"].startswith("local.graph."))
                b = call("edit", b, operations=[dict(kind="add", id="other", ref=outer["ref"], params={}, x=500, y=500)])
                b = call("layout", b, operation=dict(kind="add-group", id="group", title="范围", nodeIds=["source",outer["id"]]))
                b = call("layout", b, operation=dict(kind="add-note", id="note", text="镜头", x=1, y=2))
                snapshot = b["graph"]
                disk = drafts/"maya-fbx"/"workspace.json"
                original = disk.read_bytes()
                for bad in ("source", "missing", {}):
                    with self.assertRaises(HTTPError) as error:
                        call("expand", b, id=bad)
                    self.assertEqual(error.exception.code, 400)
                    self.assertEqual(disk.read_bytes(), original)

                def race(_):
                    try:
                        return call("expand", b, id=outer["id"])
                    except HTTPError as exc:
                        return exc.code

                with ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(race, range(2)))
                self.assertEqual(results.count(409), 1, results)
                expanded = next(i for i in results if isinstance(i,dict))
                self.assertEqual(expanded["graph"]["composites"], snapshot["composites"])
                other = lambda doc: next(n for n in doc["nodes"] if n["id"]=="other")
                self.assertEqual(other(expanded["graph"]), other(snapshot))
                nested = next(n for n in expanded["graph"]["nodes"] if n["ref"]==inner["ref"])
                self.assertEqual(expanded["layout"]["groups"][0]["nodeIds"], ["source", nested["id"]])
                self.assertEqual(expanded["layout"]["notes"], b["layout"]["notes"])
                self.assertEqual(len(json.loads(disk.read_bytes())["undo"]), len(json.loads(original)["undo"])+1)
                deep = call("expand", expanded, id=nested["id"])
                self.assertEqual(semantics(snapshot), semantics(expanded["graph"]))
                self.assertEqual(semantics(snapshot), semantics(deep["graph"]))
                frames = next(n for n in deep["graph"]["nodes"] if n["ref"].endswith("frames@1.0.0"))
                self.assertEqual(frames["params"]["frames"], [4,27])
                self.assertEqual(call("load"), deep)
                undo = call("undo", deep)
                self.assertEqual(undo["graph"], expanded["graph"])
                self.assertEqual(undo["layout"], expanded["layout"])
                self.assertEqual(call("redo", undo)["graph"], deep["graph"])
                self.assertEqual([p for p in Path(tmp).rglob("*.fbx")], [])
