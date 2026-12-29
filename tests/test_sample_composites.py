
import copy,tempfile,unittest,json,shutil
from pathlib import Path
from workflow_studio.catalog import BUILTIN_ROOT
from workflow_studio.sample_composites import authoring_registry,sample_manifests,load_sample_catalog
from workflow_studio.graph import GraphWorkflow,GraphNode,Edge
from workflow_studio.graph_composite import compose_graph,parameter_leaves
from workflow_studio.compiler import compile_workflow,PlanError
from workflow_studio.model import ModuleInstance,ValidationError,Registry
from workflow_studio.storage import ModuleLibrary

class SampleCompositeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.d=Path(self.tmp.name);self.reg=authoring_registry()

    def graph(self,ref,values=None):
        host=self.reg.dcc_label(ref).lower();source=self.d/("shot.ma" if host=="maya" else "shot.blend");source.touch()
        src=self.reg.normalize(ModuleInstance("source","builtin."+host+".scene.source@1.0.0",dict(host=host,source=str(source))))
        spec=self.reg.get(ref)
        params=dict(directory=str(self.d),basename="shot",frames=[1001,1003])
        if "targets" in spec.defaults():params["targets"]=["|Body" if host=="maya" else "Body"]
        if "hair_options" in spec.defaults():params.update(hair_options=dict(hair_target="Head",controllers=["HairCtrl"]),csv_options=dict(csv_node="Ctrl"))
        if values:params.update(values)
        inst=self.reg.normalize(ModuleInstance("sample",ref,params))
        return GraphWorkflow.parse(dict(schema=2,name="Sample",nodes=[GraphNode(src,0,0).document(),GraphNode(inst,350,0).document()],edges=[Edge("source","scene","sample","scene").document()],composites=self.reg.manifests_for([inst])))

    def test_catalog_locked_and_local_library_independent(self):
        self.assertEqual(len(sample_manifests()),4)
        self.assertFalse(Registry().composites)
        self.assertEqual(ModuleLibrary(self.d).load(),[])
        self.assertFalse((self.d/"module_library").exists())
        copy1=sample_manifests();copy1[0]["steps"].clear()
        self.assertTrue(sample_manifests()[0]["steps"])
        other=self.d/"catalog";shutil.copytree(BUILTIN_ROOT,other)
        entry=json.loads((other/"samples-index.json").read_text(encoding="utf8"))["entries"][0]
        from workflow_studio.module_paths import manifest_path
        path=manifest_path(other,entry["dcc"],entry["ref"])
        raw=json.loads(path.read_text(encoding="utf8"));raw["name"]="Changed"
        path.write_text(json.dumps(raw),encoding="utf8")
        with self.assertRaises(ValidationError):load_sample_catalog(other)
        with self.assertRaises(ValidationError):authoring_registry([raw])

    def test_samples_do_not_reduce_private_library_capacity(self):
        from workflow_studio.model import compose,MAX_COMPOSITES
        primitive=Registry();installed=[compose([primitive.instance("builtin.context.output@1.0.0")],primitive,"Local %d"%i) for i in range(MAX_COMPOSITES)]
        self.assertEqual(len(Registry(installed).composites),MAX_COMPOSITES)
        self.assertEqual(len(authoring_registry(installed).composites),MAX_COMPOSITES+4)
        with self.assertRaises(ValidationError):Registry(installed+sample_manifests())

    def test_every_sample_compiles_reuses_and_nests(self):
        expected=({"fbx","timing-report"},{"abc","scene-report"},{"hair-fbx","csv"},{"abc","fbx"})
        for ref,formats in zip(self.reg.composites,expected):
            graph=self.graph(ref);plan=compile_workflow(graph)
            self.assertEqual({t.draft["formats"][0] for t in plan.tasks},formats)
            self.assertEqual(len(plan.tasks),2)
            old=graph.document();m,nested=compose_graph(graph,{"sample"},"Nested")
            self.assertEqual({a.path for a in compile_workflow(nested).outputs},{a.path for a in plan.outputs})
            self.assertEqual(graph.document(),old)
            self.assertNotIn(str(self.d),str(m))
            self.assertEqual(len(graph.composites),1)
            self.assertEqual(len(m["steps"]),1)
    def test_combine_cache_and_hair_samples_into_one_delivery_node(self):
        cache=self.graph("zgy.sample.maya.exact-cache@1.0.0")
        hair=self.graph("zgy.sample.maya.hair-data@1.0.0")
        doc=cache.document();other=hair.document()
        node=next(n for n in other["nodes"] if n["id"]=="sample");node["id"]="hair"
        doc["nodes"].append(node);doc["edges"].append(dict(source="source",output="scene",target="hair",input="scene"))
        doc["composites"].extend(other["composites"]);graph=GraphWorkflow.parse(doc)
        baseline=compile_workflow(graph)
        raw,nested=compose_graph(graph,{"sample","hair"},"Cache and Hair delivery")
        self.assertEqual(len(raw["inputs"]),1)
        self.assertEqual(len(nested.nodes),2)
        self.assertEqual({t.draft["formats"][0] for t in compile_workflow(nested).tasks},{"abc","scene-report","csv","hair-fbx"})
        self.assertEqual({a.path for a in baseline.outputs},{a.path for a in compile_workflow(nested).outputs})

    def test_hair_required_options_and_mapped_contract(self):
        ref="zgy.sample.maya.hair-data@1.0.0"
        leaves=parameter_leaves(self.reg,ref,"hair_options")
        self.assertEqual([(s.format_id,p.key) for s,p in leaves],[("hair-fbx","options")])
        self.assertEqual([(s.format_id,p.key) for s,p in parameter_leaves(self.reg,ref,"csv_options")],[("csv","options")])
        with self.assertRaises((ValueError,PlanError)):compile_workflow(self.graph(ref,{"hair_options":{}}))
    def test_mcp_build_and_static_leaf_diagnostics(self):
        from workflow_studio.mcp.tools import Toolset
        mcp=Toolset(inbox=self.d/"inbox")
        ref="zgy.sample.maya.hair-data@1.0.0"
        self.assertIn(ref,{row["ref"] for row in mcp.list_commands({"host":"maya"})["commands"]})
        self.assertEqual(mcp.describe_command({"ref":ref})["spec"]["schema"],2)
        res=mcp.build_workflow(dict(host="maya",name="Portable",nodes=[
            dict(id="source",ref="builtin.maya.scene.source@1.0.0",params={"source":"C:/shot.ma"}),
            dict(id="sample",ref=ref,params={"directory":"C:/exports","frames":[1,10]})],
            edges=[dict(source="source",output="scene",target="sample",input="scene")]))
        self.assertEqual(len(res["workflow"]["composites"]),1)
        self.assertFalse(res["validation"]["ready_for_local_preflight"])
        issues=res["validation"]["issues"]
        self.assertTrue(any(x.get("parameter")=="options.hair_target" and x.get("node")=="sample" and len(x["node_path"])>=2 for x in issues))
if __name__=="__main__":unittest.main()
