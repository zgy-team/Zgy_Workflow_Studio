"""Real-filesystem identity regressions for template-draft reads.

Windows CPython has differing stat/fstat metadata sources. The fixture emits
only per-field equality/availability booleans for a synthetic file, never a
path, handle, raw timestamps, file IDs or other system data. All race tests
perform actual filesystem operations; injection controls only their order.
"""
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow_studio.authoring import template_draft_store as storage
from workflow_studio.model import ValidationError


class TemplateDraftReadIdentityQA(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "synthetic-draft.json"
        self.raw = b'{"fixture":true}'
        self.source.write_bytes(self.raw)

    @staticmethod
    def _same_fields(left, right):
        result = {}
        for field in ("st_dev", "st_ino", "st_size", "st_nlink", "st_mtime_ns",
                      "st_ctime_ns", "st_birthtime_ns", "st_file_attributes"):
            both = hasattr(left, field) and hasattr(right, field)
            result[field + "_available"] = both
            if both:
                result[field + "_equal"] = getattr(left, field) == getattr(right, field)
        result["regular_equal"] = stat.S_ISREG(left.st_mode) == stat.S_ISREG(right.st_mode)
        return result

    def test_actual_stable_file_path_descriptor_metadata_and_exact_bytes(self):
        before = self.source.lstat()
        with self.source.open("rb") as file:
            opened = os.fstat(file.fileno())
            self.assertEqual(file.read(), self.raw)
            after_read = os.fstat(file.fileno())
        after_close = self.source.lstat()
        # Field comparisons are diagnostic only; the old comparison between
        # incompatible metadata providers was the regression, not a contract.
        print("template-draft synthetic stat diagnostics",
              "python=%d.%d" % sys.version_info[:2], "windows=%s" % (os.name == "nt"),
              "path_open=%r" % self._same_fields(before, opened),
              "handle_read=%r" % self._same_fields(opened, after_read),
              "path_close=%r" % self._same_fields(before, after_close), flush=True)
        self.assertTrue(stat.S_ISREG(before.st_mode))
        self.assertEqual(before.st_nlink, 1)
        self.assertEqual(before.st_size, len(self.raw))
        for limit in (len(self.raw), len(self.raw)+1, storage.MAX_TEMPLATE_DRAFT_INDEX_BYTES):
            self.assertEqual(storage._read_file(self.source, limit), self.raw)
        self.assertEqual(self.source.read_bytes(), self.raw)
        with self.assertRaises(ValidationError):
            storage._read_file(self.source, len(self.raw)-1)
        absent = self.root / "missing.json"
        self.assertIsNone(storage._read_file(absent, len(self.raw), missing=True))
        with self.assertRaises(ValidationError):
            storage._read_file(absent, len(self.raw))
        self.assertFalse(absent.exists())

    def test_actual_hardlink_and_nonregular_refusal(self):
        alias = self.root / "another-name.json"
        os.link(self.source, alias)
        self.assertGreaterEqual(self.source.lstat().st_nlink, 2)
        for path in (self.source, alias):
            with self.subTest(kind="hardlink"):
                with self.assertRaises(ValidationError):
                    storage._read_file(path, len(self.raw))
        self.assertEqual(alias.read_bytes(), self.raw)
        alias.unlink()
        self.assertEqual(storage._read_file(self.source, len(self.raw)), self.raw)
        folder = self.root / "directory.json"
        folder.mkdir()
        with self.assertRaises(ValidationError):
            storage._read_file(folder, len(self.raw))
        self.assertTrue(folder.is_dir())

    def test_actual_link_or_reparse_refusal(self):
        alias = self.root / "symbolic.json"
        try:
            alias.symlink_to(self.source)
        except (OSError, NotImplementedError):
            self.skipTest("host does not permit test file symlinks; separate junction guard remains")
        with self.assertRaises(ValidationError):
            storage._read_file(alias, len(self.raw))
        self.assertEqual(self.source.read_bytes(), self.raw)

    def _prepare_same_bytes_replacement(self, target):
        alternate = self.root / "replacement.json"
        alternate.write_bytes(target.read_bytes())
        before = target.lstat()
        os.utime(alternate, ns=(before.st_atime_ns, before.st_mtime_ns))
        if os.name == "nt":
            # Match Windows creation time too. Native identity (volume/file
            # ID) must still distinguish two existing independent NTFS files.
            # Uses actual filesystem metadata, not a substituted stat_result.
            import ctypes
            from ctypes import wintypes
            import msvcrt
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            get_time = kernel.GetFileTime
            get_time.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME),
                                 ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME)]
            get_time.restype = wintypes.BOOL
            set_time = kernel.SetFileTime
            set_time.argtypes = get_time.argtypes
            set_time.restype = wintypes.BOOL
            creation, access, write = [wintypes.FILETIME() for _ in range(3)]
            with target.open("rb") as inp, alternate.open("r+b") as out:
                self.assertTrue(get_time(msvcrt.get_osfhandle(inp.fileno()), ctypes.byref(creation),
                                         ctypes.byref(access), ctypes.byref(write)))
                self.assertTrue(set_time(msvcrt.get_osfhandle(out.fileno()), ctypes.byref(creation),
                                         ctypes.byref(access), ctypes.byref(write)))
        peer = alternate.lstat()
        self.assertEqual(before.st_size, peer.st_size)
        self.assertEqual(before.st_mtime_ns, peer.st_mtime_ns)
        if os.name == "nt":
            # On Python 3.12 birthtime is explicit; older supported Python
            # exposes Windows creation time as st_ctime.
            birth = "st_birthtime_ns" if hasattr(before, "st_birthtime_ns") else "st_ctime_ns"
            self.assertEqual(getattr(before,birth), getattr(peer,birth))
        self.assertNotEqual((before.st_dev, before.st_ino), (peer.st_dev, peer.st_ino),
                            "fixture must be two actual file identities")
        self.assertEqual(peer.st_nlink, 1)
        return alternate

    def test_actual_same_bytes_same_times_replacement_before_open(self):
        alternate = self._prepare_same_bytes_replacement(self.source)
        original_open = Path.open
        attempts = []
        def replace_then_open(path, *args, **kw):
            if path == self.source and args[:1] == ("rb",):
                if not attempts:
                    os.replace(alternate, self.source)
                attempts.append(True)
            return original_open(path, *args, **kw)
        with patch.object(Path, "open", replace_then_open):
            with self.assertRaises(ValidationError):
                storage._read_file(self.source, len(self.raw))
        self.assertTrue(attempts, "race fixture did not reach actual open")
        self.assertFalse(alternate.exists())
        self.assertEqual(self.source.read_bytes(), self.raw)
        self.assertEqual(storage._read_file(self.source, len(self.raw)), self.raw)

    def test_actual_same_bytes_same_times_replacement_after_close(self):
        alternate = self._prepare_same_bytes_replacement(self.source)
        original_open = Path.open
        target = self.source
        switched = []
        wrapped = []
        class ReplaceOnClose:
            def __init__(self, stream): self.stream = stream
            def __enter__(self): return self.stream.__enter__()
            def __exit__(self, *args):
                result = self.stream.__exit__(*args)
                if not switched:
                    os.replace(alternate, target)
                    switched.append(True)
                return result
        def wrapped_open(path, *args, **kw):
            opened = original_open(path, *args, **kw)
            if path == target and args[:1] == ("rb",) and not wrapped:
                wrapped.append(True)
                return ReplaceOnClose(opened)
            return opened
        with patch.object(Path, "open", wrapped_open):
            with self.assertRaises(ValidationError):
                storage._read_file(target, len(self.raw))
        self.assertTrue(switched, "race fixture did not run after actual close")
        self.assertFalse(alternate.exists())
        self.assertEqual(target.read_bytes(), self.raw)
        self.assertEqual(storage._read_file(target, len(self.raw)), self.raw)

    def test_actual_hardlink_added_after_file_read(self):
        target = self.source
        alias = self.root / "added-while-reading.json"
        original_open = Path.open
        switched = []
        wrapped = []
        class LinkOnClose:
            def __init__(self, stream): self.stream = stream
            def __enter__(self): return self.stream.__enter__()
            def __exit__(self, *args):
                result = self.stream.__exit__(*args)
                if not switched:
                    os.link(target, alias)
                    switched.append(True)
                return result
        def wrapped_open(path, *args, **kw):
            opened = original_open(path, *args, **kw)
            if path == target and args[:1] == ("rb",) and not wrapped:
                wrapped.append(True)
                return LinkOnClose(opened)
            return opened
        with patch.object(Path, "open", wrapped_open):
            with self.assertRaises(ValidationError):
                storage._read_file(target, len(self.raw))
        self.assertTrue(switched)
        self.assertEqual(target.lstat().st_nlink, 2)
        self.assertEqual(alias.read_bytes(), self.raw)
        alias.unlink()
        self.assertEqual(storage._read_file(target, len(self.raw)), self.raw)


    def test_actual_metadata_changes_during_read_or_are_blocked_by_os(self):
        target = self.source
        old = target.lstat()
        original_open = Path.open
        outcome = []
        wrapped = []
        class MutationDuringRead:
            def __init__(self, stream): self.stream = stream
            def __enter__(self):
                self.stream.__enter__()
                return self
            def __exit__(self, *args): return self.stream.__exit__(*args)
            def fileno(self): return self.stream.fileno()
            def read(self, *args):
                data = self.stream.read(*args)
                try:
                    os.utime(target, ns=(old.st_atime_ns, old.st_mtime_ns-120_000_000_000))
                except (PermissionError, OSError) as exc:
                    # An open-handle share restriction is itself safe. Do
                    # not equate an unsupported unrelated filesystem error
                    # with a product rejection or waive an untested branch.
                    if os.name != "nt" or getattr(exc,"winerror",None) not in (5,32,33):
                        raise
                    outcome.append(False)
                else:
                    outcome.append(True)
                return data
        def wrapped_open(path, *args, **kw):
            opened = original_open(path, *args, **kw)
            if path == target and args[:1] == ("rb",) and not wrapped:
                wrapped.append(True)
                return MutationDuringRead(opened)
            return opened
        rejected = False
        with patch.object(Path, "open", wrapped_open):
            try:
                result = storage._read_file(target, len(self.raw))
            except ValidationError:
                rejected = True
        self.assertEqual(len(outcome),1,"fixture did not run inside the actual data read")
        if outcome[0]:
            self.assertTrue(rejected, "an admitted metadata mutation cannot return a confirmed read")
            self.assertNotEqual(target.lstat().st_mtime_ns,old.st_mtime_ns)
        else:
            self.assertEqual(target.lstat().st_mtime_ns,old.st_mtime_ns)
            self.assertFalse(rejected, "the OS denied the mutation; the stable read must still pass")
            self.assertEqual(result,self.raw)
        print("template-draft synthetic metadata mutation", "admitted=%s" % outcome[0],
              "rejected=%s" % rejected, flush=True)
        self.assertEqual(storage._read_file(target,len(self.raw)),self.raw)


if __name__ == "__main__":
    unittest.main()
