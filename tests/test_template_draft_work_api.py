"""Direct work-copy contracts on real composed Maya/Blender authoring drafts."""
import base64
import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_template_draft import graph, node, ref, rehash
from workflow_studio.authoring.service import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.template_draft_work import TemplateDraftWork, MAX_WORK_HISTORY
from workflow_studio.authoring.template_draft_work_store import TemplateDraftWorkStore
from workflow_studio.model import Registry, ValidationError
from workflow_studio.runtime.task_profile import _bytes, _replace
from workflow_studio.graph_composite import compose_graph

WORK_STORE = "workflow_studio.authoring.template_draft_work_store"
MAYA = ["abc","hair-fbx","csv","fbx","selection-fbx"]
BLENDER = ["abc","fbx"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def op(row,value):
    return dict(kind="set-step-default",stepId=row["stepId"],field=row["field"],value=value)


class TemplateDraftWorkTests(unittest.TestCase):
    def seed(self,host="maya",bound=False,nested=False,invalid_camera=False):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.api=GraphAuthoring(self.root,module_directory=self.root/"installed")
        self.workspace=host+"-blank"
        self.workflow=self.root/self.workspace/"workspace.json"
        self.workflow.parent.mkdir()
        registry=Registry()
        names=MAYA if host=="maya" else BLENDER
        nodes=[node(registry,"export_"+name,"builtin."+host+".export."+name+"@1.0.0") for name in names]
        nodes.extend([node(registry,"camera","builtin."+host+".capture.camera-preview@1.0.0",
                           {"mp4":host=="maya" and not bound,"width":1279 if invalid_camera else 1280}),
                      node(registry,"output","builtin.context.output@1.0.0",{"directory":"PRIVATE_PATH_ONLY"}),
                      node(registry,"frames","builtin."+host+".context.frames@1.0.0"),
                      node(registry,"source","builtin."+host+".scene.source@1.0.0")])
        primitive=graph(nodes)
        self.workflow.write_bytes(_bytes(dict(schema=1,graph=primitive.document(),executables={},pending=None)))
        start=self.dispatch("load",workspace=self.workspace)
        composed=self.dispatch("compose",workspace=self.workspace,revision=start["revision"],ids=[n["id"] for n in nodes],name="Template")
        manifest=composed["graph"]["composites"][-1]
        if bound:
            # Real Registry-valid shared formal binding. The plain step mp4
            # is false, yet actual definition default projection is true.
            manifest=copy.deepcopy(manifest)
            camera=next(s for s in manifest["steps"] if ".capture.camera-preview@" in s["ref"])
            fbx=next(s for s in manifest["steps"] if ".export.fbx@" in s["ref"])
            for key,step,field,default in [("shared_mp4",camera,"mp4",True),("shared_zip",fbx,"zip",False)]:
                manifest["parameters"].append(dict(key=key,kind="boolean",label=key,default=default,description="",parameterize=False))
                manifest["bindings"].append(dict(parameter=key,step_id=step["id"],field=field))
            rehash(manifest)
            reg=Registry([manifest])
            value=graph([node(reg,"owner",ref(manifest))],[manifest])
            if nested:
                # Only a direct primitive remains eligible; the nested
                # composite and all its bound/default fields are read-only.
                value=graph([node(reg,"owner",ref(manifest)),node(reg,"standalone","builtin."+host+".export.abc@1.0.0")],[manifest])
                outer,value=compose_graph(value,{"owner","standalone"},"Outer")
                manifest=outer
            self.workflow.write_bytes(_bytes(dict(schema=1,graph=value.document(),executables={},pending=None)))
            composed=self.dispatch("load",workspace=self.workspace)
        owner=next(n for n in composed["graph"]["nodes"] if n["ref"]==ref(manifest))
        self.manifest=manifest
        capture=self.dispatch("template-draft-create",workspace=self.workspace,revision=composed["revision"],
            path=[owner["id"]],ref=ref(manifest),sha256=manifest["sha256"],indexRevision="new")
        self.entry=capture["entry"]
        self.base=base64.b64decode(capture["snapshot_base64"],validate=True)
        self.index=self.root/"module_drafts"/"index.json"
        self.snapshot=self.root/"module_drafts"/"snapshots"/self.entry["id"]/"draft.json"
        self.workdir=self.root/"module_drafts"/"workspaces"/self.entry["id"]
        self.disk=self.workdir/"state.json"
        self.outside={path:path.read_bytes() for path in (self.workflow,self.index,self.snapshot)}

    def dispatch(self,action,**extra):
        return self.api.dispatch(dict(api=1,action=action,**extra))

    def load(self):
        return self.dispatch("template-draft-work-load",id=self.entry["id"],snapshotSha256=self.entry["snapshot_sha256"])

    def edit(self,revision,operation):
        return self.dispatch("template-draft-work-edit",id=self.entry["id"],snapshotSha256=self.entry["snapshot_sha256"],
                             revision=revision,operation=operation)

    def unchanged(self):
        for path,data in self.outside.items():self.assertEqual(path.read_bytes(),data)
        self.assertFalse((self.root/"installed").exists())

    def state(self,result):
        self.assertEqual(result["id"],self.entry["id"])
        self.assertEqual(result["snapshotSha256"],self.entry["snapshot_sha256"])
        if result["revision"]=="new":
            self.assertIsNone(result["working_base64"]);self.assertFalse(self.disk.exists())
            return None
        raw=base64.b64decode(result["working_base64"],validate=True)
        self.assertEqual(raw,self.disk.read_bytes())
        self.assertEqual("stored:"+sha(raw),result["revision"])
        value=json.loads(raw)
        self.assertEqual(set(value),{"schema","base","generation","overrides","undo","redo"})
        self.assertEqual(value["base"],dict(id=self.entry["id"],snapshot_sha256=self.entry["snapshot_sha256"]))
        return value

    def test_real_both_hosts_exact_eligibility_and_history_raw(self):
        for host,expected in [("maya",8),("blender",5)]:
            with self.subTest(host=host):
                self.seed(host)
                fresh=self.load()
                self.assertEqual(set(fresh),{"api","id","snapshotSha256","revision","working_base64","eligible"})
                self.assertIsNone(self.state(fresh))
                self.assertFalse(self.workdir.exists())
                rows=fresh["eligible"]
                self.assertEqual(len(rows),expected)
                self.assertEqual(rows,sorted(rows,key=lambda row:(row["stepId"],row["field"])))
                self.assertTrue(all(set(row)=={"stepId","ref","field","kind","baseValue","min","max","even"} for row in rows))
                zips=[row for row in rows if row["field"]=="zip"]
                self.assertEqual(len(zips),len(MAYA if host=="maya" else BLENDER))
                self.assertTrue(all(row["kind"]=="boolean" and row["baseValue"] is False and row["min"] is None
                                    and row["max"] is None and row["even"] is False for row in zips))
                camera={row["field"]:row for row in rows if row["kind"]=="integer"}
                self.assertEqual([camera[k]["min"] for k in ("width","height","fps")],[64,64,0])
                self.assertEqual([camera[k]["max"] for k in ("width","height","fps")],[1920,1080,240])
                self.assertEqual(camera["width"]["even"],host=="maya")
                self.assertEqual(camera["height"]["even"],host=="maya")
                self.assertFalse(camera["fps"]["even"])
                noop=self.edit("new",op(zips[0],False))
                self.assertEqual(noop,dict(fresh,status="unchanged"))
                self.assertFalse(self.workdir.exists())
                with self.assertRaises(ValidationError):self.edit("new",{"kind":"undo"})
                self.assertFalse(self.workdir.exists())
                saved=self.edit("new",op(zips[0],True))
                first=self.state(saved)
                self.assertEqual(saved["status"],"saved")
                self.assertEqual(first["overrides"],[op(zips[0],True)])
                self.assertEqual(first["undo"],[[]]);self.assertEqual(first["redo"],[])
                self.assertRegex(first["generation"],r"^[a-f0-9]{32}$")
                self.assertEqual(self.edit(saved["revision"],op(zips[0],True)),dict(saved,status="unchanged"))
                undone=self.edit(saved["revision"],{"kind":"undo"})
                second=self.state(undone)
                self.assertEqual(second["overrides"],[]);self.assertEqual(second["redo"],[first["overrides"]])
                self.assertNotEqual(first["generation"],second["generation"])
                self.assertNotEqual(undone["revision"],"new")
                with self.assertRaises(RevisionConflict):self.edit(saved["revision"],{"kind":"redo"})
                redone=self.edit(undone["revision"],{"kind":"redo"})
                third=self.state(redone)
                self.assertEqual(third["overrides"],first["overrides"])
                self.assertNotEqual(first["generation"],third["generation"])
                self.assertNotEqual(saved["revision"],redone["revision"])
                restarted=GraphAuthoring(self.root)
                self.assertEqual(restarted.dispatch(dict(api=1,action="template-draft-work-load",
                    id=self.entry["id"],snapshotSha256=self.entry["snapshot_sha256"])),
                    {k:v for k,v in redone.items() if k!="status"})
                self.unchanged()

    def test_bound_projection_odd_private_nested_and_invalid_original(self):
        self.seed(bound=True)
        rows=self.load()["eligible"]
        self.assertFalse(any(row["ref"].endswith(".export.fbx@1.0.0") and row["field"]=="zip" for row in rows))
        width=next(row for row in rows if row["field"]=="width")
        self.assertTrue(width["even"],"effective formal MP4 default is true")
        z=next(row for row in rows if row["field"]=="zip")
        camera=next(s for s in self.manifest["steps"] if ".capture.camera-preview@" in s["ref"])
        output=next(s for s in self.manifest["steps"] if s["ref"]=="builtin.context.output@1.0.0")
        for bad in [op(width,1279),op(width,True),op(width,63),op(width,1921),op(z,1),
                    dict(kind="set-step-default",stepId=camera["id"],field="mp4",value=False),
                    dict(kind="set-step-default",stepId=output["id"],field="directory",value="else"),
                    dict(op(z,True),extra=True)]:
            with self.assertRaises(ValidationError):self.edit("new",bad)
        self.assertFalse(self.workdir.exists())
        saved=self.edit("new",op(width,1400));self.assertEqual(self.state(saved)["overrides"],[op(width,1400)])
        self.unchanged()
        self.seed(bound=True,nested=True)
        rows=self.load()["eligible"]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["ref"],"builtin.maya.export.abc@1.0.0")
        self.unchanged()
        self.seed(invalid_camera=True)
        with self.assertRaises(ValidationError):self.load()
        self.assertFalse(self.workdir.exists())
        self.unchanged()

    def test_strict_state_history_and_bounded_cap(self):
        self.seed()
        row=next(x for x in self.load()["eligible"] if x["field"]=="zip")
        model=TemplateDraftWork(self.entry,self.base)
        active=[op(row,True)]
        history=[active if i%2 else [] for i in range(MAX_WORK_HISTORY)]
        value=dict(schema=1,base=model.base,generation="a"*32,overrides=[],undo=history,redo=[])
        self.assertEqual(model.validate(value),value)
        width=next(x for x in model.eligible if x["field"]=="width")
        for mutation in [lambda v:v.update(schema=True),lambda v:v["base"].update(snapshot_sha256="0"*64),
                         lambda v:v.update(generation="g"*32),lambda v:v["undo"].append([]),
                         lambda v:v.update(undo=[[]]),lambda v:v.update(undo=[[op(width,1279)]]),
                         lambda v:v.update(undo=[[op(row,False)]]),lambda v:v.update(undo=[[op(row,True),op(row,True)]]),
                         lambda v:v.update(undo=[[op(row,1)]])]:
            bad=copy.deepcopy(value);mutation(bad)
            with self.assertRaises(ValidationError):model.validate(bad)
        self.workdir.mkdir(parents=True);self.disk.write_bytes(_bytes(value)+b" ")
        stored=self.load();self.assertEqual(self.state(stored),value)
        self.assertEqual(base64.b64decode(stored["working_base64"]),self.disk.read_bytes())
        changed=self.edit(stored["revision"],op(row,True))
        new=self.state(changed)
        self.assertEqual(len(new["undo"]),MAX_WORK_HISTORY)
        self.assertEqual(new["overrides"],active)
        self.unchanged()

    def test_actual_write_failure_and_noop_race_fail_closed(self):
        self.seed()
        row=next(x for x in self.load()["eligible"] if x["field"]=="zip")
        with patch(WORK_STORE+"._replace",side_effect=OSError("before")):
            with self.assertRaises(RuntimeError):self.edit("new",op(row,True))
        self.assertFalse(self.disk.exists())
        calls=[]
        def after(path,data):
            _replace(path,data);calls.append("committed")
            raise OSError("lost receipt")
        with patch(WORK_STORE+"._replace",side_effect=after):
            with self.assertRaises(RuntimeError):self.edit("new",op(row,True))
        self.assertEqual(calls,["committed"])
        saved=self.load();self.assertEqual(self.state(saved)["overrides"],[op(row,True)])
        with self.assertRaises(RevisionConflict):self.edit("new",op(row,True))
        old=self.disk.read_bytes()
        real=TemplateDraftWorkStore._confirm_base
        def changed(store,entry,data):
            real(store,entry,data)
            self.disk.write_bytes(old+b" ")
        with patch.object(TemplateDraftWorkStore,"_confirm_base",changed),patch(WORK_STORE+"._replace") as replace:
            with self.assertRaises(RevisionConflict):self.edit(saved["revision"],op(row,True))
            replace.assert_not_called()
        self.assertEqual(self.disk.read_bytes(),old+b" ")
        self.unchanged()

    def test_nonregular_identity_exact_shapes_and_zero_work_writes(self):
        self.seed()
        row=next(x for x in self.load()["eligible"] if x["field"]=="zip")
        for action,kwargs in [("template-draft-work-load",{"extra":True}),
            ("template-draft-work-load",{"id":"../outside"}),
            ("template-draft-work-edit",{"revision":True,"operation":op(row,True)}),
            ("template-draft-work-edit",{"revision":"new","operation":{"kind":"publish"}})]:
            req=dict(id=self.entry["id"],snapshotSha256=self.entry["snapshot_sha256"]);req.update(kwargs)
            with self.assertRaises(ValidationError):self.dispatch(action,**req)
        self.assertFalse(self.workdir.exists())
        saved=self.edit("new",op(row,True))
        twin=self.root/"outside-hardlink"
        try:os.link(self.disk,twin)
        except OSError:self.skipTest("filesystem does not support hard links")
        with self.assertRaises(ValidationError):self.load()
        with self.assertRaises(ValidationError):self.edit(saved["revision"],op(row,False))
        self.assertEqual(self.disk.read_bytes(),twin.read_bytes())
        self.unchanged()
