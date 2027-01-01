"""Parent-owned temporary stage for the narrow Blender FBX/OBJ worker.

No disk discovery or historical cleanup. The parent retains the exact stage
identity; only an already reaped direct child may be cleaned by its caller.
The normal worker borrows this directory and never removes it.
"""
from dataclasses import dataclass
from itertools import islice
import json
import os
from pathlib import Path
import re
import stat

from ..module_paths import safe_path
from .model import ValidationError

_TOKEN = re.compile(r"[0-9a-f]{32}\Z")
_FORMATS = {("fbx",): ".fbx", ("obj-snapshot",): ".obj"}


class ReservationUnconfirmed(RuntimeError):
    """A newly created stage may remain; do not treat the task as retryable."""


def supported(job):
    return job.host == "blender" and job.formats in _FORMATS and not job.options


def _canonical(path):
    path = safe_path(path)
    if path != path.resolve(strict=True):
        raise OSError("Managed stage requires an exact local path")
    return path


def _directory_identity(path):
    path = _canonical(path)
    s = path.lstat()
    if not stat.S_ISDIR(s.st_mode):
        raise OSError("Managed stage directory identity unavailable")
    if os.name == "nt":
        from .windows_artifact_identity import record_path
        info, _, directory = record_path(path)
        if not directory:
            raise OSError("Managed stage directory identity unavailable")
        return tuple(info[i] for i in (0, 1, 5))
    if not s.st_ino:
        raise OSError("Managed stage directory identity unavailable")
    return (s.st_dev, s.st_ino)


def _file_identity(path):
    path = _canonical(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise OSError("Managed stage entry is not a regular file")
    if os.name == "nt":
        from .windows_artifact_identity import record_path
        ident, links, directory = record_path(path)
        if directory:
            raise OSError("Managed stage entry is not a regular file")
        return tuple(ident), links
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns), info.st_nlink


def _fd_identity(fd):
    if os.name == "nt":
        from .windows_artifact_identity import record_fd
        ident, links, directory = record_fd(fd)
        if directory:
            raise OSError("Managed stage entry is not a regular file")
        return tuple(ident), links
    s = os.fstat(fd)
    if not stat.S_ISREG(s.st_mode):
        raise OSError("Managed stage entry is not a regular file")
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns), s.st_nlink


def _stable_file(identity):
    return (identity[0], identity[1], identity[5]) if os.name == "nt" else identity[:2]


