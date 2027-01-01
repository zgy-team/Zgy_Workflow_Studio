"""Actual NativeWorkflowRun/CLI/process lifecycle; no DCC or large files."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from workflow_studio.native_run import NativeWorkflowRun
from workflow_studio.runtime.task_profile import prepare_run
from workflow_studio.runtime.artifact_binding import ArtifactWitness
from workflow_studio.templates import build

ROOT=Path(__file__).resolve().parents[1]
CHILD=ROOT/'tests'/'managed_stage_child_fixture.py'
PAYLOAD=b'Synthetic trusted child fixture\n'+b'x'*2048

@contextmanager
def real_child(mode, ready):
    requests=[]
    def prepare(*args,**kwargs):
        request=prepare_run(*args,**kwargs)
        # Preserve the *actual* canonical CLI tail and new fixed managed flag.
        tail=request.args[request.args.index('--')+1:]
        request.program=sys.executable
        request.args=[str(CHILD),'--mode',mode,'--ready',str(ready),'--',*tail]
        requests.append(request)
        return request
    with patch('workflow_studio.native_run.prepare_run',side_effect=prepare):
        yield requests

class NativeManagedStageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='zgy-managed-stage-test-');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.source=self.root/'shot.blend';self.source.write_bytes(b'unchanged source fixture')
        self.out=self.root/'outputs';self.out.mkdir()
        self.program=self.root/('blender.exe' if os.name=='nt' else 'blender')
        self.program.touch();self.program.chmod(0o700)
        self.foreign=self.out/'unrelated.fbx';self.foreign.write_bytes(b'foreign output')
        self.legacy=self.out/'.zgy-export-old-random';self.legacy.mkdir();(self.legacy/'partial').write_bytes(b'legacy data')
        self.other=self.out/('.zgy-owned-'+'a'*32);self.other.mkdir();(self.other/'partial').write_bytes(b'other run')
        self.ready=self.root/'ready'
        self.run=NativeWorkflowRun(self.root/'runs',managed_stage=True)
        self.addCleanup(self.stop_live)

    def stop_live(self):
        if self.run.busy:
            try:self.run.shutdown()
            except RuntimeError:
                if self.run.child and self.run.child.poll() is None:
                    self.run.child.kill();self.run.child.wait(timeout=5)
                raise

    def graph(self,fmt='fbx'):
        return build('blender-obj' if fmt=='obj-snapshot' else 'blender-fbx',
                     {'source':str(self.source),'directory':str(self.out),'targets':['Body'],'frames':[3,3]})

    def launch(self,requests,fmt='fbx'):
        self.run.start(self.graph(fmt),{'blender':str(self.program)})
        self.run.poll()
        self.assertIsNotNone(self.run.child)
        until=time.monotonic()+10
        while (not self.ready.exists() or not self.ready.stat().st_size) and time.monotonic()<until:
            if self.run.child.poll() is not None:break
            time.sleep(.01)
        self.assertTrue(self.ready.is_file(),self.run.log_path.read_text(errors='replace'))
        self.assertEqual(len(requests),1)
        req=requests[0];stage=Path(self.ready.read_text(encoding='utf8'))
        self.assertIsNotNone(req.managed_stage)
        self.assertEqual(req.managed_stage.path,stage)
        self.assertEqual(stage,self.out/('.zgy-owned-'+req.token))
        self.assertIn('--managed-stage',req.args)
        return req,stage

    def terminal(self):
        until=time.monotonic()+12
        while self.run.busy and time.monotonic()<until:
            self.run.poll();time.sleep(.01)
        self.assertFalse(self.run.busy,self.run.message)
        self.assertIsNone(self.run.child)
        return self.run.state

    def protected(self):
        self.assertEqual(self.source.read_bytes(),b'unchanged source fixture')
        self.assertEqual(self.foreign.read_bytes(),b'foreign output')
        self.assertEqual((self.legacy/'partial').read_bytes(),b'legacy data')
        self.assertEqual((self.other/'partial').read_bytes(),b'other run')

    def test_actual_cancel_kills_only_owned_stage_after_exit(self):
        with real_child('kill',self.ready) as requests:
            req,stage=self.launch(requests);child=self.run.child
            self.assertIsNone(child.poll())
            self.assertTrue(stage.is_dir())
            self.assertEqual((stage/req.outputs[0].name).read_bytes(),PAYLOAD)
            # Poll during live child must not clean, even if cancellation was
            # initiated; POSIX fixture deliberately ignores SIGTERM.
            self.run.poll();self.assertTrue(stage.is_dir())
            self.run.cancel()
            if child.poll() is None:self.assertTrue(stage.is_dir())
            self.assertEqual(self.terminal(),'cancelled')
            self.assertIsNotNone(child.poll())
            self.assertFalse(stage.exists());self.assertFalse(req.outputs[0].exists())
            self.protected()

    def test_nonzero_exit_reclaims_owned_but_zero_without_receipt_is_unknown(self):
        with real_child('nonzero',self.ready) as requests:
            req,stage=self.launch(requests)
            self.assertEqual(self.terminal(),'failed')
            self.assertFalse(stage.exists());self.assertFalse(req.outputs[0].exists())
        self.ready.unlink()
        with real_child('zero-no-receipt',self.ready) as requests:
            req,stage=self.launch(requests)
            self.assertEqual(self.terminal(),'unknown')
            self.assertTrue(stage.is_dir());self.assertEqual((stage/req.outputs[0].name).read_bytes(),PAYLOAD)
            self.assertFalse(req.outputs[0].exists());self.protected()

    def test_actual_partial_publish_with_final_link_is_unknown_and_retained(self):
        with real_child('partial-publish',self.ready) as requests:
            req,stage=self.launch(requests)
            final=req.outputs[0];staged=stage/final.name
            self.assertTrue(final.samefile(staged))
            self.assertEqual(final.read_bytes(),PAYLOAD)
            self.run.cancel();self.assertEqual(self.terminal(),'unknown')
            self.assertTrue(final.samefile(staged),'unknown result must keep both published and staged identity')
            self.assertEqual(final.read_bytes(),PAYLOAD);self.protected()

    def test_confirmed_success_reclaims_stage_before_actual_digest_witness(self):
        self.run.artifact_witness=ArtifactWitness('b'*32,'blender-fbx','stored:'+'c'*64,self.out)
        with real_child('success',self.ready) as requests:
            req,stage=self.launch(requests)
            self.assertEqual(self.terminal(),'succeeded')
            self.assertFalse(stage.exists())
            final=req.outputs[0]
            self.assertEqual(final.read_bytes(),PAYLOAD);self.assertEqual(final.stat().st_nlink,1)
            entries=list(self.run.artifact_witness.entries.values())
            self.assertEqual(len(entries),1,entries);self.assertNotIn('error',entries[0],entries)
            self.assertEqual(entries[0]['sha256'],hashlib.sha256(PAYLOAD).hexdigest())
            self.protected()

    def test_obj_single_format_uses_same_owned_lifecycle(self):
        with real_child('success',self.ready) as requests:
            req,stage=self.launch(requests,'obj-snapshot')
            self.assertEqual(self.terminal(),'succeeded')
            self.assertEqual(req.outputs[0].suffix,'.obj');self.assertEqual(req.outputs[0].read_bytes(),PAYLOAD)
            self.assertFalse(stage.exists());self.protected()

    def test_default_native_legacy_stage_behavior_is_unchanged(self):
        self.run=NativeWorkflowRun(self.root/'legacy-runs')
        with real_child('nonzero',self.ready) as requests:
            self.run.start(self.graph(),{'blender':str(self.program)});self.run.poll()
            self.run.child.wait(timeout=8)
            self.assertTrue(self.ready.is_file(),self.run.log_path.read_text(errors='replace'))
            req=requests[0];stage=Path(self.ready.read_text(encoding='utf8'))
            self.assertIsNone(req.managed_stage);self.assertNotIn('--managed-stage',req.args)
            self.assertTrue(stage.name.startswith('.zgy-export-'))
            self.assertEqual(self.terminal(),'failed')
            self.assertEqual((stage/req.outputs[0].name).read_bytes(),PAYLOAD)
            self.assertFalse(req.outputs[0].exists());self.protected()

    def test_spawn_without_confirmed_handle_retains_new_reservation(self):
        with real_child('success',self.ready) as requests, patch('workflow_studio.native_run.subprocess.Popen',side_effect=OSError('injected launch uncertainty')):
            self.run.start(self.graph(),{'blender':str(self.program)});self.run.poll()
            self.assertEqual(self.run.state,'unknown');self.assertFalse(self.run.busy)
            req=requests[0];stage=req.managed_stage.path
            self.assertTrue(stage.is_dir());self.assertFalse(req.outputs[0].exists());self.assertFalse(self.ready.exists())
            self.protected()

    def test_marker_changed_retains_stage_and_escalates_uncertainty(self):
        with real_child('kill',self.ready) as requests:
            req,stage=self.launch(requests)
            marker=stage/('.zgy-owner-'+req.token+'.json')
            original=marker.read_bytes()
            # Rewrite exact path with a different token/identity; never
            # convert corrupt ownership to an authorization for deletion.
            marker.write_bytes(original.replace(req.token.encode(),b'd'*32))
            self.run.cancel();self.assertEqual(self.terminal(),'unknown')
            self.assertTrue(stage.is_dir());self.assertEqual((stage/req.outputs[0].name).read_bytes(),PAYLOAD)
            self.protected()

    def test_replaced_stage_with_copied_marker_does_not_gain_ownership(self):
        with real_child('nonzero',self.ready) as requests:
            req,stage=self.launch(requests)
            self.run.child.wait(timeout=5)
            original=self.out/'retired-original'
            stage.rename(original)
            stage.mkdir()
            shutil.copy2(original/('.zgy-owner-'+req.token+'.json'),stage/('.zgy-owner-'+req.token+'.json'))
            (stage/'foreign').write_bytes(b'replacement stage evidence')
            self.assertEqual(self.terminal(),'unknown')
            self.assertEqual((stage/'foreign').read_bytes(),b'replacement stage evidence')
            self.assertEqual((original/req.outputs[0].name).read_bytes(),PAYLOAD);self.protected()

    def test_nested_link_refuses_whole_cleanup_without_touching_target(self):
        with real_child('nonzero',self.ready) as requests:
            req,stage=self.launch(requests);self.run.child.wait(timeout=5)
            nested=stage/'nested';nested.mkdir()
            outside=self.root/'protected.bin';outside.write_bytes(b'outside untouched')
            try:(nested/'link').symlink_to(outside)
            except OSError as exc:self.skipTest('symlink unavailable on this OS/account: '+str(exc))
            self.assertEqual(self.terminal(),'unknown')
            self.assertTrue((nested/'link').is_symlink());self.assertEqual(outside.read_bytes(),b'outside untouched')
            self.assertEqual((stage/req.outputs[0].name).read_bytes(),PAYLOAD);self.protected()

    def test_replaced_output_root_never_follows_new_directory(self):
        with real_child('nonzero',self.ready) as requests:
            req,stage=self.launch(requests);self.run.child.wait(timeout=5)
            old=self.root/'retired-output-root'
            try:self.out.rename(old)
            except OSError as exc:
                if os.name=='nt':self.skipTest('OS held output root against rename: '+str(exc))
                raise
            self.out.mkdir()
            replacement=self.out/stage.name;replacement.mkdir()
            shutil.copy2(old/stage.name/('.zgy-owner-'+req.token+'.json'),replacement/('.zgy-owner-'+req.token+'.json'))
            (replacement/'foreign').write_bytes(b'new root sentinel')
            self.assertEqual(self.terminal(),'unknown')
            self.assertEqual((replacement/'foreign').read_bytes(),b'new root sentinel')
            self.assertEqual((old/stage.name/req.outputs[0].name).read_bytes(),PAYLOAD)
            self.assertEqual((old/self.foreign.name).read_bytes(),b'foreign output')
            self.assertEqual(self.source.read_bytes(),b'unchanged source fixture')


if __name__=='__main__':unittest.main()
