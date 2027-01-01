"""Independent real .120 promotion/proof HTTP QA; only synthetic workspaces.

Promotion may add exact local manifests/index, never modify source, working
copy, or preexisting versions. Proof is a read of a frozen proposal, not a
replay, and manually adding an installed node is a separate graph operation.
"""
import base64
import copy
import hashlib
import importlib
import json
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath, PureWindowsPath
from unittest.mock import patch

import test_template_draft_work_http as prior
from template_draft_work_fixture import seed, ref_of, EXPORTS
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.native_close import NativeCloseGate, CloseGateConflict
from workflow_studio.catalog import canonical, digest
from workflow_studio.model import Registry, MAX_COMPOSITES
from workflow_studio.module_paths import manifest_path
from workflow_studio.storage import ModuleLibrary, MAX_LIBRARY, _module_lock
from workflow_studio.runtime.task_profile import _bytes

SAVE="template-draft-work-save-module"
PROOF="template-draft-work-module-proof"

def sha(data): return hashlib.sha256(data).hexdigest()


def inside_workspace(relative, workspace):
    # Keys are normalized to POSIX separators before entering this boundary.
    # Component comparison forbids similarly named siblings and parent escape.
    parts=PurePosixPath(relative).parts
    return parts[:2]==("drafts",workspace) and ".." not in parts

def save_request(entry, revision):
    return dict(api=1,action=SAVE,id=entry["id"],snapshotSha256=entry["snapshot_sha256"],revision=revision)

def proof_request(entry, overrides):
    return dict(api=1,action=PROOF,id=entry["id"],snapshotSha256=entry["snapshot_sha256"],overrides=copy.deepcopy(overrides))

def expected_manifest(entry, snapshot, overrides):
    """Independent user-contract derivation: never call production promotion logic."""
    root=copy.deepcopy(snapshot["definition"])
    root["module_id"]="local.graph."+sha(canonical(dict(domain="template-work-module-v1",id=entry["id"],
                                                   snapshotSha256=entry["snapshot_sha256"],overrides=overrides)))
    root["version"]="1.0.0"
    suffix=" · 副本 "+root["module_id"].rsplit(".",1)[-1][:8]
    root["name"]=root["name"][:100-len(suffix)]+suffix
    for row in overrides:
        step=next(s for s in root["steps"] if s["id"]==row["stepId"])
        step["params"][row["field"]]=row["value"]
    root.pop("sha256");root["sha256"]=digest(root)
    return root,sorted([root,*snapshot["dependencies"]],key=ref_of)


