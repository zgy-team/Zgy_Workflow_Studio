import tempfile,unittest,sys,subprocess,json,hashlib
from pathlib import Path
from workflow_studio.mcp.tools import Toolset
from workflow_studio.mcp.server import MODERN,Server,MAX_LINE
from workflow_studio.templates import build
ROOT=Path(__file__).resolve().parents[1]
META={"io.modelcontextprotocol/protocolVersion":MODERN,"io.modelcontextprotocol/clientCapabilities":{}}

def req(id,method,params=None):
    return dict(jsonrpc="2.0",id=id,method=method,params=params or {})

class MCPTests(unittest.TestCase):
    def test_real_stdio_both_protocol_eras(self):
        requests=[req(1,"server/discover"),req(2,"tools/list",{"_meta":META}),
          req(3,"tools/call",{"_meta":META,"name":"studio_list_commands","arguments":{"host":"maya"}}),
          req(4,"tools/call",{"_meta":META,"name":"studio_get_workflow","arguments":{"id":"maya-fbx"}}),
          req(5,"tools/call",{"_meta":META,"name":"studio_stage_workflow","arguments":{}}),
          req(6,"initialize",{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}),
          {"jsonrpc":"2.0","method":"notifications/initialized"},
          req(7,"tools/list"),req(8,"tools/call",{"name":"studio_development_contract","arguments":{}})]
        proc=subprocess.run([sys.executable,str(ROOT/"mcp_workflow_studio.py")],cwd=str(ROOT),input="".join(json.dumps(r)+"\n" for r in requests),encoding="utf-8",capture_output=True,timeout=20)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertFalse(proc.stderr,proc.stderr)
        rows={x["id"]:x for x in map(json.loads,proc.stdout.splitlines())}
        self.assertEqual(set(rows),set(range(1,9)))
        self.assertIn(MODERN,rows[1]["result"]["supportedVersions"])
        self.assertEqual(rows[2]["result"]["resultType"],"complete")
        self.assertEqual(len(rows[2]["result"]["tools"]),7)
        self.assertEqual(rows[2]["result"]["cacheScope"],"private")
        self.assertEqual(rows[2]["result"]["ttlMs"],0)
        self.assertTrue(any(x["ref"]=="builtin.maya.export.selection-fbx@1.0.0" for x in rows[3]["result"]["structuredContent"]["commands"]))
        self.assertEqual(rows[4]["result"]["structuredContent"]["workflow"]["schema"],2)
        self.assertEqual(rows[5]["error"]["code"],-32602)
        self.assertEqual(rows[6]["result"]["protocolVersion"],"2025-11-25")
        self.assertNotIn("resultType",rows[7]["result"])
        self.assertEqual(rows[8]["result"]["structuredContent"]["workflow_schema"],2)

    def test_validation_and_draft_inbox_constrained(self):
        g=build("maya-fbx").document()
        with tempfile.TemporaryDirectory() as td:
            inbox=Path(td)/"drafts";t=Toolset(True,inbox)
            report=t.validate_workflow({"workflow":g,"host":"maya"})
            self.assertTrue(report["structure_valid"]);self.assertFalse(report["ready_for_local_preflight"])
            only_context=dict(g,nodes=[g["nodes"][0]],edges=[])
            self.assertTrue(any(row["kind"]=="no_executor" for row in t.validate_workflow({"workflow":only_context})["issues"]))
            self.assertFalse(inbox.exists())
            result=t.stage_workflow({"workflow":g,"host":"maya"})
            path=inbox/result["filename"];before=hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(t.stage_workflow({"workflow":g})["draft_id"],result["draft_id"])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),before)
            self.assertEqual(len(list(inbox.iterdir())),1)
            with self.assertRaises(ValueError):t.stage_workflow({"workflow":g,"filename":"../bad.json"})
            with self.assertRaises(ValueError):t.stage_workflow({"workflow":g,"host":"blender"})

    def test_build_and_fail_closed(self):
        g=build("maya-fbx").document();t=Toolset()
        nodes=[{k:n[k] for k in ("id","ref","params")} for n in g["nodes"]]
        args=dict(host="maya",name="AI workflow",nodes=nodes,edges=g["edges"])
        result=t.build_workflow(args)
        self.assertEqual(len(result["workflow"]["nodes"]),4)
        self.assertNotEqual(result["workflow"]["nodes"][0]["x"],result["workflow"]["nodes"][-1]["x"])
        bad=dict(args,edges=g["edges"]+[{"source":"result","output":"file","target":"output","input":"scene"}])
        with self.assertRaises(ValueError):t.build_workflow(bad)
        with self.assertRaises(ValueError):t.build_workflow(dict(args,host="blender"))

    def test_tool_errors_not_process_crash(self):
        srv=Server(Toolset())
        bad=srv.dispatch(req(1,"tools/call",{"_meta":META,"name":"studio_validate_workflow","arguments":{"workflow":{}}}))
        self.assertTrue(bad["result"]["isError"])
        self.assertEqual(srv.dispatch(req(2,"tools/list",{"_meta":{"io.modelcontextprotocol/protocolVersion":"1900-01-01"}}))["error"]["code"],-32022)
        self.assertIsNone(srv.dispatch({"jsonrpc":"2.0","method":"notifications/initialized"}))
        self.assertEqual(srv.dispatch(req(3,"tools/call",{"_meta":META,"name":"run_shell","arguments":{}}))["error"]["code"],-32602)

if __name__=="__main__":unittest.main()
