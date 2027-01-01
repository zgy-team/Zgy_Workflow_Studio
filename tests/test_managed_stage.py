"""Pure parent-owned stage contracts; no Qt or DCC SDK."""
import os
from pathlib import Path
import tempfile
import unittest
import uuid

from workflow_studio.runtime.managed_stage import ManagedStage, ReservationUnconfirmed
from workflow_studio.runtime.model import Job
from workflow_studio.runtime.runner import Adapter,Capabilities,run
from workflow_studio.runtime.task_profile import prepare_run
from unittest.mock import patch


class SyntheticFbx(Adapter):
    capabilities=Capabilities("blender",(".blend",),("fbx",),"synthetic")
    def files(self,job):return [job.name+".fbx"]
    def export(self,job,stage): (stage/self.files(job)[0]).write_bytes(b"synthetic export")


class ManagedStageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.output=self.root/"output";self.output.mkdir()
        self.source=self.root/"scene.blend";self.source.write_bytes(b"synthetic scene")
        self.token=uuid.uuid4().hex
        self.names=("cache.fbx",)
        self.final=self.output/self.names[0]

    def reserve(self,token=None): return ManagedStage.reserve(self.output,token or self.token,self.names)

    def test_borrow_publish_parent_cleanup_and_legacy_temp(self):
        stage=self.reserve()
        with self.assertRaises(FileExistsError):self.reserve()
        borrowed=ManagedStage.borrow(self.output,self.token,self.names)
        self.assertEqual(stage,borrowed)
        job=Job.parse(dict(schema=1,host="blender",source=str(self.source),output_dir=str(self.output),name="cache",
                           formats=["fbx"],targets=["Body"],frames=[1,2],options={}))
        self.assertEqual(run(job,{"blender":SyntheticFbx()},managed_token=self.token),(self.final,))
        self.assertTrue(stage.path.is_dir());self.assertTrue((stage.path/self.names[0]).samefile(self.final))
        self.assertEqual(self.final.stat().st_nlink,2)
        stage.cleanup((self.final,),success=True)
        self.assertFalse(stage.path.exists());self.assertEqual(self.final.read_bytes(),b"synthetic export")
        self.assertEqual(self.final.stat().st_nlink,1)
        # Independent legacy behavior is unchanged.
        self.final.unlink()
        self.assertEqual(run(job,{"blender":SyntheticFbx()}),(self.final,))
        self.assertFalse(any(self.output.glob(".zgy-export-*")))

    def test_only_owned_exact_token_no_unexpected_entry_or_foreign_final(self):
        first=self.reserve();second=self.reserve(uuid.uuid4().hex)
        other=self.output/".zgy-export-old";other.mkdir();(other/"old").write_text("keep")
        target=first.path/self.names[0];target.write_bytes(b"partial")
        extra=first.path/"foreign";extra.write_bytes(b"keep")
        with self.assertRaises(OSError):first.cleanup((self.final,),success=False)
        self.assertTrue(target.exists());extra.unlink()
        self.final.write_bytes(b"other run")
        with self.assertRaises(OSError):first.cleanup((self.final,),success=False)
        self.assertEqual(self.final.read_bytes(),b"other run");self.assertTrue(target.exists())
        self.final.unlink();first.cleanup((self.final,),success=False)
        self.assertFalse(first.path.exists());self.assertTrue(second.path.exists());self.assertTrue(other.exists())

    def test_marker_and_stage_identity_changes_refuse(self):
        stage=self.reserve();target=stage.path/self.names[0];target.write_bytes(b"partial")
        marker=stage.marker.read_bytes();stage.marker.write_bytes(marker+b"x")
        with self.assertRaises(OSError):stage.cleanup((self.final,),success=False)
        self.assertTrue(target.exists())
        # A copied marker may contain the same token, but not this stage's identity.
        old=stage.path.with_name("renamed-stage");stage.path.rename(old);stage.path.mkdir()
        stage.marker.write_bytes(marker);(stage.path/self.names[0]).write_bytes(b"foreign")
        with self.assertRaises(OSError):stage.cleanup((self.final,),success=False)
        with self.assertRaises(OSError):ManagedStage.borrow(self.output,self.token,self.names)
        self.assertEqual((stage.path/self.names[0]).read_bytes(),b"foreign")

    def test_hardlink_marker_and_foreign_stage_hardlink_refused(self):
        stage=self.reserve();foreign=self.root/"foreign";foreign.write_bytes(b"keep")
        os.link(foreign,stage.path/self.names[0])
        with self.assertRaises(OSError):stage.cleanup((self.final,),success=False)
        self.assertEqual(foreign.read_bytes(),b"keep");self.assertTrue((stage.path/self.names[0]).exists())
        (stage.path/self.names[0]).unlink()
        alias=self.root/"marker-alias";os.link(stage.marker,alias)
        with self.assertRaises(OSError):stage.cleanup((self.final,),success=False)
        self.assertTrue(alias.exists());self.assertTrue(stage.marker.exists())

    def test_unexpected_link_or_directory_refused(self):
        stage=self.reserve();target=stage.path/self.names[0]
        target.mkdir();(target/"keep").write_bytes(b"keep")
        with self.assertRaises(OSError):stage.cleanup((self.final,),success=False)
        self.assertTrue((target/"keep").exists())
        (target/"keep").unlink();target.rmdir()
        external=self.root/"external";external.write_bytes(b"keep")
        try:target.symlink_to(external)
        except (OSError,NotImplementedError):self.skipTest("Symlink unavailable")
        with self.assertRaises((OSError,ValueError)):stage.cleanup((self.final,),success=False)
        self.assertEqual(external.read_bytes(),b"keep")

    def test_root_identity_and_incomplete_reservation_refused(self):
        stage=self.reserve()
        (stage.path/self.names[0]).write_bytes(b"partial")
        previous=self.output.with_name("previous");self.output.rename(previous);self.output.mkdir()
        with self.assertRaises(OSError):stage.cleanup((self.final,),success=False)
        self.assertTrue((previous/stage.path.name/self.names[0]).exists())
        token=uuid.uuid4().hex
        with patch("workflow_studio.runtime.managed_stage.ManagedStage.check_ready",side_effect=OSError("fixture")):
            with self.assertRaises(ReservationUnconfirmed):self.reserve(token)
        self.assertTrue((self.output/(".zgy-owned-"+token)).exists())

    def test_prepare_is_opt_in_and_generic_close_does_not_clean(self):
        raw=dict(schema=1,host="blender",source=str(self.source),output_dir=str(self.output),name="cache",
                   formats=["fbx"],targets=["Body"],frames=[1,2],options={})
        with patch("workflow_studio.runtime.task_profile.resolve_program",return_value="blender"):
            old=prepare_run(raw,"",managed_stage=False)
            self.assertIsNone(old.managed_stage);self.assertNotIn("--managed-stage",old.args);old.close()
            req=prepare_run(raw,"",managed_stage=True)
            stage=req.managed_stage;self.assertIn("--managed-stage",req.args);self.assertTrue(stage.path.is_dir())
            req.close();self.assertTrue(stage.path.is_dir())
            stage.cleanup(req.outputs,success=False)
            with self.assertRaises(ValueError):prepare_run(dict(raw,formats=["abc"]),"",managed_stage=True)


