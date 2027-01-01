"""Independent append-only store for private composite definition snapshots.

Index bytes are the only commit authority. Orphans are invisible; only an
explicit same-origin creation can reuse an exact existing snapshot. This is
an internal storage contract, not module installation or a transport API.
"""
import copy
import hashlib
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path

from workflow_studio.catalog import canonical
from workflow_studio.model import ValidationError
from workflow_studio.module_paths import SHA256, decode_json
from workflow_studio.runtime.task_profile import _bytes, _replace
from workflow_studio.storage import ModuleLibrary, _module_lock, _safe_path
from .template_draft import (
    MAX_TEMPLATE_DRAFT_BYTES, _origin, serialize_template_draft, restore_template_draft,
)

MAX_TEMPLATE_DRAFTS = 64
MAX_TEMPLATE_DRAFT_INDEX_BYTES = 256 * 1024
_STORED = re.compile(r"stored:[a-f0-9]{64}\Z")
_ENTRY_FIELDS = {"id", "origin", "snapshot_sha256", "size", "label"}


class TemplateDraftConflict(RuntimeError):
    """A cooperating writer or stale index prevented a confirmed commit."""


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _identifier(origin):
    return _digest(canonical(_origin(origin)))


def _revision(data):
    return "new" if data is None else "stored:" + _digest(data)


def _index_revision(value):
    if type(value) is not str or (value != "new" and not _STORED.fullmatch(value)):
        raise ValidationError("Invalid template draft index revision")
    return value


def _sha(value):
    if type(value) is not str or not SHA256.fullmatch(value):
        raise ValidationError("Invalid template draft identifier or digest")
    return value


def _regular(info):
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and not getattr(info, "st_file_attributes", 0) & 0x400)


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _windows_regular(info):
    # File identity must actually be available, not zero-valued placeholders
    # from a filesystem/API that cannot establish the file's identity.
    return _regular(info) and info.st_dev > 0 and info.st_ino > 0


def _windows_kind_identity(info):
    return _identity(info) + (getattr(info, "st_birthtime_ns", None),)


def _windows_cross_identity(info):
    # CPython 3.12 win32_xstat reports creation time as path st_ctime,
    # while fstat's FILE_BASIC_INFO can report metadata ChangeTime.
    # Compare like-kind ctime exactly and cross-check the common fields,
    # including birthtime when the runtime supplies it. We do not omit
    # either device/file ID or the same-kind change/creation time checks.
    # https://github.com/python/cpython/issues/157671
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            getattr(info, "st_birthtime_ns", None))


def _read_windows_file(path, limit, before):
    """Use the same handle API for both actual and path-witness identity.

    On Windows 3.8/3.12 fstat obtains Win32 handle metadata. The second
    independent read-only path open checks the actual path while the data
    handle is still open. Path lstat remains an independent before/after
    guard, including ctime and reparse/nlink checks. Ordinary replacement
    is rejected; this does not promise hostile same-user TOCTOU resistance.
    """
    if not _windows_regular(before):
        raise ValidationError("Template draft file identity is unavailable")
    with _safe_path(path).open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if (not _windows_regular(opened)
                or _windows_cross_identity(opened) != _windows_cross_identity(before)):
            raise ValidationError("Template draft file changed while opening")
        data = stream.read(limit + 1)
        readback = os.fstat(stream.fileno())
        handle_identity = _windows_kind_identity(opened)
        if (not _windows_regular(readback) or _windows_kind_identity(readback) != handle_identity
                or len(data) != before.st_size or len(data) > limit):
            raise ValidationError("Template draft file changed while reading")
        # Both descriptors reference ordinary independent files and must
        # report the same complete handle identity; this also rejects a
        # changed pathname even if the original stream remains readable.
        with _safe_path(path).open("rb") as witness:
            rebound = os.fstat(witness.fileno())
            final = os.fstat(stream.fileno())
            if (not _windows_regular(rebound) or not _windows_regular(final)
                    or _windows_kind_identity(rebound) != handle_identity
                    or _windows_kind_identity(final) != handle_identity):
                raise ValidationError("Template draft file changed while reading")
    after = _safe_path(path).lstat()
    if not _windows_regular(after) or _windows_kind_identity(before) != _windows_kind_identity(after):
        raise ValidationError("Template draft file changed while reading")
    return data


