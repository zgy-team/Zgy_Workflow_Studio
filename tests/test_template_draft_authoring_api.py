"""Small direct API contracts for exact committed template snapshot bytes."""
import base64
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_template_draft import source_fixture, ref, SENTINEL
from workflow_studio.authoring.service import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.template_draft import restore_template_draft
from workflow_studio.authoring.template_draft_store import TemplateDraftStore
from workflow_studio.model import ValidationError
from workflow_studio.runtime.task_profile import _bytes, _replace

STORE = "workflow_studio.authoring.template_draft_store"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class TemplateDraftAuthoringAPITests(unittest.TestCase):
    def seed(self,host="maya",pending=False):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        self.api=GraphAuthoring(self.root,module_directory=self.root/"installed")
        value,self.outer,self.inner,_=source_fixture(host)
        self.workspace=host+"-blank"
        self.source=self.root/self.workspace/"workspace.json"
        self.source.parent.mkdir()
        self.before=_bytes(dict(schema=1,graph=value.document(),executables={host:SENTINEL},
            pending=dict(id=value.nodes[0].id,text=SENTINEL) if pending else None))
        self.source.write_bytes(self.before)
        self.revision="stored:"+sha(self.before)
        self.home=self.root/"module_drafts"
        self.index=self.home/"index.json"

    def dispatch(self,action,**kwargs):
        return self.api.dispatch(dict(api=1,action=action,**kwargs))

    def create_request(self,index="new",path=None,definition=None):
        definition=definition or self.outer
        return dict(workspace=self.workspace,revision=self.revision,path=path or ["outer_a"],
                    ref=ref(definition),sha256=definition["sha256"],indexRevision=index)

    def snap(self,entry):
        return self.home/"snapshots"/entry["id"]/"draft.json"

    def unchanged(self):
        self.assertEqual(self.source.read_bytes(),self.before)
        self.assertFalse((self.source.parent/".modules.lock").exists())
        self.assertFalse((self.root/"installed").exists())

    def verified_index(self,result):
        if result["revision"]=="new":
            self.assertIsNone(result["index_base64"])
            self.assertEqual(result["entries"],[])
            self.assertFalse(self.index.exists())
            return None
        raw=base64.b64decode(result["index_base64"],validate=True)
        self.assertEqual(base64.b64encode(raw).decode("ascii"),result["index_base64"])
        self.assertEqual(raw,self.index.read_bytes())
        self.assertEqual(result["revision"],"stored:"+sha(raw))
        index=json.loads(raw)
        self.assertEqual(set(index),{"schema","entries"})
        self.assertEqual(index["schema"],1)
        if "entries" in result:
            self.assertEqual(index["entries"],result["entries"])
        if "entry" in result:
            self.assertEqual([row for row in index["entries"] if row["id"]==result["entry"]["id"]],
                             [result["entry"]])
        return raw

    def verified_receipt(self,result):
        if "index_base64" in result:self.verified_index(result)
        entry=result["entry"]
        data=base64.b64decode(result["snapshot_base64"],validate=True)
        self.assertEqual(base64.b64encode(data).decode("ascii"),result["snapshot_base64"])
        self.assertEqual(data,self.snap(entry).read_bytes())
        self.assertEqual(len(data),entry["size"])
        self.assertEqual(sha(data),entry["snapshot_sha256"])
        self.assertNotIn(SENTINEL.encode(),data)
        self.assertEqual(restore_template_draft(data,entry["origin"])["origin"],entry["origin"])
        return data

    def test_three_actions_read_actual_bytes_and_preserve_internal_contract(self):
        for host in ("maya","blender"):
            with self.subTest(host=host):
                self.seed(host)
                empty=self.dispatch("template-draft-list")
                self.assertEqual(empty,dict(api=1,revision="new",entries=[],index_base64=None))
                self.verified_index(empty)
                self.assertFalse(self.home.exists())
                result=self.dispatch("template-draft-create",**self.create_request())
                self.assertEqual(set(result),{"api","revision","entry","status","snapshot_base64","index_base64"})
                self.assertEqual(result["status"],"saved")
                self.assertEqual(result["revision"],"stored:"+sha(self.index.read_bytes()))
                raw=self.verified_receipt(result)
                entry=result["entry"]
                listing=self.dispatch("template-draft-list")
                self.assertEqual(listing,dict(api=1,revision=result["revision"],entries=[entry],
                                             index_base64=result["index_base64"]))
                self.verified_index(listing)
                loaded=self.dispatch("template-draft-load",id=entry["id"],snapshotSha256=entry["snapshot_sha256"])
                self.assertEqual(set(loaded),{"api","entry","snapshot_base64"})
                self.assertEqual(loaded["entry"],entry)
                self.assertEqual(self.verified_receipt(loaded),raw)
                internal=self.api._load_template_draft(entry["id"],entry["snapshot_sha256"])
                self.assertEqual(internal,restore_template_draft(raw,entry["origin"]))
                with self.assertRaises(RevisionConflict):
                    self.dispatch("template-draft-create",**self.create_request())
                duplicate=self.dispatch("template-draft-create",**self.create_request(result["revision"]))
                self.assertEqual(duplicate,dict(result,status="already-saved"))
                receipt=self.api._create_template_draft(self.workspace,self.revision,["outer_a"],
                    ref(self.outer),self.outer["sha256"],result["revision"])
                self.assertEqual(receipt,{k:v for k,v in duplicate.items() if k not in ("api","snapshot_base64","index_base64")})
                self.unchanged()

    def test_exact_shapes_and_validation_refusal_no_store(self):
        self.seed()
        good=self.create_request()
        for action,kwargs in [
            ("template-draft-list",{"workspace":self.workspace}),
            ("template-draft-load",{"id":"0"*64,"snapshotSha256":"0"*64,"path":"outside"}),
            ("template-draft-load",{"id":"../workspace.json","snapshotSha256":"0"*64}),
            ("template-draft-create",dict(good,definition={})),
            ("template-draft-create",{k:v for k,v in good.items() if k!="sha256"}),
            ("template-draft-create",dict(good,sha256="0"*64)),
            ("template-draft-create",dict(good,indexRevision=True)),
            ("template-draft-create",dict(good,revision=True)),
            ("template-draft-create",dict(good,revision=1)),
            ("template-draft-create",dict(good,revision="malformed")),
            ("template-draft-create",dict(good,path=[False])),
            ("template-draft-create",dict(good,path=["missing"])),
            ("template-draft-create",dict(good,workspace="../outside")),
            ("template-draft-delete",{"id":"0"*64}),
            ("template-draft-edit",{"id":"0"*64}),
        ]:
            with self.subTest(action=action,kwargs=kwargs):
                with self.assertRaises(ValidationError):self.dispatch(action,**kwargs)
        with self.assertRaises(RevisionConflict):
            self.dispatch("template-draft-create",**dict(good,revision="stored:"+"0"*64))
        with self.assertRaises(ValidationError):
            self.api.dispatch(dict(api=True,action="template-draft-list"))
        self.assertFalse(self.home.exists())
        self.unchanged()
        self.seed(pending=True)
        with self.assertRaises(ValidationError):
            self.dispatch("template-draft-create",**self.create_request())
        self.assertFalse(self.home.exists())
        self.unchanged()

    def test_read_existing_formatting_bytes_not_reserialized_and_one_selected_read(self):
        self.seed()
        result=self.dispatch("template-draft-create",**self.create_request())
        entry=copy.deepcopy(result["entry"])
        raw=self.snap(entry).read_bytes()
        # A valid previously committed alternate JSON representation. The
        # actual index is the authority; reconstructing JSON would lose bytes.
        padded=b" \n"+raw+b" "
        entry.update(size=len(padded),snapshot_sha256=sha(padded))
        self.snap(entry).write_bytes(padded)
        self.index.write_bytes(_bytes(dict(schema=1,entries=[entry])))
        index_before=self.index.read_bytes()
        real=TemplateDraftStore._read_entry
        reads=[]
        def count(store,record):
            reads.append(record["id"])
            return real(store,record)
        with patch.object(TemplateDraftStore,"_read_entry",count):
            loaded=self.dispatch("template-draft-load",id=entry["id"],snapshotSha256=entry["snapshot_sha256"])
        self.assertEqual(reads,[entry["id"]])
        self.assertEqual(self.verified_receipt(loaded),padded)
        self.assertEqual(loaded["entry"],entry)
        # An explicit creation may never replace an alternate byte snapshot
        # at the same exact origin; it must preserve the authoritative file.
        with self.assertRaises(ValidationError):
            self.dispatch("template-draft-create",**self.create_request("stored:"+sha(index_before)))
        self.assertEqual(self.index.read_bytes(),index_before)
        self.assertEqual(self.snap(entry).read_bytes(),padded)
        self.unchanged()

    def test_commit_followed_by_snapshot_change_no_success_or_replay(self):
        self.seed()
        calls=[]
        def replace_then_change(path,data):
            _replace(path,data)
            committed=json.loads(data)
            entry=committed["entries"][-1]
            snapshot=self.snap(entry)
            snapshot.write_bytes(snapshot.read_bytes()+b" ")
            calls.append("index-committed")
        with patch(STORE+"._replace",side_effect=replace_then_change):
            with self.assertRaises(RevisionConflict):
                self.dispatch("template-draft-create",**self.create_request())
        self.assertEqual(calls,["index-committed"])
        self.assertTrue(self.index.is_file())
        committed=self.index.read_bytes()
        with self.assertRaises(ValidationError):self.dispatch("template-draft-list")
        self.assertEqual(self.index.read_bytes(),committed)
        self.unchanged()

    def test_index_changes_mid_load_or_already_saved_fail_closed_without_replay(self):
        self.seed()
        saved=self.dispatch("template-draft-create",**self.create_request())
        entry=saved["entry"]
        actual=self.index.read_bytes()
        snapshot=self.snap(entry).read_bytes()
        lock=self.home/".modules.lock";lock_before=lock.read_bytes()
        real=TemplateDraftStore._read_entry
        observed=[]
        def read_then_change(store,record):
            result=real(store,record)
            observed.append(record["id"])
            self.index.write_bytes(actual+b" ")
            return result
        # Exact same parsed records but a different raw index revision. Public
        # load must reject rather than return bytes with stale index authority.
        with patch.object(TemplateDraftStore,"_read_entry",read_then_change):
            with self.assertRaises(RevisionConflict):
                self.dispatch("template-draft-load",id=entry["id"],snapshotSha256=entry["snapshot_sha256"])
        self.assertEqual(observed,[entry["id"]])
        self.assertEqual(self.index.read_bytes(),actual+b" ")
        self.assertEqual(self.snap(entry).read_bytes(),snapshot)
        self.assertEqual(lock.read_bytes(),lock_before)
        # Old parsed internal API remains an immutable-by-ID historical read
        # without the new transport-specific post-read index recheck.
        self.index.write_bytes(actual);observed.clear()
        with patch.object(TemplateDraftStore,"_read_entry",read_then_change):
            self.assertEqual(self.api._load_template_draft(entry["id"],entry["snapshot_sha256"]),
                             restore_template_draft(snapshot,entry["origin"]))
        self.assertEqual(observed,[entry["id"]])
        # Already-saved path also cannot acknowledge an older index after a
        # non-cooperating mutation, and must not call the index publisher.
        self.index.write_bytes(actual);observed.clear()
        with patch.object(TemplateDraftStore,"_read_entry",read_then_change), patch(STORE+"._replace") as replace:
            with self.assertRaises(RevisionConflict):
                self.dispatch("template-draft-create",**self.create_request(saved["revision"]))
            replace.assert_not_called()
        self.assertEqual(observed,[entry["id"]])
        self.assertEqual(self.index.read_bytes(),actual+b" ")
        self.assertEqual(self.snap(entry).read_bytes(),snapshot)
        self.assertEqual(lock.read_bytes(),lock_before)
        fresh=self.dispatch("template-draft-list")
        self.assertEqual(fresh["entries"],[entry])
        self.assertEqual(fresh["revision"],"stored:"+sha(actual+b" "))
        self.verified_index(fresh)
        # Public list also refuses a raw-index change during verification,
        # whereas the private legacy list still returns its historical view.
        actual=self.index.read_bytes();observed.clear()
        with patch.object(TemplateDraftStore,"_read_entry",read_then_change):
            with self.assertRaises(RevisionConflict):
                self.dispatch("template-draft-list")
        self.assertEqual(observed,[entry["id"]])
        self.assertEqual(self.snap(entry).read_bytes(),snapshot)
        self.assertEqual(lock.read_bytes(),lock_before)
        self.verified_index(self.dispatch("template-draft-list"))
        self.unchanged()
