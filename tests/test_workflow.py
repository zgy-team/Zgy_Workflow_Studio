import copy
import tempfile
from pathlib import Path
import unittest
from workflow_studio import Workflow,Registry,compose,compile_workflow
from workflow_studio.catalog import digest
from workflow_studio.model import ModuleInstance,ValidationError
from workflow_studio.compiler import PlanError
from workflow_studio.storage import ModuleLibrary,save_workflow


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.source=self.root/"synthetic.blend";self.source.write_bytes(b"dummy")
        self.registry=Registry()

    def step(self,kind,**params):
        step=self.registry.instance("builtin."+kind+"@1.0.0")
        return self.registry.normalize(ModuleInstance(step.id,step.ref,params))

    def sequence(self):
        return [self.step("scene.source",host="blender",source=str(self.source)),
                self.step("context.output",directory=str(self.root),name="test"),
                self.step("context.selection",targets=["Body"]),
                self.step("context.frames",frames=[101,103]),
                self.step("export.abc"),self.step("export.fbx")]

    def workflow(self,steps=None,composites=()):
        return Workflow.parse(dict(schema=1,name="Synthetic",steps=[s.document() for s in (self.sequence() if steps is None else steps)],composites=list(composites)))

    def test_compile(self):
        plan=compile_workflow(self.workflow())
        self.assertEqual(len(plan.tasks),2)
        self.assertEqual({x.type for x in plan.outputs},{"GeometryCache","FBX"})
        self.assertEqual(plan.tasks[0].draft["frames"],[101,103])
        self.assertEqual(plan.tasks[0].draft["targets"],["Body"])
        self.assertTrue(plan.tasks[0].source.unchanged())
        self.source.write_bytes(b"changed source")
        self.assertFalse(plan.tasks[0].source.unchanged())

    def test_duplicate_conflict(self):
        steps=self.sequence()
        with self.assertRaises(PlanError):compile_workflow(self.workflow(steps+[self.step("export.abc")]))
        plan=compile_workflow(self.workflow())
        plan.outputs[0].path.write_bytes(b"existing")
        self.assertEqual(compile_workflow(self.workflow()).conflicts,(plan.outputs[0].path,))
        self.assertEqual(plan.outputs[0].path.read_bytes(),b"existing")

    def test_order_disabled_host(self):
        steps=self.sequence()
        with self.assertRaises(PlanError):compile_workflow(self.workflow(steps[1:]))
        with self.assertRaises(PlanError):compile_workflow(self.workflow(steps+[self.step("capture.playblast")]))
        with self.assertRaises(PlanError):compile_workflow(self.workflow(steps+[self.step("export.csv")]))
        with self.assertRaises(PlanError):compile_workflow(self.workflow(steps+[self.step("scene.source",host="blender",source=str(self.source)),self.step("export.abc")]))

    def test_composite_portability(self):
        steps=self.sequence()
        module=compose(steps,self.registry,"Batch")
        self.assertNotIn(str(self.root),str(module))
        self.assertNotIn("Body",str(module))
        registry=Registry([module])
        step=registry.instance(module["module_id"]+"@"+module["version"])
        params=step.params
        for binding in module["bindings"]:
            original=next(s for s in steps if s.id==binding["step_id"])
            params[binding["parameter"]]=original.params[binding["field"]]
        result=compile_workflow(self.workflow([ModuleInstance(step.id,step.ref,params)],[module]))
        self.assertEqual(len(result.tasks),2)
        self.assertTrue(all(n.top_id==step.id for n in result.nodes))

    def test_digest_tamper_and_binding(self):
        module=compose(self.sequence(),self.registry,"Batch")
        tampered=copy.deepcopy(module)
        tampered["name"]="changed"
        with self.assertRaises(ValidationError):Registry([tampered])
        tampered=copy.deepcopy(module)
        tampered["dependencies"][0]["sha256"]="0"*64
        tampered["sha256"]=digest({k:v for k,v in tampered.items() if k!="sha256"})
        with self.assertRaises(ValidationError):Registry([tampered])
        tampered=copy.deepcopy(module)
        tampered["bindings"][0]["field"]="missing"
        tampered["sha256"]=digest({k:v for k,v in tampered.items() if k!="sha256"})
        with self.assertRaises(ValidationError):Registry([tampered])

    def test_storage_and_version(self):
        path=self.root/"workflow.json";wf=self.workflow()
        save_workflow(path,wf.document())
        with self.assertRaises(FileExistsError):save_workflow(path,wf.document())
        directory=self.root/"config";store=ModuleLibrary(directory);self.assertEqual(store.load(),[])
        module=compose(self.sequence(),self.registry,"Batch")
        store.save([module]);other=ModuleLibrary(directory);self.assertEqual(other.load(),[module])
        changed=copy.deepcopy(module);changed["name"]="changed";changed["sha256"]=digest({k:v for k,v in changed.items() if k!="sha256"})
        with self.assertRaises(ValidationError):store.save([changed])
        other.save([module,compose(self.sequence(),self.registry,"Other")])
        with self.assertRaises(RuntimeError):store.save([module])

if __name__=="__main__":unittest.main()
