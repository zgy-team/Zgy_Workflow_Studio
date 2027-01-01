"""Actual loopback template-draft HTTP contract, with authentic saved source.

No browser/Qt/DCC process, execution privileges, network provider, or real
project data are used. Only one explicit append-only store may change.
"""
import base64
import copy
import hashlib
import json
import re
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import test_template_draft_snapshot as source_qa
from launch_web_studio import server_for
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring import template_draft as domain
from workflow_studio.authoring import template_draft_store as storage
from workflow_studio.authoring.native_close import NativeCloseGate, CloseGateConflict
from workflow_studio.catalog import canonical


def sha(data):
    return hashlib.sha256(data).hexdigest()


def identity(raw):
    return raw["module_id"] + "@" + raw["version"]


class TemplateDraftHTTPQA(unittest.TestCase):
    def setUp(self):
        self.fixture=source_qa.TemplateDraftSnapshotQA("runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root=self.fixture.root
        self.drafts=self.fixture.drafts
        self.library=self.fixture.library
        self.store=self.drafts/"module_drafts"
        self.index=self.store/"index.json"
        self.static=self.root/"static"
        self.static.mkdir()
        (self.static/"index.html").write_text("<html><head></head><body>QA</body></html>",encoding="utf8")
        # Opaque neighboring files; do not initialize a real queue or library.
        (self.drafts/"queue.private").parent.mkdir(parents=True)
        (self.drafts/"queue.private").write_bytes(b"opaque queue")
        (self.root/"project-settings.json").write_bytes(b"opaque settings")

    def seed(self,host):
        state,inner,aux,outer,unrelated,path,nested=self.fixture.fixture(host)
        return dict(workspace=host+"-fbx",state=state,outer=outer,inner=inner,path=path,nested=nested,
                    before=self.fixture.capture(state,outer,path),child=self.fixture.capture(state,inner,nested))

    def outside(self):
        return {str(p.relative_to(self.root)):p.read_bytes() if p.is_file() else None
                for p in self.root.rglob("*") if p!=self.store and self.store not in p.parents}

    def whole(self):
        return {str(p.relative_to(self.root)):p.read_bytes() if p.is_file() else None for p in self.root.rglob("*")}

    @contextmanager
    def start(self, **options):
        with server_for(self.static,self.drafts,module_directory=self.library,**options) as server:
            worker=threading.Thread(target=server.serve_forever,args=(.025,),daemon=True)
            worker.start()
            try:
                base="http://127.0.0.1:%d"%server.server_port
                with urlopen(base+"/",timeout=5) as r:
                    token=re.search(rb'name="studio-session" content="([0-9a-f]{64})"',r.read())[1].decode()
                def post(payload=None,*,headers=None,raw=None,endpoint="/api/authoring"):
                    h={"Origin":base,"X-Studio-Session":token,"Content-Type":"application/json"}
                    h.update(headers or {})
                    request=Request(base+endpoint,data=raw if raw is not None else json.dumps(payload,ensure_ascii=False).encode(),headers=h)
                    try:
                        with urlopen(request,timeout=8) as r:
                            body=r.read()
                            self.last_wire_bytes=len(body)
                            self.assertLessEqual(self.last_wire_bytes,2*1024*1024)
                            return r.status,json.loads(body) if r.headers.get_content_type()=="application/json" else None
                    except HTTPError as error:
                        try:
                            return error.code,json.load(error) if error.headers.get_content_type()=="application/json" else None
                        finally:error.close()
                yield server,post,token,base
            finally:
                server.shutdown()
                worker.join(5)

    @staticmethod
    def list_request():
        return dict(api=1,action="template-draft-list")

    @staticmethod
    def create_request(source,index="new",nested=False):
        manifest=source["inner"] if nested else source["outer"]
        return dict(api=1,action="template-draft-create",workspace=source["workspace"],revision=source["state"]["revision"],
                    path=source["nested"] if nested else source["path"],ref=identity(manifest),sha256=manifest["sha256"],indexRevision=index)

    @staticmethod
    def load_request(entry):
        return dict(api=1,action="template-draft-load",id=entry["id"],snapshotSha256=entry["snapshot_sha256"])

    def verify_receipt(self,result,expected,kind="saved"):
        self.assertEqual(set(result),{"api","revision","entry","status","snapshot_base64","index_base64"})
        self.assertEqual(result["api"],1)
        self.assertEqual(result["status"],kind)
        entry=result["entry"]
        self.assertEqual(set(entry),{"id","origin","snapshot_sha256","size","label"})
        self.assertEqual(entry["origin"],expected["origin"])
        self.assertEqual(entry["id"],sha(canonical(expected["origin"])))
        self.assertEqual(entry["label"],expected["definition"]["name"])
        data=base64.b64decode(result["snapshot_base64"],validate=True)
        self.assertEqual(data,domain.serialize_template_draft(expected,expected["origin"]))
        self.assertEqual(sha(data),entry["snapshot_sha256"])
        self.assertEqual(len(data),entry["size"])
        self.assertEqual((self.store/"snapshots"/entry["id"]/"draft.json").read_bytes(),data)
        self.assertNotIn(b"PRIVATE_",data)
        index_bytes=base64.b64decode(result["index_base64"],validate=True)
        self.assertEqual(index_bytes,self.index.read_bytes())
        self.assertEqual(result["revision"],"stored:"+sha(index_bytes))
        self.assertIn(entry,json.loads(index_bytes)["entries"])
        return entry

    def verified_list(self,post):
        status,value=post(self.list_request())
        self.assertEqual(status,200,value)
        self.assertEqual(set(value),{"api","revision","entries","index_base64"})
        self.assertEqual(value["api"],1)
        if not self.index.exists():
            self.assertEqual(value,{"api":1,"revision":"new","entries":[],"index_base64":None})
        else:
            raw=base64.b64decode(value["index_base64"],validate=True)
            self.assertEqual(raw,self.index.read_bytes())
            self.assertEqual(value["revision"],"stored:"+sha(raw))
            self.assertEqual(value["entries"],json.loads(raw)["entries"])
        return value

    def verify_load(self,post,entry,expected):
        status,value=post(self.load_request(entry))
        self.assertEqual(status,200,value)
        self.assertEqual(set(value),{"api","entry","snapshot_base64"})
        self.assertEqual(value["api"],1);self.assertEqual(value["entry"],entry)
        data=base64.b64decode(value["snapshot_base64"],validate=True)
        self.assertEqual(data,domain.serialize_template_draft(expected,expected["origin"]))
        self.assertEqual(data,(self.store/"snapshots"/entry["id"]/"draft.json").read_bytes())

    def test_dual_host_nested_actual_bytes_and_restart_after_source_change(self):
        maya=self.seed("maya");blender=self.seed("blender")
        outside=self.outside()
        with self.start() as (_,post,token,_):
            self.assertEqual(self.verified_list(post),{"api":1,"revision":"new","entries":[],"index_base64":None})
            self.assertFalse(self.store.exists())
            witnesses=[]
            revision="new"
            for source,nested in ((maya,False),(maya,True),(blender,False),(blender,True)):
                expected=source["child" if nested else "before"]
                req=self.create_request(source,revision,nested)
                status,saved=post(req);self.assertEqual(status,200,saved)
                entry=self.verify_receipt(saved,expected)
                revision=saved["revision"]
                witnesses.append((entry,expected))
                original=self.whole()
                self.assertEqual(post(req)[0],409,"old index CAS, even the same origin")
                status,again=post(dict(req,indexRevision=revision));self.assertEqual(status,200,again)
                self.verify_receipt(again,expected,"already-saved")
                self.verify_load(post,entry,expected)
                listing=self.verified_list(post)
                self.assertEqual(listing["revision"],revision)
                self.assertEqual(listing["entries"],[e for e,_ in witnesses])
                self.assertEqual(self.whole(),original)
                self.assertEqual(self.outside(),outside)
            self.assertNotEqual(witnesses[0][0]["id"],witnesses[1][0]["id"])
            saved_store={p:p.read_bytes() for p in self.store.rglob("*.json")}
        # Restart actual server, after changing stored source bytes. An old
        # capture cannot recreate; previously committed immutable readback survives.
        rival=GraphAuthoring(self.drafts,module_directory=self.library)
        for source in (maya,blender):
            rival.dispatch(dict(api=1,action="edit",workspace=source["workspace"],revision=source["state"]["revision"],
                                operations=[dict(kind="rename",name="PRIVATE_SOURCE_CHANGED")]))
        outside=self.outside()
        with self.start() as (_,post,restarted,_):
            self.assertNotEqual(token,restarted)
            self.assertEqual(post(self.list_request(),headers={"X-Studio-Session":token})[0],403)
            listing=self.verified_list(post)
            self.assertEqual(listing["revision"],revision)
            self.assertEqual(listing["entries"],[e for e,_ in witnesses])
            for entry,expected in witnesses:self.verify_load(post,entry,expected)
            self.assertEqual(post(self.create_request(maya,revision))[0],409)
            self.assertEqual({p:p.read_bytes() for p in self.store.rglob("*.json")},saved_store)
            self.assertEqual(self.outside(),outside)

    def test_exact_shape_origin_session_pending_and_unknown_actions_zero_write(self):
        maya=self.seed("maya");before=self.outside()
        create=self.create_request(maya)
        with self.start() as (_,post,_,_):
            for headers in ({"Origin":"https://elsewhere.invalid"},{"X-Studio-Session":"wrong"},{"Host":"elsewhere.invalid"}):
                for payload in (self.list_request(),create,dict(api=1,action="template-draft-load",id="0"*64,snapshotSha256="0"*64)):
                    with self.subTest(headers=headers,action=payload["action"]):
                        self.assertEqual(post(payload,headers=headers)[0],403)
            self.assertEqual(post(create,headers={"Content-Type":"text/plain"})[0],415)
            for value in (dict(self.list_request(),workspace=maya["workspace"]),
                          dict(create,extra=True),dict(create,manifest=maya["outer"]),dict(create,snapshot_base64="AA=="),
                          dict(create,indexRevision=None),dict(create,path=["missing"]),dict(create,path=["../escape"]),
                          dict(create,ref=identity(maya["inner"])),dict(create,sha256="0"*64),
                          dict(create,workspace="../outside"),dict(create,api=True),
                          dict(api=1,action="template-draft-load",id="../outside",snapshotSha256="0"*64),
                          dict(api=1,action="template-draft-load",id="0"*64,snapshotSha256="0"*64,workspace="maya-fbx"),
                          dict(api=1,action="template-draft-load",id="0"*64,snapshotSha256="0"*64),
                          dict(api=1,action="template-draft-edit",id="0"*64),
                          dict(api=1,action="template-draft-delete",id="0"*64),
                          dict(api=1,action="template-draft-install",id="0"*64)):
                with self.subTest(payload=value.get("action"),keys=sorted(value)):
                    self.assertEqual(post(value)[0],400)
                    self.assertEqual(self.outside(),before)
                    self.assertFalse(self.index.exists())
            for field in create:
                missing=dict(create);missing.pop(field)
                self.assertEqual(post(missing)[0],400)
            self.assertEqual(post(raw=b'{"api":1,"api":1,"action":"template-draft-list"}')[0],400)
            self.assertEqual(post(dict(api=1,action="template-draft-list"),endpoint="/api/execution")[0],404)
            self.assertEqual(post(dict(create,revision="stored:"+"1"*64))[0],409)
            # No graph, module library, selected paths or queue changed.
            self.assertEqual(self.outside(),before)
            self.assertFalse(self.index.exists())
            pending=self.fixture.persist(maya["state"]["graph"],pending={"id":maya["path"][0],"text":"PRIVATE_PENDING"})
            changed=self.outside()
            self.assertEqual(post(dict(create,revision=pending["revision"]))[0],400)
            self.assertFalse(self.index.exists())
            self.assertEqual(self.outside(),changed)

    def test_actual_native_close_gate_holds_create_ack_then_freezes_all_actions(self):
        maya=self.seed("maya")
        create=self.create_request(maya)
        with self.start(native_project=True,native_close_gate=NativeCloseGate) as (server,post,_,_):
            gate=server.native_close_gate
            identity_args=("a"*32,maya["workspace"],maya["state"]["revision"])
            arrived=threading.Event();release=threading.Event()
            original=GraphAuthoring.dispatch
            def hold(service,request):
                result=original(service,request)
                if request.get("action")=="template-draft-create":
                    arrived.set()
                    if not release.wait(8):raise TimeoutError("QA held response not released")
                return result
            outside=self.outside()
            with patch.object(GraphAuthoring,"dispatch",hold),ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(post,create)
                try:
                    self.assertTrue(arrived.wait(5))
                    self.assertTrue(self.index.is_file(),"actual index committed before ACK gate")
                    with self.assertRaises(CloseGateConflict):
                        gate.prepare(*identity_args)
                finally:release.set()
                status,saved=future.result(timeout=10)
            self.assertEqual(status,200,saved)
            entry=self.verify_receipt(saved,maya["before"])
            self.assertEqual(self.outside(),outside)
            self.assertEqual(gate.prepare(*identity_args)["status"],"sealed")
            before=self.whole()
            for request in (self.list_request(),self.load_request(entry),dict(create,indexRevision=saved["revision"])):
                self.assertEqual(post(request)[0],409)
                self.assertEqual(post(request,headers={"X-Studio-Session":"wrong"})[0],403)
            self.assertEqual(self.whole(),before)
            self.assertEqual(gate.cancel(*identity_args)["status"],"released")
            self.verify_load(post,entry,maya["before"])
            self.assertEqual(post(self.list_request())[0],200)
            self.assertEqual(self.whole(),before)

    def test_exact_original_padded_snapshot_bytes_at_one_mib_response_limit(self):
        maya=self.seed("maya")
        outside=self.outside()
        with self.start() as (_,post,_,_):
            status,saved=post(self.create_request(maya));self.assertEqual(status,200)
            entry=self.verify_receipt(saved,maya["before"])
            path=self.store/"snapshots"/entry["id"]/"draft.json"
            data=path.read_bytes()
            # A valid imported/stored representation can have different
            # whitespace. Response bytes must come from verified disk, not
            # reserialization of a parsed object. Test fixture only.
            padded=data+b" "*(1024*1024-len(data))
            path.write_bytes(padded)
            disk=json.loads(self.index.read_bytes())
            disk["entries"][0].update(size=len(padded),snapshot_sha256=sha(padded))
            self.index.write_bytes(json.dumps(disk).encode())
            # At the same time the raw committed index is exactly 256 KiB,
            # so public list proves those original bytes, not reconstructed JSON.
            packed=self.index.read_bytes()
            index_padded=packed+b" "*(256*1024-len(packed))
            self.index.write_bytes(index_padded)
            listed=self.verified_list(post)
            self.assertEqual(len(base64.b64decode(listed["index_base64"])),256*1024)
            self.assertGreater(self.last_wire_bytes,256*1024)
            current=listed["entries"][0]
            self.assertEqual(current["size"],1024*1024)
            before=self.whole()
            status,value=post(self.load_request(current));self.assertEqual(status,200,value)
            self.assertEqual(value["entry"],current)
            self.assertEqual(base64.b64decode(value["snapshot_base64"],validate=True),padded)
            self.assertGreater(self.last_wire_bytes,1024*1024)
            self.assertLessEqual(self.last_wire_bytes,2*1024*1024)
            # Tight worst-case Base64 budget for both proofs in one reply,
            # plus entry/protocol metadata safely below the existing 2 MiB cap.
            self.assertLess(4*((1024*1024+2)//3)+4*((256*1024+2)//3)+16384,2*1024*1024)
            self.assertEqual(json.loads(padded),maya["before"])
            # An explicit read of the old digest, or create attempting to
            # overwrite a same-origin different byte representation, refuses.
            self.assertEqual(post(self.load_request(entry))[0],400)
            self.assertEqual(post(self.create_request(maya,listed["revision"]))[0],400)
            self.assertEqual(self.whole(),before);self.assertEqual(self.outside(),outside)
            # A genuine canonical snapshot plus exact max-sized index can
            # be echoed in the same already-saved ACK without normalizing it.
            path.write_bytes(data)
            disk["entries"][0]=entry
            packed=json.dumps(disk).encode()
            actual_index=packed+b" "*(256*1024-len(packed))
            self.index.write_bytes(actual_index)
            listed=self.verified_list(post)
            before=self.whole()
            status,replayed=post(self.create_request(maya,listed["revision"]))
            self.assertEqual(status,200,replayed)
            self.verify_receipt(replayed,maya["before"],"already-saved")
            self.assertEqual(base64.b64decode(replayed["index_base64"]),actual_index)
            self.assertEqual(self.whole(),before)
            self.index.write_bytes(actual_index+b" ")
            over=self.whole()
            self.assertEqual(post(self.list_request())[0],400)
            self.assertEqual(post(self.load_request(entry))[0],400)
            self.assertEqual(self.whole(),over)

    def test_postcommit_verification_failure_reports_conflict_not_validation_only(self):
        maya=self.seed("maya")
        outside=self.outside()
        with self.start() as (_,post,_,_):
            replace=storage._replace
            read=storage.TemplateDraftStore._read_entry
            committed=[]
            def publish(path,data):
                replace(path,data)
                committed.append(path)
            def verify_after_publish(store,entry):
                if committed:
                    raise storage.ValidationError("QA read failed after actual index commit")
                return read(store,entry)
            with patch.object(storage,"_replace",side_effect=publish),patch.object(storage.TemplateDraftStore,"_read_entry",verify_after_publish):
                status,value=post(self.create_request(maya))
                self.assertEqual(status,409,value)
                self.assertEqual(value["error"],"revision_conflict")
            self.assertEqual(len(committed),1)
            before=self.whole()
            listed=self.verified_list(post)
            self.assertEqual(len(listed["entries"]),1)
            self.verify_load(post,listed["entries"][0],maya["before"])
            self.assertEqual(self.whole(),before);self.assertEqual(self.outside(),outside)

    def test_real_index_bytes_change_during_load_or_replay_is_conflict(self):
        maya=self.seed("maya")
        outside=self.outside()
        with self.start() as (_,post,_,_):
            status,saved=post(self.create_request(maya));self.assertEqual(status,200)
            entry=self.verify_receipt(saved,maya["before"])
            rev=saved["revision"]
            snapshot=(self.store/"snapshots"/entry["id"]/"draft.json").read_bytes()
            read=storage.TemplateDraftStore._state
            for kind in ("list","load","already-saved"):
                original_index=self.index.read_bytes()
                changed=original_index+b" "
                hit=[]
                def actual_read_then_external_edit(store,**kw):
                    result=read(store,**kw)
                    if (kind=="list" or kw.get("keep_id")==entry["id"]) and not hit:
                        self.index.write_bytes(changed)
                        hit.append(True)
                    return result
                request=self.list_request() if kind=="list" else self.load_request(entry) if kind=="load" else self.create_request(maya,rev)
                with patch.object(storage.TemplateDraftStore,"_state",actual_read_then_external_edit):
                    status,body=post(request)
                    self.assertEqual(status,409,body)
                    self.assertEqual(body["error"],"revision_conflict")
                self.assertEqual(hit,[True])
                self.assertEqual(self.index.read_bytes(),changed)
                self.assertEqual((self.store/"snapshots"/entry["id"]/"draft.json").read_bytes(),snapshot)
                listed=self.verified_list(post)
                self.assertEqual(listed["entries"],[entry])
                rev=listed["revision"];self.assertEqual(rev,"stored:"+sha(changed))
                self.verify_load(post,entry,maya["before"])
                self.assertEqual(self.outside(),outside)

    def test_http_postcommit_lost_receipt_needs_explicit_list_then_load(self):
        maya=self.seed("maya")
        outside=self.outside()
        with self.start() as (_,post,_,_):
            replace=storage._replace
            hits=[]
            def actual_commit_then_fail(path,data):
                self.assertEqual(Path(path),self.index)
                replace(path,data)
                hits.append(path)
                raise OSError("QA lost ACK after real index replace")
            with patch.object(storage,"_replace",side_effect=actual_commit_then_fail):
                status,_=post(self.create_request(maya))
                self.assertEqual(status,503)
            self.assertEqual(len(hits),1)
            before=self.whole()
            # The 503 is deliberately not success evidence. Read independently.
            listed=self.verified_list(post)
            self.assertEqual(len(listed["entries"]),1)
            entry=listed["entries"][0]
            self.verify_load(post,entry,maya["before"])
            self.assertEqual(self.whole(),before)
            self.assertEqual(self.outside(),outside)
