
import unittest,tempfile
from pathlib import Path
from workflow_studio.model import Registry
from workflow_studio.templates import build
from workflow_studio.graph_composite import compose_graph,project_composite,flatten_graph
from workflow_studio.connection_choices import compatible_connections

class ConnectionChoiceTests(unittest.TestCase):
    def test_direction_type_and_host(self):
        reg=Registry()
        rows=compatible_connections(reg,"builtin.maya.scene.source@1.0.0","scene",True)
        self.assertIn(("builtin.context.output@1.0.0","scene"),{(r.ref,r.port) for r in rows})
        self.assertTrue(all(not r.output and r.artifact=="Scene" and r.hosts==("maya",) for r in rows))
        self.assertFalse(any(".blender." in r.ref for r in rows))
        reverse=compatible_connections(reg,"builtin.maya.export.fbx@1.0.0","scene",False)
        self.assertIn(("builtin.maya.scene.source@1.0.0","scene"),{(r.ref,r.port) for r in reverse})
        self.assertTrue(all(r.output and r.artifact=="Scene" for r in reverse))
        self.assertEqual(compatible_connections(reg,"builtin.maya.scene.source@1.0.0","scene",True,"blender"),())
    def test_nested_effective_values_and_host_scope(self):
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/"shot.ma";source.touch()
            graph=build("maya-fbx",dict(source=str(source),directory=td,frames=[1001,1120]))
            inner,one=compose_graph(graph,{"frames","result"},"Core")
            inner_ref=inner["module_id"]+"@"+inner["version"]
            nested_id=next(n.id for n in one.nodes if n.instance.ref==inner_ref)
            outer,two=compose_graph(one,{nested_id,"output"},"Delivery")
            reg=Registry(two.composites)
            root=next(n.instance for n in two.nodes if n.id!="source")
            spec,children=project_composite(reg,root)
            nested=next(child for child in children if child.ref==inner_ref)
            _,leaves=project_composite(reg,nested)
            leaf=next(child for child in leaves if "context.frames" in child.ref)
            self.assertEqual(leaf.params["frames"],[1001,1120])
            flat,_=flatten_graph(two)
            self.assertEqual(next(n.instance.params["frames"] for n in flat.nodes if "context.frames" in n.instance.ref),leaf.params["frames"])
            leaf.params["frames"][0]=999
            self.assertEqual(next(c.params["frames"] for c in project_composite(reg,nested)[1] if "context.frames" in c.ref),[1001,1120])
            scene_port=next(p["name"] for p in outer["inputs"] if p["artifact"]=="Scene")
            rows=compatible_connections(reg,spec.ref,scene_port,False)
            self.assertTrue(rows);self.assertTrue(all("maya" in r.hosts and "blender" not in r.hosts for r in rows))
            self.assertIn("builtin.maya.scene.source@1.0.0",{r.ref for r in rows})
            self.assertNotIn("builtin.blender.scene.source@1.0.0",{r.ref for r in rows})

if __name__=="__main__":unittest.main()
