import copy,hashlib,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from workflow_studio import Registry,Workflow
from workflow_studio.model import ModuleInstance,ValidationError
from workflow_studio.batch.store import QueueStore,scene_folder
from workflow_studio.batch.runner import Lease,BatchRunner,recover,estimate
from workflow_studio.runtime.durable import digest_file,write_receipt,read_proof,verify_full

class BatchTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.out=self.root/"out";self.out.mkdir()
        self.source=self.root/"shot.ma";self.source.write_bytes(b"fixture")
        self.config=self.root/"cfg";self.store=QueueStore(self.config)
        reg=Registry()
        def step(id,kind,**params):
            return reg.normalize(ModuleInstance(id,"builtin."+kind+"@1.0.0",params)).document()
        self.wf=Workflow.parse(dict(schema=1,name="Recipe",steps=[
            step("source","maya.scene.source",source=str(self.source)),
            step("out","context.output",directory=str(self.out),name="deliver"),
            step("sel","maya.context.selection",targets=["|Body"]),
            step("frame","maya.context.frames",frames=[1,3]),
            step("abc","maya.export.abc")],composites=[]))
    def queue(self):
        self.store.add_workflow(self.wf);return self.store.rows()[0]
    def proof(self,row,token,folder):
        proofs=[]
        for p in row["expected"]:
            Path(p).write_bytes(b"verified payload")
            proofs.append(dict(digest_file(p),path=str(Path(p).absolute())))
        write_receipt(token,folder/"receipt.json",proofs)
    def test_batch_same_stem_reservations_and_reopen(self):
        a=self.root/"a";b=self.root/"b";a.mkdir();b.mkdir()
        for d in (a,b):(d/"same.ma").write_bytes(b"scene")
        ids,ignored=self.store.add_scenes(self.wf,[a/"same.ma",b/"same.ma",a/"same.ma"])
        self.assertEqual(len(ids),2)
        rows=QueueStore(self.config).rows();self.assertEqual([r["id"] for r in rows],ids)
        self.assertNotEqual(rows[0]["draft"]["output_dir"],rows[1]["draft"]["output_dir"])
        self.assertEqual(rows[0]["draft"]["targets"],["|Body"])
        self.assertEqual(self.wf.steps[0].params["source"],str(self.source))
        with self.assertRaises(ValidationError):self.store.add_scenes(self.wf,[a/"same.ma"])
        self.assertEqual(len(self.store.rows()),2)
        self.assertTrue(self.store.move_group(ids[1],-1))
        self.assertEqual([r["id"] for r in self.store.rows()],ids[::-1])
        self.store.remove(ids[0]);self.assertEqual(len(self.store.rows()),1)
    def test_lease_exclusion(self):
        a=Lease(self.store.directory/"run.lock");b=Lease(self.store.directory/"run.lock")
        a.acquire()
        try:
            with self.assertRaises(RuntimeError):b.acquire()
        finally:a.release()
        b.acquire();b.release()
    def test_success_recovery_and_tamper_with_same_size_time(self):
        r=self.queue();token,folder=self.store.claim(r["id"]);self.store.pid(token,123)
        self.proof(r,token,folder)
        with patch("workflow_studio.batch.runner.pid_alive",return_value=False):recover(self.store,lambda:False,lambda _:None)
        self.assertEqual(self.store.rows()[0]["state"],"succeeded")
        # Same length and timestamp is not enough: durable resume re-hashes.
        p=Path(r["expected"][0]);st=p.stat();p.write_bytes(b"tampered payload");os.utime(p,ns=(st.st_atime_ns,st.st_mtime_ns))
        self.assertEqual(p.stat().st_size,st.st_size)
        with self.assertRaisesRegex(RuntimeError,"blocked"):recover(self.store,lambda:False,lambda _:None)
        self.assertEqual(self.store.rows()[0]["state"],"unknown")
        self.assertTrue(p.exists())
    def test_interrupted_retry_only_when_proven_dead_and_absent(self):
        r=self.queue();token,folder=self.store.claim(r["id"]);self.store.pid(token,123)
        with patch("workflow_studio.batch.runner.pid_alive",return_value=True):
            with self.assertRaises(RuntimeError):recover(self.store,lambda:False,lambda _:None)
        self.assertEqual(self.store.rows()[0]["state"],"unknown")
        with patch("workflow_studio.batch.runner.pid_alive",return_value=False):recover(self.store,lambda:False,lambda _:None)
        self.assertEqual(self.store.rows()[0]["state"],"paused")
        next_token,next_folder=self.store.claim(r["id"])
        self.assertNotEqual(token,next_token)
        # Launch-before-PID-persist crash cannot be declared safe.
        with self.assertRaises(RuntimeError):recover(self.store,lambda:False,lambda _:None)
        self.assertEqual(self.store.rows()[0]["state"],"unknown")
    def test_partial_artifact_blocks_and_archive_preserves(self):
        r=self.queue();token,folder=self.store.claim(r["id"]);self.store.pid(token,123)
        p=Path(r["expected"][0]);p.write_bytes(b"partial")
        with patch("workflow_studio.batch.runner.pid_alive",return_value=False):
            with self.assertRaisesRegex(RuntimeError,"without a receipt"):recover(self.store,lambda:False,lambda _:None)
            self.store.archive_unknown(r["id"])
        self.assertEqual(self.store.rows()[0]["state"],"archived")
        self.assertEqual(p.read_bytes(),b"partial")
        with self.assertRaises((FileExistsError,ValidationError)):self.store.add_workflow(self.wf)
    def test_modified_source_fails_before_process_start(self):
        r=self.queue();self.source.write_bytes(b"changed fixture")
        run=BatchRunner(self.store);run.start({})
        until=time.monotonic()+5
        while run.busy and time.monotonic()<until:run.poll();time.sleep(.01)
        self.assertEqual(run.state,"failed");self.assertEqual(self.store.rows()[0]["state"],"failed")
        self.assertFalse(any(Path(p).exists() for p in r["expected"]))
    def test_eta_no_fabrication(self):
        r=self.queue()
        self.assertIsNone(estimate([r])["seconds"])
        done=copy.deepcopy(r);done["state"]="succeeded";done["elapsed"]=10
        self.assertEqual(estimate([done,r])["seconds"],10)
        other=copy.deepcopy(r);other["workload"]="unseen"
        self.assertIsNone(estimate([done,r,other])["seconds"])
    def test_owned_stage_cleanup_never_touches_foreign_files(self):
        import json,uuid
        from workflow_studio.runtime.durable import cleanup_owned_stage,stage_directory
        foreign=self.out/"foreign.abc";foreign.write_bytes(b"user file")
        token=uuid.uuid4().hex
        with stage_directory(self.out,token) as stage:
            (stage/"partial.abc").write_bytes(b"partial")
            self.assertTrue(stage.exists())
        self.assertFalse(stage.exists());self.assertEqual(foreign.read_bytes(),b"user file")
        # A cancelled attempt leaves a private stage. Only the matching marker
        # authorizes recursive cleanup after worker exit.
        token=uuid.uuid4().hex;stage=self.out/(".zgy-batch-"+token);stage.mkdir()
        (stage/"partial.abc").write_bytes(b"partial")
        with self.assertRaises(OSError):cleanup_owned_stage(self.out,token)
        self.assertTrue(stage.exists())
        (stage/".zgy-owner.json").write_text(json.dumps(dict(schema=1,run_id=token,root=str(self.out.resolve()))))
        self.assertTrue(cleanup_owned_stage(self.out,token))
        self.assertFalse(stage.exists());self.assertEqual(foreign.read_bytes(),b"user file")
    def test_queue_programs_persist_and_clear_history_preserves_outputs(self):
        r=self.queue();token,folder=self.store.claim(r["id"]);self.store.pid(token,123);self.proof(r,token,folder)
        self.store.finish(r["id"],token,"succeeded","verified",12)
        self.store.save_programs({"maya":"D:/Tools/mayapy.exe","blender":"D:/Tools/blender.exe"})
        reopened=QueueStore(self.config);self.assertEqual(reopened.programs()["maya"],"D:/Tools/mayapy.exe")
        self.assertEqual(reopened.clear_verified(),1);self.assertEqual(reopened.rows(),[])
        self.assertEqual(reopened.rows(removed=True)[0]["elapsed"],12)
        self.assertTrue((folder/"receipt.json").exists());self.assertTrue(all(Path(p).is_file() for p in r["expected"]))
    def test_host_scope_rejects_other_dcc(self):
        with self.assertRaises(ValidationError):QueueStore(self.config,"blender").add_workflow(self.wf)
        self.assertEqual(QueueStore(self.config,"blender").rows(),[])
if __name__=="__main__":unittest.main()