def _marker_bytes(root, token, names, root_identity, stage_identity):
    return json.dumps(dict(schema=1, run_id=token, root=str(root), outputs=list(names),
                           root_identity=list(root_identity), stage_identity=list(stage_identity)),
                      ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf8")


@dataclass(frozen=True)
class ManagedStage:
    root: Path
    token: str
    names: tuple
    root_identity: tuple
    stage_identity: tuple
    marker_identity: tuple

    @property
    def path(self):
        return self.root / (".zgy-owned-" + self.token)

    @property
    def marker(self):
        return self.path / (".zgy-owner-" + self.token + ".json")

    @staticmethod
    def _inputs(root, token, names):
        if not isinstance(token, str) or not _TOKEN.fullmatch(token):
            raise ValidationError("Invalid managed stage token")
        if (not isinstance(names, (tuple, list)) or len(names) != 1 or
                not isinstance(names[0], str) or Path(names[0]).name != names[0] or
                any(c in names[0] for c in "/\\\x00:") or
                Path(names[0]).suffix not in _FORMATS.values()):
            raise ValidationError("Invalid managed stage output name")
        root = Path(root)
        if not root.is_absolute() or root == Path(root.anchor):
            raise ValidationError("Managed stage requires an absolute local output directory")
        root = _canonical(root)
        if len(root.as_posix().encode("utf8")) > 4096:
            raise ValidationError("Managed stage output root exceeds path budget")
        return root, tuple(names)

    @classmethod
    def reserve(cls, root, token, names):
        root, names = cls._inputs(root, token, names)
        root_identity = _directory_identity(root)
        path = root / (".zgy-owned-" + token)
        # Never accept an already existing directory, even with a matching
        # marker. It is not this parent's newly reserved stage.
        path.mkdir(mode=0o700, exist_ok=False)
        try:
            stage_identity = _directory_identity(path)
            marker = path / (".zgy-owner-" + token + ".json")
            if _directory_identity(root) != root_identity:
                raise OSError("Managed stage root changed during reservation")
            payload = _marker_bytes(root, token, names, root_identity, stage_identity)
            with marker.open("xb") as f:
                f.write(payload);f.flush();os.fsync(f.fileno())
            ident, links = _file_identity(marker)
            result = cls(root, token, names, root_identity, stage_identity, ident)
            if links != 1:
                raise OSError("Managed stage marker has unexpected links")
            result.check_ready()
            return result
        except (OSError,ValueError,RuntimeError) as exc:
            # The reservation was created but could not be verified. Its
            # identity is not reliable enough for automatic removal.
            raise ReservationUnconfirmed("Private stage reservation unconfirmed: "+path.name) from exc

    @classmethod
    def borrow(cls, root, token, names):
        root, names = cls._inputs(root, token, names)
        path = root / (".zgy-owned-" + token)
        marker = path / (".zgy-owner-" + token + ".json")
        root_identity, stage_identity = _directory_identity(root), _directory_identity(path)
        ident, links = _file_identity(marker)
        if links != 1:
            raise OSError("Managed stage marker has unexpected links")
        result = cls(root, token, names, root_identity, stage_identity, ident)
        result.check_ready()
        return result

    def _check(self):
        if (_directory_identity(self.root) != self.root_identity or
                _directory_identity(self.path) != self.stage_identity):
            raise OSError("Managed stage directory identity changed")
        payload = _marker_bytes(self.root, self.token, self.names, self.root_identity, self.stage_identity)
        expected = (self.marker_identity, 1)
        if _file_identity(self.marker) != expected:
            raise OSError("Managed stage marker identity changed")
        fd = os.open(str(self.marker), os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as f:
            if _fd_identity(f.fileno()) != expected or f.read(len(payload)+1) != payload or _fd_identity(f.fileno()) != expected:
                raise OSError("Managed stage marker mismatch")
        if (_file_identity(self.marker) != expected or
                _directory_identity(self.root) != self.root_identity or _directory_identity(self.path) != self.stage_identity):
            raise OSError("Managed stage identity changed during verification")

    def _entries(self):
        self._check()
        # Inspect only this exact stage; a single known output plus marker.
        # A foreign entry (or even a third entry) blocks the entire cleanup.
        with os.scandir(self.path) as entries:
            found = {entry.name for entry in islice(entries, 3)}
        if self.marker.name not in found or found - set(self.names) - {self.marker.name}:
            raise OSError("Managed stage has unexpected contents")
        self._check()
        return found - {self.marker.name}

    def check_ready(self):
        if self._entries():
            raise OSError("Managed stage was not empty at launch")

    def check_publish(self):
        if self._entries() != set(self.names):
            raise OSError("Managed stage output is incomplete")
        for name in self.names:
            ident, links = _file_identity(self.path / name)
            if links != 1 or ident[2] <= 0:
                raise OSError("Managed stage output is not an exclusive regular file")

    def cleanup(self, outputs, *, success):
        # This primitive is invoked only by the owning parent after a confirmed
        # child exit (or a proven pre-launch failure). No cleanup on inference.
        outputs = tuple(Path(p) for p in outputs)
        if outputs != tuple(self.root / name for name in self.names):
            raise OSError("Managed stage output plan changed")
        if not success and any(os.path.lexists(p) for p in outputs):
            raise OSError("Managed stage retained with unconfirmed final output")
        finals={}
        if success:
            for output in outputs:
                ident,links=_file_identity(output)
                if ident[2]<=0 or links not in (1,2):
                    raise OSError("Managed stage publication identity unavailable")
                finals[output.name]=(ident,links)
        files = self._entries()
        if success and any(links != (2 if name in files else 1) for name,(_,links) in finals.items()):
            raise OSError("Managed stage publication link count changed")
        for name in files:
            path = self.path / name
            ident, links = _file_identity(path)
            if success:
                final, final_links = _file_identity(self.root / name)
                if ((final,final_links)!=finals[name] or links != 2 or final_links != 2 or
                        _stable_file(ident) != _stable_file(final) or ident[2]!=final[2]):
                    raise OSError("Managed stage output lacks the expected publication link")
            elif links != 1:
                raise OSError("Managed stage has unexpected hard links")
            self._check()
            if _file_identity(path) != (ident, links):
                raise OSError("Managed stage entry changed before cleanup")
            if not success and any(os.path.lexists(p) for p in outputs):
                raise OSError("Managed stage retained with unconfirmed final output")
            path.unlink()
        if self._entries():
            raise OSError("Managed stage changed before cleanup completed")
        if success:
            for output in outputs:
                final,links=_file_identity(output)
                before=finals[output.name][0]
                if links != 1 or _stable_file(final)!=_stable_file(before) or final[2:4]!=before[2:4]:
                    raise OSError("Managed stage publication changed during cleanup")
        if not success and any(os.path.lexists(p) for p in outputs):
            raise OSError("Managed stage retained with unconfirmed final output")
        self.marker.unlink()
        self.path.rmdir()
