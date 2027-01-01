"""Explicit immutable module copy and independent proof through real authoring."""
import base64
import copy
import hashlib
import json
import re
import threading
import unittest
from urllib.request import Request, urlopen
from unittest.mock import patch

import test_template_draft_work_api as work_fixture
from test_template_draft import graph, node, ref
from workflow_studio.authoring.service import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.template_draft_work_store import TemplateDraftWorkStore
from workflow_studio.catalog import canonical, digest
from workflow_studio.graph_composite import compose_graph
from workflow_studio.model import Composite, Registry, ValidationError
from workflow_studio.module_paths import manifest_path
from workflow_studio.runtime.task_profile import _bytes, _replace
from workflow_studio.storage import ModuleLibrary, _module_lock
from launch_web_studio import server_for

SAVE="template-draft-work-save-module"
PROOF="template-draft-work-module-proof"
MODULE="workflow_studio.authoring.template_draft_module"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class TemplateDraftModuleAPITests(unittest.TestCase):
    def seed(self,host="maya",nested=False):
        fixture=work_fixture.TemplateDraftWorkTests()
        self.addCleanup(fixture.doCleanups)
        fixture.seed(host,bound=nested,nested=nested)
        self.fixture=fixture
        self.api=fixture.api
        self.directory=fixture.root/"installed"
        self.library=ModuleLibrary(self.directory)
        self.index=self.library.path
        row=next(r for r in fixture.load()["eligible"] if r["field"]=="zip")
        self.row=row
        self.working=fixture.edit("new",work_fixture.op(row,True))
        self.overrides=fixture.state(self.working)["overrides"]
        self.frozen=dict(id=fixture.entry["id"],snapshotSha256=fixture.entry["snapshot_sha256"])
        self.original=json.loads(fixture.base)
        self.before={p:p.read_bytes() for p in (fixture.workflow,fixture.index,fixture.snapshot,fixture.disk)}

    def call(self,action,**kwargs):
        return self.api.dispatch(dict(api=1,action=action,**self.frozen,**kwargs))

    def save(self,revision=None):
        return self.call(SAVE,revision=revision or self.working["revision"])

    def proof(self,overrides=None):
        return self.call(PROOF,overrides=self.overrides if overrides is None else overrides)

    def unchanged(self,work=True):
        for path,raw in self.before.items():
            if work or path!=self.fixture.disk:
                self.assertEqual(path.read_bytes(),raw)

    def expected(self,overrides=None):
        overrides=self.overrides if overrides is None else overrides
        hash_=digest(dict(domain="template-work-module-v1",**self.frozen,overrides=overrides))
        raw=copy.deepcopy(self.original["definition"])
        raw["module_id"]="local.graph."+hash_;raw["version"]="1.0.0"
        suffix=" · 副本 "+hash_[:8]
        raw["name"]=raw["name"][:100-len(suffix)]+suffix
        steps={s["id"]:s for s in raw["steps"]}
        for op in overrides:steps[op["stepId"]]["params"][op["field"]]=op["value"]
        raw["sha256"]=digest({k:v for k,v in raw.items() if k!="sha256"})
        return raw

    def receipt(self,result,status,overrides=None):
        target=self.expected(overrides)
        self.assertEqual(result["status"],status)
        self.assertEqual((result["ref"],result["sha256"]),(ref(target),target["sha256"]))
        self.assertEqual({k:result[k] for k in self.frozen},self.frozen)
        if result["indexRevision"]=="new":
            self.assertIsNone(result["index_base64"]);self.assertFalse(self.index.exists())
            self.assertEqual(result["closure"],[])
            return []
        index_raw=base64.b64decode(result["index_base64"],validate=True)
        self.assertEqual(index_raw,self.index.read_bytes())
        self.assertEqual(result["indexRevision"],"stored:"+sha(index_raw))
        index=json.loads(index_raw)
        by_ref={e["ref"]:e for e in index["entries"]}
        if status=="not-found":
            self.assertNotIn(ref(target),by_ref);self.assertEqual(result["closure"],[])
            return index["entries"]
        closure=sorted([target]+self.original["dependencies"],key=ref)
        self.assertEqual([r["ref"] for r in result["closure"]],[ref(m) for m in closure])
        for row,manifest in zip(result["closure"],closure):
            self.assertEqual(set(row),{"ref","sha256","dcc","body_base64"})
            record={k:v for k,v in row.items() if k!="body_base64"}
            self.assertEqual(record,by_ref[row["ref"]])
            raw=base64.b64decode(row["body_base64"],validate=True)
            installed=manifest_path(self.library.root,row["dcc"],row["ref"]).read_bytes()
            self.assertEqual(raw,canonical(json.loads(installed.decode("utf-8-sig"))))
            self.assertEqual(json.loads(raw),manifest)
            self.assertEqual(Composite.parse(json.loads(raw)).sha256,row["sha256"])
        return index["entries"]

    def test_real_both_hosts_explicit_save_then_existing_add_installed(self):
        for host in ("maya","blender"):
            with self.subTest(host=host):
                self.seed(host)
                not_found=self.proof()
                self.assertEqual(set(not_found),{"api","id","snapshotSha256","ref","sha256","status","indexRevision","index_base64","closure"})
                self.receipt(not_found,"not-found")
                self.assertFalse(self.directory.exists())
                result=self.save()
                self.assertEqual(set(result),{"api","id","snapshotSha256","revision","ref","sha256","status",
                                              "added","indexRevision","index_base64","closure"})
                self.assertEqual(result["revision"],self.working["revision"])
                self.assertEqual(result["added"],1)
                self.receipt(result,"saved")
                self.unchanged()
                self.assertEqual(self.save(),dict(result,status="already-saved",added=0))
                proof=self.proof();self.receipt(proof,"available")
                self.assertEqual(proof["closure"],result["closure"])
                # Saving is not adding a node. Only the existing explicit
                # add-installed action modifies the chosen other workflow.
                other=host+"-fbx"
                old=self.api.dispatch(dict(api=1,action="load",workspace=other))
                catalog=self.api.dispatch(dict(api=1,action="catalog",workspace=other,revision=old["revision"]))
                self.assertTrue(any(m["ref"]==result["ref"] and m["sha256"]==result["sha256"] for m in catalog["modules"]))
                next_state=self.api.dispatch(dict(api=1,action="edit",workspace=other,revision=old["revision"],
                    operations=[dict(kind="add-installed",id="derived",ref=result["ref"],sha256=result["sha256"],params={},x=15,y=30)]))
                self.assertTrue(any(n["id"]=="derived" and n["ref"]==result["ref"] for n in next_state["graph"]["nodes"]))
                self.unchanged()

    def test_nested_existing_prefix_and_actual_preexisting_body(self):
        self.seed(nested=True)
        deps=self.original["dependencies"]
        self.assertTrue(deps)
        leaf=graph([node(Registry(),"leaf","builtin.context.output@1.0.0")])
        unrelated,_=compose_graph(leaf,{"leaf"},"Existing")
        library=ModuleLibrary(self.directory);library.load();library.save([unrelated]+deps)
        original_index=json.loads(self.index.read_bytes())
        dependency=next(row for row in original_index["entries"] if row["ref"]==ref(deps[0]))
        body_path=manifest_path(library.root,dependency["dcc"],dependency["ref"])
        # A legitimate older indexed body with BOM/formatting remains
        # byte-identical on disk; proof carries Python canonical content.
        original_body=b"\xef\xbb\xbf"+body_path.read_bytes()+b" "
        body_path.write_bytes(original_body)
        result=self.save()
        self.assertEqual(result["added"],1)
        entries=self.receipt(result,"saved")
        self.assertEqual(entries[:len(original_index["entries"])],original_index["entries"])
        self.assertEqual(body_path.read_bytes(),original_body)
        self.assertEqual(base64.b64decode(next(r["body_base64"] for r in result["closure"] if r["ref"]==dependency["ref"])),
                         canonical(json.loads(original_body.decode("utf-8-sig"))))
        self.unchanged()

    def test_frozen_proof_independent_of_later_work_and_stale_save_rejected(self):
        self.seed()
        saved=self.save();self.receipt(saved,"saved")
        old_work=self.working["revision"]
        self.fixture.edit(old_work,work_fixture.op(self.row,False))
        with self.assertRaises(RevisionConflict):self.save(old_work)
        empty=self.fixture.load()
        with self.assertRaises(ValidationError):self.save(empty["revision"])
        # Even a missing current state file is irrelevant to the separately
        # frozen proof. Do not inspect the state file during proof.
        with patch("workflow_studio.authoring.template_draft_work_store.TemplateDraftWorkStore._read",
                   side_effect=AssertionError("proof must not read work state")):
            self.receipt(self.proof(),"available")
        self.unchanged(work=False)

    def test_legacy_only_zero_writes_existing_migrated_prefix_preserved(self):
        self.seed()
        leaf=graph([node(Registry(),"leaf","builtin.context.output@1.0.0")])
        old,_=compose_graph(leaf,{"leaf"},"Legacy")
        self.directory.mkdir()
        legacy=self.directory/"modules.json"
        legacy_raw=_bytes(dict(schema=1,modules=[old]))
        legacy.write_bytes(legacy_raw)
        for call in (self.save,self.proof):
            with self.assertRaises(ValidationError):call()
            self.assertFalse(self.index.exists())
            self.assertFalse((self.directory/".modules.lock").exists())
        self.assertEqual(legacy.read_bytes(),legacy_raw)
        # Only the already-existing explicit module center path migrates.
        library=ModuleLibrary(self.directory);manifests=library.load();library.save(manifests)
        initial=json.loads(self.index.read_bytes())
        backup=library._legacy_backup_path(initial["legacy_sha256"])
        backup_raw=backup.read_bytes()
        result=self.save();entries=self.receipt(result,"saved")
        self.assertEqual(entries[:len(initial["entries"])],initial["entries"])
        self.assertEqual(legacy.read_bytes(),legacy_raw)
        self.assertEqual(backup.read_bytes(),backup_raw)
        self.unchanged()

    def test_actual_precommit_orphan_and_lost_ack_no_replay(self):
        self.seed()
        expected=self.expected()
        calls=[]
        def before(path,data):
            calls.append("before");raise OSError("precommit failure")
        with patch(MODULE+"._replace",side_effect=before):
            with self.assertRaises(RuntimeError):self.save()
        self.assertEqual(calls,["before"])
        self.assertFalse(self.index.exists())
        self.receipt(self.proof(),"not-found")
        orphan=manifest_path(self.library.root,"maya",ref(expected))
        immutable=orphan.read_bytes();inode=orphan.stat().st_ino
        def after(path,data):
            _replace(path,data);calls.append("after");raise OSError("lost receipt")
        with patch(MODULE+"._replace",side_effect=after):
            with self.assertRaises(RuntimeError):self.save()
        self.assertEqual(calls,["before","after"])
        self.receipt(self.proof(),"available")
        self.assertEqual(orphan.read_bytes(),immutable)
        self.assertEqual(orphan.stat().st_ino,inode)
        committed=self.index.read_bytes()
        self.assertEqual(self.save()["status"],"already-saved")
        self.assertEqual(self.index.read_bytes(),committed)
        self.unchanged()

    def test_actual_http_entry_and_shape_lock_rejection(self):
        self.seed()
        self.directory.mkdir()
        with _module_lock(self.directory):
            with self.assertRaises(RevisionConflict):self.save()
        self.assertFalse(self.index.exists())
        with self.assertRaises(ValidationError):self.call(SAVE,revision=self.working["revision"],overrides=self.overrides)
        with self.assertRaises(ValidationError):self.proof([])
        static=self.fixture.root/"static";static.mkdir()
        (static/"index.html").write_text("<html><head></head><body>QA</body></html>",encoding="utf8")
        with server_for(static,self.fixture.root,module_directory=self.directory) as server:
            thread=threading.Thread(target=server.serve_forever,args=(.025,),daemon=True);thread.start()
            try:
                origin="http://127.0.0.1:%d"%server.server_port
                with urlopen(origin+"/",timeout=5) as response:
                    token=re.search(rb'name="studio-session" content="([0-9a-f]{64})"',response.read())[1].decode()
                def post(action,**extra):
                    request=Request(origin+"/api/authoring",data=json.dumps(dict(api=1,action=action,**self.frozen,**extra)).encode(),
                        headers={"Origin":origin,"X-Studio-Session":token,"Content-Type":"application/json"})
                    with urlopen(request,timeout=10) as response:
                        raw=response.read();self.assertEqual(response.status,200)
                        self.assertLessEqual(len(raw),2*1024*1024)
                        return json.loads(raw)
                self.receipt(post(SAVE,revision=self.working["revision"]),"saved")
                self.receipt(post(PROOF,overrides=self.overrides),"available")
            finally:
                server.shutdown();thread.join(5)
        self.unchanged()

    def test_same_index_changed_actual_manifest_never_positive_proof_or_duplicate_ack(self):
        self.seed(nested=True)
        saved=self.save();self.receipt(saved,"saved")
        # Change a dependency behind an unchanged valid index while the
        # captured source is being reconfirmed. Even equivalent whitespace
        # is a changed raw body; the old proof must not be returned.
        dependency=next(row for row in saved["closure"] if row["ref"]!=saved["ref"])
        path=manifest_path(self.library.root,dependency["dcc"],dependency["ref"])
        raw=path.read_bytes();index=self.index.read_bytes()
        real_base=TemplateDraftWorkStore._confirm_base
        def mutate_proof(store,entry,data):
            real_base(store,entry,data);path.write_bytes(raw+b" ")
        with patch.object(TemplateDraftWorkStore,"_confirm_base",mutate_proof):
            with self.assertRaises(RevisionConflict):self.proof()
        self.assertEqual(self.index.read_bytes(),index)
        self.assertEqual(path.read_bytes(),raw+b" ")
        path.write_bytes(raw)
        real_raw=TemplateDraftWorkStore._confirm_raw
        calls=[]
        def mutate_duplicate(store,ident,data):
            result=real_raw(store,ident,data);calls.append("confirm")
            if len(calls)==3:path.write_bytes(raw+b" ")
            return result
        with patch.object(TemplateDraftWorkStore,"_confirm_raw",mutate_duplicate),patch(MODULE+"._replace") as replace:
            with self.assertRaises(RevisionConflict):self.save()
            replace.assert_not_called()
        self.assertEqual(len(calls),3)
        self.assertEqual(self.index.read_bytes(),index)
        self.assertEqual(path.read_bytes(),raw+b" ")
        path.write_bytes(raw)
        self.receipt(self.proof(),"available")
        self.unchanged()

    def test_stage_mutated_before_commit_keeps_old_index_and_postcommit_unknown(self):
        self.seed()
        expected=self.expected()
        path=manifest_path(self.library.root,"maya",ref(expected))
        real_raw=TemplateDraftWorkStore._confirm_raw
        calls=[]
        def mutate_stage(store,ident,data):
            result=real_raw(store,ident,data);calls.append("confirm")
            if len(calls)==3:
                self.assertTrue(path.is_file())
                path.write_bytes(path.read_bytes()+b" ")
            return result
        with patch.object(TemplateDraftWorkStore,"_confirm_raw",mutate_stage),patch(MODULE+"._replace") as replace:
            with self.assertRaises(RevisionConflict):self.save()
            replace.assert_not_called()
        self.assertEqual(len(calls),3)
        self.assertFalse(self.index.exists())
        orphan=path.read_bytes()
        self.receipt(self.proof(),"not-found")
        self.assertEqual(path.read_bytes(),orphan)
        with self.assertRaises(ValidationError):self.save()
        # Independent fresh draft: after the atomic index commit, a changed
        # body during final work confirmation is unknown, never success or
        # automatic replay. A later exact read can report the stable result.
        self.seed()
        expected=self.expected();path=manifest_path(self.library.root,"maya",ref(expected))
        calls.clear()
        def mutate_committed(store,ident,data):
            result=real_raw(store,ident,data);calls.append("confirm")
            if len(calls)==4:
                self.assertTrue(self.index.is_file())
                path.write_bytes(path.read_bytes()+b" ")
            return result
        with patch.object(TemplateDraftWorkStore,"_confirm_raw",mutate_committed):
            with self.assertRaises(RevisionConflict):self.save()
        self.assertEqual(len(calls),4)
        self.assertTrue(self.index.is_file())
        index=self.index.read_bytes()
        self.receipt(self.proof(),"available")
        self.assertEqual(self.index.read_bytes(),index)
        self.unchanged()