def _read_file(path, limit, *, missing=False):
    """Bound and check an independent regular file, before and after reading.

    The existing safe-path walk rejects symlinks/reparse points including
    ancestors. Rechecks also reject ordinary concurrent non-cooperating
    changes. No hostile same-user TOCTOU guarantee is implied.
    """
    path = _safe_path(path)
    try:
        before = path.lstat()
    except FileNotFoundError as exc:
        if missing:
            return None
        raise ValidationError("Missing indexed template draft file") from exc
    except OSError as exc:
        raise ValidationError("Cannot inspect template draft file") from exc
    if not _regular(before) or not 0 <= before.st_size <= limit:
        raise ValidationError("Template draft file is not independent or exceeds its limit")
    try:
        if os.name == "nt":
            return _read_windows_file(path, limit, before)
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            if not _regular(opened) or _identity(opened) != _identity(before):
                raise ValidationError("Template draft file changed while opening")
            data = stream.read(limit + 1)
            closed = os.fstat(stream.fileno())
        after = _safe_path(path).lstat()
    except OSError as exc:
        raise ValidationError("Cannot safely read template draft file") from exc
    if (len(data) != before.st_size or len(data) > limit or not _regular(closed)
            or not _regular(after) or _identity(before) != _identity(closed)
            or _identity(before) != _identity(after)):
        raise ValidationError("Template draft file changed while reading")
    return data


def _check_lock(path, *, missing=False):
    # Do not read another process's locked byte. Windows byte-range locks
    # can deny a second handle even in the same process. Stat-only validates
    # independence before the existing portable lock acquires its own handle.
    path = _safe_path(path)
    try:
        info = path.lstat()
    except FileNotFoundError as exc:
        if missing:
            return
        raise ValidationError("Missing template draft lock") from exc
    except OSError as exc:
        raise ValidationError("Cannot inspect template draft lock") from exc
    # The inherited lock uses the first byte only. Two simultaneous first
    # opens can both append its sentinel before locking; the resulting two
    # bytes are legitimate. Do not read, truncate or rewrite lock content.
    if not _regular(info) or (not missing and info.st_size < 1):
        raise ValidationError("Invalid template draft lock")


def _index_document(raw):
    if raw is None:
        return {"schema": 1, "entries": []}
    doc = decode_json(raw)
    if (type(doc) is not dict or set(doc) != {"schema", "entries"} or
            type(doc["schema"]) is not int or doc["schema"] != 1 or
            type(doc["entries"]) is not list or len(doc["entries"]) > MAX_TEMPLATE_DRAFTS):
        raise ValidationError("Invalid template draft index")
    seen = set()
    for entry in doc["entries"]:
        if type(entry) is not dict or set(entry) != _ENTRY_FIELDS:
            raise ValidationError("Invalid template draft index entry")
        ident, origin = _sha(entry["id"]), _origin(entry["origin"])
        label, size = entry["label"], entry["size"]
        _sha(entry["snapshot_sha256"])
        if (ident != _identifier(origin) or ident in seen or type(size) is not int
                or not 1 <= size <= MAX_TEMPLATE_DRAFT_BYTES or type(label) is not str
                or len(label) > 100 or "\0" in label or not label.strip()):
            raise ValidationError("Invalid or duplicate template draft index identity")
        seen.add(ident)
    return doc


