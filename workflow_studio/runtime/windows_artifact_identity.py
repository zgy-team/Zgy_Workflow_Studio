"""Exact Windows file identity from the same API for path and opened handle.

No CRT/path-stat comparison: CPython's Windows lstat and fstat can report
different representations for the same file. Native FileIdInfo preserves the
128-bit identifier (including ReFS) and volume serial. Unsupported filesystems
are not considered verified.
"""
import ctypes
from ctypes import wintypes
from pathlib import Path


class FILE_ID_INFO(ctypes.Structure):
    _fields_ = [("VolumeSerialNumber", ctypes.c_uint64), ("FileId", ctypes.c_ubyte * 16)]


class FILE_BASIC_INFO(ctypes.Structure):
    _fields_ = [("CreationTime", ctypes.c_int64), ("LastAccessTime", ctypes.c_int64),
                ("LastWriteTime", ctypes.c_int64), ("ChangeTime", ctypes.c_int64),
                ("FileAttributes", wintypes.DWORD)]


class FILE_STANDARD_INFO(ctypes.Structure):
    _fields_ = [("AllocationSize", ctypes.c_int64), ("EndOfFile", ctypes.c_int64),
                ("NumberOfLinks", wintypes.DWORD), ("DeletePending", ctypes.c_ubyte),
                ("Directory", ctypes.c_ubyte)]


class FILE_ATTRIBUTE_TAG_INFO(ctypes.Structure):
    _fields_ = [("FileAttributes", wintypes.DWORD), ("ReparseTag", wintypes.DWORD)]


def _kernel():
    dll = ctypes.WinDLL("kernel32", use_last_error=True)
    dll.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    dll.CreateFileW.restype = wintypes.HANDLE
    dll.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                 ctypes.c_void_p, wintypes.DWORD]
    dll.GetFileInformationByHandleEx.restype = wintypes.BOOL
    dll.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    dll.GetDriveTypeW.restype = ctypes.c_uint
    dll.GetFileType.argtypes = [wintypes.HANDLE]
    dll.GetFileType.restype = wintypes.DWORD
    dll.CloseHandle.argtypes = [wintypes.HANDLE]
    dll.CloseHandle.restype = wintypes.BOOL
    return dll


def _query(dll, handle, kind, cls):
    value = cls()
    if not dll.GetFileInformationByHandleEx(handle, kind, ctypes.byref(value), ctypes.sizeof(value)):
        raise OSError("Windows file identity unavailable")
    return value


def _record(dll, handle):
    if dll.GetFileType(handle) != 1:  # FILE_TYPE_DISK
        raise OSError("Windows handle is not a disk file")
    basic = _query(dll, handle, 0, FILE_BASIC_INFO)
    standard = _query(dll, handle, 1, FILE_STANDARD_INFO)
    tag = _query(dll, handle, 9, FILE_ATTRIBUTE_TAG_INFO)
    ident = _query(dll, handle, 18, FILE_ID_INFO)
    if (basic.FileAttributes | tag.FileAttributes) & 0x400 or tag.ReparseTag or standard.DeletePending:
        raise OSError("Windows reparse or delete-pending file")
    file_id = int.from_bytes(bytes(ident.FileId), "little")
    if not file_id or not ident.VolumeSerialNumber:
        raise OSError("Windows file identity unavailable")
    return ([int(ident.VolumeSerialNumber), file_id, int(standard.EndOfFile),
             int(basic.LastWriteTime), int(basic.ChangeTime), int(basic.CreationTime)],
            int(standard.NumberOfLinks), bool(standard.Directory))


def record_path(path):
    dll = _kernel()
    # Apply to all evidence files, including the private receipt, metadata,
    # and seal, not just the authorized output root.
    path = Path(path)
    if not path.is_absolute() or path.anchor.startswith("\\\\") or dll.GetDriveTypeW(path.anchor) not in (2, 3, 6):
        raise OSError("Windows identity requires a known local drive")
    # Attributes-only, share normal reads/writes/deletes, never follow the
    # final reparse point. BACKUP_SEMANTICS also permits directory identity.
    handle = dll.CreateFileW(str(path), 0x80, 0x7, None, 3, 0x02200000, None)
    if handle is None or handle == ctypes.c_void_p(-1).value:
        raise OSError("Windows file identity open failed")
    try:
        return _record(dll, handle)
    finally:
        if not dll.CloseHandle(handle):
            raise OSError("Windows file identity handle close failed")


def record_fd(fd):
    import msvcrt
    # Borrow the actual Python reader's handle. The file stream owns closure.
    return _record(_kernel(), msvcrt.get_osfhandle(fd))