class TemplateDraftModuleHTTPQA(unittest.TestCase):
    def setUp(self):
        # Composition instead of inheriting .119 tests (discovery must not run
        # those 11 tests twice). Reuse its real server, fixture and receipts.
        self.fixture=prior.TemplateDraftWorkHTTPQA("runTest");self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root=self.fixture.root;self.drafts=self.fixture.drafts;self.library=self.fixture.library
        self.library_root=self.library/"module_library";self.index=self.library_root/"index.json"
        self.lock=self.library/".modules.lock";self.store=self.fixture.store
        self.start=self.fixture.start

    def bytes(self,root):
        # Opaque neighboring bytes and directory existence; no link traversal.
        return {p.relative_to(root).as_posix(): (p.read_bytes() if p.is_file() and not p.is_symlink() else None)
                for p in root.rglob("*")}

    def protected(self):
        return {**{"drafts/"+k:v for k,v in self.bytes(self.drafts).items()},
                "library/opaque.json":(self.library/"opaque.json").read_bytes()}

    def all_bytes(self): return self.bytes(self.root)
    def snapshot(self,e): return json.loads((self.store/"snapshots"/e["id"]/"draft.json").read_bytes())
    def expected(self,e,rows): return expected_manifest(e,self.snapshot(e),rows)

    def edit(self,post,f,entry,revision,field,value,step=None):
        return self.fixture.edit(post,f,entry,revision,prior.op(step or f["camera"],field,value))

    def seeded(self,post,host="maya",entry_name="entry"):
        f=seed(self.drafts,host);e=f[entry_name]
        value,state=self.edit(post,f,e,"new","fps",24)
        return f,e,value,state

    def check(self, value, entry, rows, status, *, revision=None, added=None):
        keys={"api","id","snapshotSha256","ref","sha256","status","indexRevision","index_base64","closure"}
        if revision is not None:keys|={"revision","added"}
        self.assertEqual(set(value),keys);self.assertEqual(value["api"],1)
        self.assertEqual(value["id"],entry["id"]);self.assertEqual(value["snapshotSha256"],entry["snapshot_sha256"])
        root,closure=self.expected(entry,rows);ref=ref_of(root)
        self.assertEqual(root["visibility"],"private");self.assertEqual(root["schema"],2)
        self.assertEqual(value["ref"],ref);self.assertEqual(value["sha256"],root["sha256"])
        self.assertEqual(value["status"],status)
        if revision is not None:
            self.assertEqual(value["revision"],revision);self.assertEqual(value["added"],added)
        if self.index.exists():
            raw=base64.b64decode(value["index_base64"],validate=True)
            self.assertEqual(value["index_base64"],base64.b64encode(raw).decode())
            self.assertEqual(self.index.read_bytes(),raw)
            self.assertEqual(value["indexRevision"],"stored:"+sha(raw))
            index=json.loads(raw);self.assertEqual(set(index),{"schema","legacy_sha256","entries"});self.assertEqual(index["schema"],1)
            byref={r["ref"]:r for r in index["entries"]}
            self.assertEqual(len(byref),len(index["entries"]))
        else:
            byref={};self.assertEqual(value["indexRevision"],"new");self.assertIsNone(value["index_base64"])
        if status=="not-found":
            self.assertEqual(value["closure"],[]);self.assertNotIn(ref,byref)
        else:
            self.assertEqual([r["ref"] for r in value["closure"]],[ref_of(r) for r in closure])
            registry=Registry(closure)
            for receipt,expected in zip(value["closure"],closure):
                ident=ref_of(expected);self.assertEqual(set(receipt),{"ref","sha256","dcc","body_base64"})
                self.assertEqual({k:receipt[k] for k in ("ref","sha256","dcc")},byref[ident])
                self.assertEqual(receipt["sha256"],expected["sha256"])
                expect_host=entry["origin"]["host"]
                self.assertTrue(registry.dcc_tags(ident)<={expect_host,"common"})
                data=base64.b64decode(receipt["body_base64"],validate=True)
                self.assertEqual(base64.b64encode(data).decode(),receipt["body_base64"])
                on_disk=manifest_path(self.library_root,receipt["dcc"],ident).read_bytes()
                self.assertEqual(json.loads(on_disk),expected)
                self.assertEqual(data,canonical(json.loads(on_disk)))
                self.assertEqual(json.loads(data),expected)
            installed=ModuleLibrary(self.library).load()
            self.assertIn(root,installed)
            self.assertNotEqual(ref,self.snapshot(entry)["origin"]["ref"])
        return root,closure

    def proof(self,post,e,rows,status):
        before=self.all_bytes();code,value=post(proof_request(e,rows));self.assertEqual(code,200,value)
        self.check(value,e,rows,status);self.assertEqual(self.all_bytes(),before,"proof must not write or create locks")
        return value

    def save(self,post,e,value,state,status,added):
        before=self.protected();code,result=post(save_request(e,value["revision"]));self.assertEqual(code,200,result)
        self.check(result,e,state["overrides"],status,revision=value["revision"],added=added)
        self.assertEqual(self.protected(),before)
        return result

    def load_graph(self,post,workspace):
        code,data=post(dict(api=1,action="load",workspace=workspace));self.assertEqual(code,200,data);return data

    def catalog(self,post,workspace,graph):
        code,data=post(dict(api=1,action="catalog",workspace=workspace,revision=graph["revision"]));self.assertEqual(code,200,data)
        self.assertTrue(data["available"],data);return {m["ref"]:m for m in data["modules"]}

    def add(self,post,workspace,graph,module):
        return post(dict(api=1,action="edit",workspace=workspace,revision=graph["revision"],operations=[dict(kind="add-installed",id="qa_promoted",ref=module["ref"],sha256=module["sha256"],params={},x=55,y=77)]))

    def test_workspace_boundary_accepts_exact_windows_and_posix_components_only(self):
        for path_type in (PureWindowsPath,PurePosixPath):
            for parts,want in ((('drafts','maya-blank'),True),
                               (('drafts','maya-blank','workspace.json'),True),
                               (('drafts','maya-blank','state','part.json'),True),
                               (('drafts','maya-blank-copy','workspace.json'),False),
                               (('drafts','blender-blank','workspace.json'),False),
                               (('drafts','maya-blank','..','elsewhere.json'),False),
                               (('library','maya-blank','workspace.json'),False)):
                with self.subTest(path_type=path_type.__name__,parts=parts):
                    self.assertIs(inside_workspace(path_type(*parts).as_posix(),"maya-blank"),want)

    def test_two_hosts_actual_promotion_catalog_and_manual_add_with_originals_retained(self):
        fixtures={host:seed(self.drafts,host) for host in EXPORTS}
        witnesses=[]
        with self.start() as (_,post,token):
            for host,f in fixtures.items():
                e=f["entry"]
                # Explicitly install the ORIGINAL local definition + nested
                # dependency by the existing user action. Promotion cannot
                # overwrite it or move its version; its dependencies may be
                # reused unchanged. No new graph mutation while promoting.
                source=f["state"]
                code,prior_module=post(dict(api=1,action="save-embedded",workspace=f["workspace"],revision=source["revision"],ref=ref_of(f["manifest"]),sha256=f["manifest"]["sha256"]))
                self.assertEqual(code,200,prior_module)
                files={p:p.read_bytes() for p in self.library_root.rglob("manifest.json")}
                self.assertIn(ref_of(f["manifest"]),[ref_of(m) for m in ModuleLibrary(self.library).load()])
                before=self.all_bytes();self.assertEqual(post(save_request(e,"new"))[0],409);self.assertEqual(self.all_bytes(),before)
                value,state=self.edit(post,f,e,"new","fps",24)
                z=next(r for r in f["expected"] if r["field"]=="zip")
                value,state=self.edit(post,f,e,value["revision"],"zip",not z["baseValue"],z["stepId"])
                rows=state["overrides"]
                missing=self.proof(post,e,rows,"not-found")
                saved=self.save(post,e,value,state,"saved",1)
                self.assertEqual(saved["ref"],missing["ref"])
                self.assertEqual(saved["sha256"],missing["sha256"])
                committed=self.all_bytes()
                self.save(post,e,value,state,"already-saved",0)
                self.assertEqual(self.all_bytes(),committed)
                self.proof(post,e,rows,"available")
                for p,raw in files.items():self.assertEqual(p.read_bytes(),raw)
                # Correct host receives actual new root, wrong host cannot see
                # or add it. Only manual add-installed creates one graph edit.
                workspace=host+"-blank";other=("blender" if host=="maya" else "maya")+"-blank"
                graph=self.load_graph(post,workspace);foreign=self.load_graph(post,other)
                catalog=self.catalog(post,workspace,graph)
                self.assertIn(saved["ref"],catalog);self.assertEqual(catalog[saved["ref"]]["sha256"],saved["sha256"])
                self.assertNotIn(saved["ref"],self.catalog(post,other,foreign))
                protected=self.all_bytes();self.assertEqual(self.add(post,other,foreign,saved)[0],400);self.assertEqual(self.all_bytes(),protected)
                bad_pin=dict(saved,sha256="0"*64);self.assertEqual(self.add(post,workspace,graph,bad_pin)[0],400);self.assertEqual(self.all_bytes(),protected)
                code,added=self.add(post,workspace,graph,saved);self.assertEqual(code,200,added)
                self.assertNotEqual(added["revision"],graph["revision"])
                nodes=added["graph"]["nodes"];self.assertEqual([n["id"] for n in nodes if n["ref"]==saved["ref"]],["qa_promoted"])
                root,closure=self.expected(e,rows)
                embedded={ref_of(m):m for m in added["graph"]["composites"]}
                for m in closure:self.assertEqual(embedded[ref_of(m)],m)
                # No other graph/data changed. Manual add belongs to target
                # blank only; original saved graphs and work bytes unchanged.
                after=self.all_bytes()
                changed={k for k in set(protected)|set(after) if protected.get(k)!=after.get(k) or (k in protected)!=(k in after)}
                self.assertTrue(changed);self.assertTrue(all(inside_workspace(k,workspace) for k in changed),changed)
                witnesses.append((f,e,rows,saved))
        with self.start() as (_,post,new_token):
            self.assertNotEqual(token,new_token)
            for f,e,rows,saved in witnesses:
                self.assertEqual(post(proof_request(e,rows),headers={"X-Studio-Session":token})[0],403)
                actual=self.proof(post,e,rows,"available");self.assertEqual(actual["ref"],saved["ref"])
                graph=self.load_graph(post,f["host"]+"-blank")
                self.assertIn(saved["ref"],[n["ref"] for n in graph["graph"]["nodes"]])

    def test_effective_identity_across_undo_redo_stale_save_and_frozen_old_proof(self):
        with self.start() as (_,post,_):
            f,e,a,sa=self.seeded(post)
            original=self.save(post,e,a,sa,"saved",len(self.expected(e,sa["overrides"])[1]))
            b,sb=self.edit(post,f,e,a["revision"],"fps",30)
            before=self.all_bytes();self.assertEqual(post(save_request(e,a["revision"]))[0],409);self.assertEqual(self.all_bytes(),before)
            self.proof(post,e,sa["overrides"],"available")
            next_module=self.save(post,e,b,sb,"saved",1)
            self.assertNotEqual(original["ref"],next_module["ref"])
            undone,reverted=self.fixture.edit(post,f,e,b["revision"],{"kind":"undo"})
            self.assertNotEqual(undone["revision"],a["revision"]);self.assertEqual(reverted["overrides"],sa["overrides"])
            same=self.save(post,e,undone,reverted,"already-saved",0);self.assertEqual(same["ref"],original["ref"])
            redone,state=self.fixture.edit(post,f,e,undone["revision"],{"kind":"redo"})
            same=self.save(post,e,redone,state,"already-saved",0);self.assertEqual(same["ref"],next_module["ref"])
            empty,no_changes=self.edit(post,f,e,redone["revision"],"fps",0)
            self.assertEqual(no_changes["overrides"],[])
            before=self.all_bytes();self.assertEqual(post(save_request(e,empty["revision"]))[0],400);self.assertEqual(self.all_bytes(),before)
            self.proof(post,e,sa["overrides"],"available");self.proof(post,e,sb["overrides"],"available")
            # Same definition, identical edits in another immutable draft
            # origin still receive an independent private identity.
            p=f["peer"];v,sp=self.edit(post,f,p,"new","fps",24)
            peer=self.save(post,p,v,sp,"saved",1);self.assertNotEqual(peer["ref"],original["ref"])

    def test_exact_request_scope_invalid_proposals_and_no_authority_expansion(self):
        with self.start() as (_,post,_):
            f,e,a,sa=self.seeded(post);good=save_request(e,a["revision"]);proof=proof_request(e,sa["overrides"])
            before=self.all_bytes()
            for request in (dict(good,api=True),dict(good,id="../x"),dict(good,snapshotSha256="0"*64),dict(good,revision="bad"),dict(good,overrides=sa["overrides"]),dict(good,visibility="public"),dict(good,ref="local.graph.inject@1.0.0"),
                            dict(proof,revision=a["revision"]),dict(proof,overrides=[]),dict(proof,overrides=[prior.op(f["camera"],"fps",0)]),dict(proof,overrides=[prior.op(f["camera"],"fps",True)]),dict(proof,overrides=[prior.op(f["camera"],"width",65)]),dict(proof,overrides=[prior.op(f["camera"],"fps",241)]),dict(proof,overrides=[prior.op(f["camera"],"mp4",False)]),dict(proof,overrides=[prior.op(f["bound"],"zip",False)]),dict(proof,overrides=[prior.op(f["nested"],"zip",True)]),dict(proof,overrides=[prior.op(f["output"],"directory","x")]),dict(proof,overrides=[prior.op(f["source"],"host","blender")]),dict(proof,overrides=sa["overrides"]*2)):
                with self.subTest(action=request["action"],keys=sorted(request)):
                    code,value=post(request);self.assertEqual(code,400,value);self.assertEqual(self.all_bytes(),before)
            for headers in ({"X-Studio-Session":"bad"},{"Origin":"https://example.invalid"}):
                self.assertEqual(post(good,headers=headers)[0],403);self.assertEqual(post(proof,headers=headers)[0],403)
                self.assertEqual(self.all_bytes(),before)
            for action in ("template-draft-work-install", "template-draft-work-publish", "template-draft-work-run", "template-draft-work-delete"):
                self.assertEqual(post(dict(good,action=action))[0],400);self.assertEqual(self.all_bytes(),before)
            self.proof(post,e,sa["overrides"],"not-found")

    def test_store_locks_legacy_only_hardlinks_and_tampered_index_fail_closed(self):
        with self.start() as (_,post,_):
            f,e,value,state=self.seeded(post);good=save_request(e,value["revision"]);proof=proof_request(e,state["overrides"])
            # A .119 legacy aggregate may be read by existing catalog but
            # .120 must not migrate or write it behind the user's back.
            legacy=self.library/"modules.json"
            snapshot=self.snapshot(e)
            legacy.write_bytes(json.dumps(dict(schema=1,modules=[*snapshot["dependencies"],snapshot["definition"]])).encode())
            before=self.all_bytes();self.assertEqual(post(good)[0],400);self.assertEqual(post(proof)[0],400);self.assertEqual(self.all_bytes(),before)
            self.assertFalse(self.index.exists());legacy.unlink()
            with _module_lock(self.library):
                before=self.protected();code,_=post(good);self.assertEqual(code,409);self.assertEqual(self.protected(),before);self.assertFalse(self.index.exists())
            before=self.protected()
            with _module_lock(self.fixture.path(e).parent):
                code,_=post(good);self.assertEqual(code,409);self.assertFalse(self.index.exists())
            self.assertEqual(self.protected(),before)
            saved=self.save(post,e,value,state,"saved",len(self.expected(e,state["overrides"])[1]))
            # Corrupt or aliased committed authority may not become a valid
            # receipt or be repaired/migrated by either new action.
            root_row=next(r for r in saved["closure"] if r["ref"]==saved["ref"])
            module=manifest_path(self.library_root,root_row["dcc"],root_row["ref"])
            for target in (self.index,module):
                duplicate=target.with_name("qa-hardlink.json");os.link(target,duplicate)
                try:
                    before=self.all_bytes();self.assertEqual(post(proof)[0],400);self.assertEqual(post(good)[0],400);self.assertEqual(self.all_bytes(),before)
                finally:duplicate.unlink()
            self.proof(post,e,state["overrides"],"available")
            raw=self.index.read_bytes();self.index.write_bytes(b'{"schema":1,"schema":1,"legacy_sha256":null,"entries":[]}')
            try:
                before=self.all_bytes();self.assertEqual(post(proof)[0],400);self.assertEqual(post(good)[0],400);self.assertEqual(self.all_bytes(),before)
            finally:self.index.write_bytes(raw)
            self.proof(post,e,state["overrides"],"available")

    def test_existing_indexed_legacy_backup_and_manifest_bytes_stay_exact(self):
        with self.start() as (_,post,_):
            f,e,value,state=self.seeded(post)
            env=self.snapshot(e);legacy=self.library/"modules.json"
            # Legal unrelated schema-1 installed module options can contain
            # real floating JSON numbers. Current schema-2 graph definitions
            # neutralize private options and have no builtin number fields;
            # do not invent an illegal graph dependency just for lexical QA.
            old_number=copy.deepcopy(env["dependencies"][0]);old_number["schema"]=1
            old_number["module_id"]="local.graph.qa.legacy.number"
            for key in ("license","edges","inputs","outputs","sha256"):old_number.pop(key)
            old_number["steps"][0]["params"]["options"]={"synthetic_tolerance":1e-7}
            old_number["sha256"]=digest(old_number)
            legacy_raw=json.dumps(dict(schema=1,modules=[*env["dependencies"],env["definition"],old_number]),ensure_ascii=False,separators=(",",":")).encode()
            legacy.write_bytes(legacy_raw)
            # Explicit previous-generation library migration, outside .120.
            library=ModuleLibrary(self.library);originals=library.load();library.save(originals)
            backup=library._legacy_backup_path(sha(legacy_raw));self.assertEqual(backup.read_bytes(),legacy_raw)
            old_index=json.loads(self.index.read_bytes());self.assertEqual(old_index["legacy_sha256"],sha(legacy_raw))
            dependency=next(r for r in old_index["entries"] if r["ref"]==ref_of(env["dependencies"][0]))
            path=manifest_path(self.library_root,dependency["dcc"],dependency["ref"])
            # Existing valid independent bytes may differ from the serializer.
            # Preserve raw bytes; proof carries canonical same-read manifest.
            noncanonical=b"\xef\xbb\xbf"+path.read_bytes()+b" \n";path.write_bytes(noncanonical)
            unrelated=next(r for r in old_index["entries"] if r["ref"]==ref_of(old_number))
            unrelated_path=manifest_path(self.library_root,unrelated["dcc"],unrelated["ref"])
            raw_number=unrelated_path.read_bytes();self.assertIn(b"1e-07",raw_number)
            alternate_number=b"\xef\xbb\xbf"+raw_number.replace(b"1e-07",b"1e-7")
            self.assertEqual(json.loads(alternate_number),old_number);unrelated_path.write_bytes(alternate_number)
            before={p:p.read_bytes() for p in self.library_root.rglob("manifest.json")}
            saved=self.save(post,e,value,state,"saved",1)
            proof=self.proof(post,e,state["overrides"],"available")
            self.assertEqual(base64.b64decode(next(r for r in proof["closure"] if r["ref"]==dependency["ref"])["body_base64"]),canonical(json.loads(noncanonical)))
            self.assertEqual(path.read_bytes(),noncanonical)
            self.assertEqual(unrelated_path.read_bytes(),alternate_number)
            new_index=json.loads(self.index.read_bytes())
            self.assertEqual(new_index["entries"][:-1],old_index["entries"])
            self.assertEqual(new_index["entries"][-1]["ref"],saved["ref"])
            self.assertEqual(new_index["legacy_sha256"],old_index["legacy_sha256"])
            self.assertEqual(legacy.read_bytes(),legacy_raw);self.assertEqual(backup.read_bytes(),legacy_raw)
            for p,data in before.items():self.assertEqual(p.read_bytes(),data)

    def test_module_capacity_additional_root_rejected_without_index_or_existing_version_writes(self):
        with self.start() as (_,post,_):
            f,e,value,state=self.seeded(post)
            snapshot=self.snapshot(e)
            # Use the fixture's actual one-step nested definition, not the
            # large multi-step outer root. All original dependency pins stay
            # installed, so promotion would add exactly ONE new root. Prove
            # even the hypothetical 65 manifests fit the byte budget; the
            # request must fail specifically at the entry-count boundary.
            filled=list(snapshot["dependencies"])
            small=next(m for m in filled if len(m["steps"])==1 and m["steps"][0]["ref"].startswith("builtin."))
            for i in range(MAX_COMPOSITES-len(filled)):
                m=copy.deepcopy(small);m["module_id"]="local.graph.qa.capacity.%02d"%i;m.pop("sha256");m["sha256"]=digest(m);filled.append(m)
            root,closure=self.expected(e,state["overrides"])
            self.assertEqual(len(filled),64)
            self.assertEqual({ref_of(m) for m in closure}-{ref_of(m) for m in filled},{ref_of(root)})
            self.assertLess(len(_bytes(dict(schema=1,modules=[*filled,root]))),MAX_LIBRARY)
            library=ModuleLibrary(self.library);library.load();library.save(filled)
            self.assertEqual(len(library.load()),64)
            self.assertEqual(len(json.loads(self.index.read_bytes())["entries"]),64)
            self.assertLess(sum(p.stat().st_size for p in self.library_root.rglob("manifest.json"))+len(_bytes(root)),MAX_LIBRARY)
            self.proof(post,e,state["overrides"],"not-found")
            before=self.all_bytes();code,result=post(save_request(e,value["revision"]));self.assertEqual(code,400,result)
            self.assertEqual(self.all_bytes(),before)

    def test_actual_index_commit_failure_invisible_orphans_and_postcommit_proof(self):
        # Only the atomic publish is injected. All manifest/index bytes and
        # orphan visibility remain controlled by the true production store.
        production=importlib.import_module("workflow_studio.authoring.template_draft_module")
        original=production._replace
        with self.start() as (_,post,_):
            f,e,value,state=self.seeded(post);rows=state["overrides"];good=save_request(e,value["revision"])
            protected=self.protected();calls=[]
            def fail_before(path,data):
                self.assertEqual(Path(path),self.index);calls.append("before");raise OSError("synthetic index failure before replace")
            with patch.object(production,"_replace",fail_before):
                code,_=post(good);self.assertEqual(code,503)
            self.assertEqual(calls,["before"]);self.assertFalse(self.index.exists());self.assertEqual(self.protected(),protected)
            orphan={p:p.read_bytes() for p in self.library_root.rglob("manifest.json")};self.assertTrue(orphan)
            self.proof(post,e,rows,"not-found")
            # A byte-modified orphan is invisible but cannot be reused or
            # silently overwritten by a later explicit identical request.
            victim=next(iter(orphan));victim.write_bytes(orphan[victim]+b" ")
            tampered=self.all_bytes();self.assertEqual(post(good)[0],400)
            self.assertEqual(self.all_bytes(),tampered);self.assertFalse(self.index.exists())
            victim.write_bytes(orphan[victim])
            self.assertFalse(self.catalog(post,"maya-blank",self.load_graph(post,"maya-blank")))
            def fail_after(path,data):
                self.assertEqual(Path(path),self.index);calls.append("after");original(path,data);raise OSError("synthetic lost receipt after index replace")
            with patch.object(production,"_replace",fail_after):
                code,_=post(good);self.assertIn(code,(409,503))
            self.assertEqual(calls,["before","after"]);self.assertTrue(self.index.exists())
            self.assertEqual(self.protected(),protected)
            for p,data in orphan.items():self.assertEqual(p.read_bytes(),data)
            self.proof(post,e,rows,"available")
            before=self.all_bytes();self.save(post,e,value,state,"already-saved",0);self.assertEqual(self.all_bytes(),before)

    def test_true_manifest_changes_at_final_proof_and_positive_receipt_are_not_confirmed(self):
        production=importlib.import_module("workflow_studio.authoring.template_draft_module")
        work=production.TemplateDraftWorkStore
        with self.start() as (_,post,_):
            f,e,value,state=self.seeded(post);rows=state["overrides"]
            saved=self.save(post,e,value,state,"saved",len(self.expected(e,rows)[1]))
            paths={r["ref"]:manifest_path(self.library_root,r["dcc"],r["ref"]) for r in saved["closure"]}
            target=paths[saved["ref"]];dep=next(p for ref,p in paths.items() if ref!=saved["ref"])
            original_index=self.index.read_bytes();protected=self.protected();old_confirm=work._confirm_base
            # proof calls _confirm_base after its first complete installed
            # snapshot. Real same-index byte drift/deletion is also rejected
            # when the altered dependency still parses to identical content.
            for victim,mutation in ((target,"whitespace"),(dep,"delete")):
                raw=victim.read_bytes();hits=[]
                def alter_after_base(service,*args,**kw):
                    result=old_confirm(service,*args,**kw);hits.append(1)
                    if mutation=="delete":victim.unlink()
                    else:victim.write_bytes(raw+b" ")
                    return result
                try:
                    with patch.object(work,"_confirm_base",alter_after_base):
                        code,_=post(proof_request(e,rows));self.assertEqual(code,409)
                    self.assertEqual(hits,[1]);self.assertEqual(self.index.read_bytes(),original_index)
                    self.assertEqual(self.protected(),protected)
                finally:victim.write_bytes(raw)
                self.proof(post,e,rows,"available")
            # An already-saved positive receipt must likewise recheck every
            # body after the third work-confirm point (outer lock, library
            # lock, immediate final confirm). No append or stale body receipt.
            old_raw=work._confirm_raw;raw=dep.read_bytes();hits=[]
            def alter_duplicate(service,*args,**kw):
                result=old_raw(service,*args,**kw);hits.append(1)
                if len(hits)==3:dep.write_bytes(raw+b" ")
                return result
            try:
                with patch.object(work,"_confirm_raw",alter_duplicate):self.assertEqual(post(save_request(e,value["revision"]))[0],409)
                self.assertEqual(len(hits),3);self.assertEqual(self.index.read_bytes(),original_index);self.assertEqual(self.protected(),protected)
            finally:dep.write_bytes(raw)
            # Genuine new index commit, dependency altered only after commit
            # at final work confirmation. Never claim success or undo commit.
            latest,newstate=self.edit(post,f,e,value["revision"],"fps",30)
            expected,_=self.expected(e,newstate["overrides"]);protected=self.protected();hits=[]
            def alter_postcommit(service,*args,**kw):
                result=old_raw(service,*args,**kw);hits.append(1)
                if len(hits)==4:dep.unlink()
                return result
            try:
                with patch.object(work,"_confirm_raw",alter_postcommit):self.assertEqual(post(save_request(e,latest["revision"]))[0],409)
                self.assertEqual(len(hits),4);self.assertNotEqual(self.index.read_bytes(),original_index)
                self.assertIn(ref_of(expected),[r["ref"] for r in json.loads(self.index.read_bytes())["entries"]])
                self.assertEqual(self.protected(),protected)
                self.assertEqual(post(proof_request(e,newstate["overrides"]))[0],400)
            finally:dep.write_bytes(raw)
            self.proof(post,e,newstate["overrides"],"available")

    def test_real_staged_addition_changed_deleted_or_hardlinked_cannot_advance_index(self):
        production=importlib.import_module("workflow_studio.authoring.template_draft_module")
        work=production.TemplateDraftWorkStore;old_confirm=work._confirm_raw
        with self.start() as (_,post,_):
            f,e,value,state=self.seeded(post)
            # Keep a genuinely committed old index and closure as witness.
            self.save(post,e,value,state,"saved",len(self.expected(e,state["overrides"])[1]))
            old_index=self.index.read_bytes();prior_manifests={p:p.read_bytes() for p in self.library_root.rglob("manifest.json")}
            for fps,mutation in ((27,"whitespace"),(28,"delete"),(29,"hardlink")):
                value,state=self.edit(post,f,e,value["revision"],"fps",fps)
                root,_=self.expected(e,state["overrides"]);victim=manifest_path(self.library_root,"maya",ref_of(root))
                alias=self.root/("qa-alias-"+str(fps));hits=[];original=[];protected=self.protected()
                def fault(service,*args,**kw):
                    result=old_confirm(service,*args,**kw);hits.append(1)
                    if len(hits)==3:
                        self.assertTrue(victim.exists(),"fault must be after actual publish and before index replace")
                        original.append(victim.read_bytes())
                        if mutation=="whitespace":victim.write_bytes(original[0]+b" ")
                        elif mutation=="delete":victim.unlink()
                        else:os.link(victim,alias);self.assertGreaterEqual(victim.stat().st_nlink,2)
                    return result
                try:
                    with patch.object(work,"_confirm_raw",fault):self.assertEqual(post(save_request(e,value["revision"]))[0],409)
                    self.assertEqual(len(hits),3);self.assertEqual(len(original),1)
                    self.assertEqual(self.index.read_bytes(),old_index)
                    self.assertEqual(self.protected(),protected)
                    for p,raw in prior_manifests.items():self.assertEqual(p.read_bytes(),raw)
                    self.proof(post,e,state["overrides"],"not-found")
                finally:
                    if alias.exists():alias.unlink()
                    if original:victim.write_bytes(original[0])
            self.assertEqual(self.index.read_bytes(),old_index)

    def test_actual_close_admission_freezes_new_save_and_proof_during_held_commit(self):
        with self.start(native_project=True,native_close_gate=NativeCloseGate) as (server,post,_):
            f,e,value,state=self.seeded(post);gate=server.native_close_gate
            checkpoint=("d"*32,f["workspace"],f["state"]["revision"])
            good=save_request(e,value["revision"]);proof=proof_request(e,state["overrides"])
            original=GraphAuthoring.dispatch;arrived=threading.Event();release=threading.Event();hits=[]
            def hold(service,req):
                result=original(service,req)
                if req.get("action")==SAVE:
                    hits.append(1);arrived.set()
                    if not release.wait(8):raise TimeoutError("QA held promotion ACK")
                return result
            before=self.protected()
            with patch.object(GraphAuthoring,"dispatch",hold),ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(post,good)
                try:
                    self.assertTrue(arrived.wait(5));self.assertTrue(self.index.exists())
                    with self.assertRaises(CloseGateConflict):gate.prepare(*checkpoint)
                finally:release.set()
                code,result=future.result(timeout=10)
            self.assertEqual(code,200,result);self.assertEqual(hits,[1]);self.assertEqual(self.protected(),before)
            self.assertEqual(gate.prepare(*checkpoint)["status"],"sealed")
            committed=self.all_bytes()
            for req in (good,proof):
                self.assertEqual(post(req)[0],409);self.assertEqual(post(req,headers={"X-Studio-Session":"bad"})[0],403)
                self.assertEqual(self.all_bytes(),committed)
            self.assertEqual(gate.cancel(*checkpoint)["status"],"released")
            self.proof(post,e,state["overrides"],"available");self.assertEqual(self.all_bytes(),committed)

if __name__=="__main__":unittest.main()
