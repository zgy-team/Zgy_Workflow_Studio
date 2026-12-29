import copy,tempfile,unittest
from pathlib import Path
from workflow_studio.model import Registry,ModuleInstance,Workflow,ValidationError
from workflow_studio.graph import GraphNode,GraphWorkflow,migrate_workflow
from workflow_studio.compiler import compile_workflow,PlanError
from workflow_studio.runtime.task_profile import preflight
from workflow_studio.runtime.reference import prepare,validate

SWAP="builtin.maya.scene.reference-swap@1.1.0"

class ReferenceGraphTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name);self.reg=Registry()
        self.scene,self.anim,self.render=[self.root/x for x in ("shot.ma","anim.ma","render.mb")]
        for p in (self.scene,self.anim,self.render):p.write_bytes(b"fixture")
        self.params=dict(node="actorRN",source=str(self.anim),namespace=":actor",path=str(self.render))
    def node(self,id,ref,**params):
        return GraphNode(self.reg.normalize(ModuleInstance(id,ref,params)),0,0).document()
    def edge(self,a,b,i="scene",o="scene"):
        return dict(source=a,output=o,target=b,input=i)
    def doc(self):
        n=[self.node("source","builtin.maya.scene.source@1.0.0",source=str(self.scene)),
           self.node("swap",SWAP,**self.params),
           self.node("output","builtin.context.output@1.0.0",directory=str(self.root),name="render"),
           self.node("sel","builtin.maya.context.selection@1.0.0",targets=["|actor:renderOnly"]),
           self.node("frames","builtin.maya.context.frames@1.0.0",frames=[1,3]),
           self.node("export","builtin.maya.export.abc@1.0.0")]
        e=[self.edge("source","swap")]+[self.edge("swap",x) for x in ("output","sel","frames","export")]+[
            self.edge("output","export","destination","destination"),
            self.edge("sel","export","selection","selection"),self.edge("frames","export","timeline","timeline")]
        return dict(schema=2,name="Reference",nodes=n,edges=e,composites=[])
    def test_branch_and_sequential_migration(self):
        d=self.doc()
        plan=compile_workflow(d)
        task=plan.tasks[0]
        self.assertEqual(task.draft["options"]["reference_swap"]["node"],"actorRN")
        self.assertEqual(task.draft["targets"],["|actor:renderOnly"])
        self.assertEqual(task.draft["frames"],[1,3])
        wf=Workflow.parse(dict(schema=1,name="Sequential",steps=[{k:n[k] for k in ("id","ref","params")} for n in d["nodes"]],composites=[]))
        self.assertEqual(compile_workflow(wf).tasks[0].draft,task.draft)
        self.assertEqual(compile_workflow(migrate_workflow(wf)).tasks[0].draft,task.draft)
        # Export original branch independently without inheriting the Rig request.
        d["nodes"] += [self.node("orig_output","builtin.context.output@1.0.0",directory=str(self.root),name="original"),
                       self.node("orig_sel","builtin.maya.context.selection@1.0.0",targets=["|actor:ctrl"]),
                       self.node("orig_export","builtin.maya.export.abc@1.0.0")]
        d["edges"] += [self.edge("source",x) for x in ("orig_output","orig_sel","orig_export")]+[
            self.edge("orig_output","orig_export","destination","destination"),self.edge("orig_sel","orig_export","selection","selection")]
        drafts={t.top_id:t.draft for t in compile_workflow(d).tasks}
        self.assertNotIn("reference_swap",drafts["orig_export"]["options"])
        self.assertIn("reference_swap",drafts["export"]["options"])
    def test_stale_inputs_and_capture_fail_closed(self):
        d=self.doc();d["edges"][2]["source"]="source"
        with self.assertRaisesRegex(PlanError,"different scene branches"):compile_workflow(d)
        d=self.doc();d["nodes"][-1]=self.node("export","builtin.maya.capture.camera-preview@1.0.0",camera="camera")
        d["edges"]=[e for e in d["edges"] if e["target"]!="export" or e["input"]!="selection"]
        with self.assertRaises(PlanError):compile_workflow(d)
    def test_missing_same_wrong_target_and_tampered_job(self):
        for invalid in ("missing.ma",str(self.scene),str(self.anim)):
            d=self.doc();d["nodes"][1]["params"]["path"]=invalid
            with self.assertRaises(PlanError):compile_workflow(d)
        d=self.doc();d["nodes"][1]["params"]["node"]="actor*"
        with self.assertRaises(PlanError):compile_workflow(d)
        draft=compile_workflow(self.doc()).tasks[0].draft
        self.render.write_bytes(b"changed")
        with self.assertRaisesRegex(ValidationError,"changed after preflight"):preflight(draft)
        d=self.doc();d["nodes"][-1]["params"]["options"]={"reference_swap":{}}
        with self.assertRaisesRegex(PlanError,"dedicated reference"):compile_workflow(d)
    def test_saved_timeline_never_reads_referenced_rig_or_executes_script(self):
        from workflow_studio.runtime.adapters.maya.timeline import saved_timeline,parse_playback
        class Fake:
            data={
              "sceneConfigurationScriptNode":(True,6,0,"playbackOptions -min -80 -max 70 -ast -80 -aet 70"),
              "sceneConfigurationScriptNode1":(False,6,0,"playbackOptions -min 1 -max 3 -ast 1 -aet 3"),
              "arbitrary":(False,1,0,"playbackOptions -min -5 -max 5 -ast -5 -aet 5")}
            def ls(self,**kwargs):return list(self.data)
            def referenceQuery(self,node,**kwargs):return self.data[node][0]
            def getAttr(self,attr):
                n,k=attr.rsplit(".",1);return self.data[n][{"scriptType":1,"sourceType":2,"before":3}[k]]
        f=Fake();self.assertEqual(saved_timeline(f)["maxTime"],3)
        self.assertIsNone(parse_playback("playbackOptions -min 1 -max 3 -ast 1 -aet 3; delete *;"))
        f.data["other"]=(False,6,0,"playbackOptions -min 100 -max 103 -ast 100 -aet 103")
        with self.assertRaisesRegex(ValidationError,"uniquely"):saved_timeline(f)
        del f.data["other"];del f.data["sceneConfigurationScriptNode1"]
        with self.assertRaisesRegex(ValidationError,"uniquely"):saved_timeline(f)
    def test_disabled_prior_version_and_persistence(self):
        self.assertFalse(self.reg.enabled(SWAP.replace("1.1.0","1.0.0")))
        self.assertFalse(self.reg.visible(SWAP.replace("1.1.0","1.0.0")))
        self.assertTrue(self.reg.visible(SWAP))
        graph=GraphWorkflow.parse(self.doc());self.assertEqual(graph.document(),GraphWorkflow.parse(graph.document()).document())
        # Private slots may not leak during public export; every parameter is explicitly parameterized.
        spec=self.reg.get(SWAP)
        self.assertTrue(all(p.parameterize and p.default=="" for p in spec.parameters))
        from workflow_studio.graph_composite import compose_graph
        from workflow_studio.registry import prepare_graph_submission
        manifest,composed=compose_graph(graph,{n.id for n in graph.nodes},"Rig recipe")
        self.assertEqual(compile_workflow(composed).tasks[0].draft,compile_workflow(graph).tasks[0].draft)
        self.assertNotIn(str(self.root),str(manifest))
        self.assertNotIn("actorRN",str(manifest))
        reg=Registry([manifest])
        public,entry=prepare_graph_submission(reg,manifest["module_id"]+"@"+manifest["version"],
             "zgy.maya.rig-recipe@1.0.0","ZGY","Rig recipe",license_id="AGPL-3.0-only")
        self.assertNotIn(str(self.root),str(public))
        self.assertNotIn("actorRN",str(public))
        self.assertEqual(entry.dcc,"maya")
if __name__=="__main__":unittest.main()
