"""Independent real loopback replacement QA: exact pinned current instance only."""
import base64,copy,hashlib,json,stat,threading,unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import test_template_draft_work_http as prior
from template_instance_replace_fixture import seed,ref_of
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.authoring.native_close import NativeCloseGate,CloseGateConflict
from workflow_studio.catalog import canonical,digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import Registry,MAX_COMPOSITES
from workflow_studio.module_paths import manifest_path
from workflow_studio.runtime.task_profile import _bytes

PREVIEW="template-draft-work-replace-preview";REPLACE="template-draft-work-replace-instance";PROOF="template-draft-work-replace-proof"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def request(f,state=None,action=PREVIEW,promotion=None,transition=None):
    e=f["entry"];p=promotion or f["b"]
    result=dict(api=1,action=action,workspace=f["workspace"],revision=(state or f["state"])["revision"],id=e["id"],snapshotSha256=e["snapshot_sha256"],
                workRevision=p["work"]["revision"],overrides=copy.deepcopy(p["rows"]),nodeId=f["owner"],ref=p["save"]["ref"],sha256=p["save"]["sha256"])
    if action!=PREVIEW:result["transitionSha256"]=transition or f.get("_transition","0"*64)
    return result
def transition_hash(req,candidate):
    # Independently derive the public domain-separated exact raw transition
    # commitment, not production helper or a normalized UI state.
    intent={k:req[k] for k in ("workspace","id","snapshotSha256","workRevision","overrides","nodeId","ref","sha256")}
    intent["baseRevision"]=req["revision"]
    raw=copy.deepcopy(candidate);raw.pop("generation",None)
    return sha(canonical(dict(domain="template-work-replace-transition-v1",intent=intent,candidate=raw)))
def expected_raw_candidate(doc,f,basis):
    raw=copy.deepcopy(doc);raw["graph"]=independent_target(f,basis)
    raw["undo"]=(raw["undo"]+[{"graph":doc["graph"],"layout":doc["layout"]}])[-40:]
    raw["redo"]=[];raw["pending"]=None
    return raw
def independent_target(f,state=None):
    old=copy.deepcopy((state or f["state"])["graph"]);p=f["b"]
    target=next(n for n in old["nodes"] if n["id"]==f["owner"]);assert target["ref"]==ref_of(f["manifest"])
    target["ref"]=p["save"]["ref"];pins={ref_of(m):m for m in old["composites"]}
    for row in sorted(p["proof"]["closure"],key=lambda r:r["ref"]):
        body=json.loads(base64.b64decode(row["body_base64"],validate=True));assert body["sha256"]==row["sha256"] and ref_of(body)==row["ref"]
        if row["ref"] in pins:assert pins[row["ref"]]==body
        else:old["composites"].append(body);pins[row["ref"]]=body
    return old