class TemplateDraftStore:
    """Only this dedicated directory can be changed; no scan/delete/update."""

    def __init__(self, directory):
        self.root = Path(directory)
        self.path = self.root / "index.json"
        self.lock_path = self.root / ".modules.lock"

    def _snapshot_path(self, ident):
        return self.root / "snapshots" / _sha(ident) / "draft.json"

    def _raw_index(self):
        return _read_file(self.path, MAX_TEMPLATE_DRAFT_INDEX_BYTES, missing=True)

    @staticmethod
    def _decode_entry(data, entry):
        # Expected origin and byte identity come from the independent index (or
        # the trusted just-captured server entry during first publication).
        if len(data) != entry["size"] or _digest(data) != entry["snapshot_sha256"]:
            raise ValidationError("Template draft snapshot does not match index bytes")
        envelope = restore_template_draft(data, entry["origin"])
        if envelope["definition"]["name"] != entry["label"]:
            raise ValidationError("Template draft snapshot label does not match index")
        return envelope

    def _read_entry(self, entry):
        data = _read_file(self._snapshot_path(entry["id"]), MAX_TEMPLATE_DRAFT_BYTES)
        return data, self._decode_entry(data, entry)

    def _state(self, *, keep_id=None):
        raw = self._raw_index()
        doc = _index_document(raw)
        # Full indexed verification is deliberately bounded and cold; never
        # enumerate unindexed snapshots or interrupted staging directories.
        # Retain only the one requested record and its original verified bytes.
        # A response must not reconstruct bytes from a parsed envelope.
        selected = None
        for entry in doc["entries"]:
            data, envelope = self._read_entry(entry)
            if entry["id"] == keep_id:
                selected = (copy.deepcopy(entry), data, envelope)
        return raw, doc, selected

    @contextmanager
    def _locked(self):
        # Reuse the existing cross-process nonblocking lock, but first reject
        # hard links/nonregular/reparse paths that its generic implementation
        # does not otherwise rule out. An empty lock after interruption is safe
        # to initialize; no document is rewritten.
        _check_lock(self.lock_path, missing=True)
        try:
            with _module_lock(self.root):
                _check_lock(self.lock_path)
                yield
        except RuntimeError as exc:
            if isinstance(exc, TemplateDraftConflict):
                raise
            raise TemplateDraftConflict("Template draft store is busy or changed; reread explicitly") from exc

    def list(self):
        """Preserve the internal committed index view without a byte receipt."""
        raw, doc, _ = self._state()
        return dict(revision=_revision(raw), entries=copy.deepcopy(doc["entries"]))

    def list_with_bytes(self):
        """Public readback: verify every entry and reconfirm actual index bytes."""
        raw, doc, _ = self._state()
        confirmed = self._confirm_index(raw)
        return dict(revision=_revision(confirmed), entries=copy.deepcopy(doc["entries"])), confirmed

    def _confirm_index(self, expected):
        # Explicit readback at this point, not a promise that future writers
        # cannot advance the index. A failed recheck is uncertain, not replay.
        try:
            current = self._raw_index()
        except (ValidationError, OSError) as exc:
            raise TemplateDraftConflict("Template draft index could not be reconfirmed") from exc
        if current != expected:
            raise TemplateDraftConflict("Template draft index changed during readback")
        return current

    def _selected(self, ident, expected_snapshot_sha256, *, require_current=False):
        _sha(ident)
        _sha(expected_snapshot_sha256)
        raw, _, selected = self._state(keep_id=ident)
        if selected is None or selected[0]["snapshot_sha256"] != expected_snapshot_sha256:
            raise ValidationError("Unknown template draft or snapshot identity changed")
        if require_current:
            self._confirm_index(raw)
        return selected

    def load(self, ident, expected_snapshot_sha256):
        """Preserve the internal parsed-envelope contract."""
        return self._selected(ident, expected_snapshot_sha256)[2]

    def load_with_bytes(self, ident, expected_snapshot_sha256):
        """The exact verified index entry and original immutable bytes.

        Every indexed snapshot is validated in one pass; only the selected
        original byte buffer is retained. The same raw index is confirmed
        after the snapshot read without creating a lock or retrying.
        """
        entry, data, _ = self._selected(ident, expected_snapshot_sha256, require_current=True)
        return entry, data

    def create(self, snapshot, expected_origin, expected_revision):
        """Preserve the internal receipt-only contract."""
        receipt, _, _ = self.create_with_bytes(snapshot, expected_origin, expected_revision)
        return receipt

    def create_with_bytes(self, snapshot, expected_origin, expected_revision):
        """Append a trusted server capture using an independently read index CAS.

        Creation requires independently established source identity from the
        internal caller; the snapshot may not attest its own origin. On the
        read side, origin authority is solely the verified committed index.
        A stale index is a conflict even if the exact origin is saved. Return
        only verified original snapshot and confirmed index byte buffers with
        the receipt; the caller must not synthesize either from parsed JSON.
        """
        expected_revision = _index_revision(expected_revision)
        origin = _origin(expected_origin)
        data = serialize_template_draft(snapshot, origin)
        entry = dict(id=_identifier(origin), origin=origin, snapshot_sha256=_digest(data),
                     size=len(data), label=snapshot["definition"]["name"])
        with self._locked():
            old_raw, doc, selected = self._state(keep_id=entry["id"])
            if _revision(old_raw) != expected_revision:
                raise TemplateDraftConflict("Template draft index has changed; reread explicitly")
            if selected is not None:
                existing, old_data, _ = selected
                if existing != entry or old_data != data:
                    raise ValidationError("Immutable template draft identity conflict")
                confirmed = self._confirm_index(old_raw)
                receipt = dict(revision=_revision(confirmed), entry=existing, status="already-saved")
                return receipt, old_data, confirmed
            if len(doc["entries"]) >= MAX_TEMPLATE_DRAFTS:
                raise ValidationError("Template draft count limit reached")
            index = _bytes(dict(schema=1, entries=doc["entries"] + [entry]))
            if len(index) > MAX_TEMPLATE_DRAFT_INDEX_BYTES:
                raise ValidationError("Template draft index exceeds size limit")
            _index_document(index)
            path = self._snapshot_path(entry["id"])

            def verify_orphan():
                existing_data = _read_file(path, MAX_TEMPLATE_DRAFT_BYTES)
                if existing_data != data:
                    raise ValidationError("Immutable template draft orphan conflict")
                self._decode_entry(existing_data, entry)

            # Complete exclusive directory publication under the dedicated
            # process lock. A pre-index interruption may leave a valid orphan;
            # there is never a retry overwrite or automatic orphan cleanup.
            ModuleLibrary._publish_file(path, data, verify_orphan)
            verify_orphan()
            if self._raw_index() != old_raw:
                raise TemplateDraftConflict("Template draft index changed during publication")
            _replace(_safe_path(self.path), index)
            # No rollback or replay if publication committed but its final
            # receipt cannot be verified. An explicit list is authoritative.
            try:
                committed = self._raw_index()
                if committed != index:
                    raise TemplateDraftConflict("Template draft commit could not be confirmed")
                # Re-read the actual committed record and its exact disk bytes
                # in this same lock. Comparing to the pre-capture serialization
                # is an integrity guard, never the response byte source.
                actual = next((row for row in _index_document(committed)["entries"]
                               if row["id"] == entry["id"]), None)
                if actual != entry:
                    raise TemplateDraftConflict("Template draft committed identity could not be confirmed")
                committed_bytes, _ = self._read_entry(actual)
                if committed_bytes != data:
                    raise TemplateDraftConflict("Template draft commit could not be confirmed")
                confirmed = self._confirm_index(committed)
            except (ValidationError, OSError) as exc:
                # An index might already be committed. Do not misreport this
                # as a validation-only refusal or try to replay the write.
                raise TemplateDraftConflict("Template draft commit could not be confirmed") from exc
            return (dict(revision=_revision(confirmed), entry=copy.deepcopy(actual), status="saved"),
                    committed_bytes, confirmed)
