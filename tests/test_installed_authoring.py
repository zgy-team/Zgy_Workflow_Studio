"""Real installed-library catalog/authoring contract (no host or user data)."""
from pathlib import Path
import tempfile
import unittest

from workflow_studio.authoring import GraphAuthoring
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.model import ValidationError, Registry
from workflow_studio.storage import ModuleLibrary
from workflow_studio.sample_composites import sample_manifests


def install_fixture(directory):
    manifests = []
    for host, ref in (("maya", "zgy.sample.maya.animation-delivery@1.0.0"),
                      ("blender", "zgy.sample.blender.geometry-delivery@1.0.0")):
        sample = next(m for m in sample_manifests() if m["module_id"]+"@"+m["version"] == ref)
        graph = GraphWorkflow.parse(dict(schema=2, name="fixture", nodes=[
            dict(id="child", ref=ref, params={}, x=0, y=0)], edges=[], composites=[sample]))
        manifest, _ = compose_graph(graph, {"child"}, "Installed "+host, module_id="zgy.test."+host+".delivery")
        manifests.extend([sample, manifest])
    library = ModuleLibrary(directory)
    library.load()
    library.save(manifests)
    return manifests


class InstalledCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.directory = self.root/"modules"
        self.service = GraphAuthoring(self.root/"drafts", module_directory=self.directory)

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, action, workspace="maya-blank", **kwargs):
        return self.service.dispatch(dict(api=1, action=action, workspace=workspace, **kwargs))

    def test_empty_catalog_does_not_create_directory(self):
        state=self.call("load")
        result=self.call("catalog",revision=state["revision"])
        self.assertTrue(result["available"])
        self.assertEqual(result["modules"],[])
        self.assertFalse(self.directory.exists())

    def test_pinned_add_and_dependency_closure(self):
        manifests=install_fixture(self.directory)
        state=self.call("load")
        result=self.call("catalog",revision=state["revision"])
        self.assertTrue(result["available"])
        self.assertEqual([m["ref"] for m in result["modules"]],["zgy.test.maya.delivery@1.0.0"])
        blender=self.call("load","blender-blank")
        catalog=self.call("catalog","blender-blank",revision=blender["revision"])
        self.assertEqual([m["ref"] for m in catalog["modules"]],["zgy.test.blender.delivery@1.0.0"])
        spec=result["modules"][0]
        op=dict(kind="add-installed",id="local",ref=spec["ref"],sha256=spec["sha256"],params={},x=0,y=0)
        with self.assertRaises(ValidationError):
            self.call("edit",revision=state["revision"],operations=[dict(op,sha256="0"*64)])
        with self.assertRaises(ValidationError):
            self.call("edit","blender-blank",revision=blender["revision"],operations=[op])
        saved=self.call("edit",revision=state["revision"],operations=[op])
        graph=GraphWorkflow.parse(saved["graph"])
        self.assertEqual(len(graph.composites),2)
        self.assertEqual(Registry(graph.composites).get(spec["ref"]).sha256,spec["sha256"])
        # A corrupt or unavailable library never invalidates existing pinned drafts.
        library=ModuleLibrary(self.directory)
        library.path.write_text("{}",encoding="utf8")
        self.assertEqual(self.call("load"),saved)
        self.assertFalse(self.call("catalog",revision=saved["revision"])["available"])
        with self.assertRaises(ValidationError):
            self.call("edit",revision=saved["revision"],operations=[dict(op,id="bad")])
        moved=self.call("edit",revision=saved["revision"],operations=[dict(kind="move",id="local",x=12,y=20)])
        self.assertEqual(moved["graph"]["nodes"][0]["x"],12)
        self.assertEqual(self.call("inspect",revision=moved["revision"],path=["local"])["ref"],spec["ref"])


    def test_multiple_versions_keep_exact_pin_and_manifest_tamper_fails_closed(self):
        from copy import deepcopy
        from workflow_studio.catalog import digest
        from workflow_studio.module_paths import manifest_path
        manifests=install_fixture(self.directory)
        old=next(m for m in manifests if m["module_id"]=="zgy.test.maya.delivery")
        new=deepcopy(old)
        new["version"]="1.1.0"
        new["sha256"]=digest({k:v for k,v in new.items() if k!="sha256"})
        library=ModuleLibrary(self.directory)
        current=library.load()
        library.save(current+[new])
        state=self.call("load")
        entries=self.call("catalog",revision=state["revision"])["modules"]
        self.assertEqual({m["ref"] for m in entries},{"zgy.test.maya.delivery@1.0.0","zgy.test.maya.delivery@1.1.0"})
        op=dict(kind="add-installed",id="old",ref=old["module_id"]+"@"+old["version"],sha256=old["sha256"],params={},x=0,y=0)
        saved=self.call("edit",revision=state["revision"],operations=[op])
        self.assertEqual(saved["graph"]["nodes"][0]["ref"],op["ref"])
        path=manifest_path(library.root,"maya",op["ref"])
        path.write_text("{}",encoding="utf8")
        self.assertFalse(self.call("catalog",revision=saved["revision"])["available"])
        self.assertEqual(self.call("load"),saved)
        # Bundled modules remain available; corrupt library cannot block ordinary editing.
        changed=self.call("edit",revision=saved["revision"],operations=[dict(kind="add",id="source",ref="builtin.maya.scene.source@1.0.0",params={},x=0,y=300)])
        self.assertEqual(len(changed["graph"]["nodes"]),2)

if __name__=="__main__":
    unittest.main()
