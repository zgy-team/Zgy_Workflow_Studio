"""Strict Windows metadata comparison: actual stable file and pure field guards."""
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from workflow_studio.authoring.template_draft_store import (
    _read_file, _windows_cross_identity, _windows_kind_identity, _windows_regular,
)


class TemplateDraftWindowsIdentityTests(unittest.TestCase):
    def test_cross_kind_keeps_ids_and_creation_but_same_kind_keeps_ctime(self):
        fields=dict(st_dev=1,st_ino=2,st_size=5,st_mtime_ns=11,st_ctime_ns=12,
                    st_birthtime_ns=12,st_mode=stat.S_IFREG|0o600,st_nlink=1,st_file_attributes=0)
        path=SimpleNamespace(**fields)
        handle=SimpleNamespace(**dict(fields,st_ctime_ns=13))
        self.assertEqual(_windows_cross_identity(path),_windows_cross_identity(handle))
        self.assertNotEqual(_windows_kind_identity(path),_windows_kind_identity(handle))
        self.assertTrue(_windows_regular(path))
        self.assertTrue(_windows_regular(handle))
        for field,value in [("st_dev",3),("st_ino",3),("st_size",6),("st_mtime_ns",14),
                            ("st_birthtime_ns",14)]:
            changed=SimpleNamespace(**dict(fields,**{field:value}))
            self.assertNotEqual(_windows_cross_identity(path),_windows_cross_identity(changed))
        for field,value in [("st_dev",0),("st_ino",0),("st_nlink",2),
                            ("st_mode",stat.S_IFDIR),("st_file_attributes",0x400)]:
            self.assertFalse(_windows_regular(SimpleNamespace(**dict(fields,**{field:value}))))

    @unittest.skipUnless(os.name=="nt","Windows real handle metadata regression")
    def test_real_stable_windows_file_with_nonmatching_metadata_semantics(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"fixture.json"
            data=b'{"fixture":true}\n'
            path.write_bytes(data)
            before=path.lstat()
            with path.open("rb") as stream:
                handle=os.fstat(stream.fileno())
            # Only field names and equality booleans: no private paths,
            # timestamps, serial numbers or file IDs in CI diagnostics.
            names=("st_dev","st_ino","st_size","st_mtime_ns","st_ctime_ns","st_birthtime_ns")
            print("Windows path/handle metadata agreement:",
                  json.dumps({name:(getattr(before,name,None)==getattr(handle,name,None))
                              for name in names if hasattr(before,name) and hasattr(handle,name)},
                             sort_keys=True))
            self.assertEqual(_read_file(path,1024),data)
            self.assertEqual(path.read_bytes(),data)
