"""Internal independent immutable template snapshot persistence."""
import copy
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_template_draft import source_fixture, graph, node, ref
from workflow_studio.authoring.service import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.template_draft import serialize_template_draft
from workflow_studio.authoring.template_draft_store import (
    TemplateDraftStore, TemplateDraftConflict, MAX_TEMPLATE_DRAFT_INDEX_BYTES,
    MAX_TEMPLATE_DRAFTS,
)
from workflow_studio.catalog import canonical
from workflow_studio.model import Registry, ValidationError
from workflow_studio.runtime.task_profile import _bytes, _replace
from workflow_studio.graph_composite import compose_graph

MODULE = "workflow_studio.authoring.template_draft_store"


def digest(data):
    return hashlib.sha256(data).hexdigest()


class TemplateDraftStoreTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.case = 0

    def seed(self, host="maya", pending=False, override=None):
        self.case += 1
        self.directory = self.base / str(self.case)
        self.api = GraphAuthoring(self.directory, module_directory=self.directory/"installed")
        self.workspace = host + "-blank"
        self.disk = self.directory / self.workspace / "workspace.json"
        self.disk.parent.mkdir(parents=True)
        value, self.outer, self.inner, _ = source_fixture(host)
        if override is not None:
            value = override
        doc = dict(schema=1, graph=value.document(), executables={},
                   pending={"id":value.nodes[0].id,"text":"unsaved"} if pending else None)
        self.source_bytes = _bytes(doc)
        self.disk.write_bytes(self.source_bytes)
        self.revision = "stored:" + digest(self.source_bytes)
        self.root = self.directory/"module_drafts"
        self.store = TemplateDraftStore(self.root)
        self.index = self.root/"index.json"

    def capture(self, path, raw=None):
        raw = raw or self.outer
        return self.api._capture_template_draft(self.workspace,self.revision,path,ref(raw),raw["sha256"])

    def create(self,path,expected="new",raw=None):
        raw = raw or self.outer
        return self.api._create_template_draft(self.workspace,self.revision,path,ref(raw),raw["sha256"],expected)

    def unchanged(self):
        self.assertEqual(self.disk.read_bytes(),self.source_bytes)
        self.assertFalse((self.disk.parent/".modules.lock").exists())
        self.assertFalse((self.directory/"installed").exists())

    def snapshot_path(self,entry):
        return self.root/"snapshots"/entry["id"]/"draft.json"

    def test_real_restart_exact_id_origin_and_cas(self):
        for host in ("maya","blender"):
            with self.subTest(host=host):
                self.seed(host)
                self.assertEqual(self.api._list_template_drafts(),{"revision":"new","entries":[]})
                self.assertFalse(self.root.exists())
                envelope=self.capture(["outer_a"])
                first=self.create(["outer_a"])
                entry=first["entry"]
                expected_data=serialize_template_draft(envelope,envelope["origin"])
                self.assertEqual(entry,dict(id=digest(canonical(envelope["origin"])),origin=envelope["origin"],
                    snapshot_sha256=digest(expected_data),size=len(expected_data),label=self.outer["name"]))
                self.assertEqual(first["revision"],"stored:"+digest(self.index.read_bytes()))
                self.assertEqual(first["status"],"saved")
                self.assertEqual(self.snapshot_path(entry).read_bytes(),expected_data)
                fresh=GraphAuthoring(self.directory)
                self.assertEqual(fresh._list_template_drafts(),dict(revision=first["revision"],entries=[entry]))
                self.assertEqual(fresh._load_template_draft(entry["id"],entry["snapshot_sha256"]),envelope)
                with self.assertRaises(TemplateDraftConflict):self.create(["outer_a"],"new")
                duplicate=self.create(["outer_a"],first["revision"])
                self.assertEqual(duplicate,dict(first,status="already-saved"))
                second=self.create(["outer_b"],first["revision"])
                self.assertNotEqual(second["entry"]["id"],entry["id"])
                self.assertEqual(self.api._list_template_drafts()["entries"],[entry,second["entry"]])
                self.assertEqual(self.snapshot_path(entry).read_bytes(),expected_data)
                self.unchanged()

    def test_precommit_failure_invisible_exact_orphan_reuse_then_corruption_rejected(self):
        self.seed()
        envelope=self.capture(["outer_a"])
        with patch(MODULE+"._replace",side_effect=OSError("precommit")):
            with self.assertRaises(OSError):self.create(["outer_a"])
        ident=digest(canonical(envelope["origin"]))
        path=self.root/"snapshots"/ident/"draft.json"
        data=path.read_bytes()
        self.assertEqual(data,serialize_template_draft(envelope,envelope["origin"]))
        self.assertFalse(self.index.exists())
        self.assertEqual(self.api._list_template_drafts(),{"revision":"new","entries":[]})
        with self.assertRaises(ValidationError):self.api._load_template_draft(ident,digest(data))
        inode=path.stat().st_ino
        result=self.create(["outer_a"])
        self.assertEqual(path.read_bytes(),data)
        self.assertEqual(path.stat().st_ino,inode)
        self.assertEqual(result["status"],"saved")
        before=self.index.read_bytes()
        with patch(MODULE+"._replace",side_effect=OSError("precommit")):
            with self.assertRaises(OSError):self.create(["outer_b"],result["revision"])
        orphan=self.capture(["outer_b"])
        badpath=self.root/"snapshots"/digest(canonical(orphan["origin"]))/"draft.json"
        badpath.write_bytes(b"\n")
        with self.assertRaises(ValidationError):self.create(["outer_b"],result["revision"])
        self.assertEqual(badpath.read_bytes(),b"\n")
        self.assertEqual(self.index.read_bytes(),before)
        self.assertEqual(self.api._list_template_drafts()["entries"],[result["entry"]])
        self.unchanged()

    def test_commit_lost_ack_explicit_read_no_replay(self):
        self.seed()
        def commit_then_lose(path,data):
            _replace(path,data)
            raise OSError("lost receipt")
        with patch(MODULE+"._replace",side_effect=commit_then_lose):
            with self.assertRaises(OSError):self.create(["outer_a"])
        state=self.api._list_template_drafts()
        self.assertEqual(len(state["entries"]),1)
        committed=self.index.read_bytes()
        with self.assertRaises(TemplateDraftConflict):self.create(["outer_a"])
        self.assertEqual(self.create(["outer_a"],state["revision"])["status"],"already-saved")
        self.assertEqual(self.index.read_bytes(),committed)
        self.unchanged()

    def test_index_snapshot_tamper_no_writes_or_fallback(self):
        self.seed()
        first=self.create(["outer_a"])
        second=self.create(["outer_b"],first["revision"])
        saved=self.index.read_bytes()
        state=self.api._list_template_drafts()
        for mutate in [lambda rows:rows.append(rows[0]),lambda rows:rows[0].update(id="0"*64),
                       lambda rows:rows[0].update(size=True),lambda rows:rows[0].update(label="wrong"),
                       lambda rows:rows[0].update(snapshot_sha256="0"*64),
                       lambda rows:rows[0]["origin"].update(path=["outer_b"])]:
            entries=copy.deepcopy(state["entries"]);mutate(entries)
            bad=_bytes(dict(schema=1,entries=entries));self.index.write_bytes(bad)
            with self.assertRaises(ValidationError):self.api._list_template_drafts()
            with self.assertRaises(ValidationError):self.create(["outer_a"],"stored:"+digest(bad))
            self.assertEqual(self.index.read_bytes(),bad)
        self.index.write_bytes(b"x"*(MAX_TEMPLATE_DRAFT_INDEX_BYTES+1))
        with self.assertRaises(ValidationError):self.api._list_template_drafts()
        self.index.write_bytes(saved)
        good=self.snapshot_path(second["entry"])
        original=good.read_bytes();good.write_bytes(original+b" ")
        with self.assertRaises(ValidationError):self.api._list_template_drafts()
        with self.assertRaises(ValidationError):
            self.api._load_template_draft(first["entry"]["id"],first["entry"]["snapshot_sha256"])
        self.assertEqual(good.read_bytes(),original+b" ")
        self.assertEqual(self.index.read_bytes(),saved)
        self.unchanged()

    def test_pending_stale_and_unsafe_source_zero_store_writes(self):
        self.seed(pending=True)
        with self.assertRaises(ValidationError):self.create(["outer_a"])
        self.assertFalse(self.root.exists())
        self.unchanged()
        self.seed()
        with self.assertRaises(RevisionConflict):
            self.api._create_template_draft(self.workspace,"stored:"+"0"*64,["outer_a"],ref(self.outer),self.outer["sha256"],"new")
        self.assertFalse(self.root.exists())
        link=self.disk.with_name("other-copy.json")
        try:
            os.link(self.disk,link)
        except OSError:
            self.skipTest("filesystem does not support hard links")
        with self.assertRaises(ValidationError):self.create(["outer_a"])
        self.assertFalse(self.root.exists())
        self.assertEqual(self.disk.read_bytes(),self.source_bytes)
        self.assertEqual(link.read_bytes(),self.source_bytes)
        for action in ("create-template-draft","list-template-drafts","load-template-draft"):
            with self.assertRaises(ValidationError):self.api.dispatch(dict(api=1,action=action,workspace=self.workspace))

    def test_hard_link_lock_index_snapshot_rejected(self):
        self.seed()
        self.root.mkdir()
        target=self.directory/"unrelated-file"
        target.write_bytes(b"\0")
        lock=self.root/".modules.lock"
        try:
            os.link(target,lock)
        except OSError:
            self.skipTest("filesystem does not support hard links")
        with self.assertRaises(ValidationError):self.create(["outer_a"])
        self.assertEqual(target.read_bytes(),b"\0")
        self.assertFalse(self.index.exists())
        lock.unlink()
        one=self.create(["outer_a"])
        index_link=self.directory/"index-copy"
        os.link(self.index,index_link)
        with self.assertRaises(ValidationError):self.api._list_template_drafts()
        with self.assertRaises(ValidationError):self.create(["outer_b"],one["revision"])
        self.assertEqual(index_link.read_bytes(),self.index.read_bytes())
        index_link.unlink()
        snap=self.snapshot_path(one["entry"])
        snap_link=self.directory/"snapshot-copy"
        os.link(snap,snap_link)
        with self.assertRaises(ValidationError):self.api._load_template_draft(one["entry"]["id"],one["entry"]["snapshot_sha256"])
        self.assertEqual(snap_link.read_bytes(),snap.read_bytes())
        self.unchanged()

    def test_nonregular_lock_and_bad_ids(self):
        self.seed()
        self.root.mkdir()
        (self.root/".modules.lock").mkdir()
        with self.assertRaises(ValidationError):self.create(["outer_a"])
        self.assertFalse(self.index.exists())
        for ident in ("../workspace.json","A"*64,"0"*63,"0"*65):
            with self.assertRaises(ValidationError):self.api._load_template_draft(ident,"0"*64)
        self.unchanged()

    def test_count_capacity_exact_precommit(self):
        reg=Registry()
        primitive=graph([node(reg,"leaf","builtin.context.output@1.0.0")])
        raw,_=compose_graph(primitive,{"leaf"},"Count","local.graph.capacity")
        reg=Registry([raw])
        value=graph([node(reg,"n%d"%i,ref(raw)) for i in range(MAX_TEMPLATE_DRAFTS+1)],[raw])
        self.seed(override=value)
        # Seed bounded valid snapshots from the actual trusted pure capture,
        # avoiding quadratic fixture setup; the production read still checks
        # every index row and Registry snapshot before an attempted append.
        entries=[]
        for i in range(MAX_TEMPLATE_DRAFTS):
            env=self.capture(["n%d"%i],raw)
            data=serialize_template_draft(env,env["origin"])
            entry=dict(id=digest(canonical(env["origin"])),origin=env["origin"],
                       snapshot_sha256=digest(data),size=len(data),label=raw["name"])
            path=self.snapshot_path(entry)
            path.parent.mkdir(parents=True);path.write_bytes(data)
            entries.append(entry)
        index=_bytes(dict(schema=1,entries=entries));self.index.write_bytes(index)
        expected="stored:"+digest(index)
        self.assertEqual(self.api._list_template_drafts(),dict(revision=expected,entries=entries))
        with self.assertRaises(ValidationError):self.create(["n%d"%MAX_TEMPLATE_DRAFTS],expected,raw)
        self.assertEqual(self.index.read_bytes(),index)
        self.assertEqual(len(list((self.root/"snapshots").iterdir())),MAX_TEMPLATE_DRAFTS)
        self.unchanged()

    def test_symlink_and_unindexed_orphan_are_not_read_or_followed(self):
        self.seed()
        outside=self.directory/"outside";outside.mkdir()
        (outside/"draft.json").write_bytes(b"outside")
        envelope=self.capture(["outer_a"])
        ident=digest(canonical(envelope["origin"]))
        orphan=self.root/"snapshots"/ident
        orphan.parent.mkdir(parents=True)
        try:
            orphan.symlink_to(outside,target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        # Missing index remains empty: no scan or inspection of the other
        # source. Explicit creation of this ID must reject the unsafe orphan.
        self.assertEqual(self.api._list_template_drafts(),{"revision":"new","entries":[]})
        with self.assertRaises(ValidationError):self.create(["outer_a"])
        self.assertEqual((outside/"draft.json").read_bytes(),b"outside")
        self.assertFalse(self.index.exists())
        orphan.unlink()
        first=self.create(["outer_a"])
        path=self.snapshot_path(first["entry"])
        data=path.read_bytes();path.unlink()
        path.symlink_to(outside/"draft.json")
        with self.assertRaises(ValidationError):self.api._list_template_drafts()
        with self.assertRaises(ValidationError):self.create(["outer_a"],first["revision"])
        self.assertEqual((outside/"draft.json").read_bytes(),b"outside")
        path.unlink();path.write_bytes(data)
        self.unchanged()

    def test_independent_creation_origin_and_two_byte_lock_compatibility(self):
        self.seed()
        original=self.capture(["outer_a"])
        sibling=self.capture(["outer_b"])
        different=self.capture(["outer_a",self.outer["steps"][0]["id"]],self.inner)
        for wrong in (sibling,different):
            with self.assertRaises(ValidationError):
                self.store.create(wrong,original["origin"],"new")
        self.assertFalse(self.root.exists())
        # Simulate the valid two-sentinel first-open race deterministically.
        # The existing cross-platform lock only locks byte zero.
        self.root.mkdir()
        lock=self.root/".modules.lock";lock.write_bytes(b"\0\0")
        saved=self.create(["outer_a"])
        self.assertEqual(self.api._list_template_drafts()["entries"],[saved["entry"]])
        self.assertEqual(lock.read_bytes(),b"\0\0")
        self.unchanged()
