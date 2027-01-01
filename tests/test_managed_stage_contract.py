"""Small direct ownership primitive checks; no child or DCC execution."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from workflow_studio.runtime.managed_stage import ManagedStage
from workflow_studio.runtime.task_profile import new_draft, prepare_run, preflight

class ManagedStageContract(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='zgy-stage-contract-');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.output=self.root/'out';self.output.mkdir()
        self.name='result.fbx';self.final=self.output/self.name
        self.token='1'*32
    def reserve(self,name=None):
        return ManagedStage.reserve(self.output,self.token,[name or self.name])

    def test_exact_reserved_stage_and_borrow_never_reuse_other_token(self):
        stage=self.reserve()
        self.assertEqual(stage.path,self.output/('.zgy-owned-'+self.token))
        self.assertTrue(stage.marker.is_file())
        self.assertEqual(ManagedStage.borrow(self.output,self.token,[self.name]),stage)
        with self.assertRaises(FileExistsError):self.reserve()
        for token,names in [('2'*32,[self.name]),(self.token,['other.fbx']),('../bad',[self.name]),(self.token,['../outside.fbx']),(self.token,['.zgy-owner-'+self.token+'.json'])]:
            with self.subTest(token=token,names=names),self.assertRaises((OSError,ValueError)):
                ManagedStage.borrow(self.output,token,names)
        old=self.output/'.zgy-export-legacy';old.mkdir();(old/'foreign').write_bytes(b'unchanged')
        (stage.path/self.name).write_bytes(b'partial')
        with self.assertRaises(OSError):ManagedStage.borrow(self.output,self.token,[self.name])
        stage.cleanup([self.final],success=False)
        self.assertFalse(stage.path.exists());self.assertEqual((old/'foreign').read_bytes(),b'unchanged')

    def test_actual_success_hardlink_removed_without_touching_final(self):
        # A dot-prefixed valid filename cannot collide with the JSON marker.
        name='.zgy-owner-'+self.token+'.fbx';stage=self.reserve(name)
        out=self.output/name;p=stage.path/name;p.write_bytes(b'published')
        stage.check_publish();os.link(p,out)
        self.assertTrue(p.samefile(out));self.assertEqual(out.stat().st_nlink,2)
        stage.cleanup([out],success=True)
        self.assertFalse(stage.path.exists());self.assertEqual(out.read_bytes(),b'published')
        self.assertEqual(out.stat().st_nlink,1)

    def test_unknown_final_or_wrong_success_link_never_cleanup(self):
        stage=self.reserve();p=stage.path/self.name;p.write_bytes(b'partial')
        self.final.write_bytes(b'foreign')
        with self.assertRaises(OSError):stage.cleanup([self.final],success=False)
        with self.assertRaises(OSError):stage.cleanup([self.final],success=True)
        self.assertEqual(p.read_bytes(),b'partial');self.assertEqual(self.final.read_bytes(),b'foreign')
        with self.assertRaises(OSError):stage.cleanup([self.output/'other.fbx'],success=False)
        self.assertEqual(p.read_bytes(),b'partial')

    def test_hardlinked_marker_and_partial_output_refused(self):
        stage=self.reserve();p=stage.path/self.name;p.write_bytes(b'partial')
        marker_alias=self.root/'marker-alias';os.link(stage.marker,marker_alias)
        with self.assertRaises(OSError):stage.cleanup([self.final],success=False)
        self.assertEqual(p.read_bytes(),b'partial');marker_alias.unlink()
        # Removing a hardlink changes marker ctime on some filesystems; use
        # independent fresh token rather than waive the original identity.
        other=ManagedStage.reserve(self.output,'3'*32,[self.name])
        q=other.path/self.name;q.write_bytes(b'partial')
        alias=self.root/'foreign-alias';os.link(q,alias)
        with self.assertRaises(OSError):other.cleanup([self.final],success=False)
        self.assertEqual(q.read_bytes(),b'partial');self.assertEqual(alias.read_bytes(),b'partial')

    def test_unexpected_nested_contents_and_marker_replacement_retain_all(self):
        stage=self.reserve();p=stage.path/self.name;p.write_bytes(b'partial')
        nested=stage.path/'unknown-folder';nested.mkdir();(nested/'user.data').write_bytes(b'not ours')
        with self.assertRaises(OSError):stage.cleanup([self.final],success=False)
        self.assertEqual(p.read_bytes(),b'partial');self.assertEqual((nested/'user.data').read_bytes(),b'not ours')
        shutil.rmtree(nested)
        data=stage.marker.read_bytes();stage.marker.unlink();stage.marker.write_bytes(data)
        with self.assertRaises(OSError):stage.cleanup([self.final],success=False)
        self.assertEqual(p.read_bytes(),b'partial')

    def test_root_symlink_or_stage_symlink_refused(self):
        stage=self.reserve();p=stage.path/self.name;p.write_bytes(b'partial')
        outside=self.root/'outside';outside.mkdir();(outside/'owner').write_bytes(b'outside')
        alias=self.root/'alias'
        try:alias.symlink_to(self.output,target_is_directory=True)
        except OSError as exc:self.skipTest('symlink unavailable: '+str(exc))
        with self.assertRaises((OSError,ValueError)):ManagedStage.reserve(alias,'5'*32,[self.name])
        saved=self.output/'saved';stage.path.rename(saved);stage.path.symlink_to(outside,target_is_directory=True)
        with self.assertRaises((OSError,ValueError)):stage.cleanup([self.final],success=False)
        self.assertEqual((outside/'owner').read_bytes(),b'outside');self.assertEqual((saved/self.name).read_bytes(),b'partial')

    @unittest.skipUnless(os.name=='nt','Windows reparse-point test')
    def test_real_windows_directory_junction_refusal(self):
        stage=self.reserve();(stage.path/self.name).write_bytes(b'partial')
        saved=self.output/'saved';stage.path.rename(saved)
        outside=self.root/'outside';outside.mkdir();(outside/'sentinel').write_bytes(b'outside')
        creation=subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(stage.path),str(outside)],capture_output=True)
        if creation.returncode!=0:self.skipTest('Windows junction creation unavailable')
        try:
            with self.assertRaises((OSError,ValueError)):stage.cleanup([self.final],success=False)
            self.assertEqual((outside/'sentinel').read_bytes(),b'outside')
            self.assertEqual((saved/self.name).read_bytes(),b'partial')
        finally:stage.path.rmdir()

    def test_prepare_legacy_durable_default_no_stage_and_managed_only_opt_in(self):
        src=self.root/'scene.blend';src.write_bytes(b'scene')
        draft=dict(new_draft('blender'),source=str(src),output_dir=str(self.output),name='result',formats=['fbx'],targets=['Body'],frames=[1,1],options={})
        with patch('workflow_studio.runtime.task_profile.resolve_program',return_value='fixture'):
            preview=preflight(draft);self.assertEqual(preview.outputs,(self.final,));self.assertEqual(list(self.output.iterdir()),[])
            ordinary=prepare_run(draft,'fixture')
            try:self.assertIsNone(ordinary.managed_stage);self.assertNotIn('--managed-stage',ordinary.args);self.assertEqual(list(self.output.iterdir()),[])
            finally:ordinary.close()
            durable_root=self.root/('f'*32);durable_root.mkdir()
            durable=prepare_run(draft,'fixture',attempt=durable_root)
            try:self.assertIsNone(durable.managed_stage);self.assertIn('--durable-receipt',durable.args);self.assertNotIn('--managed-stage',durable.args)
            finally:durable.close()
            managed=prepare_run(draft,'fixture',managed_stage=True)
            stage=managed.managed_stage
            self.assertIsNotNone(stage);self.assertIn('--managed-stage',managed.args)
            self.assertTrue(stage.path.is_dir())
            managed.close()
            self.assertTrue(stage.path.is_dir(),'closing private profile does not prove child termination')
            stage.cleanup([self.final],success=False)
            self.assertFalse(stage.path.exists())
            for changes in ({'formats':['fbx','zip']},{'formats':['abc']},{'options':{'global_scale':1.0}}):
                with self.subTest(changes=changes),self.assertRaises((OSError,ValueError)):
                    prepare_run(dict(draft,**changes),'fixture',managed_stage=True)
            with self.assertRaises((OSError,ValueError)):
                prepare_run(draft,'fixture',attempt=durable_root,managed_stage=True)
            self.assertEqual(list(self.output.iterdir()),[])

if __name__=='__main__':unittest.main()
