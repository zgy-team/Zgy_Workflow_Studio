import copy,tempfile,unittest
from pathlib import Path
from workflow_studio import Registry,Workflow,compile_workflow
from workflow_studio.model import ModuleInstance,ValidationError,compose
from workflow_studio.graph import GraphWorkflow,GraphNode,Edge,migrate_workflow,save_graph,load_graph
from workflow_studio.compiler import PlanError
from workflow_studio.host_context import require_host

class GraphTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.source=self.root/"sample.blend";self.source.write_bytes(b"test")
        self.reg=Registry()
    def node(self,ident,kind,**params):
        ref="builtin."+kind+"@1.0.0";inst=self.reg.normalize(ModuleInstance(ident,ref,params))
        return GraphNode(inst,100,100).document()
    def edge(self,a,output,b,input):return dict(source=a,output=output,target=b,input=input)
    def doc(self):
        n=[self.node("source","blender.scene.source",source=str(self.source),host="blender"),
           self.node("location","context.output",directory=str(self.root),name="scene"),
           self.node("sel_a","blender.context.selection",targets=["BodyA"]),
           self.node("sel_b","blender.context.selection",targets=["BodyB"]),
           self.node("abc","blender.export.abc"),self.node("fbx","blender.export.fbx")]
        e=[self.edge("source","scene","location","scene"),
           self.edge("source","scene","sel_a","scene"),self.edge("source","scene","sel_b","scene"),
           self.edge("source","scene","abc","scene"),self.edge("source","scene","fbx","scene"),
           self.edge("location","destination","abc","destination"),self.edge("location","destination","fbx","destination"),
           self.edge("sel_a","selection","abc","selection"),self.edge("sel_b","selection","fbx","selection")]
        return dict(schema=2,name="Branch",nodes=n,edges=e,composites=[])
    def test_branch_independence_and_stable_order(self):
        d=self.doc();g=GraphWorkflow.parse(d);plan=compile_workflow(g)
        self.assertEqual({n.ref:n.draft["targets"] for n in plan.tasks},{"builtin.blender.export.abc@1.0.0":["BodyA"],"builtin.blender.export.fbx@1.0.0":["BodyB"]})
        d["nodes"].reverse();d["edges"].reverse()
        self.assertEqual(g.order(),GraphWorkflow.parse(d).order())
        self.assertEqual(plan.outputs,compile_workflow(d).outputs)
    def test_mixed_scene_context(self):
        d=self.doc()
        d["nodes"].append(self.node("source2","blender.scene.source",source=str(self.source),host="blender"))
        d["edges"][1]["source"]="source2"
        with self.assertRaises(PlanError):compile_workflow(d)
    def test_port_mismatch_duplicate_cycle(self):
        d=self.doc();d["edges"][0]["output"]="destination"
        with self.assertRaises(ValidationError):GraphWorkflow.parse(d)
        d=self.doc();d["edges"].append(copy.deepcopy(d["edges"][0]))
        with self.assertRaises(ValidationError):GraphWorkflow.parse(d)
        d=self.doc();d["nodes"]=[self.node("a","blender.scene.bake"),self.node("b","blender.scene.bake")]
        d["edges"]=[self.edge("a","scene","b","scene"),self.edge("b","scene","a","scene")]
        with self.assertRaisesRegex(ValidationError,"cycle"):GraphWorkflow.parse(d)
    def test_missing_and_cross_host(self):
        d=self.doc();d["edges"].pop()
        with self.assertRaises(PlanError):compile_workflow(d)
        d=self.doc();d["nodes"][-1]["ref"]="builtin.maya.export.abc@1.0.0"
        with self.assertRaises(PlanError):compile_workflow(d)
        with self.assertRaises(ValueError):require_host(GraphWorkflow.parse(self.doc()),"maya")
    def test_collision_and_no_overwrite(self):
        d=self.doc();d["nodes"][-1]["ref"]="builtin.blender.export.abc@1.0.0"
        with self.assertRaises(PlanError):compile_workflow(d)
        g=GraphWorkflow.parse(self.doc());p=compile_workflow(g).outputs[0].path;p.write_bytes(b"preserve")
        self.assertIn(p,compile_workflow(g).conflicts);self.assertEqual(p.read_bytes(),b"preserve")
    def test_migrate_save_reload(self):
        d=self.doc();rows=[d["nodes"][i] for i in [0,1,2,4,3,5]]
        wf=Workflow.parse(dict(schema=1,name="Linear",steps=[{k:r[k] for k in ("id","ref","params")} for r in rows],composites=[]))
        graph=migrate_workflow(wf)
        self.assertEqual(set(compile_workflow(wf).outputs),set(compile_workflow(graph).outputs))
        dst=self.root/"graph.json";save_graph(dst,graph);self.assertEqual(graph.document(),load_graph(dst).document())
        with self.assertRaises(FileExistsError):save_graph(dst,graph)
    def test_workspace_cas_and_large_coordinate(self):
        from workflow_studio.graph_storage import GraphStore
        store=GraphStore(self.root/"graph");assert store.load() is None
        d=self.doc();state=dict(schema=1,graph=d,executables={},pending={"id":"abc","text":"{"})
        store.save(state);other=GraphStore(self.root/"graph");self.assertEqual(other.load(),state)
        changed=copy.deepcopy(state);changed["pending"]["text"]="{bad";other.save(changed)
        with self.assertRaises(RuntimeError):store.save(state)
        d["nodes"][0]["x"]=10**500
        with self.assertRaises(ValidationError):GraphWorkflow.parse(d)
    def test_composite_isolated(self):
        rows=[self.doc()["nodes"][i] for i in [0,1,2,4]]
        steps=[ModuleInstance.parse({k:r[k] for k in ("id","ref","params")}) for r in rows]
        manifest=compose(steps,self.reg,"Export bundle")
        reg=Registry([manifest]);inst=reg.instance(manifest["module_id"]+"@"+manifest["version"]);params=inst.params
        for b in manifest["bindings"]:
            params[b["parameter"]]=next(s.params[b["field"]] for s in steps if s.id==b["step_id"])
        d=dict(schema=2,name="Composite",nodes=[GraphNode(ModuleInstance(inst.id,inst.ref,params),0,0).document()],edges=[],composites=[manifest])
        self.assertEqual(len(compile_workflow(d).tasks),1)
if __name__=="__main__":unittest.main()
