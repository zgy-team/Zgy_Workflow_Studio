import copy,unittest,tempfile
from pathlib import Path
from workflow_studio import compile_workflow,Registry
from workflow_studio.model import ValidationError,Workflow
from workflow_studio.graph import GraphWorkflow,ports
from workflow_studio.graph_composite import compose_graph,upgrade_graph_instance
from workflow_studio.catalog import digest
import test_graph

class CompositeGraphTests(test_graph.GraphTests):
    def test_compose_boundary_and_private_values(self):
        graph=GraphWorkflow.parse(self.doc());original=compile_workflow(graph)
        manifest,new=compose_graph(graph,{"sel_a","abc"},"Portable")
        self.assertNotIn("BodyA",str(manifest));self.assertNotIn(str(self.root),str(manifest))
        self.assertTrue(manifest["inputs"]);self.assertTrue(manifest["outputs"])
        self.assertEqual({a.path for a in original.outputs},{a.path for a in compile_workflow(new).outputs})
        self.assertEqual({n.draft["name"]:n.draft["targets"] for n in original.tasks},{n.draft["name"]:n.draft["targets"] for n in compile_workflow(new).tasks})
        self.assertTrue(any(len(n.path)>1 for n in compile_workflow(new).nodes))
    def test_context_output_composite_nested(self):
        graph=GraphWorkflow.parse(self.doc())
        m,one=compose_graph(graph,{"source","location","sel_a","sel_b"},"Context")
        ref=m["module_id"]+"@"+m["version"]
        selected={n.id for n in one.nodes if n.instance.ref==ref}
        second,two=compose_graph(one,selected,"Nested")
        self.assertEqual(len(compile_workflow(two).tasks),2)
        self.assertNotIn(str(self.root),str(second))
    def test_tamper_required_and_private(self):
        m,g=compose_graph(GraphWorkflow.parse(self.doc()),{"sel_a","abc"},"Portable")
        bad=copy.deepcopy(m);bad["inputs"][0]["artifact"]="Video";bad["sha256"]=digest({k:v for k,v in bad.items() if k!="sha256"})
        with self.assertRaises(ValidationError):Registry([bad])
        bad=copy.deepcopy(m);param=next(p for p in bad["parameters"] if p["kind"]=="strings");param["default"]=["PRIVATE"]
        bad["sha256"]=digest({k:v for k,v in bad.items() if k!="sha256"})
        with self.assertRaises(ValidationError):Registry([bad])
        with self.assertRaises(ValidationError):Workflow.parse(dict(schema=1,name="bad",steps=[next(n.instance.document() for n in g.nodes if n.instance.ref==m["module_id"]+"@1.0.0")],composites=[m]))
    def test_version_update_only_selected(self):
        graph=GraphWorkflow.parse(self.doc())
        m,old=compose_graph(graph,{"sel_a","abc"},"Portable")
        v2,new=compose_graph(graph,{"sel_a","abc"},"Portable",m["module_id"],"1.1.0")
        inst=next(n for n in old.nodes if n.instance.ref==m["module_id"]+"@1.0.0")
        upgraded=upgrade_graph_instance(old,inst.id,v2["module_id"]+"@1.1.0",[m,v2])
        self.assertEqual(len(compile_workflow(upgraded).tasks),2)
        self.assertEqual(inst.instance.ref,m["module_id"]+"@1.0.0")
    def test_reviewed_share_install(self):
        from dataclasses import asdict
        from workflow_studio.registry import prepare_graph_submission,share_link,parse_share_link,install_share_link,CatalogClient,relative_manifest
        from workflow_studio.storage import ModuleLibrary
        from workflow_studio.catalog import canonical
        m,graph=compose_graph(GraphWorkflow.parse(self.doc()),{"sel_a","abc"},"Portable")
        with self.assertRaises(ValidationError):
            prepare_graph_submission(Registry([m]),m["module_id"]+"@1.0.0","community.synthetic@1.0.0","Reviewer","Portable")
        public,entry=prepare_graph_submission(Registry([m]),m["module_id"]+"@1.0.0","community.synthetic@1.0.0","Reviewer","Portable",license_id="CC-BY-4.0")
        self.assertEqual(public["license"],"CC-BY-4.0")
        self.assertNotIn("BodyA",str(public));link=share_link(entry)
        self.assertEqual(parse_share_link(link),(entry.ref,entry.sha256))
        data={"index.json":canonical({"schema":1,"entries":[asdict(entry)]}),relative_manifest(entry.ref):canonical(public)}
        client=CatalogClient(fetch=lambda path,limit:data[path])
        library=ModuleLibrary(self.root/"library");result=install_share_link(client,link,library)
        self.assertEqual(result,[public]);self.assertEqual(library.load(),[public])
        with self.assertRaises(ValidationError):install_share_link(client,link.replace(entry.sha256,"0"*64),library)
        with self.assertRaises(ValidationError):parse_share_link(link.replace("github.com","evil.invalid"))
    def test_nonconvex_rejected(self):
        graph=GraphWorkflow.parse(self.doc())
        with self.assertRaises(ValidationError):compose_graph(graph,{"source","abc"},"Bad")
if __name__=="__main__":unittest.main()
