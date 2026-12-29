import copy,json,tempfile,unittest
from pathlib import Path
from workflow_studio.model import Registry,ModuleInstance,Workflow,ValidationError
from workflow_studio.registry import CatalogClient,parse_index,relative_manifest,upgrade_instance
from workflow_studio.storage import ModuleLibrary
from workflow_studio.compiler import compile_workflow
from workflow_studio.catalog import digest
from workflow_studio.host_context import require_host

ROOT=Path(__file__).resolve().parents[1]/"registry"
OLD="zgy.maya.abc-delivery@1.0.0"
NEW="zgy.maya.abc-delivery@1.1.0"
BLENDER="zgy.blender.fbx-delivery@1.0.0"

class CatalogTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.library=ModuleLibrary(self.root/"cache")
        self.calls=[];self.client=CatalogClient(self.fetch)
    def fetch(self,relative,limit):
        self.calls.append(relative);return (ROOT/relative).read_bytes()
    def test_renamed_registry_and_legacy_shares(self):
        from workflow_studio.registry import (OFFICIAL_ROOT,SHARE_ROOT,LEGACY_SHARE_ROOT,
            share_link,parse_share_link,install_share_link)
        self.assertIn("/zgy-team/Zgy_Workflow_Studio/",OFFICIAL_ROOT)
        self.client.refresh()
        entry=self.client.entries[OLD]
        modern=share_link(entry)
        self.assertTrue(modern.startswith(SHARE_ROOT))
        legacy=modern.replace(SHARE_ROOT,LEGACY_SHARE_ROOT)
        for link in (modern,legacy):
            self.assertEqual(parse_share_link(link),(OLD,entry.sha256))
            install_share_link(self.client,link,self.library,host="maya")
        self.assertEqual(len(self.library.load()),1)
        for bad in (modern.replace("github.com","evil.invalid"),modern.replace("zgy-team","evil-team"),
                    legacy.replace("/registry/","/registry-other/"),legacy+"#fragment",
                    modern.replace(entry.sha256,"0"*64)):
            with self.assertRaises(ValidationError):
                install_share_link(self.client,bad,self.library,host="maya")
        self.assertEqual(len(self.library.load()),1)

    def test_no_startup_network(self):
        self.assertEqual(self.calls,[]);self.assertEqual(self.library.load(),[])
        with self.assertRaises(ValidationError):self.client.install(OLD,self.library)
        self.assertEqual(self.calls,[])
    def test_install_pins_both(self):
        self.assertEqual(len(self.client.refresh()),6)
        a=self.client.install(OLD,self.library)
        self.assertEqual(self.client.updates(a),[{"installed":OLD,"available":NEW}])
        original=copy.deepcopy(a[0])
        b=self.client.install(NEW,self.library)
        self.assertEqual(len(b),2);self.assertEqual(b[0],original)
        self.assertEqual(self.client.updates(b),[])
        self.assertEqual(self.library.load(),b)
    def test_scope(self):
        r=Registry()
        for host in ("maya","blender"):
            ref="builtin."+host+".scene.source@1.0.0"
            self.assertEqual(r.dcc_tags(ref),{host})
            step=r.instance(ref)
            self.assertEqual(step.params["host"],host)
            with self.assertRaises(ValidationError):r.normalize(ModuleInstance(step.id,ref,dict(step.params,host="blender" if host=="maya" else "maya")))
        self.assertFalse(r.visible("builtin.scene.source@1.0.0"))
        self.assertEqual(r.dcc_tags("builtin.context.output@1.0.0"),{"common"})
    def test_upgrade_one_step(self):
        self.client.refresh();self.client.install(OLD,self.library);installed=self.client.install(NEW,self.library)
        reg=Registry(installed);old=reg.instance(OLD)
        steps=[old,ModuleInstance("second",OLD,copy.deepcopy(old.params))]
        wf=Workflow.parse(dict(schema=1,name="Pinned",steps=[s.document() for s in steps],composites=reg.manifests_for(steps)))
        result=upgrade_instance(wf,old.id,NEW,installed)
        self.assertEqual([s.ref for s in result.steps],[NEW,OLD]);self.assertEqual(result.steps[0].params,old.params)
        self.assertEqual(wf.steps[0].ref,OLD)
        self.assertEqual(len(result.composites),2)
        with self.assertRaises(ValidationError):upgrade_instance(wf,old.id,BLENDER,installed)
    def test_updated_template_changes_only_explicit_version(self):
        self.client.refresh();self.client.install(OLD,self.library);installed=self.client.install(NEW,self.library)
        reg=Registry(installed);step=reg.instance(OLD)
        source=self.root/"test.ma";source.write_bytes(b"synthetic")
        values={"source":str(source),"directory":str(self.root),"name":"test","targets":["|Body"],"frames":[1,3],"options":{}}
        params=copy.deepcopy(step.params)
        for binding in reg.get(OLD).raw["bindings"]:
            params[binding["parameter"]]=values[binding["field"]]
        wf=Workflow.parse(dict(schema=1,name="Pinned",steps=[ModuleInstance(step.id,OLD,params).document()],composites=reg.manifests_for([step])))
        before=compile_workflow(wf)
        after=compile_workflow(upgrade_instance(wf,step.id,NEW,installed))
        self.assertEqual(before.tasks[0].draft["formats"],["abc"])
        self.assertEqual(after.tasks[0].draft["formats"],["abc","zip"])
        self.assertEqual(before.tasks[0].draft["targets"],after.tasks[0].draft["targets"])

    def test_tamper_no_write(self):
        self.client.refresh();self.client.install(OLD,self.library);before=self.library.path.read_bytes()
        def tamper(path,limit):
            data=json.loads(self.fetch(path,limit))
            if path==relative_manifest(NEW):data["description"]="edited"
            return json.dumps(data).encode()
        self.client.fetch=tamper
        with self.assertRaises(ValidationError):self.client.install(NEW,self.library)
        self.assertEqual(self.library.path.read_bytes(),before)
    def test_dcc_mismatch_no_write(self):
        self.client.refresh()
        from dataclasses import replace
        self.client.entries[OLD]=replace(self.client.entries[OLD],dcc="blender")
        with self.assertRaises(ValidationError):self.client.install(OLD,self.library)
        self.assertFalse(self.library.path.exists())
    def test_index_bad_shape(self):
        raw=json.loads((ROOT/"index.json").read_bytes());raw["entries"][0]["dcc"]=[]
        with self.assertRaises(ValidationError):parse_index(raw)
        raw=json.loads((ROOT/"index.json").read_bytes());raw["entries"].append(raw["entries"][0])
        with self.assertRaises(ValidationError):parse_index(raw)
    def test_maya_blender_composite_rejection(self):
        self.client.refresh();installed=self.client.install(BLENDER,self.library)
        r=Registry(installed);step=r.instance(BLENDER)
        wf=Workflow.parse(dict(schema=1,name="Blender",steps=[step.document()],composites=installed))
        require_host(wf,"blender")
        with self.assertRaises(ValueError):require_host(wf,"maya")
    def test_cas_and_retention(self):
        self.client.refresh();self.client.install(OLD,self.library)
        writer=ModuleLibrary(self.library.directory);old=writer.load()
        self.client.install(NEW,self.library)
        with self.assertRaises(RuntimeError):writer.save(old)
        writer.load()
        with self.assertRaises(ValidationError):writer.save(old)

if __name__=="__main__":unittest.main()