class NativeStageLifecycleTests(unittest.TestCase):
    """Exercise parent polling without launching a real process or DCC."""
    setUp=ManagedStageTests.setUp
    def test_poll_owns_stage_until_exit_and_witness_after_cleanup(self):
        from types import SimpleNamespace
        from workflow_studio.native_run import NativeWorkflowRun
        from workflow_studio.runtime.receipt import write_receipt

        raw=dict(schema=1,host="blender",source=str(self.source),output_dir=str(self.output),name="cache",
                 formats=["fbx"],targets=["Body"],frames=[1,2],options={})
        with patch("workflow_studio.runtime.task_profile.resolve_program",return_value="blender"):
            req=prepare_run(raw,"",managed_stage=True)
        stage=req.managed_stage
        staged=stage.path/self.names[0];staged.write_bytes(b"partial")
        class Child:
            code=None
            def poll(self):return self.code
        child=Child();observed=[]
        class Witness:
            def capture(inner,index,node,request):
                observed.append((index,not stage.path.exists(),request.receipt.is_file(),self.final.stat().st_nlink))
        runner=NativeWorkflowRun(self.root,artifact_witness=Witness(),managed_stage=True)
        runner.plan=SimpleNamespace(nodes=[object()]);runner.ledger=dict(state="running",nodes=[dict(state="running")])
        runner.run_path=self.root/"ledger.json";runner.child=child;runner.request=req;runner.state="running"
        self.assertEqual(runner.poll(),"running");self.assertTrue(staged.exists())
        os.link(staged,self.final);write_receipt(req.token,req.receipt,req.outputs);child.code=0
        self.assertEqual(runner.poll(),"succeeded");self.assertEqual(observed,[(0,True,True,1)])
        self.assertFalse(stage.path.exists());self.assertFalse(req.receipt.exists())

    def test_unknown_and_cleanup_refused_stages_remain(self):
        from types import SimpleNamespace
        from workflow_studio.native_run import NativeWorkflowRun
        from workflow_studio.runtime.receipt import write_receipt

        raw=dict(schema=1,host="blender",source=str(self.source),output_dir=str(self.output),name="cache",
                 formats=["fbx"],targets=["Body"],frames=[1,2],options={})
        for mode in ("unknown","refused","cancelled"):
            with self.subTest(mode=mode):
                with patch("workflow_studio.runtime.task_profile.resolve_program",return_value="blender"):
                    req=prepare_run(raw,"",managed_stage=True)
                stage=req.managed_stage
                staged=stage.path/self.names[0];staged.write_bytes(b"partial")
                if mode=="refused":
                    os.link(staged,self.final);write_receipt(req.token,req.receipt,req.outputs)
                    (stage.path/"foreign").write_bytes(b"keep")
                runner=NativeWorkflowRun(self.root,managed_stage=True)
                runner.plan=SimpleNamespace(nodes=[object()]);runner.ledger=dict(state="running",nodes=[dict(state="running")])
                runner.run_path=self.root/"ledger.json";runner.child=SimpleNamespace(poll=lambda:17 if mode=="cancelled" else 0)
                runner.request=req;runner.state="running";runner.deadline=1 if mode=="cancelled" else None
                self.assertEqual(runner.poll(),"cancelled" if mode=="cancelled" else "unknown")
                self.assertEqual(stage.path.exists(),mode!="cancelled")
                if mode=="refused":
                    self.assertEqual(self.final.read_bytes(),b"partial");self.assertTrue((stage.path/"foreign").exists())
                    self.final.unlink()
