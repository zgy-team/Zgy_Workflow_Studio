import json,tempfile,unittest
from pathlib import Path
from workflow_studio.model import Registry,ModuleInstance,ValidationError
from workflow_studio.graph import GraphWorkflow,GraphNode
from workflow_studio.compiler import compile_workflow
from workflow_studio.registry import CatalogClient,install_share_link,share_link
from workflow_studio.storage import ModuleLibrary
ROOT=Path(__file__).resolve().parents[1]/"registry"
class PublicGraphTests(unittest.TestCase):
    def test_public_graphs_compile_from_locked_link(self):
        for host,ext in (("maya",".ma"),("blender",".blend")):
            with self.subTest(host=host),tempfile.TemporaryDirectory() as td:
                root=Path(td);source=root/("scene"+ext);source.write_bytes(b"synthetic")
                client=CatalogClient(fetch=lambda path,limit:(ROOT/path).read_bytes())
                entries=client.refresh();entry=next(e for e in entries if e.ref=="zgy."+host+".dual-graph@1.0.0")
                link=share_link(entry);lib=ModuleLibrary(root/"library")
                with self.assertRaises(ValidationError):install_share_link(client,link,lib,"maya" if host=="blender" else "blender")
                installed=install_share_link(client,link,lib,host)
                self.assertEqual(len(installed),1);reg=Registry(installed);comp=reg.get(entry.ref)
                self.assertTrue(comp.graph);self.assertEqual(comp.raw["license"],"AGPL-3.0-only");self.assertEqual(reg.dcc_tags(entry.ref),{host})
                inst=reg.instance(entry.ref);params=inst.params;counter=0
                for binding in comp.raw["bindings"]:
                    p=next(p for p in comp.parameters if p.key==binding["parameter"])
                    if binding["field"]=="name":counter+=1;params[p.key]="output_"+str(counter)
                    elif p.kind=="directory":params[p.key]=str(root)
                    elif p.kind=="strings":params[p.key]=["|Body" if host=="maya" else "Body"]
                    elif p.kind=="frames":params[p.key]=[101,103]
                inst=reg.normalize(ModuleInstance(inst.id,inst.ref,params))
                scene=reg.normalize(ModuleInstance("source","builtin."+host+".scene.source@1.0.0",{"source":str(source),"host":host}))
                inport=comp.raw["inputs"][0];self.assertEqual(inport["artifact"],"Scene")
                g=GraphWorkflow.parse(dict(schema=2,name="Shared",nodes=[GraphNode(scene,0,0).document(),GraphNode(inst,300,0).document()],
                   edges=[dict(source=scene.id,output="scene",target=inst.id,input=inport["name"])],composites=installed))
                self.assertEqual(len(compile_workflow(g).tasks),2)
                self.assertNotIn(str(root),str(installed))
if __name__=="__main__":unittest.main()
