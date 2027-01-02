"""Actual GraphAuthoring source, frozen work, installed copy and one graph CAS."""
import copy
import hashlib
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_template_draft_work_api as fixture_module
from test_template_draft import graph, node, ref, rehash
from workflow_studio.authoring.service import RevisionConflict, prepare_template_replacement
from workflow_studio.authoring.template_draft_module import (
    derive_local_module,
)
from workflow_studio.authoring.template_draft_work_store import TemplateDraftWorkStore
from workflow_studio.catalog import digest
from workflow_studio.graph_storage import GraphStore
from workflow_studio.model import Registry, ValidationError
from workflow_studio.runtime.task_profile import _bytes

PREVIEW = "template-draft-work-replace-preview"
REPLACE = "template-draft-work-replace-instance"
PROOF = "template-draft-work-replace-proof"


class TemplateDraftReplaceTests(unittest.TestCase):
    def seed(self,host="maya",nested=True,save=True):
        self.fixture = f = fixture_module.TemplateDraftWorkTests()
        self.addCleanup(f.doCleanups)
        f.seed(host,bound=nested,nested=nested)
        self.owner=f.entry["origin"]["path"][0]
        self.work=f.edit("new",fixture_module.op(next(r for r in f.load()["eligible"] if r["field"]=="zip"),True))
        self.overrides=f.state(self.work)["overrides"]
        self.ident=dict(id=f.entry["id"],snapshotSha256=f.entry["snapshot_sha256"])
        self.proof=None
        self.transition=None
        if save:
            self.proof=f.dispatch("template-draft-work-save-module",**self.ident,revision=self.work["revision"])
        else:
            entry,data,model=TemplateDraftWorkStore(f.root/"module_drafts")._base(**dict(ident=self.ident["id"],snapshot_sha256=self.ident["snapshotSha256"]))
            target=derive_local_module(model,self.overrides)
            self.proof=dict(ref=target.ref,sha256=target.sha256)
        self.state=f.dispatch("load",workspace=f.workspace)
        return self.state

    def request(self,**extra):
        return dict(dict(workspace=self.fixture.workspace,revision=self.state["revision"],**self.ident,
                         workRevision=self.work["revision"],overrides=self.overrides,nodeId=self.owner,
                         ref=self.proof["ref"],sha256=self.proof["sha256"]),**extra)

    def call(self,action,**extra):
        if action!=PREVIEW:
            extra.setdefault("transitionSha256",self.transition or "a"*64)
        result=self.fixture.dispatch(action,**self.request(**extra))
        if action==PREVIEW:self.transition=result["transitionSha256"]
        return result

    def edit(self,*operations):
        self.state=self.fixture.dispatch("edit",workspace=self.fixture.workspace,revision=self.state["revision"],operations=list(operations))

    def layout(self,operation):
        self.state=self.fixture.dispatch("layout",workspace=self.fixture.workspace,revision=self.state["revision"],operation=operation)

    def tree(self,include_graph=True):
        f=self.fixture
        return {p.relative_to(f.root).as_posix():p.read_bytes() for p in f.root.rglob("*")
                if p.is_file() and (include_graph or p!=f.workflow)}

    def test_two_hosts_exact_graph_history_and_actual_receipt(self):
        for host in ("maya","blender"):
            with self.subTest(host=host):
                self.seed(host)
                f=self.fixture
                old_ref=f.entry["origin"]["ref"]
                params=next(n["params"] for n in self.state["graph"]["nodes"] if n["id"]==self.owner)
                directory=next(p["key"] for p in f.manifest["parameters"] if p["kind"]=="directory")
                self.edit(dict(kind="params",id=self.owner,values={directory:"  current/中文 "}))
                if host=="maya":
                    self.edit(dict(kind="add",id="peer",ref=old_ref,params=params,x=123,y=456))
                self.layout(dict(kind="add-group",id="group",title="保持组",nodeIds=[self.owner]))
                self.layout(dict(kind="add-note",id="note",text="保持注释",x=17,y=23))
                # A genuine earlier position receipt must remain retained.
                f.dispatch("gesture-commit",workspace=f.workspace,revision=self.state["revision"],gestureId="1"*32,
                           operation=dict(kind="translate",ids=[self.owner],dx=2,dy=3))
                self.state=f.dispatch("load",workspace=f.workspace)
                before=self.tree()
                old=json.loads(f.workflow.read_bytes())
                preview=self.call(PREVIEW)
                self.assertEqual(self.tree(),before)
                self.assertEqual(preview["revision"],self.state["revision"])
                self.assertEqual(preview["baseRevision"],self.state["revision"])
                expected=copy.deepcopy(self.state["graph"])
                next(n for n in expected["nodes"] if n["id"]==self.owner)["ref"]=self.proof["ref"]
                source_refs={ref(m) for m in expected["composites"]}
                import base64
                for row in self.proof["closure"]:
                    if row["ref"] not in source_refs:
                        expected["composites"].append(json.loads(base64.b64decode(row["body_base64"])))
                self.assertEqual(preview["graph"],expected)
                self.assertEqual(preview["layout"],self.state["layout"])
                self.assertTrue(preview["canUndo"]);self.assertFalse(preview["canRedo"])
                # Before the commit, the same frozen proof is not available.
                with self.assertRaises(RevisionConflict):self.call(PROOF)
                self.assertEqual(self.tree(),before)
                result=self.call(REPLACE)
                self.assertNotEqual(result["revision"],preview["revision"])
                self.assertEqual(dict(result,revision=preview["revision"]),preview)
                self.assertEqual(result["revision"],"stored:"+hashlib.sha256(f.workflow.read_bytes()).hexdigest())
                new=json.loads(f.workflow.read_bytes())
                self.assertEqual(new["undo"][-1],dict(graph=old["graph"],layout=old["layout"]))
                self.assertEqual(new["receipts"],old["receipts"])
                intent=self.request();intent["baseRevision"]=intent.pop("revision")
                actual_digest=digest(dict(domain="template-work-replace-transition-v1",intent=intent,
                    candidate={k:v for k,v in new.items() if k!="generation"}))
                self.assertEqual(actual_digest,self.transition)
                verified=self.call(PROOF)
                self.assertEqual(verified,dict(result,undo=dict(graph=self.state["graph"],layout=self.state["layout"]),
                    workspaceSha256=result["revision"][7:]))
                self.assertEqual(self.tree(False),{name:raw for name,raw in before.items() if name!=f.workflow.relative_to(f.root).as_posix()})
                # Zero implicit replay; both a stale retry and a current retry
                # (owner no longer points to the original) must refuse.
                stored=f.workflow.read_bytes()
                # Authentic current graph, same canUndo/canRedo, but changed
                # raw history/executables is not the frozen exact transition.
                tampered=copy.deepcopy(new);tampered["undo"][-1]["graph"]["name"]="Different undo"
                f.workflow.write_bytes(_bytes(tampered))
                with self.assertRaises(RevisionConflict):self.call(PROOF)
                f.workflow.write_bytes(stored)
                # Later working-draft edit does not erase the embedded copy's
                # exact read-only proof. No library/work write in proof.
                f.edit(self.work["revision"],{"kind":"undo"})
                self.assertEqual(self.call(PROOF),verified)
                with self.assertRaises(RevisionConflict):self.call(REPLACE)
                with self.assertRaises((ValidationError,RevisionConflict)):self.call(REPLACE,revision=result["revision"])
                self.assertEqual(f.workflow.read_bytes(),stored)
                undone=f.dispatch("undo",workspace=f.workspace,revision=result["revision"])
                self.assertEqual(undone["graph"],self.state["graph"])
                redone=f.dispatch("redo",workspace=f.workspace,revision=undone["revision"])
                self.assertEqual(redone["graph"],expected);self.assertEqual(redone["layout"],self.state["layout"])

    def test_refusal_pending_peer_wrong_revision_and_uninstalled(self):
        self.seed(save=False)
        before=self.tree()
        for action in (PREVIEW,REPLACE):
            with self.assertRaises(ValidationError):self.call(action)
            self.assertEqual(self.tree(),before)
        self.seed()
        f=self.fixture
        self.edit(dict(kind="add",id="peer",ref=f.entry["origin"]["ref"],params={},x=2,y=3))
        before=self.tree()
        for props,error in [
            ({"nodeId":"peer"},ValidationError),({"sha256":"a"*64},ValidationError),
            ({"revision":"stored:"+"a"*64},RevisionConflict),({"workRevision":"stored:"+"a"*64},RevisionConflict),
            ({"overrides":[]},ValidationError),({"extra":True},ValidationError),
            ({"workspace":"blender-blank"},RevisionConflict)]:
            with self.subTest(props=props):
                with self.assertRaises(error):self.call(REPLACE,**props)
                self.assertEqual(self.tree(),before)
        doc=json.loads(f.workflow.read_bytes());doc["pending"]=dict(id=self.owner,text="not applied")
        f.workflow.write_bytes(_bytes(doc));self.state=f.dispatch("load",workspace=f.workspace)
        before=self.tree()
        with self.assertRaises(ValidationError):self.call(REPLACE)
        self.assertEqual(self.tree(),before)

    def test_reconfirm_actual_work_change_and_lost_graph_ack(self):
        self.seed()
        f=self.fixture;old=f.workflow.read_bytes()
        def changed_before_lock(*args,**kwargs):
            prepared=prepare_template_replacement(*args,**kwargs)
            f.edit(self.work["revision"],{"kind":"undo"})
            return prepared
        self.call(PREVIEW)
        with patch("workflow_studio.authoring.service.prepare_template_replacement",changed_before_lock):
            with self.assertRaises(RevisionConflict):self.call(REPLACE)
        self.assertEqual(f.workflow.read_bytes(),old)
        self.assertEqual(f.state(f.load())["overrides"],[])
        # Fresh separate project, genuine storage commit followed by loss of
        # acknowledgment. Read the committed state but never send twice.
        self.seed();f=self.fixture;expected=self.call(PREVIEW)
        save=GraphStore.save
        def after_save(store,doc):
            save(store,doc);raise OSError("synthetic response lost after actual commit")
        with patch.object(GraphStore,"save",after_save):
            with self.assertRaises(RuntimeError):self.call(REPLACE)
        actual=f.dispatch("load",workspace=f.workspace)
        self.assertEqual(self.call(PROOF)["revision"],actual["revision"])
        self.assertEqual(actual["graph"],expected["graph"])
        self.assertEqual(actual["layout"],expected["layout"])
        prior=f.dispatch("undo",workspace=f.workspace,revision=actual["revision"])
        self.assertEqual(prior["graph"],self.state["graph"])

    def test_work_mutex_pins_current_revision_across_graph_cas_and_readback(self):
        self.seed()
        f=self.fixture;before=f.disk.read_bytes();expected=self.call(PREVIEW)
        # Separate OS process using the real work-edit dispatch. Both the
        # instant before GraphStore.save and the instant after actual graph
        # commit must refuse the cooperating write; not a mocked lock.
        save=GraphStore.save;attempts=[]
        def separate_work_edit():
            child=subprocess.run([sys.executable,"-B","-c",
                "import json,sys\nfrom workflow_studio.authoring import GraphAuthoring,RevisionConflict\n"
                "api=GraphAuthoring(sys.argv[1],module_directory=sys.argv[2])\n"
                "try: api.dispatch(json.loads(sys.argv[3]))\n"
                "except RevisionConflict: print('blocked')\n"
                "else: print('NOT_BLOCKED')\n",
                str(f.root),str(f.root/"installed"),
                json.dumps(dict(api=1,action="template-draft-work-edit",**self.ident,
                                revision=self.work["revision"],operation={"kind":"undo"}))],
                capture_output=True,text=True,timeout=15,check=True)
            self.assertEqual(child.stdout.strip(),"blocked",child.stderr)
            self.assertEqual(f.disk.read_bytes(),before)
            attempts.append(True)
        def save_with_competitors(store,doc):
            separate_work_edit()
            save(store,doc)
            separate_work_edit()
        with patch.object(GraphStore,"save",save_with_competitors):
            result=self.call(REPLACE)
        self.assertEqual(len(attempts),2)
        self.assertEqual(result["graph"],expected["graph"])
        self.assertEqual(f.disk.read_bytes(),before)
        # The ordinary work edit is now free after graph receipt closes.
        later=f.edit(self.work["revision"],{"kind":"undo"})
        self.assertEqual(f.state(later)["overrides"],[])
        self.assertEqual(f.dispatch("load",workspace=f.workspace)["revision"],result["revision"])

    def test_missing_work_mutex_preview_read_only_and_replace_no_init(self):
        self.seed()
        f=self.fixture
        lock=f.workdir/".modules.lock"
        lock.unlink()
        before=self.tree()
        self.call(PREVIEW)
        self.assertEqual(self.tree(),before)
        with self.assertRaises(ValidationError):self.call(REPLACE)
        self.assertEqual(self.tree(),before)
        self.assertFalse(lock.exists())

    def test_capacity_and_legacy_undo_are_not_silently_discarded(self):
        self.seed(nested=False)
        f=self.fixture
        graph_raw=copy.deepcopy(self.state["graph"])
        owner=next(n for n in graph_raw["nodes"] if n["id"]==self.owner)
        source=next(p["key"] for p in f.manifest["parameters"] if p["kind"]=="source")
        original=owner["params"][source]
        for value in (None,"s"*550000):
            with self.subTest(large=value is not None):
                if value is None:
                    owner["params"].pop(source,None) # legal old omitted default
                else:
                    owner["params"][source]=value
                doc=dict(schema=2,graph=graph_raw,executables={},pending=None,
                         generation="0"*32,undo=[],redo=[])
                f.workflow.write_bytes(_bytes(doc))
                self.state=f.dispatch("load",workspace=f.workspace)
                before=self.tree()
                for action in (PREVIEW,REPLACE):
                    with self.assertRaises(ValidationError):self.call(action)
                    self.assertEqual(self.tree(),before)
                owner["params"][source]=original

    def test_actual_instance_bound_mp4_not_definition_default(self):
        f=fixture_module.TemplateDraftWorkTests();self.addCleanup(f.doCleanups)
        f.seed("blender",bound=True)
        source=copy.deepcopy(f.manifest)
        next(p for p in source["parameters"] if p["key"]=="shared_mp4")["default"]=False
        rehash(source)
        reg=Registry([source])
        value=graph([node(reg,"owner",ref(source),{"shared_mp4":True})],[source])
        f.workflow.write_bytes(_bytes(dict(schema=1,graph=value.document(),executables={},pending=None)))
        state=f.dispatch("load",workspace=f.workspace)
        old_index=f.dispatch("template-draft-list")
        capture=f.dispatch("template-draft-create",workspace=f.workspace,revision=state["revision"],
                           path=["owner"],ref=ref(source),sha256=source["sha256"],indexRevision=old_index["revision"])
        ident=dict(id=capture["entry"]["id"],snapshotSha256=capture["entry"]["snapshot_sha256"])
        work=f.dispatch("template-draft-work-load",**ident)
        row=next(r for r in work["eligible"] if r["field"]=="width")
        self.assertFalse(row["even"])
        edited=f.dispatch("template-draft-work-edit",**ident,revision="new",
                          operation=fixture_module.op(row,1279))
        saved=f.dispatch("template-draft-work-save-module",**ident,revision=edited["revision"])
        request=dict(workspace=f.workspace,revision=state["revision"],**ident,workRevision=edited["revision"],
                     overrides=[fixture_module.op(row,1279)],nodeId="owner",ref=saved["ref"],sha256=saved["sha256"])
        old=f.workflow.read_bytes()
        with self.assertRaisesRegex(ValidationError,"MP4"):f.dispatch(PREVIEW,**request)
        with self.assertRaisesRegex(ValidationError,"MP4"):f.dispatch(REPLACE,**request,transitionSha256="a"*64)
        self.assertEqual(f.workflow.read_bytes(),old)
