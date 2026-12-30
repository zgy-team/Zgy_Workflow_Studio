"""Actual Windows same-file path/descriptor identity contract.

Uses only ordinary independent temporary files on the test runner, not mocks of
Win32 file IDs. The broader HTTP/Chromium suite exercises the receipt consumer.
"""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from workflow_studio.runtime.artifact_binding import digest_regular
from workflow_studio.runtime.model import ValidationError


@unittest.skipUnless(os.name == "nt", "Actual Windows identity API")
class WindowsArtifactIdentityTests(unittest.TestCase):
    def test_ordinary_file_path_and_open_descriptor_share_exact_identity(self):
        from workflow_studio.runtime.windows_artifact_identity import record_path, record_fd
        with tempfile.TemporaryDirectory(prefix="studio-artifact-win-") as folder:
            root = Path(folder).resolve()
            path = root / "ordinary metadata.json"
            data = b'{"schema":1,"fixture":true}'
            path.write_bytes(data)
            before = record_path(path)
            self.assertTrue(len(before[0]) == 6 and before[1] == 1 and not before[2])
            with path.open("rb") as stream:
                self.assertTrue(record_fd(stream.fileno()) == before,
                                "Windows path and opened descriptor disagree for the same ordinary file")
                self.assertEqual(stream.read(),data)
                self.assertTrue(record_fd(stream.fileno()) == before,
                                "Read-only descriptor inspection changed the file identity")
            self.assertTrue(record_path(path) == before)
            ident, digest, raw = digest_regular(path,4096,expected=before[0],retain=True)
            self.assertTrue(ident == before[0])
            self.assertEqual(digest,hashlib.sha256(data).hexdigest())
            self.assertEqual(raw,data)

    def test_same_bytes_replacement_is_not_the_original_windows_file(self):
        from workflow_studio.runtime.windows_artifact_identity import record_path
        with tempfile.TemporaryDirectory(prefix="studio-artifact-win-") as folder:
            root = Path(folder).resolve()
            path, replacement = root/"fixture.obj", root/"replacement.obj"
            data = b"synthetic ordinary file"
            path.write_bytes(data)
            replacement.write_bytes(data) # Both files coexist, so cannot reuse the original file ID.
            before = record_path(path)
            info = path.stat()
            os.utime(replacement,ns=(info.st_atime_ns,info.st_mtime_ns))
            os.replace(replacement,path)
            self.assertFalse(record_path(path)[0] == before[0])
            with self.assertRaises((ValidationError,OSError)):
                digest_regular(path,4096,expected=before[0])
            self.assertEqual(path.read_bytes(),data)

    def test_actual_hardlink_count_never_passes_as_independent_file(self):
        from workflow_studio.runtime.windows_artifact_identity import record_path, record_fd
        with tempfile.TemporaryDirectory(prefix="studio-artifact-win-") as folder:
            root = Path(folder).resolve()
            path, alias = root/"fixture.fbx", root/"alias.fbx"
            path.write_bytes(b"synthetic ordinary file")
            try:
                os.link(path,alias)
            except OSError:
                self.skipTest("Test filesystem does not support hardlinks")
            record = record_path(path)
            self.assertEqual(record[1],2)
            with path.open("rb") as stream:
                self.assertTrue(record_fd(stream.fileno()) == record)
            self.assertTrue(record_path(alias) == record)
            with self.assertRaises((ValidationError,OSError)):
                digest_regular(path,4096)