class TemplateInstanceReplacementHTTPQA(unittest.TestCase):
    def setUp(self):
        self.f=prior.TemplateDraftWorkHTTPQA("runTest");self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.root=self.f.root;self.drafts=self.f.drafts;self.modules=self.f.library;self.start=self.f.start
    def tree(self):return {p.relative_to(self.root).as_posix():p.read_bytes() if p.is_file() else None for p in self.root.rglob("*")}
    def lock_identity(self,lock):
        # On Windows the real work mutex byte is exclusively locked by
        # msvcrt.locking while the replace request holds it. lstat on the
        # exact pre-existing sentinel does not read the locked byte.
        st=lock.lstat()
        self.assertTrue(stat.S_ISREG(st.st_mode));self.assertEqual(st.st_nlink,1);self.assertGreater(st.st_size,0)
        attributes=getattr(st,"st_file_attributes",0)
        self.assertFalse(attributes & getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400))
        return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_mode,st.st_nlink,attributes)
    def assert_held_tree(self,before,lock,identity):
        relative=lock.relative_to(self.root).as_posix()
        self.assertIn(relative,before);self.assertIsInstance(before[relative],bytes);self.assertTrue(before[relative])
        # Only this particular held pathname cannot be read on Windows.
        # Still require its name and identity, and compare every other
        # pathname and file byte (including unrelated .modules.lock files).
        held=False;other={}
        for p in self.root.rglob("*"):
            key=p.relative_to(self.root).as_posix()
            if p==lock:
                self.assertFalse(held);held=True;self.assertEqual(self.lock_identity(p),identity)
            else:other[key]=p.read_bytes() if p.is_file() else None
        self.assertTrue(held,"expected held mutex must remain in the tree")
        self.assertEqual(set(other)|{relative},set(before))
        self.assertEqual(other,{k:v for k,v in before.items() if k!=relative})
    def path(self,f):return self.drafts/f["workspace"]/"workspace.json"
    def raw(self,f):return json.loads(self.path(f).read_bytes())
    def loaded(self,post,f):
        code,v=post(dict(api=1,action="load",workspace=f["workspace"]));self.assertEqual(code,200,v);return v
    def only_graph(self,before,f):
        after=self.tree();changed={k for k in set(before)|set(after) if k not in before or k not in after or before[k]!=after[k]}
        self.assertEqual(changed,{self.path(f).relative_to(self.root).as_posix()})
    def reject(self,post,p,code=None):
        before=self.tree();status,value=post(p)
        if code is None:self.assertIn(status,(400,409),value)
        else:self.assertEqual(status,code,value)
        self.assertEqual(self.tree(),before,"refusal changed source/store/library or lock state")
    def witness(self,value,f,basis,action):
        self.assertEqual(set(value),{"api","host","revision","graph","layout","canUndo","canRedo","modules","moduleLibraryConfigured","embedded","workspace","baseRevision","replacement","transitionSha256"})
        r=request(f,basis,action)
        self.assertEqual(value["api"],1);self.assertEqual(value["host"],f["host"]);self.assertEqual(value["workspace"],f["workspace"]);self.assertEqual(value["baseRevision"],basis["revision"])
        self.assertEqual(value["replacement"],dict({k:r[k] for k in ("id","snapshotSha256","workRevision","nodeId","ref","sha256","overrides")},sourceRef=ref_of(f["manifest"]),sourceSha256=f["manifest"]["sha256"]))
        expected=independent_target(f,basis);self.assertEqual(value["graph"],expected);self.assertEqual(value["layout"],basis["layout"])
        self.assertTrue(value["canUndo"]);self.assertFalse(value["canRedo"]);self.assertTrue(value["moduleLibraryConfigured"])
        reg=Registry(value["graph"]["composites"]);self.assertEqual(reg.get(r["ref"]).sha256,r["sha256"])
        self.assertEqual(reg.get(ref_of(f["manifest"])).raw,f["manifest"]);self.assertEqual(reg.get(ref_of(f["inner"])).raw,f["inner"])
        owner=next(n for n in value["graph"]["nodes"] if n["id"]==f["owner"]);old=next(n for n in basis["graph"]["nodes"] if n["id"]==f["owner"])
        self.assertEqual({k:v for k,v in owner.items() if k!="ref"},{k:v for k,v in old.items() if k!="ref"})
        self.assertNotEqual(old["params"][f["param"]],next(n for n in basis["graph"]["nodes"] if n["id"]==f["peer"])["params"][f["param"]])
        self.assertRegex(value["transitionSha256"],r"^[a-f0-9]{64}$")
        if action==REPLACE:self.assertEqual(value["transitionSha256"],transition_hash(r,self.raw(f)))
        if action!=PREVIEW:self.assertEqual(value["transitionSha256"],r["transitionSha256"])
        if action==PREVIEW:self.assertEqual(value["revision"],basis["revision"])
        else:self.assertEqual(value["revision"],"stored:"+sha(self.path(f).read_bytes()))
        return expected
    def preview(self,post,f,basis):
        before=self.tree();req=request(f,basis);code,value=post(req);self.assertEqual(code,200,value);self.witness(value,f,basis,PREVIEW)
        self.assertEqual(value["transitionSha256"],transition_hash(req,expected_raw_candidate(self.raw(f),f,basis)))
        self.assertEqual(self.tree(),before);f["_transition"]=value["transitionSha256"];return value
    def proof(self,post,f,basis,req,committed=None):
        before=self.tree();code,value=post(dict(req,action=PROOF));self.assertEqual(code,200,value)
        self.assertEqual(set(value),{"api","host","revision","graph","layout","canUndo","canRedo","modules","moduleLibraryConfigured",
                                    "embedded","workspace","baseRevision","replacement","transitionSha256","undo","workspaceSha256"})
        self.assertEqual(value["workspaceSha256"],sha(self.path(f).read_bytes()))
        self.assertEqual(value["revision"],"stored:"+value["workspaceSha256"])
        self.assertEqual(value["undo"],{"graph":basis["graph"],"layout":basis["layout"]})
        self.assertEqual(value["transitionSha256"],transition_hash(req,self.raw(f)))
        standard={k:v for k,v in value.items() if k not in ("undo","workspaceSha256")}
        self.witness(standard,f,basis,REPLACE)
        if committed is not None:self.assertEqual(standard,committed)
        self.assertEqual(self.tree(),before);return value

    def test_two_hosts_exact_preview_commit_history_and_restart(self):
        fixtures={h:seed(self.drafts,self.modules,h) for h in ("maya","blender")}
        with self.start() as (_,post,token):
            for f in fixtures.values():
                basis=self.loaded(post,f);old=self.raw(f);before=self.tree();self.assertEqual(basis["graph"],old["graph"])
                self.preview(post,f,basis)
                req=request(f,basis,REPLACE)
                self.reject(post,dict(req,action=PROOF),409) # preview is not a saved receipt
                self.reject(post,dict(req,transitionSha256="0"*64),409)
                code,value=post(req);self.assertEqual(code,200,value)
                self.proof(post,f,basis,req,value)
                want=self.witness(value,f,basis,REPLACE);self.assertNotEqual(value["revision"],basis["revision"]);self.only_graph(before,f)
                doc=self.raw(f);self.assertEqual(doc["graph"],want);self.assertEqual(doc["layout"],old["layout"]);self.assertEqual(doc["executables"],old["executables"]);self.assertIsNone(doc["pending"])
                self.assertEqual(doc["undo"],old["undo"]+[{"graph":old["graph"],"layout":old["layout"]}]);self.assertEqual(doc["redo"],[]);self.assertNotEqual(doc["generation"],old["generation"])
                self.reject(post,request(f,basis,REPLACE),409);self.reject(post,request(f,value,REPLACE))
                for action,expected in (("undo",old["graph"]),("redo",want)):
                    rev=self.loaded(post,f);before_history=self.tree()
                    code,result=post(dict(api=1,action=action,workspace=f["workspace"],revision=rev["revision"]))
                    self.assertEqual(code,200,result);self.assertEqual(result["graph"],expected);self.assertEqual(result["layout"],old["layout"]);self.only_graph(before_history,f)
        with self.start() as (_,post,new_token):
            self.assertNotEqual(token,new_token)
            for f in fixtures.values():self.assertEqual(self.loaded(post,f)["graph"],independent_target(f))
    def test_exact_origin_current_work_scope_validation_pending_and_missing(self):
        f=seed(self.drafts,self.modules,"maya");other=seed(self.drafts,self.modules,"blender")
        with self.start() as (_,post,_):
            basis=self.loaded(post,f);self.preview(post,f,basis);good=request(f,basis);foreign=self.loaded(post,other)
            for change in (dict(api=True),dict(extra=True),dict(workspace=other["workspace"],revision=foreign["revision"]),dict(nodeId=f["peer"]),dict(nodeId="source"),dict(nodeId="missing"),
                dict(id=f["peerEntry"]["id"],snapshotSha256=f["peerEntry"]["snapshot_sha256"],nodeId=f["peer"]),dict(id=f["nestedEntry"]["id"],snapshotSha256=f["nestedEntry"]["snapshot_sha256"]),
                dict(snapshotSha256="0"*64),dict(ref=ref_of(f["manifest"]),sha256=f["manifest"]["sha256"]),dict(ref=other["b"]["save"]["ref"],sha256=other["b"]["save"]["sha256"]),dict(sha256="0"*64),
                dict(overrides=[]),dict(overrides=f["b"]["rows"]*2),dict(overrides=[dict(f["b"]["rows"][0],value=True)]),dict(overrides=[dict(f["b"]["rows"][0],field="camera",value="NOT ALLOWED")]),
                dict(workRevision="new"),dict(revision="stored:"+"f"*64)):
                for action in (PREVIEW,REPLACE):
                    with self.subTest(change=change,action=action):self.reject(post,dict(request(f,basis,action),**change))
            for action in (PREVIEW,REPLACE):self.reject(post,request(f,basis,action,f["a"]))
            for headers in ({"X-Studio-Session":"bad"},{"Origin":"https://example.invalid"}):
                before=self.tree();self.assertEqual(post(good,headers=headers)[0],403);self.assertEqual(post(request(f,basis,REPLACE),headers=headers)[0],403);self.assertEqual(self.tree(),before)
            code,moved=post(dict(api=1,action="edit",workspace=f["workspace"],revision=basis["revision"],operations=[dict(kind="move",id=f["owner"],x=303.5,y=505.25)]))
            self.assertEqual(code,200,moved);self.assertNotEqual(moved["revision"],basis["revision"]);self.preview(post,f,moved);self.reject(post,good,409)
            store=AuthoringStore(self.drafts/f["workspace"]);doc=store.load();doc["pending"]={"id":f["owner"],"text":"INVALID QA DRAFT"};store.save(doc)
            current=self.loaded(post,f);self.reject(post,request(f,current));self.reject(post,request(f,current,REPLACE))
            store=AuthoringStore(self.drafts/f["workspace"]);doc=store.load();doc["pending"]=None;store.save(doc);current=self.loaded(post,f)
            code,removed=post(dict(api=1,action="edit",workspace=f["workspace"],revision=current["revision"],operations=[dict(kind="remove",id=f["owner"])]))
            self.assertEqual(code,200,removed);self.assertIn(f["peer"],[n["id"] for n in removed["graph"]["nodes"]]);self.reject(post,request(f,removed));self.reject(post,request(f,removed,REPLACE))
            code,reused=post(dict(api=1,action="edit",workspace=f["workspace"],revision=removed["revision"],operations=[dict(kind="add",id=f["owner"],ref="builtin.context.output@1.0.0",params={},x=303.5,y=505.25)]))
            self.assertEqual(code,200,reused);self.reject(post,request(f,reused));self.reject(post,request(f,reused,REPLACE))
    def test_one_actual_cas_competing_requests_and_native_close(self):
        f=seed(self.drafts,self.modules,"maya")
        with self.start(native_project=True,native_close_gate=NativeCloseGate) as (server,post,_):
            basis=self.loaded(post,f);self.preview(post,f,basis);good=request(f,basis,REPLACE);before=self.tree();gate=server.native_close_gate
            original=GraphAuthoring.dispatch;entered=threading.Event();release=threading.Event();hits=[]
            def hold(service,req):
                result=original(service,req)
                if req.get("action")==REPLACE and not entered.is_set():
                    hits.append(1);entered.set()
                    if not release.wait(12):raise TimeoutError("QA held actual receipt")
                return result
            with patch.object(GraphAuthoring,"dispatch",hold),ThreadPoolExecutor(max_workers=2) as pool:
                first=pool.submit(post,good)
                try:
                    self.assertTrue(entered.wait(8));self.only_graph(before,f)
                    actual=self.loaded(post,f);self.assertEqual(actual["graph"],independent_target(f,basis))
                    with self.assertRaises(CloseGateConflict):gate.prepare("c"*32,f["workspace"],actual["revision"])
                    competing=pool.submit(post,good).result(timeout=10);self.assertEqual(competing[0],409,competing)
                finally:release.set()
                status,value=first.result(timeout=12)
            self.assertEqual(status,200,value);self.assertEqual(hits,[1]);self.witness(value,f,basis,REPLACE);self.only_graph(before,f)
            self.assertEqual(gate.prepare("d"*32,f["workspace"],value["revision"])["status"],"sealed")
            for action in (PREVIEW,REPLACE,PROOF):self.reject(post,request(f,value,action),409)
            self.assertEqual(gate.cancel("d"*32,f["workspace"],value["revision"])["status"],"released")
            self.assertEqual(self.loaded(post,f)["graph"],independent_target(f,basis))
    def test_tampered_installed_closure_and_actual_composite_capacity(self):
        f=seed(self.drafts,self.modules,"maya")
        with self.start() as (_,post,_):
            basis=self.loaded(post,f);self.preview(post,f,basis);lib=self.modules/"module_library"
            for row in f["b"]["save"]["closure"]:
                p=manifest_path(lib,row["dcc"],row["ref"]);original=p.read_bytes()
                try:
                    bad=json.loads(original);bad["description"]+=" corrupted";bad["sha256"]=digest({k:v for k,v in bad.items() if k!="sha256"});p.write_bytes(json.dumps(bad,ensure_ascii=False).encode("utf8"))
                    self.reject(post,request(f,basis));self.reject(post,request(f,basis,REPLACE));p.unlink()
                    self.reject(post,request(f,basis));self.reject(post,request(f,basis,REPLACE))
                finally:p.write_bytes(original)
            self.preview(post,f,basis)
            store=AuthoringStore(self.drafts/f["workspace"]);doc=store.load();graph=copy.deepcopy(doc["graph"])
            while len(graph["composites"])<MAX_COMPOSITES:
                raw=copy.deepcopy(f["inner"]);raw["module_id"]="local.graph.qa.capacity."+str(len(graph["composites"]));raw.pop("sha256");raw["sha256"]=digest(raw);graph["composites"].append(raw)
            checked=GraphWorkflow.parse(graph).document();self.assertEqual(len(checked["composites"]),MAX_COMPOSITES)
            candidate=store.transition(doc,f["host"],edited=checked);self.assertLess(len(_bytes(candidate)),1024*1024);store.save(candidate)
            current=self.loaded(post,f);self.assertEqual(len(current["graph"]["composites"]),MAX_COMPOSITES)
            self.reject(post,request(f,current));self.reject(post,request(f,current,REPLACE))
    def test_actual_current_binding_parity_refuses_valid_template_odd_width(self):
        f=seed(self.drafts,self.modules,"blender",bound_mp4=True)
        with self.start() as (_,post,_):
            basis=self.loaded(post,f);a,b=f["a"],f["b"];self.assertEqual(b["rows"][0]["value"],65);self.assertEqual(b["rows"][0]["field"],"width")
            owner=next(n for n in basis["graph"]["nodes"] if n["id"]==f["owner"]);self.assertIs(owner["params"]["qa_mp4"],True)
            self.assertTrue(any(r["key"]=="qa_mp4" and r["default"] is False for r in f["manifest"]["parameters"]))
            self.reject(post,request(f,basis));self.reject(post,request(f,basis,REPLACE))
            e=f["entry"];code,work=post(dict(api=1,action="template-draft-work-edit",id=e["id"],snapshotSha256=e["snapshot_sha256"],revision=b["work"]["revision"],operation=dict(kind="undo")))
            self.assertEqual(code,200,work);rows=json.loads(base64.b64decode(work["working_base64"]))["overrides"];self.assertEqual(rows,a["rows"])
            code,saved=post(dict(api=1,action="template-draft-work-save-module",id=e["id"],snapshotSha256=e["snapshot_sha256"],revision=work["revision"]))
            self.assertEqual(code,200,saved);self.assertEqual(saved["status"],"already-saved");self.assertEqual(saved["ref"],a["save"]["ref"])
            f["b"]=dict(a,work=work,rows=rows,save=saved)
            self.preview(post,f,basis);before=self.tree();code,value=post(request(f,basis,REPLACE));self.assertEqual(code,200,value);self.witness(value,f,basis,REPLACE);self.only_graph(before,f)
    def test_held_tree_exempts_only_the_exact_mutex_read(self):
        # Deterministically model the Windows read restriction on Linux;
        # this is a test of the QA observer, not a mocked storage lock.
        lock=self.drafts/"module_drafts"/"workspaces"/("1"*64)/".modules.lock"
        other=self.drafts/"module_drafts"/"workspaces"/("2"*64)/".modules.lock"
        for p in (lock,other):
            p.parent.mkdir(parents=True);p.write_bytes(b"\0")
        before=self.tree();identity=self.lock_identity(lock);read=Path.read_bytes
        def deny_held(path):
            if path==lock:raise PermissionError("synthetic Windows held mutex byte")
            return read(path)
        with patch.object(Path,"read_bytes",deny_held):
            with self.assertRaises(PermissionError):self.tree()
            self.assert_held_tree(before,lock,identity)
        def deny_other(path):
            if path==other:raise PermissionError("synthetic unrelated read failure")
            return read(path)
        with patch.object(Path,"read_bytes",deny_other):
            with self.assertRaises(PermissionError):self.assert_held_tree(before,lock,identity)
        other.write_bytes(b"changed")
        with self.assertRaises(AssertionError):self.assert_held_tree(before,lock,identity)
        other.write_bytes(before[other.relative_to(self.root).as_posix()])
        unexpected=other.parent/"unexpected";unexpected.mkdir()
        with self.assertRaises(AssertionError):self.assert_held_tree(before,lock,identity)
        unexpected.rmdir();self.assertEqual(self.tree(),before)

    def test_work_writer_cannot_win_after_final_reconfirm_before_graph_cas(self):
        f=seed(self.drafts,self.modules,"maya")
        with self.start() as (_,post,_):
            basis=self.loaded(post,f);self.preview(post,f,basis);good=request(f,basis,REPLACE);before=self.tree()
            e=f["entry"];work=dict(api=1,action="template-draft-work-edit",id=e["id"],snapshotSha256=e["snapshot_sha256"],
                      revision=f["b"]["work"]["revision"],operation=dict(kind="set-step-default",stepId=f["camera"],field="fps",value=31))
            lock=self.drafts/"module_drafts"/"workspaces"/e["id"]/".modules.lock"
            identity=self.lock_identity(lock)
            original=AuthoringStore.save;entered=threading.Event();release=threading.Event();hits=[]
            def pause_writer(store,doc):
                # Actual graph CAS entry, AFTER provider's final independent
                # reconfirm. Only this fixture's replacement is paused.
                if store.path==self.path(f) and any(n["id"]==f["owner"] and n["ref"]==good["ref"] for n in doc["graph"]["nodes"]):
                    hits.append(1);entered.set()
                    if not release.wait(12):raise TimeoutError("QA held final graph CAS")
                return original(store,doc)
            with patch.object(AuthoringStore,"save",pause_writer),ThreadPoolExecutor(max_workers=2) as pool:
                replacing=pool.submit(post,good)
                try:
                    self.assertTrue(entered.wait(10));self.assert_held_tree(before,lock,identity)
                    writer=pool.submit(post,work).result(timeout=10)
                    # This real competing writer must not complete a new
                    # work generation before the frozen replacement commits.
                    self.assertEqual(writer[0],409,writer);self.assert_held_tree(before,lock,identity)
                finally:release.set()
                status,value=replacing.result(timeout=15)
            self.assertEqual(status,200,value);self.assertEqual(hits,[1]);self.witness(value,f,basis,REPLACE);self.only_graph(before,f)
            self.proof(post,f,basis,good,value)
            # Release proof: a fresh editor succeeds immediately afterward,
            # and following undo the old frozen work revision is stale.
            status,new=post(work);self.assertEqual(status,200,new);self.assertNotEqual(new["revision"],work["revision"])
            self.assertEqual(json.loads(base64.b64decode(new["working_base64"]))["overrides"][0]["value"],31)
            self.proof(post,f,basis,good,value) # frozen proof independent of later work generation
            current=self.loaded(post,f);status,undone=post(dict(api=1,action="undo",workspace=f["workspace"],revision=current["revision"]))
            self.assertEqual(status,200,undone);self.assertEqual(undone["graph"],basis["graph"])
            self.reject(post,request(f,undone,REPLACE),409)

    def test_actual_commit_lost_response_requires_authoritative_load(self):
        f=seed(self.drafts,self.modules,"maya")
        with self.start() as (_,post,_):
            basis=self.loaded(post,f);self.preview(post,f,basis);good=request(f,basis,REPLACE);before=self.tree();original=GraphAuthoring.dispatch;receipts=[]
            def lost(service,req):
                result=original(service,req)
                if req.get("action")==REPLACE:receipts.append(result);raise RuntimeError("QA transport failure after actual CAS")
                return result
            with patch.object(GraphAuthoring,"dispatch",lost):
                code,value=post(good);self.assertEqual(code,503,value)
            self.assertEqual(len(receipts),1);self.only_graph(before,f);committed=self.tree();current=self.loaded(post,f)
            self.assertEqual(current["graph"],independent_target(f,basis));self.assertEqual(current["revision"],receipts[0]["revision"]);self.assertEqual(self.tree(),committed);self.proof(post,f,basis,good,receipts[0])
            self.reject(post,good,409);self.assertEqual(self.tree(),committed)

    def test_same_candidate_graph_does_not_prove_another_history_or_redo(self):
        fixtures={h:seed(self.drafts,self.modules,h) for h in ("maya","blender")}
        with self.start() as (_,post,_):
            for host,f in fixtures.items():
                basis=self.loaded(post,f);self.preview(post,f,basis);req=request(f,basis,REPLACE)
                # A completely predicted transition and valid digest before
                # actual CAS is not a positive persisted proof.
                self.reject(post,dict(req,action=PROOF),409)
                status,committed=post(req);self.assertEqual(status,200,committed);self.proof(post,f,basis,req,committed)
                expected=committed["graph"];owner=next(n for n in expected["nodes"] if n["id"]==f["owner"])
                status,moved=post(dict(api=1,action="edit",workspace=f["workspace"],revision=committed["revision"],operations=[dict(kind="move",id=f["owner"],x=owner["x"]+7,y=owner["y"])]))
                self.assertEqual(status,200,moved)
                if host=="maya":
                    # Genuine two edits return to the exact same graph and
                    # layout, but latest undo is the intermediate graph.
                    status,returned=post(dict(api=1,action="edit",workspace=f["workspace"],revision=moved["revision"],operations=[dict(kind="move",id=f["owner"],x=owner["x"],y=owner["y"])]))
                    self.assertEqual(status,200,returned);self.assertNotEqual(self.raw(f)["undo"][-1]["graph"],basis["graph"])
                    self.assertEqual(self.raw(f)["redo"],[])
                else:
                    # Actual undo of unrelated post-replacement move leaves
                    # the intended candidate and original undo but redo full.
                    status,returned=post(dict(api=1,action="undo",workspace=f["workspace"],revision=moved["revision"]))
                    self.assertEqual(status,200,returned);self.assertEqual(self.raw(f)["undo"][-1],{"graph":basis["graph"],"layout":basis["layout"]});self.assertTrue(self.raw(f)["redo"])
                self.assertEqual(returned["graph"],expected);self.assertEqual(returned["layout"],basis["layout"]);self.assertTrue(returned["canUndo"])
                self.reject(post,dict(req,action=PROOF),409)
                # Also do not accept a digest freshly recomputed from the
                # wrong actual history if its latest undo is not the source.
                forged=transition_hash(req,self.raw(f));self.assertNotEqual(forged,req["transitionSha256"])
                self.reject(post,dict(req,action=PROOF,transitionSha256=forged),409)

if __name__=="__main__":unittest.main()
