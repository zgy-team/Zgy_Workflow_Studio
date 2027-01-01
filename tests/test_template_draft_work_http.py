"""Independent actual loopback work-state CAS and restricted editable fields."""
import base64
import copy
import hashlib
import json
import os
import re
import stat
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from launch_web_studio import server_for
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.catalog import canonical, digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.authoring.native_close import NativeCloseGate, CloseGateConflict
from workflow_studio.authoring import template_draft_work_store as work_store
from template_draft_work_fixture import seed, EXPORTS

LOAD="template-draft-work-load"
EDIT="template-draft-work-edit"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def op(step,field,value):
    return dict(kind="set-step-default",stepId=step,field=field,value=value)

class TemplateDraftWorkHTTPQA(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.drafts=self.root/"drafts";self.drafts.mkdir()
        self.store=self.drafts/"module_drafts";self.work=self.store/"workspaces"
        self.library=self.root/"library";self.library.mkdir()
        (self.library/"opaque.json").write_bytes(b"unrelated modules")
        (self.drafts/"queue.private").write_bytes(b"opaque queue")
        self.static=self.root/"static";self.static.mkdir()
        (self.static/"index.html").write_text("<html><head></head><body>QA</body></html>",encoding="utf8")

    @contextmanager
    def start(self,**options):
        with server_for(self.static,self.drafts,module_directory=self.library,**options) as server:
            thread=threading.Thread(target=server.serve_forever,args=(.025,),daemon=True);thread.start()
            try:
                origin="http://127.0.0.1:%d"%server.server_port
                with urlopen(origin+"/",timeout=5) as result:
                    token=re.search(rb'name="studio-session" content="([0-9a-f]{64})"',result.read())[1].decode()
                def post(payload=None,*,headers=None,raw=None):
                    h={"Origin":origin,"X-Studio-Session":token,"Content-Type":"application/json"};h.update(headers or {})
                    req=Request(origin+"/api/authoring",data=raw if raw is not None else json.dumps(payload).encode(),headers=h)
                    try:
                        with urlopen(req,timeout=10) as result:
                            data=result.read();self.assertLessEqual(len(data),2*1024*1024)
                            return result.status,json.loads(data)
                    except HTTPError as exc:
                        try:return exc.code,json.load(exc) if exc.headers.get_content_type()=="application/json" else None
                        finally:exc.close()
                yield server,post,token
            finally:server.shutdown();thread.join(5)

    def unchanged_scope(self):
        return {str(p.relative_to(self.root)):p.read_bytes() if p.is_file() else None
                for p in self.root.rglob("*") if p!=self.work and self.work not in p.parents}

    def all_work(self):
        result={}
        if self.work.exists():
            for path in self.work.rglob("*"):
                st=path.lstat()
                result[str(path.relative_to(self.work))]=(stat.S_IFMT(st.st_mode),st.st_nlink,
                    path.read_bytes() if stat.S_ISREG(st.st_mode) else os.readlink(path) if stat.S_ISLNK(st.st_mode) else None)
        return result

    def path(self,entry):
        return self.work/entry["id"]/"state.json"

    @staticmethod
    def request(entry,revision=None,operation=None):
        base=dict(api=1,action=LOAD,id=entry["id"],snapshotSha256=entry["snapshot_sha256"])
        if revision is not None:base.update(action=EDIT,revision=revision,operation=operation)
        return base

    def receipt(self,value,fixture,entry,status=None):
        keys={"api","id","snapshotSha256","revision","working_base64","eligible"}
        if status is not None:keys.add("status")
        self.assertEqual(set(value),keys);self.assertEqual(value["api"],1)
        self.assertEqual(value["id"],entry["id"]);self.assertEqual(value["snapshotSha256"],entry["snapshot_sha256"])
        self.assertEqual(value["eligible"],fixture["expected"])
        if status is not None:self.assertEqual(value["status"],status)
        if value["revision"]=="new":
            self.assertIsNone(value["working_base64"]);self.assertFalse(self.path(entry).exists());return None
        data=base64.b64decode(value["working_base64"],validate=True)
        self.assertEqual(base64.b64encode(data).decode(),value["working_base64"])
        self.assertEqual(value["revision"],"stored:"+sha(data));self.assertEqual(self.path(entry).read_bytes(),data)
        state=json.loads(data)
        self.assertEqual(set(state),{"schema","base","generation","overrides","undo","redo"})
        self.assertEqual(state["schema"],1);self.assertEqual(state["base"],{"id":entry["id"],"snapshot_sha256":entry["snapshot_sha256"]})
        self.assertRegex(state["generation"],r"^[a-f0-9]{32}$")
        for rows in [state["overrides"],*state["undo"],*state["redo"]]:
            self.assertEqual(rows,sorted(rows,key=lambda r:(r["stepId"],r["field"])))
            self.assertEqual(len({(r["stepId"],r["field"]) for r in rows}),len(rows))
        self.assertLessEqual(len(state["undo"]),40);self.assertLessEqual(len(state["redo"]),40);self.assertLessEqual(len(data),1024*1024)
        return state

    def load(self,post,f,entry):
        code,v=post(self.request(entry));self.assertEqual(code,200,v);return v,self.receipt(v,f,entry)

    def edit(self,post,f,entry,revision,operation,status="saved"):
        code,v=post(self.request(entry,revision,operation));self.assertEqual(code,200,v);return v,self.receipt(v,f,entry,status)

    def test_all_nine_exact_pins_dimensions_noop_undo_redo_aba_and_restart(self):
        fixtures={host:seed(self.drafts,host) for host in EXPORTS}
        outside=self.unchanged_scope()
        witnesses=[]
        with self.start() as (_,post,token):
            self.assertFalse(self.work.exists())
            for host,f in fixtures.items():
                entry=f["entry"];peer=f["peer"]
                initial,_=self.load(post,f,entry);self.assertEqual(initial["revision"],"new")
                self.assertFalse(self.path(entry).exists())
                # Every whitelisted ZIP pin genuinely changes its own value.
                current=initial;history=[];generations=set();expected=[]
                zips=[r for r in f["expected"] if r["field"]=="zip"]
                self.assertEqual(len(zips),len(EXPORTS[host]))
                for row in zips:
                    target=not row["baseValue"]
                    current,state=self.edit(post,f,entry,current["revision"],op(row["stepId"],"zip",target))
                    history.append(copy.deepcopy(expected));expected.append(op(row["stepId"],"zip",target));expected.sort(key=lambda r:(r["stepId"],r["field"]))
                    self.assertEqual(state["overrides"],expected);self.assertEqual(state["undo"],history);self.assertEqual(state["redo"],[])
                    self.assertNotIn(state["generation"],generations);generations.add(state["generation"])
                # Frame dimensions preserve integer endpoints; Maya mp4=true
                # enforces even widths/heights, Blender mp4=false allows odd.
                camera=f["camera"]
                for field,value in (("width",64 if host=="maya" else 65),("height",64),("height",1080 if host=="maya" else 1079),("fps",240)):
                    prior=copy.deepcopy(expected)
                    current,state=self.edit(post,f,entry,current["revision"],op(camera,field,value))
                    history.append(prior);expected=[r for r in expected if not (r["stepId"]==camera and r["field"]==field)]
                    expected.append(op(camera,field,value));expected.sort(key=lambda r:(r["stepId"],r["field"]))
                    self.assertEqual(state["overrides"],expected);self.assertEqual(state["undo"],history)
                    self.assertNotIn(state["generation"],generations);generations.add(state["generation"])
                bytes_before=self.path(entry).read_bytes();revision=current["revision"]
                unchanged,same=self.edit(post,f,entry,revision,op(camera,"fps",240),"unchanged")
                self.assertEqual(unchanged["revision"],revision);self.assertEqual(self.path(entry).read_bytes(),bytes_before)
                self.assertEqual(same,state)
                undone,previous=self.edit(post,f,entry,revision,{"kind":"undo"})
                self.assertNotEqual(undone["revision"],revision);self.assertEqual(previous["overrides"],history[-1]);self.assertEqual(previous["redo"],[expected])
                redone,restored=self.edit(post,f,entry,undone["revision"],{"kind":"redo"})
                self.assertEqual(restored["overrides"],expected);self.assertEqual(restored["undo"],history);self.assertEqual(restored["redo"],[])
                self.assertNotEqual(redone["revision"],revision,"ABA equivalent values still get new revision")
                snapshot=self.all_work()
                self.assertEqual(post(self.request(entry,revision,op(camera,"fps",0)))[0],409)
                self.assertEqual(self.all_work(),snapshot)
                # Setting back to base removes only that override and remains
                # a separately saved work state; other draft is untouched.
                final,done=self.edit(post,f,entry,redone["revision"],op(camera,"fps",0))
                self.assertEqual(done["overrides"],[r for r in expected if r["field"]!="fps"])
                other,none=self.load(post,f,peer);self.assertEqual(other["revision"],"new")
                self.assertFalse(self.path(peer).exists());self.assertIsNone(none)
                before=self.all_work()
                code,noop=post(self.request(peer,"new",op(camera,"fps",0)));self.assertEqual(code,200)
                self.assertIsNone(self.receipt(noop,f,peer,"unchanged"))
                self.assertFalse(self.path(peer).exists())
                self.assertEqual(self.all_work(),before,"new same-value request may not create a lock/workspace")
                self.assertEqual(self.path(entry).read_bytes(),base64.b64decode(final["working_base64"]))
                self.assertEqual(self.unchanged_scope(),outside)
                witnesses.append((f,entry,final,done))
        with self.start() as (_,post,new_token):
            self.assertNotEqual(token,new_token)
            self.assertEqual(post(self.request(witnesses[0][1]),headers={"X-Studio-Session":token})[0],403)
            for f,entry,final,done in witnesses:
                value,state=self.load(post,f,entry);self.assertEqual(value,{k:v for k,v in final.items() if k!="status"})
                self.assertEqual(state,done)
                undone,prior=self.edit(post,f,entry,value["revision"],{"kind":"undo"})
                self.assertEqual(next(r["value"] for r in prior["overrides"] if r["field"]=="fps"),240)
                self.assertEqual(self.unchanged_scope(),outside)

    def test_invalid_bound_nested_private_wrong_types_and_ranges_do_not_write(self):
        for host in EXPORTS:
            f=seed(self.drafts,host);entry=f["entry"];outside=self.unchanged_scope()
            with self.start() as (_,post,_):
                new,_=self.load(post,f,entry)
                camera=f["camera"];z=next(r for r in f["expected"] if r["field"]=="zip" and r["baseValue"] is False)["stepId"]
                rejected=[op(z,"zip",1),op(z,"zip","true"),op(z,"options",{}),op(z,"name","PRIVATE"),
                    op(f["bound"],"zip",True),op(f["nested"],"zip",True),op(f["nested"]+"/n1","zip",True),
                    op(f["source"],"host",host),op(f["source"],"source","anything"),op(f["output"],"directory","anything"),
                    op(f["obj"],"zip",True),op(camera,"mp4",False),op(camera,"camera","any"),op(camera,"ffmpeg","foo"),
                    op(camera,"width",63),op(camera,"width",1921),op(camera,"height",63),op(camera,"height",1081),
                    op(camera,"fps",-1),op(camera,"fps",241),op(camera,"width",True),op(camera,"height",64.0),op(camera,"fps","24"),
                    op("missing","zip",True),{"kind":"undo","value":True},{"kind":"redo","extra":True},{"kind":"set-step-default","field":"zip","value":True},
                    {"kind":"delete"},{"kind":"undo"},{"kind":"redo"}]
                if host=="maya":rejected.extend([op(camera,"width",65),op(camera,"height",1079)])
                for invalid in rejected:
                    with self.subTest(host=host,operation=invalid):
                        self.assertEqual(post(self.request(entry,"new",invalid))[0],400)
                        self.assertFalse(self.path(entry).exists());self.assertEqual(self.unchanged_scope(),outside)
                for headers in ({"Origin":"https://elsewhere.invalid"},{"X-Studio-Session":"bad"},{"Host":"elsewhere.invalid"}):
                    self.assertEqual(post(self.request(entry),headers=headers)[0],403)
                    self.assertEqual(post(self.request(entry,"new",op(z,"zip",True)),headers=headers)[0],403)
                for payload in (dict(self.request(entry),workspace=f["workspace"]),dict(self.request(entry),id="../escape"),
                                dict(self.request(entry),snapshotSha256="0"*64),dict(self.request(entry),api=True),
                                dict(self.request(entry,"new",op(z,"zip",True)),revision=None),
                                dict(self.request(entry,"new",op(z,"zip",True)),newVersion="2.0.0"),
                                dict(self.request(entry,"new",op(z,"zip",True)),operation=dict(op(z,"zip",True),extra=1))):
                    self.assertEqual(post(payload)[0],400)
                self.assertEqual(post(raw=b'{"api":1,"api":1,"action":"template-draft-work-load"}')[0],400)
                for action in ("template-draft-work-delete","template-draft-work-install","template-draft-work-publish","template-draft-work-execute"):
                    self.assertEqual(post(dict(self.request(entry),action=action))[0],400)
                loaded,none=self.load(post,f,entry);self.assertEqual(loaded["revision"],"new");self.assertIsNone(none)
                self.assertEqual(self.unchanged_scope(),outside)

    def test_work_state_corrupt_owner_history_rows_or_oversize_fail_closed(self):
        f=seed(self.drafts,"maya");entry=f["entry"];peer=f["peer"];z=next(r for r in f["expected"] if r["field"]=="zip" and r["baseValue"] is False)["stepId"]
        outside=self.unchanged_scope()
        with self.start() as (_,post,_):
            result,state=self.edit(post,f,entry,"new",op(z,"zip",True));path=self.path(entry);original=path.read_bytes()
            peer_result,_=self.edit(post,f,peer,"new",op(z,"zip",True));peer_path=self.path(peer);peer_before=peer_path.read_bytes()
            bad=[b"{}",b"x"*(1024*1024+1),b'{"schema":1,'+original.lstrip()[1:],peer_before]
            def variant(fn):
                d=copy.deepcopy(state);fn(d);bad.append(json.dumps(d).encode())
            variant(lambda d:d.update(schema=True))
            variant(lambda d:d.update(generation="0"*31))
            variant(lambda d:d["base"].update(id=peer["id"]))
            variant(lambda d:d["base"].update(snapshot_sha256="0"*64))
            variant(lambda d:d.update(extra="anything"))
            variant(lambda d:d["overrides"].append(copy.deepcopy(d["overrides"][0])))
            variant(lambda d:d["overrides"][0].update(value=False)) # base-value rows forbidden
            variant(lambda d:d["overrides"][0].update(value=1))
            variant(lambda d:d["overrides"][0].update(stepId=f["bound"]))
            variant(lambda d:d["overrides"][0].update(field="name"))
            variant(lambda d:d.update(undo=[[]]*41))
            variant(lambda d:d.update(undo=[[]]*21,redo=[[]]*20))
            variant(lambda d:d.update(undo=[copy.deepcopy(d["overrides"])]))
            variant(lambda d:d.update(redo=[[op(f["camera"],"width",65)]]))
            for raw in bad:
                with self.subTest(bytes=len(raw)):
                    path.write_bytes(raw);before=self.all_work()
                    self.assertEqual(post(self.request(entry))[0],400)
                    self.assertEqual(post(self.request(entry,"stored:"+sha(raw),op(z,"zip",False)))[0],400)
                    self.assertEqual(self.all_work(),before);self.assertEqual(peer_path.read_bytes(),peer_before)
                    self.assertEqual(self.load(post,f,peer)[0]["revision"],peer_result["revision"])
                    self.assertEqual(self.unchanged_scope(),outside)
            path.write_bytes(original);self.assertEqual(self.load(post,f,entry)[1],state)

    def test_actual_concurrent_cas_and_distinct_drafts_without_lost_updates(self):
        f=seed(self.drafts,"maya");entry=f["entry"];peer=f["peer"]
        outside=self.unchanged_scope()
        z=next(r for r in f["expected"] if r["field"]=="zip" and r["baseValue"] is False)["stepId"];camera=f["camera"]
        with self.start() as (_,post,_),ThreadPoolExecutor(max_workers=2) as pool:
            a=self.request(entry,"new",op(z,"zip",True));b=self.request(entry,"new",op(camera,"fps",24))
            barrier=threading.Barrier(2)
            def race(payload):
                barrier.wait(timeout=5);return post(payload)
            results=[p.result(timeout=15) for p in [pool.submit(race,a),pool.submit(race,b)]]
            self.assertEqual(sorted(code for code,_ in results),[200,409],results)
            winner=next(v for code,v in results if code==200);state=self.receipt(winner,f,entry,"saved")
            self.assertEqual(len(state["overrides"]),1);self.assertEqual(len(state["undo"]),1)
            self.assertEqual(self.load(post,f,entry)[0]["revision"],winner["revision"])
            # Different draft states can each change without sharing revisions
            # or inheriting the sibling's overrides.
            barrier=threading.Barrier(2)
            a=self.request(entry,winner["revision"],op(camera,"width",1920))
            b=self.request(peer,"new",op(z,"zip",True))
            results=[p.result(timeout=15) for p in [pool.submit(race,a),pool.submit(race,b)]]
            self.assertEqual([code for code,_ in results],[200,200],results)
            left=self.receipt(results[0][1],f,entry,"saved");right=self.receipt(results[1][1],f,peer,"saved")
            self.assertEqual(right["overrides"],[op(z,"zip",True)])
            self.assertIn(op(camera,"width",1920),left["overrides"])
            self.assertNotEqual(left["base"],right["base"]);self.assertEqual(self.unchanged_scope(),outside)

    def test_history_capacity_and_generation_for_every_real_change(self):
        f=seed(self.drafts,"blender");entry=f["entry"];z=next(r for r in f["expected"] if r["field"]=="zip" and r["baseValue"] is False)["stepId"]
        outside=self.unchanged_scope()
        with self.start() as (_,post,_):
            revision="new";previous=[];generations=set()
            for i in range(43):
                value=i%2==0
                saved,state=self.edit(post,f,entry,revision,op(z,"zip",value))
                self.assertNotEqual(saved["revision"],revision);revision=saved["revision"]
                self.assertNotIn(state["generation"],generations);generations.add(state["generation"])
                previous.append([] if value else [op(z,"zip",True)])
                self.assertEqual(state["undo"],previous[-40:])
                self.assertEqual(state["overrides"],[op(z,"zip",True)] if value else [])
                self.assertEqual(state["redo"],[])
            for i in range(2):
                undone,state=self.edit(post,f,entry,revision,{"kind":"undo"});revision=undone["revision"]
                self.assertNotIn(state["generation"],generations);generations.add(state["generation"])
                self.assertEqual(len(state["undo"]),39-i);self.assertEqual(len(state["redo"]),i+1)
            redone,state=self.edit(post,f,entry,revision,{"kind":"redo"})
            self.assertEqual(len(state["undo"]),39);self.assertEqual(len(state["redo"]),1)
            # A new ordinary edit invalidates the redo stack exactly once.
            latest,after=self.edit(post,f,entry,redone["revision"],op(f["camera"],"fps",24))
            self.assertEqual(after["redo"],[]);self.assertEqual(len(after["undo"]),40)
            self.assertEqual(self.unchanged_scope(),outside)

    def test_nonregular_hardlink_symlink_state_lock_and_wrong_indexed_base(self):
        f=seed(self.drafts,"maya");entry=f["entry"];z=next(r for r in f["expected"] if r["field"]=="zip" and r["baseValue"] is False)["stepId"]
        with self.start() as (_,post,_):
            saved,_=self.edit(post,f,entry,"new",op(z,"zip",True));path=self.path(entry)
            lock=path.parent/".modules.lock"
            for target in (path,lock):
                original=target.read_bytes();backup=target.with_name(target.name+".qa-backup")
                target.rename(backup);outside_path=self.root/("alias-"+target.name);outside_path.write_bytes(original)
                try:
                    for kind in ("directory","hardlink","symlink"):
                        with self.subTest(target=target.name,kind=kind):
                            try:
                                if kind=="directory":target.mkdir()
                                elif kind=="hardlink":os.link(outside_path,target)
                                else:os.symlink(outside_path,target)
                            except (OSError,NotImplementedError) as exc:
                                self.skipTest("host cannot create %s: %s"%(kind,exc))
                            try:
                                before=self.all_work();outside=self.unchanged_scope()
                                if target==path:self.assertEqual(post(self.request(entry))[0],400)
                                self.assertEqual(post(self.request(entry,saved["revision"],op(z,"zip",False)))[0],400)
                                self.assertEqual(self.all_work(),before);self.assertEqual(self.unchanged_scope(),outside)
                                self.assertEqual(outside_path.read_bytes(),original)
                            finally:
                                if kind=="directory":target.rmdir()
                                else:target.unlink()
                finally:backup.rename(target)
            self.assertEqual(self.load(post,f,entry)[0]["revision"],saved["revision"])
            before=self.all_work();outside=self.unchanged_scope()
            self.assertEqual(post(dict(self.request(entry),snapshotSha256=f["peer"]["snapshot_sha256"]))[0],400)
            self.assertEqual(post(dict(self.request(entry),id=f["peer"]["id"]))[0],400)
            self.assertEqual(self.all_work(),before);self.assertEqual(self.unchanged_scope(),outside)

    def test_real_replace_failure_before_and_after_commit_requires_explicit_load(self):
        f=seed(self.drafts,"maya");entry=f["entry"];z=next(r for r in f["expected"] if r["field"]=="zip" and r["baseValue"] is False)["stepId"]
        path=self.path(entry);outside=self.unchanged_scope()
        with self.start() as (_,post,_):
            replace=work_store._replace;seen=[]
            def refuse(target,data):
                self.assertEqual(Path(target),path);seen.append("before")
                raise OSError("QA before actual replace")
            with patch.object(work_store,"_replace",side_effect=refuse):
                code,_=post(self.request(entry,"new",op(z,"zip",True)))
                self.assertEqual(code,503)
            self.assertEqual(seen,["before"]);self.assertFalse(path.exists())
            new,none=self.load(post,f,entry);self.assertEqual(new["revision"],"new");self.assertIsNone(none)
            def commit_then_fail(target,data):
                self.assertEqual(Path(target),path);replace(target,data);seen.append("after")
                raise OSError("QA lost response after real replace")
            with patch.object(work_store,"_replace",side_effect=commit_then_fail):
                code,_=post(self.request(entry,"new",op(z,"zip",True)))
                self.assertEqual(code,503)
            self.assertEqual(seen,["before","after"]);self.assertTrue(path.exists())
            exact=path.read_bytes();current,state=self.load(post,f,entry)
            self.assertEqual(state["overrides"],[op(z,"zip",True)]);self.assertEqual(state["undo"],[[]])
            self.assertEqual(post(self.request(entry,"new",op(z,"zip",True)))[0],409)
            self.assertEqual(path.read_bytes(),exact);self.assertEqual(self.unchanged_scope(),outside)

    def test_postreplace_verification_error_is_unknown_conflict_not_validation(self):
        f=seed(self.drafts,"maya");entry=f["entry"];z=next(r for r in f["expected"] if r["field"]=="zip" and r["baseValue"] is False)["stepId"]
        outside=self.unchanged_scope();path=self.path(entry)
        with self.start() as (_,post,_):
            replace=work_store._replace
            read=work_store.TemplateDraftWorkStore._read
            hit=[]
            def publish(target,data):
                self.assertEqual(Path(target),path);replace(target,data);hit.append(True)
            def failed_verify(store,ident,model):
                if hit:raise work_store.ValidationError("QA state read failed after actual replace")
                return read(store,ident,model)
            with patch.object(work_store,"_replace",side_effect=publish),patch.object(work_store.TemplateDraftWorkStore,"_read",failed_verify):
                code,_=post(self.request(entry,"new",op(z,"zip",True)))
                self.assertEqual(code,409)
            self.assertEqual(hit,[True]);self.assertTrue(path.is_file())
            current,state=self.load(post,f,entry);self.assertEqual(state["overrides"],[op(z,"zip",True)])
            self.assertEqual(self.unchanged_scope(),outside)

    def test_invalid_original_camera_remains_readonly_snapshot_but_work_fails_closed(self):
        f=seed(self.drafts,"maya")
        api=GraphAuthoring(self.drafts)
        graph=copy.deepcopy(f["state"]["graph"])
        manifest=next(m for m in graph["composites"] if m["module_id"]==f["manifest"]["module_id"])
        camera=next(s for s in manifest["steps"] if s["id"]==f["camera"])
        self.assertTrue(camera["params"]["mp4"]);camera["params"]["width"]=65
        manifest.pop("sha256");manifest["sha256"]=digest(manifest)
        parsed=GraphWorkflow.parse(graph).document() # registry-legal, but invalid MP4 default
        store=AuthoringStore(self.drafts/f["workspace"]);doc=store.load()
        store.save(store.transition(doc,"maya",edited=parsed))
        state=api.dispatch(dict(api=1,action="load",workspace=f["workspace"]))
        index=api.dispatch(dict(api=1,action="template-draft-list"))
        created=api.dispatch(dict(api=1,action="template-draft-create",workspace=f["workspace"],revision=state["revision"],
                                  path=[f["owner"]],ref=f["entry"]["origin"]["ref"],sha256=manifest["sha256"],indexRevision=index["revision"]))
        entry=created["entry"]
        snapshot=api.dispatch(dict(api=1,action="template-draft-load",id=entry["id"],snapshotSha256=entry["snapshot_sha256"]))
        self.assertEqual(snapshot["snapshot_base64"],created["snapshot_base64"])
        outside=self.unchanged_scope()
        with self.start() as (_,post,_):
            self.assertEqual(post(self.request(entry))[0],400)
            self.assertEqual(post(self.request(entry,"new",op(f["camera"],"width",64)))[0],400)
            self.assertFalse(self.path(entry).exists());self.assertEqual(self.unchanged_scope(),outside)
            self.assertEqual(self.load(post,f,f["entry"])[0]["revision"],"new")

    def test_rehashed_wrong_builtin_pin_and_schema_one_cannot_be_work_sources(self):
        f=seed(self.drafts,"maya");entry=f["entry"]
        index_path=self.store/"index.json";index_original=index_path.read_bytes()
        original=(self.store/"snapshots"/entry["id"]/"draft.json").read_bytes()
        with self.start() as (_,post,_):
            for kind in ("wrong-pin","legacy-schema"):
                envelope=json.loads(original);manifest=envelope["definition"]
                if kind=="wrong-pin":
                    pin=next(d for d in manifest["dependencies"] if d["ref"].startswith("builtin."))
                    pin["sha256"]="0"*64
                else:
                    manifest["schema"]=1
                    for field in ("license","edges","inputs","outputs"):manifest.pop(field)
                manifest.pop("sha256");manifest["sha256"]=digest(manifest)
                envelope["origin"]["sha256"]=manifest["sha256"]
                data=json.dumps(envelope).encode()
                bogus=dict(id=sha(canonical(envelope["origin"])),origin=envelope["origin"],snapshot_sha256=sha(data),size=len(data),label=manifest["name"])
                target=self.store/"snapshots"/bogus["id"]/"draft.json";target.parent.mkdir();target.write_bytes(data)
                index=json.loads(index_original);index["entries"].append(bogus);index_path.write_bytes(json.dumps(index).encode())
                try:
                    outside=self.unchanged_scope()
                    self.assertEqual(post(self.request(bogus))[0],400)
                    self.assertEqual(post(self.request(bogus,"new",op(f["camera"],"fps",24)))[0],400)
                    self.assertFalse(self.work.exists());self.assertEqual(self.unchanged_scope(),outside)
                finally:
                    index_path.write_bytes(index_original)

    def test_actual_native_close_gate_admitted_work_write_and_frozen_read(self):
        f=seed(self.drafts,"maya");entry=f["entry"];z=next(r for r in f["expected"] if r["field"]=="zip" and r["baseValue"] is False)["stepId"]
        outside=self.unchanged_scope()
        with self.start(native_project=True,native_close_gate=NativeCloseGate) as (server,post,_):
            gate=server.native_close_gate;checkpoint=("c"*32,f["workspace"],f["state"]["revision"])
            original=GraphAuthoring.dispatch;arrived=threading.Event();release=threading.Event()
            def hold(service,request):
                value=original(service,request)
                if request.get("action")==EDIT:
                    arrived.set()
                    if not release.wait(8):raise TimeoutError("QA held work ACK")
                return value
            with patch.object(GraphAuthoring,"dispatch",hold),ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(post,self.request(entry,"new",op(z,"zip",True)))
                try:
                    self.assertTrue(arrived.wait(5));self.assertTrue(self.path(entry).exists())
                    with self.assertRaises(CloseGateConflict):gate.prepare(*checkpoint)
                finally:release.set()
                code,saved=future.result(timeout=10)
            self.assertEqual(code,200,saved);self.receipt(saved,f,entry,"saved")
            self.assertEqual(gate.prepare(*checkpoint)["status"],"sealed")
            before=self.all_work()
            for request in (self.request(entry),self.request(entry,saved["revision"],op(z,"zip",False))):
                self.assertEqual(post(request)[0],409)
                self.assertEqual(post(request,headers={"X-Studio-Session":"bad"})[0],403)
            self.assertEqual(self.all_work(),before)
            self.assertEqual(gate.cancel(*checkpoint)["status"],"released")
            self.assertEqual(self.load(post,f,entry)[0]["revision"],saved["revision"])
            self.assertEqual(self.all_work(),before);self.assertEqual(self.unchanged_scope(),outside)
