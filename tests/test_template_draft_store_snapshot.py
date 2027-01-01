"""Independent filesystem/CAS QA for isolated immutable template-draft store.

The real source fixture is a persisted GraphAuthoring workflow with nested
composites, shared bindings, private runtime values, and on-disk history.
Production remains an internal domain API: no HTTP, install or execution.
"""
import copy
import hashlib
import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import test_template_draft_snapshot as source_qa
from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.authoring import template_draft as domain
from workflow_studio.authoring import template_draft_store as storage
from workflow_studio.catalog import canonical
from workflow_studio.model import ValidationError


def sha(data):
    return hashlib.sha256(data).hexdigest()


def identity(raw):
    return raw["module_id"] + "@" + raw["version"]


class TemplateDraftStoreFilesystemQA(unittest.TestCase):
    def setUp(self):
        self.fixture = source_qa.TemplateDraftSnapshotQA("runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.drafts = self.fixture.drafts
        self.library = self.fixture.library
        self.service = self.fixture.service
        self.workspace = "maya-fbx"
        self.home = self.drafts / "module_drafts"
        self.index = self.home / "index.json"
        # Important: no actual queue or executable is introduced; these are
        # inert neighboring bytes whose preservation the store must prove.
        for path, data in ((self.root/"config.json", b"other configuration"),
                           (self.drafts/"queue.json", b"opaque queue"),
                           (self.library/"other-module.json", b"untouched")):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def setup_source(self, host="maya"):
        self.state, self.inner, self.aux, self.outer, self.unrelated, self.path, self.nested = self.fixture.fixture(host)
        self.workspace = self.fixture.workspace
        return self.state

    def outside(self):
        # Byte-exact and directory existence, excluding ONLY the new store.
        return {str(p.relative_to(self.root)): p.read_bytes() if p.is_file() else None
                for p in self.root.rglob("*") if p != self.home and self.home not in p.parents}

    def files(self):
        # lstat rather than open: hostile link and FIFO cases must not read
        # arbitrary targets or hang the assertion harness.
        out = {}
        for p in self.home.rglob("*") if self.home.exists() else ():
            st = p.lstat()
            out[str(p.relative_to(self.home))] = (
                stat.S_IFMT(st.st_mode), st.st_nlink,
                p.read_bytes() if stat.S_ISREG(st.st_mode) else
                os.readlink(p) if stat.S_ISLNK(st.st_mode) else None)
        return out

    def list(self):
        return self.service._list_template_drafts()

    def arguments(self, expected="new", path=None, manifest=None, state=None):
        m = manifest or self.outer
        return (self.workspace, (state or self.state)["revision"], path or self.path,
                identity(m), m["sha256"], expected)

    def create(self, expected="new", path=None, manifest=None, state=None):
        return self.service._create_template_draft(*self.arguments(expected, path, manifest, state))

    def load(self, entry):
        return self.service._load_template_draft(entry["id"], entry["snapshot_sha256"])

    def snap_path(self, entry):
        return self.home / "snapshots" / entry["id"] / "draft.json"

    def disk_index(self):
        return json.loads(self.index.read_bytes())

    def assert_saved(self, result, expected):
        self.assertEqual(result["status"], "saved")
        self.assertEqual(set(result), {"status", "entry", "revision"})
        entry = result["entry"]
        self.assertEqual(set(entry), {"id","origin","snapshot_sha256","size","label"})
        self.assertEqual(entry["origin"], expected["origin"])
        self.assertEqual(entry["label"], expected["definition"]["name"])
        self.assertEqual(entry["id"], sha(canonical(expected["origin"])))
        path = self.snap_path(entry)
        data = path.read_bytes()
        self.assertEqual(data, domain.serialize_template_draft(expected, expected["origin"]))
        self.assertEqual(entry["size"], len(data))
        self.assertEqual(entry["snapshot_sha256"], sha(data))
        self.assertEqual(result["revision"], "stored:" + sha(self.index.read_bytes()))
        self.assertEqual(self.load(entry), expected)
        self.assertNotIn(b"PRIVATE_", data)
        self.assertNotIn(b"PRIVATE_", self.index.read_bytes())
        return entry

    def test_no_directory_on_empty_read_and_no_new_public_action(self):
        before = self.outside()
        self.assertEqual(self.list(), {"revision":"new","entries":[]})
        self.assertFalse(self.home.exists())
        with self.assertRaises(ValidationError):
            self.service._load_template_draft("0"*64, "0"*64)
        self.assertFalse(self.home.exists())
        for action in ("create-template-draft", "list-template-drafts", "load-template-draft", "delete-template-draft", "edit-template-draft"):
            with self.assertRaises(ValidationError):
                self.service.dispatch(dict(api=1, action=action, workspace=self.workspace))
        self.assertEqual(self.outside(), before)
        self.assertFalse(self.home.exists())

    def test_valid_double_sentinel_lock_still_has_exact_cas_and_bytes(self):
        self.setup_source()
        self.home.mkdir()
        lock=self.home/".modules.lock"
        # Deterministic reproduction of two creators both seeing the empty
        # lock file and each appending the permanent sentinel. The portable
        # mutex locks its first byte; the second sentinel is not graph data.
        lock.write_bytes(b"\0\0")
        outside=self.outside()
        self.assertEqual(self.list(),{"revision":"new","entries":[]})
        self.assertEqual(lock.read_bytes(),b"\0\0")
        expected=self.fixture.capture(self.state,self.outer,self.path)
        saved=self.create()
        entry=self.assert_saved(saved,expected)
        before=self.files()
        with self.assertRaises(storage.TemplateDraftConflict):
            self.create("new")
        self.assertEqual(self.create(saved["revision"])["status"],"already-saved")
        self.assertEqual(self.files(),before)
        peer_path=["qa_other_instance"]
        other=self.create(saved["revision"],path=peer_path)
        self.assert_saved(other,self.fixture.capture(self.state,self.outer,peer_path))
        self.assertEqual(len(self.list()["entries"]),2)
        self.assertEqual(self.load(entry),expected)
        self.assertEqual(lock.read_bytes(),b"\0\0")
        self.assertEqual(self.outside(),outside)

    def test_direct_store_requires_independent_trusted_origin_before_any_write(self):
        self.setup_source()
        expected=dict(workspace=self.workspace,host=self.state["host"],revision=self.state["revision"],
                      path=list(self.path),ref=identity(self.outer),sha256=self.outer["sha256"])
        genuine=self.fixture.capture(self.state,self.outer,self.path)
        self.assertEqual(genuine["origin"],expected)
        other_instance=self.fixture.capture(self.state,self.outer,["qa_other_instance"])
        other_module=self.fixture.capture(self.state,self.inner,self.nested)
        forged=copy.deepcopy(genuine)
        forged["definition"]["name"]="forged definition"
        source_qa.rehash(forged["definition"])
        forged["origin"]["sha256"]=forged["definition"]["sha256"]
        store=storage.TemplateDraftStore(self.home)
        outside=self.outside()
        for value in (other_instance,other_module,forged):
            with self.subTest(ref=value["origin"]["ref"],path=value["origin"]["path"]):
                with self.assertRaises(ValidationError):
                    store.create(value,expected,"new")
                self.assertFalse(self.home.exists())
                self.assertEqual(self.outside(),outside)
        saved=store.create(genuine,expected,"new")
        self.assert_saved(saved,genuine)
        files=self.files()
        for value in (other_instance,other_module,forged):
            with self.assertRaises(ValidationError):
                store.create(value,expected,saved["revision"])
            self.assertEqual(self.files(),files)
        self.assertEqual(store.create(genuine,expected,saved["revision"])["status"],"already-saved")
        self.assertEqual(self.files(),files)
        self.assertEqual(self.outside(),outside)

    def test_real_restart_exact_bytes_and_replay_and_new_revision(self):
        for host in ("maya", "blender"):
            with self.subTest(host=host):
                self.setup_source(host)
                outside = self.outside()
                initial = self.list()["revision"]
                expected = self.fixture.capture(self.state, self.outer, self.path)
                saved = self.create(initial)
                entry = self.assert_saved(saved, expected)
                self.assertEqual(self.outside(), outside)
                persisted = self.files()
                self.service = GraphAuthoring(self.drafts, module_directory=self.library)
                self.assertIn(entry, self.list()["entries"])
                self.assertEqual(self.load(entry), expected)
                with self.assertRaises(storage.TemplateDraftConflict):
                    self.create(initial)
                retry = self.create(saved["revision"])
                self.assertEqual(retry, {**saved, "status":"already-saved"})
                self.assertEqual(self.files(), persisted)
                self.assertEqual(self.outside(), outside)
                # Same pinned definition and same workspace, but another
                # instance path gets a distinct deterministic origin.
                peer_path = ["qa_other_instance"]
                peer_value = self.fixture.capture(self.state, self.outer, peer_path)
                peer = self.create(saved["revision"], path=peer_path)
                peer_entry = self.assert_saved(peer, peer_value)
                self.assertNotEqual(peer_entry["id"], entry["id"])
                self.assertEqual(peer_value["definition"], expected["definition"])
                # Changed actual source bytes/authoring revision invalidate an
                # old capture, but cannot invalidate the immutable stored result.
                old = self.state
                fresh = self.fixture.call("edit", old, operations=[dict(kind="rename", name="PRIVATE_NEW_SOURCE")])
                changed = self.outside()
                store_before = self.files()
                with self.assertRaises(RevisionConflict):
                    self.create(peer["revision"], state=old)
                self.assertEqual(self.files(), store_before)
                self.assertEqual(self.load(entry), expected)
                self.state = fresh
                newer_value = self.fixture.capture(fresh, self.outer, self.path)
                newer = self.create(peer["revision"])
                newer_entry = self.assert_saved(newer, newer_value)
                self.assertNotEqual(newer_entry["id"], entry["id"])
                self.assertEqual(newer_value["definition"], expected["definition"])
                self.assertEqual(self.outside(), changed)
                self.assertEqual(len(self.list()["entries"]), 3 if host=="maya" else 6)

    def test_exact_path_pin_stale_pending_rejected_before_store_creation(self):
        self.setup_source()
        before = self.outside()
        args = list(self.arguments())
        for i, bad in ((0,"blender-fbx"), (0,"../escape"), (1,"new:"+"0"*64),
                       (1,"stored:"+"0"*64), (2,["missing"]), (2,[".."]), (3,identity(self.inner)), (4,"0"*64),
                       (5,"stored:"+"a"*64)):
            with self.subTest(index=i,bad=bad):
                tampered = list(args)
                tampered[i] = bad
                with self.assertRaises((ValidationError, RevisionConflict, storage.TemplateDraftConflict)):
                    self.service._create_template_draft(*tampered)
                self.assertFalse(self.index.exists())
                self.assertEqual(self.outside(), before)
        self.assertEqual(self.list(), {"revision":"new","entries":[]})
        pending = self.fixture.persist(self.state["graph"], pending={"id":self.path[0],"text":"PRIVATE_PENDING"})
        after = self.outside();store_before=self.files()
        with self.assertRaises(ValidationError):
            self.create(state=pending)
        self.assertEqual(self.files(), store_before)
        self.assertEqual(self.outside(), after)

    def test_source_file_aliases_and_postcapture_real_edit_rejected(self):
        self.setup_source()
        source=self.fixture.file
        original=source.read_bytes()
        safe_copy=self.root/"source-copy.json"
        safe_copy.write_bytes(original)
        backup=source.with_name("workspace.qa-backup.json")
        source.rename(backup)
        try:
            for kind in ("directory","hardlink","symlink"):
                with self.subTest(kind=kind):
                    try:
                        if kind=="directory":source.mkdir()
                        elif kind=="hardlink":os.link(safe_copy,source)
                        else:os.symlink(safe_copy,source)
                    except (OSError,NotImplementedError) as exc:
                        self.skipTest("host cannot create source %s: %s"%(kind,exc))
                    try:
                        self.assertFalse(self.home.exists())
                        if kind=="hardlink":
                            # .117 narrows only the newly internal persisted
                            # path. Existing .116 read/capture remains unchanged.
                            self.assertEqual(self.fixture.call("load"),self.state)
                            self.assertEqual(self.fixture.capture(self.state,self.outer,self.path)["definition"],self.outer)
                        with self.assertRaises((ValidationError,RevisionConflict)):
                            self.create()
                        self.assertFalse(self.home.exists())
                        self.assertEqual(safe_copy.read_bytes(),original)
                        self.assertEqual(backup.read_bytes(),original)
                    finally:
                        if kind=="directory":source.rmdir()
                        else:source.unlink()
        finally:
            backup.rename(source)
        real=self.service._capture_template_draft
        rival=GraphAuthoring(self.drafts,module_directory=self.library)
        def capture_then_edit(*a):
            snap=real(*a)
            rival.dispatch(dict(api=1,action="edit",workspace=self.workspace,revision=self.state["revision"],
                                operations=[dict(kind="rename",name="PRIVATE_REAL_WINNER")]))
            return snap
        with patch.object(self.service,"_capture_template_draft",side_effect=capture_then_edit):
            with self.assertRaises(RevisionConflict):
                self.create()
        self.assertFalse(self.home.exists())
        self.assertEqual(self.fixture.call("load")["graph"]["name"],"PRIVATE_REAL_WINNER")

    def test_actual_index_bytes_at_limit_and_semantic_whitespace_cas(self):
        self.setup_source()
        saved=self.create()
        entry=saved["entry"]
        old=self.index.read_bytes()
        limit=storage.MAX_TEMPLATE_DRAFT_INDEX_BYTES
        self.assertEqual(limit,256*1024)
        padded=old+b" "*(limit-len(old))
        self.index.write_bytes(padded)
        fresh=self.list()
        self.assertEqual(fresh["entries"],[entry])
        self.assertEqual(fresh["revision"],"stored:"+sha(padded))
        self.assertNotEqual(fresh["revision"],saved["revision"])
        before=self.files();outside=self.outside()
        with self.assertRaises(storage.TemplateDraftConflict):
            self.create(saved["revision"])
        self.assertEqual(self.create(fresh["revision"])["status"],"already-saved")
        self.assertEqual(self.files(),before)
        self.assertEqual(self.outside(),outside)
        self.index.write_bytes(padded+b" ")
        over=self.files()
        with self.assertRaises(ValidationError):
            self.list()
        with self.assertRaises(ValidationError):
            self.create("stored:"+sha(padded+b" "))
        self.assertEqual(self.files(),over)
        self.assertEqual(self.outside(),outside)

    def test_missing_index_hides_existing_orphans_no_scan_and_exact_reuse(self):
        self.setup_source()
        expected = self.fixture.capture(self.state, self.outer, self.path)
        outside = self.outside()
        saved = self.create()
        entry = self.assert_saved(saved, expected)
        path = self.snap_path(entry)
        original = path.read_bytes()
        inode = path.stat().st_ino
        self.index.unlink()  # crash fixture: committed file, unpublished index
        other = path.parent.parent / ("f"*64) / "draft.json"
        other.parent.mkdir()
        other.write_bytes(b"unrelated invalid orphan")
        before = self.files()
        self.assertEqual(self.list(), {"revision":"new","entries":[]})
        with self.assertRaises(ValidationError):
            self.load(entry)
        self.assertEqual(self.files(), before)
        # Recovery requires another explicit request against the exact new
        # index expectation. Unrelated unknown orphan remains untouched.
        recovered = self.create()
        self.assertEqual(self.assert_saved(recovered, expected), entry)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(path.stat().st_ino, inode, "must never replace exact immutable snapshot")
        self.assertEqual(other.read_bytes(), b"unrelated invalid orphan")
        self.assertEqual(self.outside(), outside)

    def test_corrupt_orphan_never_overwritten_or_exposed(self):
        self.setup_source()
        expected = self.fixture.capture(self.state, self.outer, self.path)
        saved = self.create()
        entry = self.assert_saved(saved, expected)
        path = self.snap_path(entry)
        original = path.read_bytes()
        self.index.unlink()
        outside = self.outside()
        peer_value=self.fixture.capture(self.state,self.outer,["qa_other_instance"])
        valid_other=domain.serialize_template_draft(peer_value,peer_value["origin"])
        for bad in (None,b"corrupt orphan", original+b" ", valid_other, original.replace(b'"schema": 1',b'"schema": true',1)):
            with self.subTest(length=None if bad is None else len(bad)):
                if bad is None:path.unlink()
                else:path.write_bytes(bad)
                before = self.files()
                self.assertEqual(self.list(), {"revision":"new","entries":[]})
                with self.assertRaises(ValidationError):
                    self.create()
                self.assertEqual(self.files(), before)
                self.assertFalse(self.index.exists())
                self.assertEqual(self.outside(), outside)
        path.write_bytes(original)
        self.assertEqual(self.assert_saved(self.create(), expected), entry)

    def test_corrupt_index_and_indexed_snapshot_fail_closed(self):
        self.setup_source()
        saved = self.create()
        entry = saved["entry"]
        path = self.snap_path(entry)
        raw_idx = self.index.read_bytes()
        raw_snap = path.read_bytes()
        disk = self.disk_index()
        outside = self.outside()
        invalids = [b"{}", b'{ "schema": 1, "schema": 1, "entries": []}', b"x"*(256*1024+1)]
        def variant(fn):
            d = copy.deepcopy(disk)
            fn(d)
            invalids.append(json.dumps(d).encode())
        variant(lambda d:d["entries"].append(copy.deepcopy(d["entries"][0])))
        variant(lambda d:d["entries"][0].update(id="../outside"))
        variant(lambda d:d["entries"][0].update(snapshot_sha256="0"*64))
        variant(lambda d:d["entries"][0].update(size=0))
        variant(lambda d:d["entries"][0].update(label="wrong"))
        variant(lambda d:d["entries"][0].update(extra="x"))
        variant(lambda d:d["entries"][0]["origin"].update(path=["qa_other_instance"]))
        variant(lambda d:d["entries"][0]["origin"].update(ref=identity(self.inner)))
        variant(lambda d:d["entries"][0]["origin"].update(sha256="0"*64))
        for bad in invalids:
            with self.subTest(bytes=len(bad)):
                self.index.write_bytes(bad)
                before = self.files()
                with self.assertRaises(ValidationError):
                    self.list()
                with self.assertRaises(ValidationError):
                    self.load(entry)
                with self.assertRaises(ValidationError):
                    self.create("stored:"+sha(bad))
                self.assertEqual(self.files(), before)
                self.assertEqual(self.outside(), outside)
        self.index.write_bytes(raw_idx)
        # Tamper snapshot bytes; also recompute the index digest and size in
        # two variants so parsing and origin checks, not just hash, must reject.
        changed = copy.deepcopy(self.load(entry))
        changed["origin"]["path"]=["qa_other_instance"]
        cases=[(None,False),(raw_snap+b" ",False),(b"x"*(1024*1024+1),True),
               (b'{"schema":1,'+raw_snap.lstrip()[1:],True),(json.dumps(changed).encode(),True)]
        for bad,reindex in cases:
            with self.subTest(case=None if bad is None else len(bad),reindex=reindex):
                self.index.write_bytes(raw_idx)
                if bad is None:
                    path.unlink()
                else:
                    path.write_bytes(bad)
                    if reindex:
                        modified = copy.deepcopy(disk)
                        modified["entries"][0].update(snapshot_sha256=sha(bad),size=len(bad))
                        self.index.write_bytes(json.dumps(modified).encode())
                before = self.files()
                with self.assertRaises(ValidationError):
                    self.list()
                with self.assertRaises(ValidationError):
                    self.load(entry)
                with self.assertRaises(ValidationError):
                    self.create("stored:"+sha(self.index.read_bytes()))
                self.assertEqual(self.files(), before)
                self.assertEqual(self.outside(), outside)
                path.write_bytes(raw_snap)
        self.index.write_bytes(raw_idx)
        self.assertEqual(self.list()["entries"], [entry])
        self.assertEqual(self.load(entry), self.fixture.capture(self.state,self.outer,self.path))

    def worker(self,args):
        # Independent processes contend on the actual file lock/index CAS;
        # never use mock thread locking as evidence for cross-process safety.
        script = """
import json,sys
from workflow_studio.authoring import GraphAuthoring
api=GraphAuthoring(sys.argv[1],module_directory=sys.argv[2])
sys.stdin.readline()
try:
 result=api._create_template_draft(*json.loads(sys.argv[3]))
 print(json.dumps({"ok":result},ensure_ascii=True))
except Exception as e:
 print(json.dumps({"error":type(e).__name__,"message":str(e)},ensure_ascii=True))
"""
        return subprocess.Popen([sys.executable,"-B","-c",script,str(self.drafts),str(self.library),json.dumps(args)],
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,
                                cwd=Path(__file__).resolve().parents[1])

    def race(self, a, b):
        workers=[self.worker(args) for args in (a,b)]
        try:
            for w in workers:
                w.stdin.write("go\n")
                w.stdin.flush()
            output=[]
            for w in workers:
                out,err=w.communicate(timeout=30)
                self.assertEqual(w.returncode,0,err)
                output.append(json.loads(out))
            return output
        finally:
            for p in workers:
                if p.poll() is None:
                    p.kill()
                    p.communicate(timeout=5)

    def test_real_two_process_cas_same_then_distinct_origins(self):
        self.setup_source()
        outside=self.outside()
        a=self.arguments()
        same=self.race(a,a)
        self.assertEqual(sum("ok" in r for r in same),1,same)
        conflict=next(r for r in same if "error" in r)
        self.assertEqual(conflict["error"],"TemplateDraftConflict",same)
        one=self.list()
        self.assertEqual(len(one["entries"]),1)
        first=one["entries"][0]
        self.assertEqual(self.create(one["revision"])["status"],"already-saved")
        second_args=self.arguments(one["revision"],path=["qa_other_instance"])
        third_args=self.arguments(one["revision"],path=self.nested,manifest=self.inner)
        distinct=self.race(second_args,third_args)
        self.assertEqual(sum("ok" in r for r in distinct),1,distinct)
        self.assertEqual(next(r["error"] for r in distinct if "error" in r),"TemplateDraftConflict",distinct)
        two=self.list()
        self.assertEqual(len(two["entries"]),2)
        self.assertIn(first,two["entries"])
        remaining=second_args if distinct[0].get("error") else third_args
        retry=self.service._create_template_draft(*remaining[:-1],two["revision"])
        self.assertEqual(retry["status"],"saved")
        self.assertEqual(len(self.list()["entries"]),3)
        self.assertEqual(self.outside(),outside)

    def test_actual_preindex_orphan_and_postindex_lost_ack_are_distinct(self):
        self.setup_source()
        outside=self.outside()
        expected=self.fixture.capture(self.state,self.outer,self.path)
        ident=sha(canonical(expected["origin"]))
        snapshot=self.snap_path({"id":ident})
        real_replace=storage._replace
        hit=[]
        def reject_index(path,data):
            self.assertEqual(Path(path),self.index)
            self.assertTrue(snapshot.is_file(),"immutable snapshot must exist before index commit")
            hit.append("before")
            raise OSError("QA failed before index publication")
        with patch.object(storage,"_replace",side_effect=reject_index):
            with self.assertRaises((ValidationError,storage.TemplateDraftConflict,OSError,RuntimeError)):
                self.create()
        self.assertEqual(hit,["before"])
        self.assertFalse(self.index.exists())
        self.assertEqual(snapshot.read_bytes(),domain.serialize_template_draft(expected,expected["origin"]))
        identity_before=snapshot.stat().st_ino
        before=self.files()
        self.assertEqual(self.list(),{"revision":"new","entries":[]})
        with self.assertRaises(ValidationError):
            self.service._load_template_draft(ident,sha(snapshot.read_bytes()))
        self.assertEqual(self.files(),before)
        saved=self.create()
        entry=self.assert_saved(saved,expected)
        self.assertEqual(snapshot.stat().st_ino,identity_before)
        # A real index commit followed by lost acknowledgement is not an
        # orphan. Re-read lists the second immutable draft; stale replay is
        # refused, then explicit same-origin current-index replay confirms it.
        peer=["qa_other_instance"]
        peer_value=self.fixture.capture(self.state,self.outer,peer)
        def commit_then_fail(path,data):
            self.assertEqual(Path(path),self.index)
            real_replace(path,data)
            hit.append("after")
            raise OSError("QA acknowledgement lost after actual atomic commit")
        with patch.object(storage,"_replace",side_effect=commit_then_fail):
            with self.assertRaises((ValidationError,storage.TemplateDraftConflict,OSError,RuntimeError)):
                self.create(saved["revision"],path=peer)
        self.assertEqual(hit,["before","after"])
        fresh=self.list()
        self.assertEqual(len(fresh["entries"]),2)
        self.assertIn(entry,fresh["entries"])
        peer_entry=next(e for e in fresh["entries"] if e["origin"]["path"]==peer)
        self.assertEqual(self.load(peer_entry),peer_value)
        committed=self.files()
        with self.assertRaises(storage.TemplateDraftConflict):
            self.create(saved["revision"],path=peer)
        self.assertEqual(self.create(fresh["revision"],path=peer)["status"],"already-saved")
        self.assertEqual(self.files(),committed)
        self.assertEqual(self.outside(),outside)

    def test_nonregular_hardlinked_symlink_files_and_lock_are_refused(self):
        self.setup_source()
        saved=self.create()
        entry=saved["entry"]
        snap=self.snap_path(entry)
        for path in (self.index,snap,self.home/".modules.lock"):
            original=path.read_bytes()
            backup=path.with_name(path.name+".qa-backup")
            path.rename(backup)
            external=self.root/("valid-"+path.name)
            external.write_bytes(original)
            for kind in ("directory","hardlink","symlink"):
                with self.subTest(path=path.name,kind=kind):
                    try:
                        if kind=="directory":
                            path.mkdir()
                        elif kind=="hardlink":
                            os.link(external,path)
                        else:
                            os.symlink(external,path)
                    except (OSError,NotImplementedError) as exc:
                        # Windows runner may not grant symlink creation; never
                        # convert an unavailable platform primitive into a pass.
                        self.skipTest("host cannot create %s: %s"%(kind,exc))
                    try:
                        before=self.files();outside=self.outside()
                        if path.name!=".modules.lock":
                            with self.assertRaises(ValidationError):
                                self.list()
                            with self.assertRaises(ValidationError):
                                self.load(entry)
                        with self.assertRaises((ValidationError,storage.TemplateDraftConflict)):
                            self.create(saved["revision"],path=["qa_other_instance"])
                        self.assertEqual(self.files(),before)
                        self.assertEqual(self.outside(),outside)
                        self.assertEqual(external.read_bytes(),original)
                    finally:
                        if kind=="directory":path.rmdir()
                        else:path.unlink()
            backup.rename(path)
        self.assertEqual(self.list()["entries"],[entry])
        # Refuse arbitrary caller-supplied file paths/ID spellings before any
        # path resolution, regardless of a matching digest.
        before=self.files()
        for ident in ("../index.json",str(self.index),"a"*63,"A"*64,"",None):
            with self.subTest(id=ident):
                with self.assertRaises(ValidationError):
                    self.service._load_template_draft(ident,entry["snapshot_sha256"])
        with self.assertRaises(ValidationError):
            self.service._load_template_draft(entry["id"],"0"*64)
        self.assertEqual(self.files(),before)

    def test_symlink_store_root_cannot_be_used_as_an_alias(self):
        self.setup_source()
        saved=self.create()
        entry=saved["entry"]
        original=self.home.with_name("external-template-fixture")
        self.home.rename(original)
        try:
            try:
                os.symlink(original,self.home,target_is_directory=True)
            except (OSError,NotImplementedError) as exc:
                self.skipTest("host cannot create directory symlink: %s"%exc)
            outside=self.outside()
            with self.assertRaises(ValidationError):
                self.list()
            with self.assertRaises(ValidationError):
                self.load(entry)
            with self.assertRaises((ValidationError,storage.TemplateDraftConflict)):
                self.create(saved["revision"],path=["qa_other_instance"])
            self.assertEqual(self.outside(),outside)
        finally:
            if self.home.is_symlink():self.home.unlink()
            original.rename(self.home)
        self.assertEqual(self.list()["entries"],[entry])

    @unittest.skipUnless(os.name=="nt","Windows junction/reparse point requires Windows")
    def test_windows_real_directory_junction_rejected(self):
        self.setup_source()
        saved=self.create()
        entry=saved["entry"]
        original=self.home.with_name("external-junction-store")
        self.home.rename(original)
        junction=False
        try:
            result=subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(self.home),str(original)],
                                  capture_output=True,timeout=15)
            if result.returncode:
                self.skipTest("Windows runner could not create directory junction (exit %d)"%result.returncode)
            junction=True
            self.assertTrue(self.home.lstat().st_file_attributes&0x400)
            outside=self.outside()
            with self.assertRaises(ValidationError):self.list()
            with self.assertRaises(ValidationError):self.load(entry)
            with self.assertRaises((ValidationError,storage.TemplateDraftConflict)):
                self.create(saved["revision"],path=["qa_other_instance"])
            self.assertEqual(self.outside(),outside)
        finally:
            if junction:os.rmdir(self.home)
            original.rename(self.home)
        self.assertEqual(self.list()["entries"],[entry])

    def test_real_64_entry_capacity_and_index_wire_bound(self):
        # Construct one genuine one-leaf local definition and 65 real instances
        # in a persisted graph. Seed capacity using 64 individually validated
        # source envelopes rather than O(n²) production writes, then exercise
        # the real list/validate/create paths at the boundary.
        self.assertEqual(storage.MAX_TEMPLATE_DRAFTS,64)
        self.assertEqual(storage.MAX_TEMPLATE_DRAFT_INDEX_BYTES,256*1024)
        begin=self.fixture.call("load")
        state=self.fixture.call("compose",begin,ids=["output"],name="Capacity")
        raw=copy.deepcopy(state["graph"])
        module=raw["composites"][-1]
        owner=next(n for n in raw["nodes"] if n["ref"]==identity(module))
        raw["edges"]=[]
        raw["nodes"]=[dict(copy.deepcopy(owner),id="capacity_%02d"%i) for i in range(65)]
        self.state=self.fixture.persist(raw)
        self.outer=module
        self.path=["capacity_00"]
        first=self.create()
        index=self.disk_index()
        host,store,doc,graph=self.service._load(self.workspace)
        common=dict(workspace=self.workspace,host=host,stored_revision=self.state["revision"],
                    expected_revision=self.state["revision"],doc=doc,graph=graph,ref=identity(module),sha256=module["sha256"])
        for i in range(1,64):
            snapshot=domain.capture_template_draft(path=["capacity_%02d"%i],**common)
            data=domain.serialize_template_draft(snapshot,snapshot["origin"])
            entry=dict(id=sha(canonical(snapshot["origin"])),origin=snapshot["origin"],
                       snapshot_sha256=sha(data),size=len(data),label=module["name"])
            path=self.snap_path(entry);path.parent.mkdir()
            path.write_bytes(data)
            index["entries"].append(entry)
        index["entries"].sort(key=lambda e:e["id"])
        self.index.write_bytes(json.dumps(index,ensure_ascii=False).encode())
        current=self.list()
        self.assertEqual(len(current["entries"]),64)
        before=self.files();outside=self.outside()
        with self.assertRaises(ValidationError):
            self.create(current["revision"],path=["capacity_64"])
        self.assertEqual(self.files(),before)
        self.assertEqual(self.outside(),outside)
        self.assertEqual(self.create(current["revision"])["status"],"already-saved")
        self.assertEqual(self.files(),before)
